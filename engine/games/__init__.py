"""遊戲模組的登記表與共用流程。

每個模組（guess_who.py、most_likely.py）只提供四個動作：
- setup(room, params, players)：出題，寫進 prompts（重複呼叫要沿用既有題目）
- accept(room, prompt, player, choice, players)：檢查一份作答，回傳要存的選擇
- reveal(room, prompt, responses)：產生揭曉資料（得票、答案／得主、誰答對）
- score(room, prompt, responses)：回傳每位玩家的分數變化

這個檔案負責引擎那一側：每題的「作答中 → 揭曉」節奏、收作答、組給畫面的資料。
"""
import random
from datetime import datetime, timedelta, timezone

from db import broadcast_progress, supabase
from engine import settings
from engine.games import guess_who, most_likely, quiz
from engine.rooms import RoomError

REGISTRY = {
    guess_who.MODULE: guess_who,
    most_likely.MODULE: most_likely,
}
ANSWER_GRACE = timedelta(seconds=1.5)  # 倒數到 0 的瞬間送出的作答，網路延遲內仍收下


def is_quiz(phase: str) -> bool:
    return phase in REGISTRY


def params(room: dict, phase: str) -> dict:
    """劇本預設值，加上主持人在設定頁改過的題數、秒數。"""
    return settings.game_params(room, phase)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


# ---------- 階段流程（由 engine/flow.py 呼叫） ----------

def enter(room: dict, phase: str, base: dict, players: list[dict]) -> dict:
    """進入遊戲階段：出題，開始第 1 題；沒有足夠的題目就停在 empty，主持人按下一步跳過。"""
    prompts = REGISTRY[phase].setup(room, params(room, phase), players)
    if not prompts:
        return {**base, "step": "empty"}
    # 先停在「規則說明」，主持人講完才出第 1 題
    return {**base, "step": "rules", "prompt_no": 0, "prompt_count": len(prompts)}


def start_prompt(room: dict, phase: str, base: dict, prompts: list[dict], n: int) -> dict:
    prompt = prompts[n - 1]
    seconds = int(params(room, phase).get("seconds", 20))
    now = _now()
    data = {
        **base,
        "step": "asking",
        "prompt_id": prompt["id"],
        "prompt_no": n,
        "prompt_count": len(prompts),
        "seconds": seconds,
        "deadline": (now + timedelta(seconds=seconds)).isoformat(),
        "author_player_id": prompt.get("owner_player_id"),
    }
    if prompt.get("owner_player_id"):
        # 作者不能作答；隨機幾秒後在大螢幕上替他亮燈，大家才看不出誰是作者
        delay = random.SystemRandom().uniform(2, max(3, min(9, seconds - 3)))
        data["owner_lit_at"] = (now + timedelta(seconds=delay)).isoformat()
    return data


def finish_prompt(room: dict, phase: str, prompt_id: str) -> None:
    """揭曉時呼叫一次：計分並記錄題目狀態。由推進流程保證同一題只會呼叫一次。"""
    prompt = quiz.get_prompt(prompt_id)
    if prompt is None:
        return
    deltas = REGISTRY[phase].score(room, prompt, quiz.responses(prompt_id))
    if deltas:
        supabase.rpc("add_scores", {"p_deltas": deltas}).execute()
    quiz.set_prompt_status(prompt_id, "revealed")


# ---------- 作答 ----------

def respond(room: dict, player: dict, choice_player_id, players: list[dict]) -> None:
    data = room.get("phase_data") or {}
    phase = room["phase"]
    if not is_quiz(phase) or data.get("step") != "asking":
        raise RoomError("現在不是作答時間", 409)
    deadline = _parse(data.get("deadline"))
    if deadline and _now() > deadline + ANSWER_GRACE:
        raise RoomError("時間到了！", 409)
    if not player.get("onboarded_at"):
        raise RoomError("請先完成入場", 409)
    if data.get("author_player_id") == player["id"]:
        raise RoomError("這題是你的，保持撲克臉！", 409)
    if not isinstance(choice_player_id, str):
        raise RoomError("請選一個人")
    prompt = quiz.get_prompt(data["prompt_id"])
    choice = REGISTRY[phase].accept(room, prompt, player, choice_player_id, players)
    quiz.insert_response(room, prompt, player, choice)
    broadcast_progress(room["code"])


