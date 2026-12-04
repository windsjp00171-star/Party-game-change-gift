"""JSON API。權限一律由 routes/decorators.py 的裝飾器處理。"""
from flask import Blueprint, g, jsonify, request

from engine import games, lobby, rooms, settings
from engine.games import awards, gift_battle
from engine.state import build_state
from routes.decorators import host_required, player_optional, player_required, room_required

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
    body = request.get_json(silent=True) or {}
    room, host_token = rooms.create_room(gift_mode=body.get("gift_mode"))
    return jsonify(code=room["code"], host_token=host_token), 201


@bp.get("/rooms/<code>/state")
@room_required
@player_optional
def room_state(code):
    room = rooms.maybe_auto_advance(g.room)
    if g.player is not None:
        rooms.touch_player(g.player)
    return jsonify(build_state(room, g.player))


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


def _expected_step(body: dict) -> int:
    expected = body.get("expected_step")
    if not isinstance(expected, int) or isinstance(expected, bool):
        raise rooms.RoomError("缺少 expected_step")
    return expected


@bp.post("/rooms/<code>/advance")
@host_required
def advance_room(code):
    """主持人的主按鈕：下一步／提前結束／下一題。body 帶畫面上看到的 step_no，重複按不會跳兩格。"""
    room, advanced = rooms.advance(g.room, _expected_step(request.get_json(silent=True) or {}), trigger="host")
    return jsonify(advanced=advanced, state=build_state(room))


@bp.post("/rooms/<code>/extend")
@host_required
def extend_room(code):
    """主持人「加 10 秒」。"""
    room, extended = rooms.extend_deadline(g.room, _expected_step(request.get_json(silent=True) or {}))
    return jsonify(extended=extended, state=build_state(room))


@bp.get("/rooms/<code>/settings")
@host_required
def get_settings(code):
    """主持人設定頁：目前的題目、題數、秒數、玩法，以及預設值與鎖定狀態。"""
    return jsonify(settings.view(g.room))


@bp.post("/rooms/<code>/settings")
@host_required
def save_settings(code):
    """主持人自訂題目／題數／秒數／玩法。只改有送來的欄位，已開始使用的項目會被拒絕。"""
    room = settings.update(g.room, request.get_json(silent=True))
    return jsonify(settings.view(room))


# ---------- 交換禮物大戰 ----------
# 這些動作都帶畫面上看到的 step_no：兩個人同時出卡，只有最先送到的那張生效。

def _battle_reply(room, moved: bool, player=None):
    return jsonify(done=moved, state=build_state(room, player))


@bp.post("/rooms/<code>/gift/pick")
@player_required
def gift_pick(code):
    """輪到的人選一份禮物。"""
    body = request.get_json(silent=True) or {}
    room, moved = rooms.transition(
        g.room, _expected_step(body), lambda r: gift_battle.plan_pick(r, body.get("number"), by_player=g.player)
    )
    return _battle_reply(room, moved, g.player)


@bp.post("/rooms/<code>/gift/host-pick")
@host_required
def gift_host_pick(code):
    """主持人替輪到的人代選（他手機沒電、不在現場時）。"""
    body = request.get_json(silent=True) or {}
    room, moved = rooms.transition(g.room, _expected_step(body), lambda r: gift_battle.plan_pick(r, body.get("number")))
    return _battle_reply(room, moved)


@bp.post("/rooms/<code>/gift/card")
@player_required
def gift_card(code):
    """出卡。最先送到的那張生效，慢了一步會收到「已經有人先出卡了」。"""
    body = request.get_json(silent=True) or {}
    expected = _expected_step(body)
    players = rooms.list_players(g.room)
    room, moved = rooms.transition(g.room, expected, lambda r: gift_battle.plan_card(r, g.player, body, players))
    if not moved:
        raise rooms.RoomError("慢了一步！已經有人先出卡了", 409)
    return _battle_reply(room, moved, g.player)


@bp.post("/rooms/<code>/gift/undo")
@host_required
def gift_undo(code):
    """撤回上一步（選禮物或出卡），處理現場拿錯禮物。"""
    body = request.get_json(silent=True) or {}
    room, moved = rooms.transition(g.room, _expected_step(body), gift_battle.plan_undo)
    return _battle_reply(room, moved)


@bp.post("/rooms/<code>/awards/vote")
@player_required
def awards_vote(code):
    """最佳送禮人投票：投一份禮物的號碼（不能投自己帶的）。"""
    body = request.get_json(silent=True) or {}
    awards.vote(g.room, g.player, body.get("number"))
    return _me_state(code)


@bp.get("/rooms/<code>/progress")
@room_required
def room_progress(code):
    """作答進度：誰已作答（不含選了誰）。大螢幕、主持人收到 progress 廣播時來拿。"""
    room = rooms.maybe_auto_advance(g.room)
    return jsonify(step_no=rooms.step_no(room), **games.progress(room, rooms.list_players(room)))


@bp.post("/rooms/<code>/respond")
@player_required
def respond(code):
    """玩家作答：選一個人。"""
    body = request.get_json(silent=True) or {}
    games.respond(g.room, g.player, body.get("choice_player_id"), rooms.list_players(g.room))
    return _me_state(code)


# ---------- 入場流程（玩家自己的資料） ----------

def _me_state(code):
    """寫入後回傳最新狀態，手機不用等廣播就能進下一步。"""
    room = rooms.get_room(code)
    player = rooms.find_player_by_token(room, request.headers.get("X-Player-Token", ""))
    return jsonify(build_state(room, player))


@bp.post("/rooms/<code>/me/avatar")
@player_required
def set_avatar(code):
    body = request.get_json(silent=True) or {}
    lobby.set_avatar(g.room, g.player, body.get("avatar", ""))
    return _me_state(code)


@bp.post("/rooms/<code>/me/signature")
@player_required
def set_signature(code):
    body = request.get_json(silent=True) or {}
    lobby.set_signature(g.room, g.player, body.get("strokes"))
    return _me_state(code)


@bp.post("/rooms/<code>/me/answers")
@player_required
def submit_answers(code):
    body = request.get_json(silent=True) or {}
    lobby.submit_answers(g.room, g.player, body.get("answers"))
    return _me_state(code)


@bp.get("/rooms/<code>/signatures")
@room_required
def room_signatures(code):
    """大螢幕聖誕卡用的簽名筆畫（公開展示用，不含任何答案）。"""
    return jsonify(signatures=lobby.signatures(g.room))
