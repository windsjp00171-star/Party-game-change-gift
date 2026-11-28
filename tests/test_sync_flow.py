"""里程碑 1：開房、加入、推進、權限、倒數到期、不跳兩格。"""
from datetime import datetime, timedelta, timezone

from engine import playbook
from engine.tokens import CODE_RE, hash_token


def _create(client):
    r = client.post("/api/rooms", json={})
    assert r.status_code == 201
    return r.get_json()


def _join(client, code, name="小美"):
    r = client.post(f"/api/rooms/{code}/players", json={"nickname": name})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["player_token"]


def _advance(client, code, host_token, expected):
    return client.post(
        f"/api/rooms/{code}/advance",
        json={"expected_index": expected},
        headers={"X-Host-Token": host_token},
    )


def test_phase_sequence_inserts_leaderboard_after_games():
    assert playbook.phases("christmas") == (
        "lobby", "guess_who", "leaderboard", "most_likely", "leaderboard",
        "deal_cards", "gift_battle", "awards", "ended",
    )


def test_create_room_stores_only_token_hash(client, fake):
    data = _create(client)
    assert CODE_RE.match(data["code"])
    room = fake.tables["rooms"][0]
    assert room["host_token_hash"] == hash_token(data["host_token"])
    assert data["host_token"] not in str(fake.tables)


def test_join_bumps_version_and_broadcasts(client, fake):
    code = _create(client)["code"]
    token = _join(client, code)
    assert fake.tables["players"][0]["token_hash"] == hash_token(token)
    assert fake.broadcasts == [(code, 2)]

    state = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()
    assert state["version"] == 2
    assert state["me"]["nickname"] == "小美"
    assert state["player_count"] == 1


def test_join_validates_nickname(client):
    code = _create(client)["code"]
    assert client.post(f"/api/rooms/{code}/players", json={"nickname": "  "}).status_code == 400
    assert client.post(f"/api/rooms/{code}/players", json={"nickname": "一" * 13}).status_code == 400


def test_invalid_player_token_is_401(client):
    code = _create(client)["code"]
    r = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": "nope"})
    assert r.status_code == 401


def test_host_advances_and_everyone_sees_it(client, fake):
    created = _create(client)
    code, host = created["code"], created["host_token"]
    token = _join(client, code)

    r = _advance(client, code, host, 0)
    body = r.get_json()
    assert r.status_code == 200 and body["advanced"] is True
    assert body["state"]["phase"] == "guess_who"
    assert fake.broadcasts[-1] == (code, 3)

    # 玩家輪詢 version → 發現落後 → 拿 state
    assert client.get(f"/api/rooms/{code}/version").get_json() == {"version": 3}
    state = client.get(f"/api/rooms/{code}/state", headers={"X-Player-Token": token}).get_json()
    assert state["phase"] == "guess_who" and state["phase_index"] == 1


def test_repeated_advance_never_skips_two(client, fake):
    created = _create(client)
    code, host = created["code"], created["host_token"]
    assert _advance(client, code, host, 0).get_json()["advanced"] is True
    # 同一個畫面連按兩次（都帶 expected_index=0）：第二次什麼都不做
    second = _advance(client, code, host, 0).get_json()
    assert second["advanced"] is False
    assert second["state"]["phase_index"] == 1
    assert len(fake.broadcasts) == 1


def test_advance_retries_when_someone_joins_at_same_moment(client, fake):
    created = _create(client)
    code, host = created["code"], created["host_token"]
    room_id = fake.tables["rooms"][0]["id"]

    def someone_joins():
        fake.rpc("bump_room_version", {"p_room_id": room_id}).execute()

    fake.before_update.append(someone_joins)
    body = _advance(client, code, host, 0).get_json()
    assert body["advanced"] is True
    assert body["state"]["phase_index"] == 1
    assert body["state"]["version"] == 3  # 1 → 加入 2 → 推進 3


def test_advance_requires_host_token(client):
    created = _create(client)
    code = created["code"]
    player = _join(client, code)
    assert client.post(f"/api/rooms/{code}/advance", json={"expected_index": 0}).status_code == 403
    assert _advance(client, code, player, 0).status_code == 403
    assert _advance(client, code, "wrong", 0).status_code == 403


def test_advance_stops_at_ended(client):
    created = _create(client)
    code, host = created["code"], created["host_token"]
    count = len(playbook.phases("christmas"))
    for i in range(count - 1):
        assert _advance(client, code, host, i).get_json()["advanced"] is True
    last = _advance(client, code, host, count - 1).get_json()
    assert last["advanced"] is False
    assert last["state"]["phase"] == "ended"
    assert client.post(f"/api/rooms/{code}/players", json={"nickname": "晚到"}).status_code == 409


def test_expired_deadline_auto_advances_once(client, fake):
    code = _create(client)["code"]
    room = fake.tables["rooms"][0]
    past = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    room["phase_data"] = {"idx": 0, "step": None, "deadline": past}

    assert client.get(f"/api/rooms/{code}/version").get_json()["version"] == 2
    assert room["phase"] == "guess_who"
    # 新階段沒有 deadline：再輪詢也不會繼續往前
    client.get(f"/api/rooms/{code}/version")
    client.get(f"/api/rooms/{code}/state")
    assert room["phase_data"]["idx"] == 1


def test_future_deadline_does_not_advance(client, fake):
    code = _create(client)["code"]
    room = fake.tables["rooms"][0]
    future = (datetime.now(timezone.utc) + timedelta(seconds=30)).isoformat()
    room["phase_data"] = {"idx": 0, "step": None, "deadline": future}
    client.get(f"/api/rooms/{code}/state")
    assert room["phase"] == "lobby" and room["version"] == 1


def test_expired_room_is_not_found(client, fake):
    code = _create(client)["code"]
    fake.tables["rooms"][0]["expires_at"] = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    assert client.get(f"/api/rooms/{code}/state").status_code == 404
    assert client.get(f"/play/{code}").status_code == 404


def test_lowercase_code_is_accepted(client):
    code = _create(client)["code"]
    assert client.get(f"/api/rooms/{code.lower()}/version").status_code == 200


def test_pages_and_qr_render(client):
    code = _create(client)["code"]
    for path in ["/", f"/host/{code}/screen", f"/host/{code}/control", f"/join/{code}", f"/play/{code}"]:
        assert client.get(path).status_code == 200, path
    qr = client.get(f"/qr/{code}/join.svg")
    assert qr.status_code == 200 and qr.mimetype == "image/svg+xml"
    assert client.get(f"/qr/{code}/other.svg").status_code == 404
    assert client.get("/host/ZZZZZZ/screen").status_code == 404


def test_csrf_is_enforced_on_post(app):
    app.config["WTF_CSRF_ENABLED"] = True
    c = app.test_client()
    r = c.post("/api/rooms", json={})
    assert r.status_code == 400
    assert "重新整理" in r.get_json()["error"]
