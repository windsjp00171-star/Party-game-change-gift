"""交換禮物大戰（含發道具卡）。規則見 docs/SPEC.md「交換禮物大戰」與 11/28 決議。

流程（phase_data.step）：
  picking   輪到的人選一份還沒拆的禮物（主持人也可以代選）
  opening   拿起來當眾拆開，主持人按「已拆」
  card_window  出卡時間，最先送到的那張卡生效；沒人出卡就自動輪下一位
  resolving 播報結果、現場照螢幕交換，主持人按「下一位」
  last_chance  全部拆完後的最後機會（搶奪卡可以搶任何沒鎖的已拆禮物）
  done      交換結束，主持人按「下一步：頒獎」
  empty     沒有禮物可以玩

三種模式（rooms.settings.gift_mode）：
  classic             每人一份，高分先拆
  heaven_hell_rounds  先天堂回合（高分先），再地獄回合（低分先），地獄回合前最後 3 名各拿一張塞給你卡
  heaven_hell_mixed   好壞混在一池、拆開才知道，每人輪兩圈

撤回：每次「選禮物」「出卡」都把受影響禮物的舊狀態推進 phase_data.history（最多 10 筆），
主持人「撤回上一步」就倒回去。gift_events 只新增不修改，撤回另外記一筆 undo 事件。
"""
import random
import uuid
from datetime import datetime, timedelta, timezone

from db import retry_transient, supabase
from engine import lobby, settings
from engine.plan import Plan
from engine.rooms import RoomError

MODULE = "gift_battle"
CARD_LABELS = {"steal": "搶奪卡", "shield": "保護卡", "swap": "交換卡", "push": "塞給你卡"}
DEAL_WEIGHTS = (("steal", 50), ("shield", 25), ("swap", 25))
TOP_EXTRA_STEAL = 3
BOTTOM_PUSH = 3
STEAL_LOCK = 2
HISTORY_MAX = 10
GIFT_FIELDS = ("holder_player_id", "opened", "times_stolen", "shielded")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _params(room: dict) -> dict:
    p = settings.game_params(room, MODULE)
    return {
        "card_window_seconds": int(p.get("card_window_seconds", 15)),
        "last_chance_seconds": int(p.get("last_chance_seconds", 30)),
    }


# ---------- 資料存取 ----------

def load_gifts(room: dict) -> list[dict]:
    res = supabase.table("gifts").select("*").eq("room_id", room["id"]).order("number").execute()
    return res.data or []


def load_cards(room: dict) -> list[dict]:
    res = supabase.table("cards").select("*").eq("room_id", room["id"]).order("created_at").execute()
    return res.data or []


def _update_gift(gift_id: str, fields: dict) -> None:
    supabase.table("gifts").update(fields).eq("id", gift_id).execute()


def _event(room: dict, event_id: str, kind: str, actor=None, gift_id=None, target=None, data=None) -> None:
    """記一筆交換事件。用固定 event_id 的 upsert：連線中斷重做時不會多記一筆。"""
    supabase.table("gift_events").upsert(
        {
            "id": event_id,
            "room_id": room["id"],
            "kind": kind,
            "actor_player_id": actor,
            "gift_id": gift_id,
            "target_player_id": target,
            "data": data or {},
        },
        on_conflict="id",
        ignore_duplicates=True,
    ).execute()


def is_locked(gift: dict) -> bool:
    return bool(gift.get("shielded")) or int(gift.get("times_stolen") or 0) >= STEAL_LOCK


# ---------- 排名、發卡、順序 ----------

def _ranked(players: list[dict], giver_ids: set[str]) -> list[dict]:
    """有帶禮物的玩家依分數由高到低；同分先入場的在前。"""
    return sorted(
        (p for p in players if p["id"] in giver_ids),
        key=lambda p: (-(p.get("score") or 0), p.get("created_at") or ""),
    )


