"""入場流程（lobby）：頭像 → 手寫簽名 → 匿名回答 3 題 → 拿到禮物號碼。

順序固定，伺服器端檢查前一步完成才收下一步。玩家可以中途加入，入場流程在任何階段都能完成。
匿名答案只寫入資料庫，永遠不放進 /state，之後由「猜猜這是誰」模組出題時使用。
"""
import hashlib
import math
import random
from datetime import datetime, timezone

from postgrest.exceptions import APIError

from db import supabase
from engine import avatars, playbook
from engine.rooms import UNIQUE_VIOLATION, RoomError, _bump_version

QUESTIONS_PER_PLAYER = 3
GIFT_HINT_KEY = "gift_hint"
ANSWER_MAX = 60

# 簽名筆畫的上限：座標正規化到 0～1，t 是從第一筆開始的毫秒數
MAX_STROKES = 40
MAX_POINTS = 2000
MAX_DURATION_MS = 60_000

# 交換禮物模式 → 每位玩家要帶的禮物種類（每一種發一個號碼）
GIFT_MODES = {
    "classic": ("normal",),
    "heaven_hell_rounds": ("heaven", "hell"),
    "heaven_hell_mixed": ("heaven", "hell"),
}
GIFT_MODE_LABELS = {
    "classic": "一般版",
    "heaven_hell_rounds": "天堂地獄（分輪）",
    "heaven_hell_mixed": "天堂地獄（混池）",
}


# ---------- 設定 ----------

def default_gift_mode(script: str) -> str:
    for m in playbook.load(script)["modules"]:
        if m["module"] == "gift_battle":
            return m.get("gift_mode", "classic")
    return "classic"


def gift_mode(room: dict) -> str:
    mode = (room.get("settings") or {}).get("gift_mode")
    return mode if mode in GIFT_MODES else default_gift_mode(room["script"])


def questions_for(room: dict, player: dict) -> list[dict]:
    """每位玩家的 3 題由玩家 id 決定：不用另外存，重新整理也是同樣 3 題。題庫可由主持人自訂。"""
    from engine import settings

    bank = settings.intro_questions(room)
    seed = int(hashlib.sha256(player["id"].encode()).hexdigest(), 16)
    # 「形容自己帶來的禮物」每個人都要答（題庫裡有這題才算；主持人刪掉就不強制）
    fixed = [q for q in bank if q["key"] == GIFT_HINT_KEY]
    rest = [q for q in bank if q["key"] != GIFT_HINT_KEY]
    picked = random.Random(seed).sample(rest, min(QUESTIONS_PER_PLAYER - len(fixed), len(rest)))
    return fixed + picked


def onboarding_step(player: dict) -> str:
    if not player.get("avatar"):
        return "avatar"
    if not player.get("signature_strokes"):
        return "signature"
    if not player.get("onboarded_at"):
        return "answers"
    return "done"


# ---------- 驗證 ----------

def validate_strokes(strokes) -> list:
    """只收 [[[x, y, t], ...], ...]，座標 0～1、t 為非負整數毫秒。不合格就拒收。"""
    if not isinstance(strokes, list) or not (1 <= len(strokes) <= MAX_STROKES):
        raise RoomError("簽名格式不對，請重簽一次")
    total = 0
    clean = []
    for stroke in strokes:
        if not isinstance(stroke, list) or not stroke:
            raise RoomError("簽名格式不對，請重簽一次")
        pts = []
        for p in stroke:
            if not (isinstance(p, list) and len(p) == 3):
                raise RoomError("簽名格式不對，請重簽一次")
            x, y, t = p
            if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y, t)):
                raise RoomError("簽名格式不對，請重簽一次")
            if not all(math.isfinite(v) for v in (x, y, t)):
                raise RoomError("簽名格式不對，請重簽一次")
            if not (0 <= x <= 1 and 0 <= y <= 1 and 0 <= t <= MAX_DURATION_MS):
                raise RoomError("簽名格式不對，請重簽一次")
            pts.append([round(float(x), 4), round(float(y), 4), int(t)])
        total += len(pts)
        clean.append(pts)
    if total > MAX_POINTS:
        raise RoomError("簽名太複雜了，簡單簽就好")
    if total < 2:
        raise RoomError("請用手指簽一下名")
    return clean


