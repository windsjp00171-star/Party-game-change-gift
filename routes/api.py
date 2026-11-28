"""JSON API。權限一律由 routes/decorators.py 的裝飾器處理。"""
from flask import Blueprint, g, jsonify, request

from engine import rooms
from routes.decorators import host_required, player_optional, room_required

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.errorhandler(rooms.RoomError)
def _room_error(exc: rooms.RoomError):
    resp = jsonify(error=exc.message)
    resp.status_code = exc.status
    return resp


@bp.after_request
def _no_cache(resp):
    resp.headers["Cache-Control"] = "no-store"
    return resp


@bp.post("/rooms")
def create_room():
    room, host_token = rooms.create_room()
    return jsonify(code=room["code"], host_token=host_token), 201


@bp.get("/rooms/<code>/state")
@room_required
@player_optional
def room_state(code):
    room = rooms.maybe_auto_advance(g.room)
    if g.player is not None:
        rooms.touch_player(g.player)
    return jsonify(rooms.build_state(room, g.player))


@bp.get("/rooms/<code>/version")
@room_required
def room_version(code):
    """給每 10 秒輪詢用，回應很小。"""
    room = rooms.maybe_auto_advance(g.room)
    return jsonify(version=room["version"])


@bp.post("/rooms/<code>/players")
@room_required
def join_room(code):
    body = request.get_json(silent=True) or {}
    player, token = rooms.add_player(g.room, body.get("nickname", ""))
    return jsonify(player_token=token, player={"id": player["id"], "nickname": player["nickname"]}), 201


@bp.post("/rooms/<code>/advance")
@host_required
def advance_room(code):
    body = request.get_json(silent=True) or {}
    expected = body.get("expected_index")
    if not isinstance(expected, int) or isinstance(expected, bool):
        raise rooms.RoomError("缺少 expected_index")
    room, advanced = rooms.advance(g.room, expected, trigger="host")
    return jsonify(advanced=advanced, state=rooms.build_state(room))