def deal_cards(room: dict, players: list[dict]) -> None:
    """每人隨機 1 張卡；分數前 3 名多 1 張搶奪卡。已經發過就不再發。"""
    existing = supabase.table("cards").select("id").eq("room_id", room["id"]).limit(1).execute().data
    if existing:
        return
    givers = {g["giver_player_id"] for g in load_gifts(room) if g.get("giver_player_id")}
    ranked = _ranked(players, givers)
    rng = random.SystemRandom()
    kinds, weights = zip(*DEAL_WEIGHTS)
    rows = [{"room_id": room["id"], "player_id": p["id"], "kind": rng.choices(kinds, weights)[0]} for p in ranked]
    rows += [{"room_id": room["id"], "player_id": p["id"], "kind": "steal"} for p in ranked[:TOP_EXTRA_STEAL]]
    if rows:
        supabase.table("cards").insert(rows).execute()


def deal_push_cards(room: dict, players: list[dict]) -> None:
    """地獄回合開始前：分數最後 3 名各拿一張塞給你卡。已經發過就不再發。"""
    existing = (
        supabase.table("cards").select("id").eq("room_id", room["id"]).eq("kind", "push").limit(1).execute().data
    )
    if existing:
        return
    givers = {g["giver_player_id"] for g in load_gifts(room) if g.get("giver_player_id")}
    bottom = list(reversed(_ranked(players, givers)))[:BOTTOM_PUSH]
    if bottom:
        supabase.table("cards").insert(
            [{"room_id": room["id"], "player_id": p["id"], "kind": "push"} for p in bottom]
        ).execute()


def build_rounds(room: dict, players: list[dict], gifts: list[dict]) -> list[dict]:
    mode = lobby.gift_mode(room)

    def givers_of(kind):
        return {g["giver_player_id"] for g in gifts if g.get("giver_player_id") and (kind is None or g["kind"] == kind)}

    def order(kind, low_first=False):
        ids = [p["id"] for p in _ranked(players, givers_of(kind))]
        return list(reversed(ids)) if low_first else ids

    if mode == "heaven_hell_rounds":
        rounds = [
            {"kind": "heaven", "label": "天堂回合", "order": order("heaven")},
            {"kind": "hell", "label": "地獄回合", "order": order("hell", low_first=True)},
        ]
    elif mode == "heaven_hell_mixed":
        rounds = [
            {"kind": None, "label": "第一圈", "order": order(None)},
            {"kind": None, "label": "第二圈", "order": order(None)},
        ]
    else:
        rounds = [{"kind": "normal", "label": "交換禮物", "order": order("normal")}]
    return [r for r in rounds if r["order"]]


# ---------- 輪次 ----------

def _strip(data: dict) -> dict:
    """存進撤回紀錄的 phase_data：不含紀錄本身與步驟序號。"""
    return {k: v for k, v in data.items() if k not in ("history", "step_no")}


def _turn(data: dict, r: int, t: int) -> dict:
    rnd = data["rounds"][r]
    return {
        **data,
        "step": "picking",
        "round_no": r,
        "turn_no": t,
        "actor_player_id": rnd["order"][t],
        "gift_id": None,
        "gift_number": None,
        "deadline": None,
        "seconds": None,
        "result": None,
    }


def _next_position(data: dict) -> tuple[int, int] | None:
    r, t = data["round_no"], data["turn_no"]
    if t + 1 < len(data["rounds"][r]["order"]):
        return r, t + 1
    if r + 1 < len(data["rounds"]):
        return r + 1, 0
    return None