# ---------- 各步驟 ----------

def set_avatar(room: dict, player: dict, key: str) -> None:
    if not avatars.is_valid(key or ""):
        raise RoomError("請選一個頭像")
    supabase.table("players").update({"avatar": key}).eq("id", player["id"]).execute()
    _bump_version(room)


def set_signature(room: dict, player: dict, strokes) -> None:
    if not player.get("avatar"):
        raise RoomError("請先選頭像", 409)
    if player.get("onboarded_at"):
        raise RoomError("已經簽過名了", 409)
    clean = validate_strokes(strokes)
    supabase.table("players").update({"signature_strokes": clean}).eq("id", player["id"]).execute()
    _bump_version(room)


def submit_answers(room: dict, player: dict, answers) -> list[dict]:
    """收下 3 題答案，發禮物號碼，標記入場完成。回傳這位玩家的禮物。"""
    step = onboarding_step(player)
    if step == "done":
        raise RoomError("已經完成入場了", 409)
    if step != "answers":
        raise RoomError("請先完成前面的步驟", 409)
    if not isinstance(answers, dict):
        raise RoomError("答案格式不對")

    rows = []
    for q in questions_for(room, player):
        text = " ".join(str(answers.get(q["key"], "")).split())
        if not text:
            raise RoomError(f"還有題目沒回答：{q['text']}")
        if len(text) > ANSWER_MAX:
            raise RoomError(f"每題最多 {ANSWER_MAX} 個字")
        rows.append({"room_id": room["id"], "player_id": player["id"], "question_key": q["key"], "answer": text})

    try:
        supabase.table("intro_answers").insert(rows).execute()
    except APIError as exc:
        # 上次已寫入答案、但在發號碼前中斷：答案沿用，繼續往下
        if exc.code != UNIQUE_VIOLATION:
            raise

    gifts = assign_gifts(room, player)
    supabase.table("players").update(
        {"onboarded_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", player["id"]).execute()
    _bump_version(room)
    return gifts


# ---------- 禮物號碼 ----------

def player_gifts(player: dict) -> list[dict]:
    res = (
        supabase.table("gifts")
        .select("number,kind")
        .eq("giver_player_id", player["id"])
        .order("number")
        .execute()
    )
    return res.data or []


def assign_gifts(room: dict, player: dict) -> list[dict]:
    """依交換模式發號碼（一般版 1 個；天堂地獄版天堂、地獄各 1 個）。已經發過就直接回傳。"""
    existing = player_gifts(player)
    if existing:
        return existing
    kinds = GIFT_MODES[gift_mode(room)]
    for _ in range(10):
        res = (
            supabase.table("gifts")
            .select("number")
            .eq("room_id", room["id"])
            .order("number", desc=True)
            .limit(1)
            .execute()
        )
        start = (res.data[0]["number"] if res.data else 0) + 1
        rows = [
            {"room_id": room["id"], "number": start + i, "kind": kind, "giver_player_id": player["id"]}
            for i, kind in enumerate(kinds)
        ]
        try:
            supabase.table("gifts").insert(rows).execute()
            return [{"number": r["number"], "kind": r["kind"]} for r in rows]
        except APIError as exc:
            if exc.code != UNIQUE_VIOLATION:  # 同時有人拿到同一號：重查最大號再試
                raise
    raise RoomError("發號碼時太擠了，請再按一次", 503)


# ---------- 大螢幕聖誕卡 ----------

def signatures(room: dict) -> list[dict]:
    """大螢幕聖誕卡用：所有已簽名玩家的筆畫。簽名本來就要公開展示，不含答案。"""
    res = (
        supabase.table("players")
        .select("id,nickname,avatar,signature_strokes,created_at")
        .eq("room_id", room["id"])
        .order("created_at")
        .execute()
    )
    return [
        {"player_id": p["id"], "nickname": p["nickname"], "avatar": p["avatar"], "strokes": p["signature_strokes"]}
        for p in (res.data or [])
        if p.get("signature_strokes")
    ]
