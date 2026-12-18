"""每個人畫面最上方的狀態列：輪到你／等待中／完成。"""
from datetime import datetime, timedelta, timezone

from engine import status
from tests.test_games import _enter, _ids, _respond, _setup, _state
from tests.test_lobby import _join, _onboard, _room


def test_lobby_waits_for_people_who_are_still_filling_in(client):
    code = _room(client)["code"]
    a = _join(client, code, "小明")
    b = _join(client, code, "阿凱")
    assert _state(client, code, a)["me"]["status"]["kind"] == "act"  # 自己還沒入場

    _onboard(client, code, a)
    st = _state(client, code, a)
    s = st["me"]["status"]
    assert s["kind"] == "wait"
    assert s["progress"] == {"done": 1, "total": 2}
    assert [p["nickname"] for p in s["waiting_for"]] == ["阿凱"]
    host = st["host_status"]
    assert host["kind"] == "wait" and "還有 1 人" in host["text"]

    _onboard(client, code, b)
    st = _state(client, code, a)
    assert st["host_status"]["kind"] == "act"
    assert "waiting_for" not in st["me"]["status"]


def test_quiz_answering_then_waiting_for_the_rest(client, fake):
    code, host, tokens = _setup(client)
    ids = _ids(fake)
    _enter(client, code, host)
    author_id = fake.tables["rooms"][0]["phase_data"]["author_player_id"]
    author = next(n for n, i in ids.items() if i == author_id)
    first, second = [n for n in ids if n != author]

    assert _state(client, code, tokens[author])["me"]["status"]["kind"] == "wait"
    assert _state(client, code, tokens[first])["me"]["status"]["kind"] == "act"

    assert _respond(client, code, tokens[first], author_id).status_code == 200
    st = _state(client, code, tokens[first])
    s = st["me"]["status"]
    assert s["kind"] == "wait" and "還在等" in s["text"]
    waiting = {p["nickname"] for p in s["waiting_for"]}
    assert second in waiting and first not in waiting
    assert s["progress"]["done"] == 1
    assert st["host_status"]["kind"] == "wait" and st["host_status"]["progress"]["done"] == 1


def test_gift_battle_actor_acts_others_wait(client, fake):
    code = _room(client)["code"]
    a = _join(client, code, "小明")
    b = _join(client, code, "阿凱")
    _onboard(client, code, a)
    _onboard(client, code, b)
    room = fake.tables["rooms"][0]
    xiaoming = next(p for p in fake.tables["players"] if p["nickname"] == "小明")
    deadline = (datetime.now(timezone.utc) + timedelta(seconds=15)).isoformat()
    rounds = [{"kind": "normal", "label": "交換禮物", "order": [p["id"] for p in fake.tables["players"]]}]
    room.update(phase="gift_battle", phase_data={
        "idx": 6, "step": "picking", "actor_player_id": xiaoming["id"], "deadline": deadline,
        "rounds": rounds, "round_no": 0, "turn_no": 0, "history": []})

    assert _state(client, code, a)["me"]["status"] == {"kind": "act", "text": "輪到你！選一份禮物號碼"}
    other = _state(client, code, b)
    assert other["me"]["status"]["kind"] == "wait"
    assert other["me"]["status"]["text"] == "等 小明 選禮物"
    assert other["me"]["status"]["waiting_for"][0]["nickname"] == "小明"
    host = other["host_status"]
    assert host["kind"] == "wait" and "小明" in host["text"]


def _room_dict(phase, step, **data):
    return {"phase": phase, "phase_data": {"step": step, **data}}


def test_awards_vote_then_wait():
    player = {"id": "p1", "nickname": "小明", "onboarded_at": "x"}
    room = _room_dict("awards", "voting")
    awards = {"answered": 1, "total": 3}
    s = status.player_status(room, [player], player, None, None, None, None, awards, {"voted": False, "won": False})
    assert s["kind"] == "act"
    s = status.player_status(room, [player], player, None, None, None, None, awards, {"voted": True, "won": False})
    assert s["kind"] == "wait" and s["progress"] == {"done": 1, "total": 3}


def test_ended_is_done():
    player = {"id": "p1", "nickname": "小明", "onboarded_at": "x"}
    room = _room_dict("ended", None)
    assert status.player_status(room, [player], player, None, None, None, None, None, None)["kind"] == "done"
    assert status.host_status(room, [player], None, False, None, None)["kind"] == "done"


def test_host_lines_and_phase_intro(client, fake):
    from tests.test_games import _host_next
    code, host, tokens = _setup(client)
    st = _state(client, code)
    assert "QR code" in st["instructions"]["host_say"]["detail"]
    assert st["phase_intro"] is None  # 入場不是遊戲關卡
    st = _host_next(client, code, host)["state"]
    assert st["phase"] == "guess_who"
    assert st["phase_intro"]["no"] == 1 and st["phase_intro"]["title"] == "猜猜這是誰"
    assert st["phase_intro"]["count"] == 5
    assert "猜猜這是誰" in st["instructions"]["host_say"]["detail"]


def test_everyone_describes_their_own_gift(client, fake):
    from engine import lobby
    code = _room(client)["code"]
    for n in ("小明", "阿凱", "安安", "小美"):
        _join(client, code, n)
    room = fake.tables["rooms"][0]
    for p in fake.tables["players"]:
        qs = lobby.questions_for(room, p)
        assert len(qs) == 3 and qs[0]["key"] == "gift_hint"
        assert len({q["key"] for q in qs}) == 3