def _after_turn(room: dict, data: dict, players: list[dict]) -> Plan:
    """一輪結束（沒人出卡，或結算完按下一位）：輪下一位、換回合，或進最後機會。"""
    pos = _next_position(data)
    if pos is None:
        secs = _params(room)["last_chance_seconds"]
        new = {
            **data, "step": "last_chance", "actor_player_id": None, "gift_id": None, "gift_number": None,
            "result": None, "seconds": secs, "deadline": (_now() + timedelta(seconds=secs)).isoformat(),
        }
        return Plan(MODULE, new)
    r, t = pos
    if r != data["round_no"] and data["rounds"][r]["kind"] == "hell":
        # 進地獄回合前先停下來說明地獄規則，並發塞給你卡
        rules = {**data, "step": "rules", "rules_key": "gift_battle.hell", "round_no": r, "turn_no": 0,
                 "actor_player_id": None, "gift_id": None, "gift_number": None, "result": None,
                 "deadline": None, "seconds": None}
        return Plan(MODULE, rules, after=lambda rm: deal_push_cards(rm, players))
    return Plan(MODULE, _turn(data, r, t))


def enter(room: dict, base: dict, players: list[dict]) -> Plan:
    gifts = load_gifts(room)
    rounds = build_rounds(room, players, gifts)
    data = {**base, "rounds": rounds, "history": []}
    if not rounds:
        return Plan(MODULE, {**data, "step": "empty"})
    # 先停在「規則說明」，主持人講完才開始第一位
    return Plan(MODULE, {**data, "step": "rules", "round_no": 0, "turn_no": 0, "actor_player_id": None})


BLOCKED = "blocked"
LEAVE = "leave"


def _retrying(after):
    """狀態已經推進後才執行的副作用（改禮物持有人、標記已拆、記事件）。

    這些動作重做也不會出錯，所以連線中斷時整組重做，避免畫面顯示已推進、資料卻只寫了一半
    （例如禮物停在「拆禮物中」、最後沒有持有人）。
    """
    return lambda rm: retry_transient(lambda: after(rm))


def plan_next(room: dict, players: list[dict], trigger: str):
    """主持人主按鈕或倒數到期時的下一步。回傳 Plan、BLOCKED（現在不能按）或 LEAVE（換到下一個階段）。"""
    data = room.get("phase_data") or {}
    step = data.get("step")
    if step == "picking":
        return BLOCKED  # 等輪到的人選，或主持人用「代選」
    if step == "rules":
        return Plan(MODULE, {**_turn(data, data.get("round_no", 0), 0), "rules_key": None})
    if step == "opening":
        secs = _params(room)["card_window_seconds"]
        gift_id = data["gift_id"]
        new = {**data, "step": "card_window", "seconds": secs,
               "deadline": (_now() + timedelta(seconds=secs)).isoformat()}

        open_event_id = str(uuid.uuid4())

        def opened(rm):
            _update_gift(gift_id, {"opened": True})
            _event(rm, open_event_id, "open", actor=data["actor_player_id"], gift_id=gift_id,
                   data={"number": data["gift_number"]})

        return Plan(MODULE, new, after=_retrying(opened))
    if step in ("card_window", "resolving"):
        if step == "resolving" and data.get("from_last_chance"):
            return Plan(MODULE, {**data, "step": "done", "deadline": None})
        return _after_turn(room, data, players)
    if step == "last_chance":
        return Plan(MODULE, {**data, "step": "done", "deadline": None, "result": None})
    return LEAVE  # done、empty


def host_action(room: dict, players: list[dict] | None = None) -> tuple[str | None, bool]:
    """主持人主按鈕的文字與能不能按。回傳 (None, …) 代表交給一般流程（下一步：頒獎）。"""
    data = room.get("phase_data") or {}
    step = data.get("step")
    names = {p["id"]: p["nickname"] for p in (players or [])}
    if step == "rules":
        return ("規則講完了，開始地獄回合" if data.get("rules_key") == "gift_battle.hell" else "規則講完了，開始交換"), True
    if step == "picking":
        return f"等 {names.get(data.get('actor_player_id'), '')} 選禮物⋯", False
    if step == "opening":
        return f"{data.get('gift_number')} 號已拆，開始出卡", True
    if step == "card_window":
        return "提前結束出卡時間", True
    if step == "resolving":
        if data.get("from_last_chance"):
            return "換好了，結束交換", True
        return ("換好了，下一位" if _next_position(data) else "換好了，進入最後機會"), True
    if step == "last_chance":
        return "結束最後機會", True
    return None, True


