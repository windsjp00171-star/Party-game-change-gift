"""頒獎：自動獎一個個揭曉 → 全員投票「最佳送禮人」→ 全體簽名聖誕卡。

自動獎（沒有人符合就跳過，同分並列）：
  王者禮物   被搶最多次的禮物（揭曉是誰帶來的）
  江洋大盜   用搶奪卡搶最多次的人（撤回的不算）
  讀心大師   猜猜這是誰猜中最多題的人
  撲克臉     答案騙過最多人的作者
  地獄之王   （天堂地獄版）手上地獄禮物最多的人，至少 2 份
投票獎：大家投「哪一份禮物最好」（不能投自己帶的；天堂地獄版只投天堂禮物），揭曉時才公布是誰送的。

phase_data：seq（頒獎順序，進入頒獎時算好固定下來）、pos（目前第幾項）、step（award／voting／vote_result／card）。
"""
from datetime import datetime, timedelta, timezone

from postgrest.exceptions import APIError

from db import broadcast_progress, supabase
from engine import lobby, settings
from engine.games import gift_battle, quiz
from engine.plan import Plan
from engine.rooms import UNIQUE_VIOLATION, RoomError

MODULE = "awards"
LEAVE = "leave"
VOTE_GRACE = timedelta(seconds=1.5)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _top(counts: dict) -> tuple[list, int]:
    """最高分的 key（同分並列）與分數；全部為 0 時回 ([], 0)。"""
    best = max(counts.values(), default=0)
    if best <= 0:
        return [], 0
    return sorted(k for k, v in counts.items() if v == best), best


def _valid_events(room: dict) -> list[dict]:
    """交換紀錄扣掉被撤回的。"""
    rows = supabase.table("gift_events").select("*").eq("room_id", room["id"]).order("created_at").execute().data or []
    undone = {(e.get("data") or {}).get("undoes") for e in rows if e["kind"] == "undo"}
    return [e for e in rows if e["kind"] != "undo" and e["id"] not in undone]


# ---------- 自動獎 ----------

def compute_auto_awards(room: dict, players: list[dict]) -> list[dict]:
    names = {p["id"]: p["nickname"] for p in players}
    gifts = gift_battle.load_gifts(room)
    events = _valid_events(room)
    out = []

    stolen: dict[int, int] = {}
    for e in events:
        if e["kind"] == "steal":
            n = (e.get("data") or {}).get("take")
            if n is not None:
                stolen[n] = stolen.get(n, 0) + 1
    numbers, times = _top(stolen)
    if numbers:
        by_num = {g["number"]: g for g in gifts}
        winners = [by_num[n]["giver_player_id"] for n in numbers if n in by_num and by_num[n].get("giver_player_id")]
        parts = [f"{n} 號（{names.get(by_num[n].get('giver_player_id'), '')} 帶來的）" for n in numbers if n in by_num]
        out.append({"key": "king_gift", "title": "王者禮物", "icon": "👑", "winner_ids": winners,
                    "detail": f"{'、'.join(parts)} 被搶了 {times} 次，大家都想要！"})

    thieves: dict[str, int] = {}
    for e in events:
        if e["kind"] == "steal" and e.get("actor_player_id"):
            thieves[e["actor_player_id"]] = thieves.get(e["actor_player_id"], 0) + 1
    ids, n = _top(thieves)
    if ids:
        out.append({"key": "thief", "title": "江洋大盜", "icon": "🦹", "winner_ids": ids,
                    "detail": f"整晚搶了 {n} 次禮物"})

    prompts = quiz.get_prompts(room, "guess_who")
    correct: dict[str, int] = {}
    fooled: dict[str, int] = {}
    for p in prompts:
        owner = p.get("owner_player_id")
        for r in quiz.responses(p["id"]):
            if r["choice_player_id"] == owner:
                correct[r["player_id"]] = correct.get(r["player_id"], 0) + 1
            elif owner:
                fooled[owner] = fooled.get(owner, 0) + 1
    ids, n = _top(correct)
    if ids:
        out.append({"key": "mind_reader", "title": "讀心大師", "icon": "🔮", "winner_ids": ids,
                    "detail": f"猜猜這是誰猜中了 {n} 題"})
    ids, n = _top(fooled)
    if ids:
        out.append({"key": "poker_face", "title": "撲克臉", "icon": "😐", "winner_ids": ids,
                    "detail": f"寫的答案騙過了 {n} 個人"})

    if lobby.gift_mode(room) != "classic":
        hell: dict[str, int] = {}
        for g in gifts:
            if g["kind"] == "hell" and g.get("opened") and g.get("holder_player_id"):
                hell[g["holder_player_id"]] = hell.get(g["holder_player_id"], 0) + 1
        ids, n = _top(hell)
        if ids and n >= 2:
            out.append({"key": "hell_king", "title": "地獄之王", "icon": "😈", "winner_ids": ids,
                        "detail": f"手上抱著 {n} 份地獄禮物回家"})
    return out