def _answered_ids(data: dict, rows: list[dict]) -> list[str]:
    ids = [r["player_id"] for r in rows]
    owner = data.get("author_player_id")
    lit_at = _parse(data.get("owner_lit_at"))
    if owner and lit_at and _now() >= lit_at and owner not in ids:
        ids.append(owner)
    return ids


def progress(room: dict, players: list[dict]) -> dict:
    """作答進度（大螢幕亮頭像、主持人看人數用）。不含任何人選了誰。"""
    data = room.get("phase_data") or {}
    total = len(quiz.eligible_players(players))
    if not is_quiz(room["phase"]) or data.get("step") != "asking":
        return {"answered_ids": [], "answered": 0, "total": total}
    ids = _answered_ids(data, quiz.responses(data["prompt_id"]))
    return {"answered_ids": ids, "answered": len(ids), "total": total}


# ---------- 給畫面的資料 ----------

def view(room: dict, players: list[dict], player: dict | None) -> tuple[dict | None, dict | None, dict]:
    """回傳 (公開的 game、玩家自己的 me_game、提示條用的代換值)。

    公開資料在作答中只有「誰已作答」，絕不含誰選了誰、也不含作者；揭曉後才給得票與答案。
    """
    phase = room["phase"]
    data = room.get("phase_data") or {}
    if not is_quiz(phase):
        return None, None, {}
    step = data.get("step")
    names = {p["id"]: p["nickname"] for p in players}
    eligible = quiz.eligible_players(players)
    game = {
        "module": phase,
        "step": step,
        "prompt_no": data.get("prompt_no"),
        "prompt_count": data.get("prompt_count"),
        "options": [{"id": p["id"], "nickname": p["nickname"], "avatar": p.get("avatar")} for p in eligible],
    }
    ctx = {"prompt_no": data.get("prompt_no", ""), "prompt_count": data.get("prompt_count", "")}
    if step not in ("asking", "revealing"):
        return game, ({"can_answer": False} if player else None), ctx

    prompt = quiz.get_prompt(data["prompt_id"])
    rows = quiz.responses(data["prompt_id"])
    game["prompt"] = {"text": prompt["text"], "context": prompt.get("context")}
    ctx["question"] = prompt["text"] if phase == "most_likely" else (prompt.get("context") or "")

    reveal = None
    if step == "asking":
        ids = _answered_ids(data, rows)
        game["answered_ids"] = ids
        game["answered"] = len(ids)
        game["total"] = len(eligible)
    else:
        module = REGISTRY[phase]
        reveal = module.reveal(room, prompt, rows)
        deltas = module.score(room, prompt, rows)
        reveal["deltas"] = deltas
        game["reveal"] = reveal
        if reveal.get("answer_id"):
            ctx["answer"] = names.get(reveal["answer_id"], "")
        if "winner_ids" in reveal:
            ctx["winners"] = "、".join(names.get(w, "") for w in reveal["winner_ids"]) or "沒有人投票"

    me = None
    if player:
        mine = next((r for r in rows if r["player_id"] == player["id"]), None)
        is_author = data.get("author_player_id") == player["id"]
        me = {
            "is_author": is_author,
            "my_choice": mine["choice_player_id"] if mine else None,
            "can_answer": step == "asking" and not mine and not is_author and bool(player.get("onboarded_at")),
            "choices": [
                o for o in game["options"]
                if not (phase == "guess_who" and o["id"] == player["id"])
            ],
        }
        if reveal is not None:
            me["delta"] = reveal["deltas"].get(player["id"], 0)
            me["correct"] = player["id"] in reveal["correct_ids"]
            if is_author:
                me["fooled"] = sum(1 for r in rows if r["choice_player_id"] != player["id"])
    return game, me, ctx