# ---------- 選禮物 ----------

def pickable(data: dict, gifts: list[dict]) -> list[dict]:
    """輪到的人能選的禮物：這一回合種類、還沒被選走；不能選自己帶來的，除非只剩自己的。"""
    kind = data["rounds"][data["round_no"]]["kind"]
    actor = data["actor_player_id"]
    left = [g for g in gifts if not g.get("holder_player_id") and not g.get("opened") and (kind is None or g["kind"] == kind)]
    others = [g for g in left if g.get("giver_player_id") != actor]
    return others or left


def plan_pick(room: dict, number, by_player: dict | None = None) -> Plan:
    """選禮物。by_player：玩家自己選（必須輪到他）；None 代表主持人代選。"""
    data = room.get("phase_data") or {}
    if room["phase"] != MODULE or data.get("step") != "picking":
        raise RoomError("現在不是選禮物的時間", 409)
    if by_player is not None and data.get("actor_player_id") != by_player["id"]:
        raise RoomError("還沒輪到你", 409)
    if not isinstance(number, int) or isinstance(number, bool):
        raise RoomError("請選一個禮物號碼")
    gift = next((g for g in pickable(data, load_gifts(room)) if g["number"] == number), None)
    if gift is None:
        raise RoomError("這份禮物不能選（可能已經被選走，或是你自己帶的）")
    actor = data["actor_player_id"]
    event_id = str(uuid.uuid4())
    history = _push_history(data, [gift], None, event_id)
    new = {**data, "step": "opening", "gift_id": gift["id"], "gift_number": gift["number"], "history": history}

    def after(rm):
        _update_gift(gift["id"], {"holder_player_id": actor})
        _event(rm, event_id, "pick", actor=actor, gift_id=gift["id"], data={"number": gift["number"]})

    return Plan(MODULE, new, after=_retrying(after))


# ---------- 出卡 ----------

def _round_kind(data: dict):
    return data["rounds"][data["round_no"]]["kind"]


def _compatible(gift: dict, kind) -> bool:
    return kind is None or gift["kind"] == kind


def _held(gifts: list[dict], pid: str, kind) -> list[dict]:
    return [g for g in gifts if g.get("opened") and g.get("holder_player_id") == pid and _compatible(g, kind)]


def _by_number(gifts: list[dict], number) -> dict | None:
    return next((g for g in gifts if g["number"] == number), None)


def _choose_give(gifts, pid, kind, body, exclude_id=None) -> dict:
    options = [g for g in _held(gifts, pid, kind) if not is_locked(g) and g["id"] != exclude_id]
    if not options:
        raise RoomError("你手上沒有可以拿來換的禮物")
    if len(options) == 1:
        return options[0]
    chosen = _by_number(options, body.get("give_number"))
    if chosen is None:
        raise RoomError("請選要拿哪一份禮物去換")
    return chosen


