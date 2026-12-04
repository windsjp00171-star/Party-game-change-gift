"""全專案唯一一份權限／身分裝飾器。route 裡不手寫任何權限檢查。

token 由前端放在 header：
- 主持人：X-Host-Token
- 玩家：X-Player-Token

被裝飾的 route 第一個參數必須是 code（房號）。檢查通過後：
- g.room：房間
- g.player：玩家（@player_optional 時可能是 None）
"""
import hmac
from functools import wraps

from flask import abort, g, jsonify, request

from engine import rooms
from engine.tokens import hash_token, normalize_code

HOST_HEADER = "X-Host-Token"
PLAYER_HEADER = "X-Player-Token"


def _api_error(message: str, status: int):
    resp = jsonify(error=message)
    resp.status_code = status
    return resp


def _load_room(code: str):
    normalized = normalize_code(code)
    return rooms.get_room(normalized) if normalized else None


def room_required(view):
    """房間要存在且未過期。API 回 JSON 404。"""

    @wraps(view)
    def wrapper(code, *args, **kwargs):
        room = _load_room(code)
        if room is None:
            return _api_error("找不到這個房間，可能已經過期", 404)
        g.room = room
        return view(room["code"], *args, **kwargs)

    return wrapper


def room_page(view):
    """頁面版：房間不存在時顯示 404 頁。"""

    @wraps(view)
    def wrapper(code, *args, **kwargs):
        room = _load_room(code)
        if room is None:
            abort(404)
        g.room = room
        return view(room["code"], *args, **kwargs)

    return wrapper


def host_required(view):
    """只有持有這個房間 host_token 的裝置能通過。"""

    @wraps(view)
    def wrapper(code, *args, **kwargs):
        room = _load_room(code)
        if room is None:
            return _api_error("找不到這個房間，可能已經過期", 404)
        token = request.headers.get(HOST_HEADER, "")
        if not token or not hmac.compare_digest(room["host_token_hash"], hash_token(token)):
            return _api_error("這台裝置沒有主持人權限", 403)
        g.room = room
        g.player = None
        return view(room["code"], *args, **kwargs)

    return wrapper


def player_required(view):
    """必須是這個房間的玩家。"""

    @wraps(view)
    def wrapper(code, *args, **kwargs):
        room = _load_room(code)
        if room is None:
            return _api_error("找不到這個房間，可能已經過期", 404)
        player = rooms.find_player_by_token(room, request.headers.get(PLAYER_HEADER, ""))
        if player is None:
            return _api_error("找不到你的玩家身分，請重新加入", 401)
        g.room = room
        g.player = player
        return view(room["code"], *args, **kwargs)

    return wrapper


def player_optional(view):
    """有帶有效的玩家 token 就認得是誰（g.player），沒帶也可以（g.player = None）。
    帶了但無效時回 401，讓手機知道要重新加入。需搭配在 @room_required 之後。"""

    @wraps(view)
    def wrapper(code, *args, **kwargs):
        token = request.headers.get(PLAYER_HEADER, "")
        g.player = None
        if token:
            g.player = rooms.find_player_by_token(g.room, token)
            if g.player is None:
                return _api_error("找不到你的玩家身分，請重新加入", 401)
        return view(code, *args, **kwargs)

    return wrapper