# ---------- 投票 ----------

def vote_kinds(room: dict) -> set[str]:
    return {"normal"} if lobby.gift_mode(room) == "classic" else {"heaven"}


def vote_options(room: dict, gifts: list[dict], player: dict | None = None) -> list[dict]:
    """可以投的禮物：已拆、好禮物；不能投自己帶的。"""
    kinds = vote_kinds(room)
    return [
        g for g in gifts
        if g.get("opened") and g["kind"] in kinds and g.get("giver_player_id")
        and (player is None or g["giver_player_id"] != player["id"])
    ]


def _vote_prompt(room: dict) -> dict | None:
    prompts = quiz.get_prompts(room, MODULE)
    return prompts[0] if prompts else None


def vote(room: dict, player: dict, number) -> None:
    data = room.get("phase_data") or {}
    if room["phase"] != MODULE or data.get("step") != "voting":
        raise RoomError("現在不是投票時間", 409)
    deadline = data.get("deadline")
    if deadline and _now() > datetime.fromisoformat(deadline) + VOTE_GRACE:
        raise RoomError("投票時間到了！", 409)
    if not player.get("onboarded_at"):
        raise RoomError("請先完成入場", 409)
    gift = next((g for g in vote_options(room, gift_battle.load_gifts(room), player) if g["number"] == number), None)
    if gift is None:
        raise RoomError("這份禮物不能投（不能投自己帶的）")
    prompt = _vote_prompt(room)
    try:
        supabase.table("responses").insert(
            {"room_id": room["id"], "prompt_id": prompt["id"], "player_id": player["id"],
             "choice_player_id": gift["giver_player_id"]}
        ).execute()
    except APIError as exc:
        if exc.code == UNIQUE_VIOLATION:
            raise RoomError("你已經投過了", 409)
        raise
    broadcast_progress(room["code"])


def vote_result(room: dict, players: list[dict]) -> dict:
    names = {p["id"]: p["nickname"] for p in players}
    prompt = _vote_prompt(room)
    rows = quiz.responses(prompt["id"]) if prompt else []
    counts = quiz.vote_counts(rows)
    ids, n = _top(counts)
    gifts = gift_battle.load_gifts(room)
    numbers = {g["giver_player_id"]: g["number"] for g in gifts if g["kind"] in vote_kinds(room)}
    if not ids:
        return {"key": "best_giver", "title": "最佳送禮人", "icon": "🎁", "winner_ids": [],
                "detail": "這次沒有人投票", "votes": 0}
    parts = "、".join(f"{numbers.get(i, '?')} 號" for i in ids)
    return {"key": "best_giver", "title": "最佳送禮人", "icon": "🎁", "winner_ids": ids,
            "detail": f"{parts} 拿下 {n} 票——是 {'、'.join(names.get(i, '') for i in ids)} 送的！", "votes": n}


# ---------- 流程 ----------

