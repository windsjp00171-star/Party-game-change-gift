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
        .select("id,nickname,created_at")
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


def create_room(script: str = "christmas") -> tuple[dict, str]:
    """開房。回傳 (room, host_token 原文)。host_token 原文只在這裡出現一次。"""
    if not playbook.exists(script):
        raise RoomError("找不到這個劇本")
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


def advance(room: dict, expected_idx: int | None, trigger: str = "host") -> tuple[dict, bool]:
    """推進到下一個階段。回傳 (最新的 room, 這次有沒有真的推進)。

    - expected_idx：呼叫方看到的目前階段序號。和資料庫不同代表已經有人推進過了，
      這次呼叫什麼都不做 → 重複按、兩台裝置同時按，都不會跳兩格。
    - trigger="timer"：倒數到期觸發，必須 phase_data.deadline 真的已過才推進。
    - 寫入用「version 沒變才更新」的條件式 UPDATE；被別的寫入搶先就重讀再判斷一次。
    """
    if trigger not in {"host", "timer"}:
        raise RoomError("不明的推進來源")
    seq = playbook.phases(room["script"])

    for _ in range(5):
        data = room.get("phase_data") or {}
        idx = int(data.get("idx", 0))
        if expected_idx is not None and idx != expected_idx:
            return room, False
        if trigger == "timer":
            deadline = _parse_ts(data.get("deadline"))
            if deadline is None or deadline > _now():
                return room, False
        if idx >= len(seq) - 1:
            return room, False

        new_idx = idx + 1
        res = (
            supabase.table("rooms")
            .update(
                {
                    "phase": seq[new_idx],
                    "phase_data": {"idx": new_idx, "step": None, "deadline": None},
                    "version": room["version"] + 1,
                }
            )
            .eq("id", room["id"])
            .eq("version", room["version"])
            .execute()
        )
        if res.data:
            room = res.data[0]
            broadcast_version(room["code"], room["version"])
            return room, True
        # version 已被其他寫入（例如有人剛加入）改掉：重讀後依同樣條件再判斷
        room = _reload_room(room["id"])
        expected_idx = idx if expected_idx is None else expected_idx
    raise RoomError("房間忙碌中，請再按一次", 503)


def maybe_auto_advance(room: dict) -> dict:
    """倒數到期就推進。任何裝置來拿狀態或版本時都會呼叫，沒有大螢幕也能自動往下走。"""
    data = room.get("phase_data") or {}
    deadline = _parse_ts(data.get("deadline"))
    if deadline is None or deadline > _now():
        return room
    room, _ = advance(room, int(data.get("idx", 0)), trigger="timer")
    return room


# ---------- 對外狀態 ----------

def build_state(room: dict, player: dict | None = None) -> dict:
    """GET /state 回傳的內容。只放公開資訊；之後各階段的私人資訊放在 me 底下。"""
    seq = playbook.phases(room["script"])
    data = room.get("phase_data") or {}
    idx = int(data.get("idx", 0))
    players = list_players(room)
    next_phase = seq[idx + 1] if idx + 1 < len(seq) else None
    return {
        "code": room["code"],
        "version": room["version"],
        "phase": room["phase"],
        "phase_label": playbook.PHASE_LABELS[room["phase"]],
        "phase_index": idx,
        "phase_count": len(seq),
        "next_phase_label": playbook.PHASE_LABELS[next_phase] if next_phase else None,
        "step": data.get("step"),
        "deadline": data.get("deadline"),
        "server_time": _now().isoformat(),
        "players": [{"id": p["id"], "nickname": p["nickname"]} for p in players],
        "player_count": len(players),
        "me": {"id": player["id"], "nickname": player["nickname"]} if player else None,
    }
