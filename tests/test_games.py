"""里程碑 3：猜猜這是誰、誰最可能、計分、排行榜、主持人控制。"""
from datetime import datetime, timedelta, timezone

from tests.test_lobby import _join, _onboard, _room


def _setup(client, names=("小明", "阿凱", "安安")):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    tokens = {}
    for n in names:
        tokens[n] = _join(client, code, n)
        _onboard(client, code, tokens[n])
    return code, host, tokens


def _state(client, code, token=None):
    headers = {"X-Player-Token": token} if token else {}
    return client.get(f"/api/rooms/{code}/state", headers=headers).get_json()


def _host_next(client, code, host):
    step = _state(client, code)["step_no"]
    r = client.post(f"/api/rooms/{code}/advance", json={"expected_step": step}, headers={"X-Host-Token": host})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def _enter(client, code, host):
    """進入下一個遊戲，並跳過開頭的「規則說明」，停在第 1 題。"""
    st = _host_next(client, code, host)["state"]
    assert st["step"] == "rules" and st["rules"]["steps"], st["step"]
    return _host_next(client, code, host)


def _respond(client, code, token, choice_id):
    return client.post(f"/api/rooms/{code}/respond", json={"choice_player_id": choice_id},
                       headers={"X-Player-Token": token})


def _ids(fake):
    return {p["nickname"]: p["id"] for p in fake.tables["players"]}


