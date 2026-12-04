"""每個遊戲開始前的規則說明，以及玩到一半隨時可看的規則。"""
from engine import rules
from tests.test_games import _host_next, _ids, _respond, _setup, _state


def test_every_rule_is_well_formed():
    for key, r in rules.all_rules().items():
        assert r["title"] and r["steps"], key
        assert isinstance(r.get("scoring", []), list), key


def test_game_starts_with_rules_and_shows_settings_numbers(client, fake):
    code, host, tokens = _setup(client)
    client.post(f"/api/rooms/{code}/settings", json={"params": {"guess_who": {"seconds": 25, "rounds": 3}}},
                headers={"X-Host-Token": host})
    st = _host_next(client, code, host)["state"]
    assert st["phase"] == "guess_who" and st["step"] == "rules"
    assert st["deadline"] is None and st["host_action"] == "規則講完了，開始第 1 題"
    assert st["rules"]["title"] == "猜猜這是誰"
    text = " ".join(st["rules"]["steps"] + st["rules"]["scoring"])
    assert "25 秒" in text and "共 3 題" in text
    # 規則說明時不能作答、倒數不會自己跑
    ids = _ids(fake)
    assert _respond(client, code, tokens["小明"], ids["阿凱"]).status_code == 409
    client.get(f"/api/rooms/{code}/version")
    assert _state(client, code)["step"] == "rules"
    # 每個人（手機）都拿得到同一份規則
    assert _state(client, code, tokens["小明"])["rules"]["key"] == "guess_who"
    st = _host_next(client, code, host)["state"]
    assert st["step"] == "asking" and st["game"]["prompt_no"] == 1
    assert st["rules"]["key"] == "guess_who"  # 玩到一半也能看


def test_rules_text_for_screen_and_phone(client, fake):
    code, host, tokens = _setup(client)
    st = _host_next(client, code, host)["state"]
    assert st["instructions"]["screen"]["title"].startswith("遊戲規則")
    assert st["instructions"]["host"]["detail"].endswith("「規則講完了，開始第 1 題」")


def test_gift_battle_rules_follow_mode(client, fake):
    from tests.test_gift_battle import Party

    p = Party(client, fake, "heaven_hell_mixed", names=("A", "B"))
    st = p.state()
    while st["phase"] != "deal_cards":
        st = p.next()
    assert st["rules"]["key"] == "deal_cards"
    st = p.next()
    assert st["battle"]["step"] == "rules" and st["rules"]["key"] == "gift_battle.heaven_hell_mixed"
    assert st["host_action"] == "規則講完了，開始交換"
    assert any("15 秒" in s for s in st["rules"]["steps"])
    st = p.next()
    assert st["battle"]["step"] == "picking"


def test_no_rules_outside_games(client):
    code, host, tokens = _setup(client)
    assert _state(client, code)["rules"] is None  # 入場
