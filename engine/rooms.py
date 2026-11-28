"""派對引擎：房間與玩家。

所有規則都在伺服器端判定。每次房間狀態有變，version +1 並透過 Realtime 廣播；
裝置收到後自己來 GET state。
"""
from datetime import datetime, timedelta, timezone

from postgrest.exceptions import APIError

from db import broadcast_version, supabase
from engine import playbook
from engine.tokens import hash_token, new_room_code, new_token

NICKNAME_MAX = 12
LAST_SEEN_THROTTLE = timedelta(seconds=30)
UNIQUE_VIOLATION = "23505"


class RoomError(Exception):
    """可以直接回給使用者看的錯誤。"""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _initial_phase_data() -> dict:
    return {"idx": 0, "step": None, "deadline": None}


# ---------- 查詢 ----------

def get_room(code: str) -> dict | None:
    """找房間；過期的房間視同不存在。"""
    res = (
        supabase.table("rooms")
        .select("*")
        .eq("code", code)
        .gt("expires_at", _now().isoformat())
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def _reload_room(room_id: str) -> dict:
    res = supabase.table("rooms").select("*").eq("id", room_id).limit(1).execute()
    if not res.data:
        raise RoomError("找不到房間", 404)
    return res.data[0]


def find_player_by_token(room: dict, token: str) -> dict | None:
    if not token:
        return None
    res = (
        supabase.table("players")
        .select("*")
        .eq("room_id", room["id"])
        .eq("token_hash", hash_token(token))
        .limit(1)
        .execute()
    )
    return res.data[0] if res.data else None


def list_players(room: dict) -> list[dict]:
    res = (
        supabase.table("players")
        .select("id,nickname,avatar,score,onboarded_at,created_at")
        .eq("room_id", room["id"])
        .order("created_at")
        .execute()
    )
    return res.data or []


# ---------- 寫入 ----------

def _bump_version(room: dict) -> int:
    """原子地把 version +1（資料庫函式），並廣播。用在不改階段、只改內容的寫入（例如有人加入）。"""
    res = supabase.rpc("bump_room_version", {"p_room_id": room["id"]}).execute()
    version = int(res.data)
    broadcast_version(room["code"], version)
    return version


def create_room(script: str = "christmas", gift_mode: str | None = None) -> tuple[dict, str]:
    """開房。回傳 (room, host_token 原文)。host_token 原文只在這裡出現一次。

    gift_mode：交換禮物模式（classic / heaven_hell_rounds / heaven_hell_mixed），不給就用劇本預設。
    """
    from engine import lobby  # 避免循環匯入

    if not playbook.exists(script):
        raise RoomError("找不到這個劇本")
    if gift_mode is None:
        gift_mode = lobby.default_gift_mode(script)
    if gift_mode not in lobby.GIFT_MODES:
        raise RoomError("不明的交換禮物模式")
    for _ in range(5):
        token = new_token()
        try:
            res = (
                supabase.table("rooms")
                .insert(
                    {
                        "code": new_room_code(),
                        "host_token_hash": hash_token(token),
                        "script": script,
                        "phase": "lobby",
                        "phase_data": _initial_phase_data(),
                        "settings": {"gift_mode": gift_mode},
                    }
                )
                .execute()
            )
            return res.data[0], token
        except APIError as exc:
            if exc.code == UNIQUE_VIOLATION:  # 房號撞號，換一組再試
                continue
            raise
    raise RoomError("暫時無法開房，請再試一次", 503)


def add_player(room: dict, nickname: str) -> tuple[dict, str]:
    """加入房間。回傳 (player, player_token 原文)。允許中途加入，只有結束後不行。"""
    nickname = " ".join((nickname or "").split())
    if not nickname:
        raise RoomError("請輸入暱稱")
    if len(nickname) > NICKNAME_MAX:
        raise RoomError(f"暱稱最多 {NICKNAME_MAX} 個字")
    if room["phase"] == "ended":
        raise RoomError("派對已經結束了", 409)

    token = new_token()
    res = (
        supabase.table("players")
        .insert({"room_id": room["id"], "nickname": nickname, "token_hash": hash_token(token)})
        .execute()
    )
    _bump_version(room)
    return res.data[0], token


def touch_player(player: dict) -> None:
    """更新 last_seen_at，最多每 30 秒寫一次，避免輪詢造成大量寫入。"""
    last = _parse_ts(player.get("last_seen_at"))
    now = _now()
    if last and now - last < LAST_SEEN_THROTTLE:
        return
    supabase.table("players").update({"last_seen_at": now.isoformat()}).eq("id", player["id"]).execute()


def step_no(room: dict) -> int:
    """房間的「步驟序號」：每推進一步（換階段、換題、揭曉）就 +1。用來防止重複推進。"""
    return int((room.get("phase_data") or {}).get("step_no", 0))


def _write_if_unchanged(room: dict, fields: dict) -> dict | None:
    """只有在 version 沒被別人改過時才寫入；成功回傳新的 room，被搶先回 None。"""
    res = (
        supabase.table("rooms")
        .update({**fields, "version": room["version"] + 1})
        .eq("id", room["id"])
        .eq("version", room["version"])
        .execute()
    )
    return res.data[0] if res.data else None


def advance(room: dict, expected_step: int | None, trigger: str = "host") -> tuple[dict, bool]:
    """往下走一步。回傳 (最新的 room, 這次有沒有真的推進)。

    「一步」可能是換階段，也可能是遊戲裡的「作答中 → 揭曉 → 下一題」，由 engine/flow.py 決定。
    - expected_step：呼叫方看到的步驟序號（state.step_no）。和資料庫不同代表已經有人推進過了，
      這次什麼都不做 → 重複按、兩台裝置同時按、倒數到期又同時有人按，都不會跳兩格。
    - trigger="timer"：倒數到期觸發，必須 phase_data.deadline 真的已過才推進。
    - 寫入用「version 沒變才更新」的條件式 UPDATE；被別的寫入搶先就重讀再判斷一次。
    - 推進成功後才執行計分等副作用，所以同一題只會計分一次。
    """
    from engine import flow  # 避免循環匯入

    if trigger not in {"host", "timer"}:
        raise RoomError("不明的推進來源")

    for _ in range(5):
        data = room.get("phase_data") or {}
        current = step_no(room)
        if expected_step is not None and current != expected_step:
            return room, False
        if trigger == "timer":
            deadline = _parse_ts(data.get("deadline"))
            if deadline is None or deadline > _now():
                return room, False

        plan = flow.plan_next(room, list_players(room))
        if plan is None:
            return room, False
        updated = _write_if_unchanged(
            room, {"phase": plan.phase, "phase_data": {**plan.phase_data, "step_no": current + 1}}
        )
        if updated:
            if plan.after:
                plan.after(updated)
            broadcast_version(updated["code"], updated["version"])
            return updated, True
        # version 已被其他寫入（例如有人剛加入）改掉：重讀後依同樣條件再判斷
        room = _reload_room(room["id"])
        expected_step = current if expected_step is None else expected_step
    raise RoomError("房間忙碌中，請再按一次", 503)


def extend_deadline(room: dict, expected_step: int, seconds: int = 10) -> tuple[dict, bool]:
    """主持人「加 10 秒」。只在有倒數的步驟有效，不改變步驟序號。"""
    for _ in range(5):
        data = room.get("phase_data") or {}
        if step_no(room) != expected_step:
            return room, False
        deadline = _parse_ts(data.get("deadline"))
        if deadline is None:
            raise RoomError("現在沒有倒數", 409)
        base = max(deadline, _now())
        new_data = {**data, "deadline": (base + timedelta(seconds=seconds)).isoformat()}
        updated = _write_if_unchanged(room, {"phase_data": new_data})
        if updated:
            broadcast_version(updated["code"], updated["version"])
            return updated, True
        room = _reload_room(room["id"])
    raise RoomError("房間忙碌中，請再按一次", 503)


def maybe_auto_advance(room: dict) -> dict:
    """倒數到期就推進。任何裝置來拿狀態或版本時都會呼叫，沒有大螢幕也能自動往下走。"""
    data = room.get("phase_data") or {}
    deadline = _parse_ts(data.get("deadline"))
    if deadline is None or deadline > _now():
        return room
    room, _ = advance(room, step_no(room), trigger="timer")
    return room