def _expire_deadline(fake):
    room = fake.tables["rooms"][0]
    room["phase_data"]["deadline"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()


def test_guess_who_round_scores_correctly(client, fake):
    code, host, tokens = _setup(client)
    ids = _ids(fake)
    st = _enter(client, code, host)["state"]
    assert st["phase"] == "guess_who" and st["step"] == "asking"
    assert st["game"]["prompt_count"] == 8  # 3 人 × 3 題 = 9 則答案，取 8
    assert st["deadline"] is not None

    room = fake.tables["rooms"][0]
    author_id = room["phase_data"]["author_player_id"]
    author = next(n for n, i in ids.items() if i == author_id)
    others = [n for n in ids if n != author]

    # 作者不能作答
    assert _respond(client, code, tokens[author], ids[others[0]]).status_code == 409
    me = _state(client, code, tokens[author])["me"]
    assert me["game"]["is_author"] is True and me["game"]["can_answer"] is False
    assert me["instruction"]["title"] == "這題是你的，保持撲克臉！"

    # 一人猜中、一人猜錯
    assert _respond(client, code, tokens[others[0]], author_id).status_code == 200
    assert _respond(client, code, tokens[others[1]], ids[others[0]]).status_code == 200
    assert _respond(client, code, tokens[others[1]], author_id).status_code == 409  # 不能改答案
    assert len(fake.progress) == 2

    # 主持人提前結束 → 揭曉、計分
    st = _host_next(client, code, host)["state"]
    assert st["step"] == "revealing"
    reveal = st["game"]["reveal"]
    assert reveal["answer_id"] == author_id
    assert reveal["counts"] == {author_id: 1, ids[others[0]]: 1}
    scores = {p["nickname"]: p["score"] for p in fake.tables["players"]}
    assert scores[others[0]] == 100
    assert scores[others[1]] == 0
    assert scores[author] == 20

    mine = _state(client, code, tokens[others[0]])["me"]
    assert mine["game"]["correct"] is True and mine["game"]["delta"] == 100
    assert "答案揭曉" in _state(client, code)["instructions"]["screen"]["title"]


def test_author_is_never_leaked_while_asking(client, fake):
    code, host, tokens = _setup(client)
    _enter(client, code, host)
    room = fake.tables["rooms"][0]
    author_id = room["phase_data"]["author_player_id"]
    author_name = next(p["nickname"] for p in fake.tables["players"] if p["id"] == author_id)
    for name, tok in tokens.items():
        if name == author_name:
            continue
        body = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": tok}).get_data(as_text=True)
        assert author_id not in body.replace(f'"id": "{author_id}"', "").replace(f'"id":"{author_id}"', "")
        assert "author" not in _state(client, code, tok)["game"]


def test_author_lights_up_after_random_delay(client, fake):
    code, host, tokens = _setup(client)
    _enter(client, code, host)
    room = fake.tables["rooms"][0]
    author_id = room["phase_data"]["author_player_id"]
    assert author_id not in client.get(f"/api/rooms/{code}/progress").get_json()["answered_ids"]
    room["phase_data"]["owner_lit_at"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    prog = client.get(f"/api/rooms/{code}/progress").get_json()
    assert author_id in prog["answered_ids"] and prog["total"] == 3


def test_timer_reveals_once_and_never_double_scores(client, fake):
    code, host, tokens = _setup(client)
    _enter(client, code, host)
    room = fake.tables["rooms"][0]
    author_id = room["phase_data"]["author_player_id"]
    voter = next(n for n, i in _ids(fake).items() if i != author_id)
    _respond(client, code, tokens[voter], author_id)
    step_before = _state(client, code)["step_no"]

    _expire_deadline(fake)
    for _ in range(3):  # 很多裝置同時來輪詢
        client.get(f"/api/rooms/{code}/version")
    st = _state(client, code)
    assert st["step"] == "revealing" and st["step_no"] == step_before + 1
    assert next(p["score"] for p in fake.tables["players"] if p["nickname"] == voter) == 100

    # 主持人拿著舊的 step_no 再按一次：不會跳到下一題
    r = client.post(f"/api/rooms/{code}/advance", json={"expected_step": step_before},
                    headers={"X-Host-Token": host}).get_json()
    assert r["advanced"] is False and r["state"]["step"] == "revealing"


def test_late_answer_rejected(client, fake):
    code, host, tokens = _setup(client)
    _enter(client, code, host)
    room = fake.tables["rooms"][0]
    author_id = room["phase_data"]["author_player_id"]
    voter = next(n for n, i in _ids(fake).items() if i != author_id)
    _expire_deadline(fake)
    assert _respond(client, code, tokens[voter], author_id).status_code == 409


def test_full_game_walks_to_leaderboard(client, fake):
    code, host, tokens = _setup(client)
    st = _enter(client, code, host)["state"]
    for n in range(1, 9):
        assert st["game"]["prompt_no"] == n and st["step"] == "asking"
        assert st["host_action"] == "提前結束，揭曉答案"
        st = _host_next(client, code, host)["state"]
        assert st["step"] == "revealing"
        assert st["host_action"] == ("下一題" if n < 8 else "下一步：排行榜")
        st = _host_next(client, code, host)["state"]
    assert st["phase"] == "leaderboard"
    assert [p["status"] for p in fake.tables["prompts"]] == ["revealed"] * 8


def test_guess_who_with_too_few_players_is_skippable(client, fake):
    created = _room(client)
    code, host = created["code"], created["host_token"]
    _onboard(client, code, _join(client, code, "孤單"))
    st = _host_next(client, code, host)["state"]
    assert st["phase"] == "guess_who" and st["step"] == "empty"
    assert _host_next(client, code, host)["state"]["phase"] == "leaderboard"


def _go_to_most_likely(client, code, host):
    st = _state(client, code)
    while st["phase"] != "most_likely":
        st = _host_next(client, code, host)["state"]
    assert st["step"] == "rules"
    return _host_next(client, code, host)["state"]


def test_most_likely_scores_voters_of_winner_with_ties(client, fake):
    code, host, tokens = _setup(client, ("小明", "阿凱", "安安", "小美"))
    ids = _ids(fake)
    for p in fake.tables["players"]:
        p["score"] = 0
    st = _go_to_most_likely(client, code, host)
    assert st["step"] == "asking" and st["game"]["prompt_count"] == 6
    assert st["game"]["prompt"]["text"].startswith("誰最可能")
    assert _state(client, code, tokens["小明"])["me"]["game"]["choices"][0]["id"] in ids.values()

    # 小明 2 票、阿凱 2 票（並列）；可以投自己
    _respond(client, code, tokens["小明"], ids["小明"])
    _respond(client, code, tokens["阿凱"], ids["小明"])
    _respond(client, code, tokens["安安"], ids["阿凱"])
    _respond(client, code, tokens["小美"], ids["阿凱"])
    st = _host_next(client, code, host)["state"]
    assert sorted(st["game"]["reveal"]["winner_ids"]) == sorted([ids["小明"], ids["阿凱"]])
    assert all(p["score"] == 50 for p in fake.tables["players"])
    assert "小明" in st["instructions"]["screen"]["title"] and "阿凱" in st["instructions"]["screen"]["title"]


def test_leaderboard_ranks_with_ties(client, fake):
    code, host, tokens = _setup(client, ("A", "B", "C"))
    scores = {"A": 120, "B": 120, "C": 50}
    for p in fake.tables["players"]:
        p["score"] = scores[p["nickname"]]
    st = _state(client, code, tokens["C"])
    assert [(r["nickname"], r["rank"]) for r in st["leaderboard"]] == [("A", 1), ("B", 1), ("C", 3)]
    assert st["me"]["rank"] == 3 and st["me"]["score"] == 50


def test_host_can_extend_deadline(client, fake):
    code, host, tokens = _setup(client)
    st = _enter(client, code, host)["state"]
    before = datetime.fromisoformat(st["deadline"])
    r = client.post(f"/api/rooms/{code}/extend", json={"expected_step": st["step_no"]},
                    headers={"X-Host-Token": host}).get_json()
    assert r["extended"] is True
    assert datetime.fromisoformat(r["state"]["deadline"]) - before == timedelta(seconds=10)
    assert r["state"]["step_no"] == st["step_no"]  # 加時不算一步，主持人的「提前結束」仍有效
    # 玩家不能加時
    any_token = next(iter(tokens.values()))
    assert client.post(f"/api/rooms/{code}/extend", json={"expected_step": st["step_no"]},
                       headers={"X-Host-Token": any_token}).status_code == 403


def test_cannot_respond_outside_asking(client, fake):
    code, host, tokens = _setup(client)
    ids = _ids(fake)
    assert _respond(client, code, tokens["小明"], ids["阿凱"]).status_code == 409  # 還在入場
    _enter(client, code, host)
    _host_next(client, code, host)  # 揭曉
    assert _respond(client, code, tokens["小明"], ids["阿凱"]).status_code == 409


def test_invalid_choice_rejected(client, fake):
    code, host, tokens = _setup(client)
    _go_to_most_likely(client, code, host)
    assert _respond(client, code, tokens["小明"], "not-a-player").status_code == 400
    assert _respond(client, code, tokens["小明"], None).status_code == 400