def card_options(room: dict, data: dict, gifts: list[dict], players: list[dict], player: dict, cards: list[dict]) -> dict:
    """手機要顯示的出卡選項（伺服器算好，手機只負責顯示）。只在出卡時間有內容。"""
    step = data.get("step")
    if step not in ("card_window", "last_chance"):
        return {}
    kind = _round_kind(data)
    pid = player["id"]
    names = {p["id"]: p["nickname"] for p in players}
    mine = [c for c in cards if c["player_id"] == pid and not c.get("used_at")]
    kinds = {c["kind"] for c in mine}
    out: dict = {}
    give = [g["number"] for g in _held(gifts, pid, kind) if not is_locked(g)]

    if "steal" in kinds and give:
        if step == "card_window":
            target = _by_number(gifts, data.get("gift_number"))
            targets = [target] if target and target.get("holder_player_id") != pid and not is_locked(target) else []
        else:
            targets = [g for g in gifts if g.get("opened") and _compatible(g, kind) and not is_locked(g)
                       and g.get("holder_player_id") not in (None, pid)]
        if targets:
            out["steal"] = {
                "targets": [{"number": g["number"], "holder": names.get(g["holder_player_id"], "")} for g in targets],
                "give": give,
            }
    if "swap" in kinds:
        cands = [g for g in gifts if g.get("opened") and _compatible(g, kind) and not is_locked(g)
                 and g.get("holder_player_id") not in (None, pid)]
        if len({g["holder_player_id"] for g in cands}) >= 2:
            out["swap"] = {"gifts": [{"number": g["number"], "holder": names.get(g["holder_player_id"], "")} for g in cands]}
    if "shield" in kinds and give:
        out["shield"] = {"gifts": give}
    if "push" in kinds and kind == "hell" and give:
        protected = {g["holder_player_id"] for g in gifts if g.get("shielded") and g["kind"] == "hell"}
        targets = [p for p in players if p.get("onboarded_at") and p["id"] != pid and p["id"] not in protected]
        if targets:
            out["push"] = {"targets": [{"id": p["id"], "nickname": p["nickname"]} for p in targets], "give": give}
    return out


