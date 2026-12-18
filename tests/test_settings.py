"""主持人自訂題目、題數、秒數、交換玩法。"""
from tests.test_games import _enter, _host_next, _setup, _state
from tests.test_lobby import SIG, _join, _onboard, _post, _room


def _get(client, code, host):
    return client.get(f"/api/rooms/{code}/settings", headers={"X-Host-Token": host})


def _save(client, code, host, body):
    return client.post(f"/api/rooms/{code}/settings", json=body, headers={"X-Host-Token": host})


def test_only_host_can_view_or_change(client):
    created = _room(client)
    code = created["code"]
    player = _join(client, code)
    assert _get(client, code, created["host_token"]).status_code == 200
    assert client.get(f"/api/rooms/{code}/settings").status_code == 403
    assert _save(client, code, player, {"gift_mode": "classic"}).status_code == 403


def test_defaults_are_returned(client):
    created = _room(client)
    d = _get(client, created["code"], created["host_token"]).get_json()
    from engine import settings
    assert len(d["intro_questions"]) == len(settings.default_intro_questions()) >= 20
    assert len(d["most_likely_questions"]) == len(settings.default_most_likely()) >= 20
    assert d["params"] == {"guess_who": {"rounds": 8, "seconds": 20}, "most_likely": {"rounds": 6, "seconds": 15}}
    assert d["locks"] == {"intro_questions": False, "guess_who": False, "most_likely": False, "gift_mode": False}


def test_custom_intro_questions_are_used(client):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    mine = ["我最喜歡的早餐", "我最想去的國家", "我最怕的動物"]
    r = _save(client, code, host, {"intro_questions": mine + ["", "我最喜歡的早餐"]})  # 空行、重複會被忽略
    assert r.status_code == 200 and r.get_json()["intro_questions"] == mine
    token = _join(client, code)
    _post(client, code, token, "avatar", {"avatar": "tree"})
    _post(client, code, token, "signature", {"strokes": SIG})
    qs = _state(client, code, token)["me"]["questions"]
    assert sorted(q["text"] for q in qs) == sorted(mine)


def test_intro_questions_lock_once_someone_starts_answering(client):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    token = _join(client, code)
    _post(client, code, token, "avatar", {"avatar": "tree"})
    assert _save(client, code, host, {"intro_questions": ["一", "二", "三"]}).status_code == 200
    _post(client, code, token, "signature", {"strokes": SIG})
    assert _get(client, code, host).get_json()["locks"]["intro_questions"] is True
    assert _save(client, code, host, {"intro_questions": ["四", "五", "六"]}).status_code == 409


def test_validation(client):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    assert _save(client, code, host, {"intro_questions": ["只有", "兩題"]}).status_code == 400
    assert _save(client, code, host, {"intro_questions": ["字" * 41, "b", "c"]}).status_code == 400
    assert _save(client, code, host, {"most_likely_questions": []}).status_code == 400
    assert _save(client, code, host, {"params": {"guess_who": {"rounds": 0}}}).status_code == 400
    assert _save(client, code, host, {"params": {"guess_who": {"seconds": 500}}}).status_code == 400
    assert _save(client, code, host, {"params": {"nope": {"rounds": 3}}}).status_code == 400
    assert _save(client, code, host, {"gift_mode": "nope"}).status_code == 400


def test_custom_most_likely_and_params_drive_the_game(client, fake):
    code, host, tokens = _setup(client)
    mine = ["誰最可能變成貓？", "誰最可能去火星？"]
    r = _save(client, code, host, {"most_likely_questions": mine,
                                   "params": {"most_likely": {"rounds": 5, "seconds": 30},
                                              "guess_who": {"rounds": 2, "seconds": 10}}})
    assert r.status_code == 200
    st = _enter(client, code, host)["state"]  # 猜猜這是誰（跳過規則說明）
    assert st["game"]["prompt_count"] == 2 and st["deadline"]
    room = fake.tables["rooms"][0]
    assert room["phase_data"]["seconds"] == 10
    while st["phase"] != "most_likely" or st["step"] == "rules":
        st = _host_next(client, code, host)["state"]
    assert st["game"]["prompt_count"] == 2  # 只有 2 題，題數 5 也只會出 2 題
    assert st["game"]["prompt"]["text"] in mine
    assert room["phase_data"]["seconds"] == 30
    # 開始後就鎖住
    locks = _get(client, code, host).get_json()["locks"]
    assert locks["guess_who"] and locks["most_likely"]
    assert _save(client, code, host, {"most_likely_questions": ["誰？"]}).status_code == 409


def test_gift_mode_changeable_until_numbers_given(client):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    assert _save(client, code, host, {"gift_mode": "heaven_hell_mixed"}).get_json()["gift_mode"] == "heaven_hell_mixed"
    st = _onboard(client, code, _join(client, code))
    assert len(st["me"]["gifts"]) == 2
    assert _save(client, code, host, {"gift_mode": "classic"}).status_code == 409
    assert _save(client, code, host, {"gift_mode": "heaven_hell_mixed"}).status_code == 200  # 不變就沒關係


def test_guess_who_context_uses_custom_question_text(client, fake):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    _save(client, code, host, {"intro_questions": ["我的隱藏才藝", "我的怪癖", "我的夢想"]})
    for n in ("A", "B"):
        _onboard(client, code, _join(client, code, n))
    st = _enter(client, code, host)["state"]
    assert st["game"]["prompt"]["context"] in ("我的隱藏才藝", "我的怪癖", "我的夢想")


def test_setup_page_renders(client):
    code = _room(client)["code"]
    assert client.get(f"/host/{code}/setup").status_code == 200


def test_host_can_mute_screen(client):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    assert _state(client, code)["muted"] is False
    assert _save(client, code, host, {"muted": True}).get_json()["muted"] is True
    assert _state(client, code)["muted"] is True
    assert _save(client, code, host, {"muted": "yes"}).status_code == 400
