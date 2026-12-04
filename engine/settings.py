"""每場派對可自訂的設定：入場題庫、「誰最可能」題目、各遊戲題數與秒數、交換禮物玩法。

預設值來自 content/*.json 與 playbooks/*.json；主持人改過的值存在 rooms.settings。
已經開始用的設定會鎖住，避免改到一半出錯：
- 入場題庫：有玩家開始答題（已簽名）後鎖住
- 遊戲題目、題數、秒數：該遊戲出題後鎖住
- 交換禮物玩法：發出第一個禮物號碼後鎖住
"""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from db import supabase
from engine import playbook
from engine.rooms import RoomError, _reload_room, _write_if_unchanged

CONTENT = Path(__file__).resolve().parent.parent / "content"

INTRO_MIN, INTRO_MAX, INTRO_TEXT_MAX = 3, 60, 40
ML_MIN, ML_MAX, ML_TEXT_MAX = 1, 100, 60
ROUNDS_RANGE = (1, 20)
SECONDS_RANGE = (5, 120)
GAMES = ("guess_who", "most_likely")


# ---------- 預設值 ----------

@lru_cache
def default_intro_questions() -> tuple[dict, ...]:
    with (CONTENT / "intro_questions.json").open(encoding="utf-8") as f:
        return tuple(json.load(f)["questions"])


@lru_cache
def default_most_likely() -> tuple[str, ...]:
    with (CONTENT / "most_likely_questions.json").open(encoding="utf-8") as f:
        return tuple(json.load(f)["questions"])


def _playbook_params(room: dict, module: str) -> dict:
    for m in playbook.load(room["script"])["modules"]:
        if m["module"] == module:
            return dict(m)
    return {}


# ---------- 這場派對實際使用的值 ----------

def _settings(room: dict) -> dict:
    return room.get("settings") or {}


def intro_questions(room: dict) -> list[dict]:
    custom = _settings(room).get("intro_questions")
    return list(custom) if custom else list(default_intro_questions())


def intro_titles(room: dict) -> dict[str, str]:
    """題目 key → 文字（含預設題庫，舊答案的 key 仍查得到）。"""
    titles = {q["key"]: q["text"] for q in default_intro_questions()}
    titles.update({q["key"]: q["text"] for q in intro_questions(room)})
    return titles


def most_likely_questions(room: dict) -> list[str]:
    custom = _settings(room).get("most_likely_questions")
    return list(custom) if custom else list(default_most_likely())


def game_params(room: dict, module: str) -> dict:
    params = _playbook_params(room, module)
    params.update(_settings(room).get("params", {}).get(module, {}))
    return params


# ---------- 鎖定狀態 ----------

def locks(room: dict) -> dict:
    players = (
        supabase.table("players").select("id,signature_strokes").eq("room_id", room["id"]).execute().data or []
    )
    prompts = supabase.table("prompts").select("module").eq("room_id", room["id"]).execute().data or []
    gifts = supabase.table("gifts").select("id").eq("room_id", room["id"]).limit(1).execute().data or []
    started = {p["module"] for p in prompts}
    return {
        "intro_questions": any(p.get("signature_strokes") for p in players),
        "guess_who": "guess_who" in started,
        "most_likely": "most_likely" in started,
        "gift_mode": bool(gifts),
    }


def muted(room: dict) -> bool:
    return bool(_settings(room).get("muted"))


def view(room: dict) -> dict:
    """主持人設定頁要的資料：目前值、預設值、哪些已鎖住。"""
    from engine import lobby

    return {
        "intro_questions": [q["text"] for q in intro_questions(room)],
        "most_likely_questions": most_likely_questions(room),
        "params": {g: {k: game_params(room, g)[k] for k in ("rounds", "seconds")} for g in GAMES},
        "gift_mode": lobby.gift_mode(room),
        "muted": muted(room),
        "gift_modes": [{"key": k, "label": v} for k, v in lobby.GIFT_MODE_LABELS.items()],
        "defaults": {
            "intro_questions": [q["text"] for q in default_intro_questions()],
            "most_likely_questions": list(default_most_likely()),
            "params": {g: {k: _playbook_params(room, g)[k] for k in ("rounds", "seconds")} for g in GAMES},
        },
        "limits": {
            "intro": [INTRO_MIN, INTRO_MAX, INTRO_TEXT_MAX],
            "most_likely": [ML_MIN, ML_MAX, ML_TEXT_MAX],
            "rounds": list(ROUNDS_RANGE),
            "seconds": list(SECONDS_RANGE),
        },
        "locks": locks(room),
    }


