"""里程碑 2：入場流程（頭像 → 簽名 → 三題 → 禮物號碼）。"""
import pytest

from engine import lobby

SIG = [[[0.1, 0.5, 0], [0.2, 0.4, 30], [0.3, 0.6, 60]], [[0.5, 0.5, 400], [0.6, 0.5, 430]]]


def _room(client, gift_mode=None):
    body = {"gift_mode": gift_mode} if gift_mode else {}
    r = client.post("/api/rooms", json=body)
    assert r.status_code == 201, r.get_json()
    return r.get_json()


def _join(client, code, name="小美"):
    return client.post(f"/api/rooms/{code}/players", json={"nickname": name}).get_json()["player_token"]


def _post(client, code, token, path, body):
    return client.post(f"/api/rooms/{code}/me/{path}", json=body, headers={"X-Player-Token": token})


def _onboard(client, code, token, avatar="tree"):
    assert _post(client, code, token, "avatar", {"avatar": avatar}).status_code == 200
    assert _post(client, code, token, "signature", {"strokes": SIG}).status_code == 200
    state = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()
    answers = {q["key"]: f"答案{i}" for i, q in enumerate(state["me"]["questions"])}
    r = _post(client, code, token, "answers", {"answers": answers})
    assert r.status_code == 200, r.get_json()
    return r.get_json()


def test_full_onboarding_gives_gift_number(client, fake):
    code = _room(client)["code"]
    token = _join(client, code)

    me = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()["me"]
    assert me["onboarding_step"] == "avatar"

    state = _onboard(client, code, token)
    assert state["me"]["onboarding_step"] == "done"
    assert state["me"]["gifts"] == [{"number": 1, "kind": "normal"}]
    assert state["ready_count"] == 1
    assert state["players"][0]["avatar"] == "tree"
    assert len(fake.tables["intro_answers"]) == 3


def test_steps_must_be_in_order(client):
    code = _room(client)["code"]
    token = _join(client, code)
    assert _post(client, code, token, "signature", {"strokes": SIG}).status_code == 409
    assert _post(client, code, token, "answers", {"answers": {}}).status_code == 409


def test_answers_never_appear_in_state(client):
    code = _room(client)["code"]
    token = _join(client, code)
    _onboard(client, code, token)
    other = _join(client, code, "阿凱")
    for headers in ({}, {"X-Player-Token": token}, {"X-Player-Token": other}):
        body = client.get(f"/api/rooms/{code}/state", headers=headers).get_data(as_text=True)
        assert "答案0" not in body
    assert "答案0" not in client.get(f"/api/rooms/{code}/signatures").get_data(as_text=True)


def test_gift_numbers_are_sequential_and_unique(client):
    code = _room(client)["code"]
    numbers = []
    for name in ["A", "B", "C"]:
        numbers += [g["number"] for g in _onboard(client, code, _join(client, code, name))["me"]["gifts"]]
    assert numbers == [1, 2, 3]


def test_heaven_hell_gives_two_numbers(client):
    code = _room(client, "heaven_hell_rounds")["code"]
    a = _onboard(client, code, _join(client, code, "A"))
    b = _onboard(client, code, _join(client, code, "B"))
    assert a["gift_mode"] == "heaven_hell_rounds"
    assert a["me"]["gifts"] == [{"number": 1, "kind": "heaven"}, {"number": 2, "kind": "hell"}]
    assert b["me"]["gifts"] == [{"number": 3, "kind": "heaven"}, {"number": 4, "kind": "hell"}]


def test_gift_number_retries_on_collision(client, fake):
    code = _room(client)["code"]
    token = _join(client, code)
    room = fake.tables["rooms"][0]
    _post(client, code, token, "avatar", {"avatar": "star"})
    _post(client, code, token, "signature", {"strokes": SIG})
    # 模擬：查完最大號之後、寫入之前，別人先拿走了 1 號
    real_table = fake.table
    state = {"injected": False}

    def table(name):
        q = real_table(name)
        if name == "gifts" and not state["injected"]:
            orig = q.insert

            def insert(payload):
                if not state["injected"]:
                    state["injected"] = True
                    fake.tables.setdefault("gifts", []).append({"room_id": room["id"], "number": 1, "giver_player_id": "x"})
                return orig(payload)

            q.insert = insert
        return q

    fake.table = table
    st = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()
    answers = {q["key"]: "x" for q in st["me"]["questions"]}
    r = _post(client, code, token, "answers", {"answers": answers}).get_json()
    assert r["me"]["gifts"] == [{"number": 2, "kind": "normal"}]


def test_cannot_onboard_twice(client):
    code = _room(client)["code"]
    token = _join(client, code)
    _onboard(client, code, token)
    assert _post(client, code, token, "answers", {"answers": {}}).status_code == 409
    assert _post(client, code, token, "signature", {"strokes": SIG}).status_code == 409


def test_answers_validation(client):
    code = _room(client)["code"]
    token = _join(client, code)
    _post(client, code, token, "avatar", {"avatar": "bell"})
    _post(client, code, token, "signature", {"strokes": SIG})
    qs = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()["me"]["questions"]
    missing = {qs[0]["key"]: "有", qs[1]["key"]: "有"}
    assert _post(client, code, token, "answers", {"answers": missing}).status_code == 400
    too_long = {q["key"]: "字" * 61 for q in qs}
    assert _post(client, code, token, "answers", {"answers": too_long}).status_code == 400


def test_questions_are_stable_per_player(client):
    code = _room(client)["code"]
    token = _join(client, code)
    _post(client, code, token, "avatar", {"avatar": "bell"})
    _post(client, code, token, "signature", {"strokes": SIG})
    get = lambda: client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()["me"]["questions"]
    first = get()
    assert len(first) == 3 and len({q["key"] for q in first}) == 3
    assert get() == first


def test_invalid_avatar_and_mode(client):
    code = _room(client)["code"]
    token = _join(client, code)
    assert _post(client, code, token, "avatar", {"avatar": "dragon"}).status_code == 400
    assert client.post("/api/rooms", json={"gift_mode": "nope"}).status_code == 400


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        [[[0.1, 0.1, 0]]],  # 只有一個點
        [[[1.5, 0.1, 0], [0.2, 0.2, 10]]],  # 超出範圍
        [[[0.1, 0.1, -1], [0.2, 0.2, 10]]],
        [[["a", 0.1, 0], [0.2, 0.2, 10]]],
        [[[0.1, 0.1], [0.2, 0.2]]],
        [[[0.1, 0.1, 0]] * 2] * 41,  # 筆畫太多
        [[[0.1, 0.1, 0]] * 2001],  # 點太多
        [[[float("nan"), 0.1, 0], [0.2, 0.2, 10]]],
    ],
)
def test_signature_validation_rejects_bad_input(bad):
    with pytest.raises(lobby.RoomError):
        lobby.validate_strokes(bad)


def test_signatures_endpoint_for_screen(client):
    code = _room(client)["code"]
    token = _join(client, code)
    _join(client, code, "還沒簽")
    _post(client, code, token, "avatar", {"avatar": "gift"})
    _post(client, code, token, "signature", {"strokes": SIG})
    sigs = client.get(f"/api/rooms/{code}/signatures").get_json()["signatures"]
    assert len(sigs) == 1 and sigs[0]["nickname"] == "小美" and sigs[0]["strokes"] == SIG


def test_each_step_bumps_version(client, fake):
    code = _room(client)["code"]
    token = _join(client, code)
    before = len(fake.broadcasts)
    _onboard(client, code, token)
    assert len(fake.broadcasts) == before + 3