def plan_card(room: dict, player: dict, body: dict, players: list[dict]) -> Plan:
    data = room.get("phase_data") or {}
    step = data.get("step")
    if room["phase"] != MODULE or step not in ("card_window", "last_chance"):
        raise RoomError("現在不是出卡時間", 409)
    deadline = data.get("deadline")
    if deadline and datetime.fromisoformat(deadline) < _now() - timedelta(seconds=1):
        raise RoomError("時間到了！", 409)
    kind_name = body.get("card")
    if kind_name not in CARD_LABELS:
        raise RoomError("請選一張卡")
    cards = load_cards(room)
    card = next((c for c in cards if c["player_id"] == player["id"] and c["kind"] == kind_name and not c.get("used_at")), None)
    if card is None:
        raise RoomError(f"你沒有{CARD_LABELS[kind_name]}")

    gifts = load_gifts(room)
    kind = _round_kind(data)
    pid = player["id"]
    names = {p["id"]: p["nickname"] for p in players}
    me = names.get(pid, "")
    changes: list[tuple[dict, dict]] = []  # (禮物, 新欄位)
    event: dict = {"kind": kind_name, "actor": pid}

    if kind_name == "steal":
        if step == "card_window":
            target = _by_number(gifts, data.get("gift_number"))
        else:
            target = _by_number(gifts, body.get("target_number"))
        if target is None or not target.get("opened") or not _compatible(target, kind):
            raise RoomError("請選要搶哪一份禮物")
        victim = target.get("holder_player_id")
        if victim in (None, pid):
            raise RoomError("這份禮物已經是你的了")
        if is_locked(target):
            raise RoomError(f"{target['number']} 號已經鎖住，搶不了")
        give = _choose_give(gifts, pid, kind, body, exclude_id=target["id"])
        times = int(target.get("times_stolen") or 0) + 1
        changes = [(target, {"holder_player_id": pid, "times_stolen": times}), (give, {"holder_player_id": victim})]
        text = f"{me} 用搶奪卡，拿 {give['number']} 號換走了 {names.get(victim, '')} 的 {target['number']} 號！"
        if times >= STEAL_LOCK:
            text += f"{target['number']} 號被搶了 {times} 次，鎖定！"
        event.update(gift_id=target["id"], target=victim, data={"take": target["number"], "give": give["number"]})

    elif kind_name == "swap":
        numbers = body.get("gift_numbers")
        if not isinstance(numbers, list) or len(numbers) != 2:
            raise RoomError("請選兩份要互換的禮物")
        a, b = _by_number(gifts, numbers[0]), _by_number(gifts, numbers[1])
        for g in (a, b):
            if g is None or not g.get("opened") or not _compatible(g, kind) or g.get("holder_player_id") in (None, pid):
                raise RoomError("只能選別人手上已拆開的禮物")
            if is_locked(g):
                raise RoomError(f"{g['number']} 號已經鎖住，換不了")
        ha, hb = a["holder_player_id"], b["holder_player_id"]
        if ha == hb:
            raise RoomError("請選兩個不同的人")
        changes = [(a, {"holder_player_id": hb}), (b, {"holder_player_id": ha})]
        text = f"{me} 用交換卡，讓 {names.get(ha, '')}（{a['number']} 號）和 {names.get(hb, '')}（{b['number']} 號）互換！"
        event.update(gift_id=a["id"], target=ha, data={"numbers": [a["number"], b["number"]]})

    elif kind_name == "shield":
        mine = [g for g in _held(gifts, pid, kind) if not is_locked(g)]
        if not mine:
            raise RoomError("你手上還沒有可以保護的禮物")
        changes = [(g, {"shielded": True}) for g in mine]
        nums = "、".join(str(g["number"]) for g in mine)
        text = f"{me} 出了保護卡，{nums} 號鎖住了，誰都搶不走！"
        event.update(gift_id=mine[0]["id"], data={"numbers": [g["number"] for g in mine]})

    else:  # push
        if kind != "hell":
            raise RoomError("塞給你卡只能在地獄回合用", 409)
        target_id = body.get("target_player_id")
        if target_id not in names or target_id == pid:
            raise RoomError("請選要塞給誰")
        if any(g.get("shielded") and g["kind"] == "hell" and g.get("holder_player_id") == target_id for g in gifts):
            raise RoomError(f"{names[target_id]} 有保護卡，塞不進去")
        give = _choose_give(gifts, pid, kind, body)
        changes = [(give, {"holder_player_id": target_id})]
        text = f"{me} 把地獄禮物 {give['number']} 號硬塞給了 {names[target_id]}！"
        event.update(gift_id=give["id"], target=target_id, data={"number": give["number"]})

    event_id = str(uuid.uuid4())
    history = _push_history(data, [g for g, _ in changes], card["id"], event_id)
    new = {**data, "step": "resolving", "deadline": None, "history": history,
           "result": {"kind": kind_name, "text": text, "numbers": sorted({g["number"] for g, _ in changes}),
                      "focus": changes[0][0]["number"]},  # 畫面特效的焦點：被搶／被塞的那份
           "from_last_chance": step == "last_chance"}

    def after(rm):
        for g, fields in changes:
            _update_gift(g["id"], fields)
        supabase.table("cards").update({"used_at": _now().isoformat()}).eq("id", card["id"]).execute()
        ev_data = {**event.get("data", {}), "card": kind_name}
        _event(rm, event_id, kind_name, actor=pid, gift_id=event.get("gift_id"), target=event.get("target"), data=ev_data)

    return Plan(MODULE, new, after=_retrying(after))


# ---------- 撤回 ----------

def _push_history(data: dict, gifts: list[dict], card_id, event_id: str) -> list:
    entry = {
        "gifts": [{"id": g["id"], **{f: g.get(f) for f in GIFT_FIELDS}} for g in gifts],
        "card_id": card_id,
        "event_id": event_id,
        "data": _strip(data),
    }
    return (list(data.get("history") or []) + [entry])[-HISTORY_MAX:]