# ---------- 修改 ----------

def _clean_lines(lines, lo: int, hi: int, text_max: int, label: str) -> list[str]:
    if not isinstance(lines, list):
        raise RoomError(f"{label}格式不對")
    out, seen = [], set()
    for line in lines:
        text = " ".join(str(line).split())
        if not text or text in seen:
            continue
        if len(text) > text_max:
            raise RoomError(f"{label}每題最多 {text_max} 個字：{text[:12]}⋯")
        seen.add(text)
        out.append(text)
    if not (lo <= len(out) <= hi):
        raise RoomError(f"{label}需要 {lo}～{hi} 題（目前 {len(out)} 題）")
    return out


def intro_key(text: str) -> str:
    """自訂題目的 key 由文字決定：同一句話永遠是同一個 key，改其他題不影響它。"""
    return "c_" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]


def _int_in(value, lo: int, hi: int, label: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or not (lo <= value <= hi):
        raise RoomError(f"{label}要介於 {lo}～{hi}")
    return value


def update(room: dict, body: dict) -> dict:
    """套用主持人的修改（只改有送來的欄位）。已鎖住的項目不能改。回傳更新後的 room。"""
    from engine import lobby

    if not isinstance(body, dict):
        raise RoomError("格式不對")
    lock = locks(room)
    changes: dict = {}

    if "intro_questions" in body:
        if lock["intro_questions"]:
            raise RoomError("已經有人開始回答入場題目，不能再改", 409)
        defaults = {q["text"]: q["key"] for q in default_intro_questions()}
        texts = _clean_lines(body["intro_questions"], INTRO_MIN, INTRO_MAX, INTRO_TEXT_MAX, "入場題目")
        changes["intro_questions"] = [{"key": defaults.get(t) or intro_key(t), "text": t} for t in texts]

    if "most_likely_questions" in body:
        if lock["most_likely"]:
            raise RoomError("「誰最可能」已經開始，不能再改題目", 409)
        changes["most_likely_questions"] = _clean_lines(
            body["most_likely_questions"], ML_MIN, ML_MAX, ML_TEXT_MAX, "「誰最可能」題目"
        )

    if "params" in body:
        if not isinstance(body["params"], dict):
            raise RoomError("格式不對")
        params = dict(_settings(room).get("params", {}))
        for game, values in body["params"].items():
            if game not in GAMES or not isinstance(values, dict):
                raise RoomError("不明的遊戲")
            if lock[game]:
                raise RoomError(f"{playbook.PHASE_LABELS[game]}已經開始，不能再改題數或秒數", 409)
            merged = dict(params.get(game, {}))
            if "rounds" in values:
                merged["rounds"] = _int_in(values["rounds"], *ROUNDS_RANGE, "題數")
            if "seconds" in values:
                merged["seconds"] = _int_in(values["seconds"], *SECONDS_RANGE, "每題秒數")
            params[game] = merged
        changes["params"] = params

    if "gift_mode" in body:
        if body["gift_mode"] not in lobby.GIFT_MODES:
            raise RoomError("不明的交換禮物玩法")
        if lock["gift_mode"] and body["gift_mode"] != lobby.gift_mode(room):
            raise RoomError("已經發出禮物號碼，不能再換玩法", 409)
        changes["gift_mode"] = body["gift_mode"]

    if "muted" in body:  # 大螢幕一鍵靜音，任何時候都能切
        if not isinstance(body["muted"], bool):
            raise RoomError("格式不對")
        changes["muted"] = body["muted"]

    if not changes:
        return room
    for _ in range(5):
        updated = _write_if_unchanged(room, {"settings": {**_settings(room), **changes}})
        if updated:
            from db import broadcast_version

            broadcast_version(updated["code"], updated["version"])
            return updated
        room = _reload_room(room["id"])
    raise RoomError("房間忙碌中，請再按一次", 503)
