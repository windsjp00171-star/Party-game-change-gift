"""「現在要做什麼」提示條。"""
from datetime import datetime, timedelta, timezone

from engine import instructions
from tests.test_lobby import _join, _onboard, _room


def _state(client, code, token=None):
    headers = {"X-Player-Token": token} if token else {}
    return client.get(f"/api/rooms/{code}/state", headers=headers).get_json()


def test_lobby_text_differs_by_audience(client):
    code = _room(client)["code"]
    token = _join(client, code)
    st = _state(client, code, token)
    assert st["instructions"]["screen"]["title"] == "掃 QR 加入派對"
    assert "0 / 1" in st["instructions"]["host"]["detail"]
    assert st["me"]["instruction"]["title"] == "完成入場"  # 還沒完成入場

    _onboard(client, code, token)
    st = _state(client, code, token)
    assert st["me"]["instruction"]["title"] == "把號碼寫在禮物吊牌上"
    assert "1 / 1" in st["instructions"]["host"]["detail"]


def test_no_me_instruction_without_token(client):
    code = _room(client)["code"]
    assert _state(client, code)["me"] is None


def test_actor_gets_personal_text(client, fake):
    code = _room(client)["code"]
    a = _join(client, code, "小明")
    b = _join(client, code, "阿凱")
    _onboard(client, code, a)
    _onboard(client, code, b)
    room = fake.tables["rooms"][0]
    xiaoming = next(p for p in fake.tables["players"] if p["nickname"] == "小明")
    deadline = (datetime.now(timezone.utc) + timedelta(seconds=15)).isoformat()
    rounds = [{"kind": "normal", "label": "交換禮物", "order": [p["id"] for p in fake.tables["players"]]}]
    turn = {"rounds": rounds, "round_no": 0, "turn_no": 0, "history": []}
    room.update(
        phase="gift_battle",
        phase_data={"idx": 6, "step": "picking", "actor_player_id": xiaoming["id"], "deadline": deadline, **turn},
    )
    assert _state(client, code)["instructions"]["screen"]["title"] == "輪到 小明 拆禮物！"
    assert _state(client, code, a)["me"]["instruction"]["title"] == "輪到你了！"
    assert _state(client, code, b)["me"]["instruction"]["title"] == "小明 正在選禮物"

    room["phase_data"] = {"idx": 6, "step": "card_window", "gift_number": 7, "seconds": 15,
                          "actor_player_id": xiaoming["id"], "deadline": deadline, **turn}
    st = _state(client, code, b)
    assert st["instructions"]["screen"]["title"] == "7 號拆開了！"
    assert "15 秒" in st["instructions"]["screen"]["detail"]
    assert st["me"]["instruction"]["title"] == "出卡時間！"


def test_falls_back_to_phase_then_default(client, fake):
    code = _room(client)["code"]
    room = fake.tables["rooms"][0]
    room.update(phase="gift_battle", phase_data={"idx": 6, "step": "unknown_step"})
    st = _state(client, code)
    assert st["instructions"]["screen"]["title"] == "交換禮物大戰"  # _default 帶入階段名稱


def test_bad_template_text_does_not_crash(monkeypatch):
    monkeypatch.setattr(
        instructions, "templates",
        lambda: {"_default": {"screen": {"title": "{nope} {", "detail": "{phase}"}}},
    )
    room = {"phase": "lobby", "script": "christmas", "phase_data": {"idx": 0}}
    out = instructions.build(room, [])
    assert out["screen"]["title"] == "{nope} {"
    assert out["screen"]["detail"] == "入場"


def test_every_template_has_screen_host_player():
    for key, entry in instructions.templates().items():
        for role in ("screen", "host", "player"):
            assert role in entry, f"{key} 缺 {role}"