def enter(room: dict, base: dict, players: list[dict]) -> Plan:
    seq = [{"type": "award", "award": a} for a in compute_auto_awards(room, players)]
    if vote_options(room, gift_battle.load_gifts(room)):
        seq.append({"type": "vote"})
    seq.append({"type": "card"})

    def make_vote_prompt(rm):
        if any(s["type"] == "vote" for s in seq):
            quiz.insert_prompts(rm, MODULE, [{"room_id": rm["id"], "module": MODULE, "seq": 1, "text": "最佳送禮人"}])

    return Plan(MODULE, _at(room, {**base, "seq": seq}, 0), after=make_vote_prompt)


def _at(room: dict, data: dict, pos: int) -> dict:
    item = data["seq"][pos]
    new = {**data, "pos": pos, "deadline": None, "seconds": None}
    if item["type"] == "award":
        new["step"] = "award"
    elif item["type"] == "vote":
        secs = int(settings.game_params(room, MODULE).get("vote_seconds", 15))
        new.update(step="voting", seconds=secs, deadline=(_now() + timedelta(seconds=secs)).isoformat())
    else:
        new["step"] = "card"
    return new


def plan_next(room: dict, players: list[dict], trigger: str):
    data = room.get("phase_data") or {}
    step = data.get("step")
    if step == "voting":
        result = vote_result(room, players)
        return Plan(MODULE, {**data, "step": "vote_result", "deadline": None, "vote_result": result})
    pos = int(data.get("pos", 0))
    if pos + 1 < len(data.get("seq", [])):
        return Plan(MODULE, _at(room, data, pos + 1))
    return LEAVE


def host_action(room: dict) -> str | None:
    data = room.get("phase_data") or {}
    seq = data.get("seq") or []
    step = data.get("step")
    pos = int(data.get("pos", 0))
    if step == "voting":
        return "提前結束投票，揭曉"
    if pos + 1 < len(seq):
        nxt = seq[pos + 1]["type"]
        return {"award": "下一個獎", "vote": "開始投票：最佳送禮人", "card": "秀出全體簽名卡"}[nxt]
    return None


# ---------- 給畫面的資料 ----------

def current_award(data: dict) -> dict | None:
    step = data.get("step")
    if step == "award":
        return data["seq"][data["pos"]]["award"]
    if step == "vote_result":
        return data.get("vote_result")
    return None


def view(room: dict, players: list[dict], player: dict | None) -> tuple[dict | None, dict | None, dict]:
    if room["phase"] != MODULE:
        return None, None, {}
    data = room.get("phase_data") or {}
    names = {p["id"]: p["nickname"] for p in players}
    avatars = {p["id"]: p.get("avatar") for p in players}
    step = data.get("step")
    seq = data.get("seq") or []
    out = {"step": step, "pos": int(data.get("pos", 0)) + 1, "count": len(seq)}
    ctx: dict = {}
    award = current_award(data)
    if award:
        out["award"] = {
            **{k: award[k] for k in ("key", "title", "icon", "detail")},
            "winners": [{"id": i, "nickname": names.get(i, ""), "avatar": avatars.get(i)} for i in award["winner_ids"]],
        }
        ctx = {"award_title": award["title"], "award_detail": award["detail"],
               "award_winners": "、".join(names.get(i, "") for i in award["winner_ids"]) or "（從缺）"}
    gifts = gift_battle.load_gifts(room) if step == "voting" else []
    if step == "voting":
        prompt = _vote_prompt(room)
        rows = quiz.responses(prompt["id"]) if prompt else []
        out["options"] = [{"number": g["number"], "holder": names.get(g.get("holder_player_id"), "")}
                          for g in vote_options(room, gifts)]
        out["answered"] = len(rows)
        out["total"] = sum(1 for p in players if p.get("onboarded_at"))
    me = None
    if player:
        me = {"won": bool(award and player["id"] in award["winner_ids"])}
        if step == "voting":
            prompt = _vote_prompt(room)
            mine = next((r for r in quiz.responses(prompt["id"]) if r["player_id"] == player["id"]), None) if prompt else None
            me["voted"] = mine is not None
            me["options"] = [{"number": g["number"], "holder": names.get(g.get("holder_player_id"), "")}
                             for g in vote_options(room, gifts, player)]
    return out, me, ctx