def plan_undo(room: dict) -> Plan:
    data = room.get("phase_data") or {}
    history = list(data.get("history") or [])
    if room["phase"] != MODULE or not history:
        raise RoomError("沒有可以撤回的步驟", 409)
    entry = history.pop()
    prev = {**entry["data"], "history": history}
    if prev.get("step") in ("card_window", "last_chance"):  # 回到出卡時間就重新倒數
        key = "card_window_seconds" if prev["step"] == "card_window" else "last_chance_seconds"
        secs = _params(room)[key]
        prev["deadline"] = (_now() + timedelta(seconds=secs)).isoformat()

    undo_event_id = str(uuid.uuid4())

    def after(rm):
        for g in entry["gifts"]:
            _update_gift(g["id"], {f: g[f] for f in GIFT_FIELDS})
        if entry.get("card_id"):
            supabase.table("cards").update({"used_at": None}).eq("id", entry["card_id"]).execute()
        _event(rm, undo_event_id, "undo", data={"undoes": entry["event_id"]})

    return Plan(MODULE, prev, after=_retrying(after))


# ---------- 給畫面的資料 ----------

def view(room: dict, players: list[dict], player: dict | None) -> tuple[dict | None, dict | None, dict]:
    """回傳 (公開的 battle、玩家自己的 me_battle、提示條代換值)。不公開禮物是誰帶來的。"""
    phase = room["phase"]
    if phase not in ("deal_cards", MODULE):
        return None, None, {}
    data = room.get("phase_data") or {}
    names = {p["id"]: p["nickname"] for p in players}
    gifts = load_gifts(room)
    cards = load_cards(room)
    mixed = lobby.gift_mode(room) == "heaven_hell_mixed"
    unused = [c for c in cards if not c.get("used_at")]
    counts = {k: sum(1 for c in unused if c["kind"] == k) for k in CARD_LABELS}

    battle = {
        "step": data.get("step") if phase == MODULE else "dealt",
        "gift_mode": lobby.gift_mode(room),
        "card_counts": counts,
        "card_labels": CARD_LABELS,
        "gifts": [
            {
                "number": g["number"],
                "kind": g["kind"] if (not mixed or g.get("opened")) else None,
                "opened": bool(g.get("opened")),
                "picked": bool(g.get("holder_player_id")),
                "holder_id": g.get("holder_player_id") if g.get("opened") else None,
                "holder": names.get(g.get("holder_player_id"), "") if g.get("opened") else "",
                "locked": is_locked(g),
                "shielded": bool(g.get("shielded")),
                "times_stolen": int(g.get("times_stolen") or 0),
            }
            for g in gifts
        ],
    }
    ctx: dict = {}
    if phase == MODULE and data.get("rounds"):
        rnd = data["rounds"][data.get("round_no", 0)] if "round_no" in data else data["rounds"][0]
        order = rnd["order"]
        t = data.get("turn_no", 0)
        battle.update(
            round_no=data.get("round_no", 0) + 1,
            round_count=len(data["rounds"]),
            round_label=rnd["label"],
            turn_no=t + 1,
            turn_count=len(order),
            actor_id=data.get("actor_player_id"),
            gift_number=data.get("gift_number"),
            result=data.get("result"),
            up_next=[{"id": i, "nickname": names.get(i, "")} for i in order[t + 1:t + 4]],
            can_undo=bool(data.get("history")),
        )
        ctx = {
            "round": rnd["label"],
            "result": (data.get("result") or {}).get("text", ""),
        }
        if data.get("step") == "picking":
            battle["pickable"] = [g["number"] for g in pickable(data, gifts)]

    me = None
    if player:
        mine = [c for c in unused if c["player_id"] == player["id"]]
        me = {
            "cards": [{"kind": c["kind"], "label": CARD_LABELS[c["kind"]]} for c in mine],
            "gifts": [
                {"number": g["number"], "kind": g["kind"], "locked": is_locked(g)}
                for g in gifts if g.get("opened") and g.get("holder_player_id") == player["id"]
            ],
            "is_actor": phase == MODULE and data.get("actor_player_id") == player["id"],
            "options": card_options(room, data, gifts, players, player, cards) if phase == MODULE else {},
        }
        if me["is_actor"] and data.get("step") == "picking":
            me["pickable"] = battle.get("pickable", [])
    return battle, me, ctx
