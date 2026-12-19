"""Supabase 連線中途被關掉（httpx.RemoteProtocolError）時，不能讓交換禮物的資料只寫一半。

背景：2026-12-18 實測時，主持人代選禮物後寫事件紀錄斷線，房間已推進、禮物卻停在「拆禮物中」、
最後沒有持有人，也不在最佳送禮人投票選項裡。
"""
import httpx
import pytest

from tests.test_gift_battle import Party, _host


@pytest.fixture
def party(client, fake):
    return Party(client, fake)


def _events(party, kind):
    return [e for e in party.fake.tables.get("gift_events", []) if e["kind"] == kind]


def test_host_pick_survives_dropped_event_write(party):
    party.go_to("gift_battle")
    actor = party.actor()
    number = party.state()["battle"]["pickable"][0]
    party.fake.fail_once.append(("gift_events", "upsert_ignore"))
    r = _host(party.c, party.code, party.host, "gift/host-pick", {"number": number})
    assert r.status_code == 200
    assert party.gift(number)["holder_player_id"] == party.ids[actor]
    assert len(_events(party, "pick")) == 1


def test_open_survives_dropped_gift_update(party):
    party.go_to("gift_battle")
    actor = party.actor()
    number = party.state(actor)["me"]["battle"]["pickable"][0]
    assert party.pick(actor, number).status_code == 200
    party.fake.fail_once.append(("gifts", "update"))
    st = party.next()  # 已拆，開始出卡
    assert st["battle"]["step"] == "card_window"
    assert party.gift(number)["opened"] is True
    assert len(_events(party, "open")) == 1


def test_steal_retry_does_not_duplicate_event(party):
    party.go_to("gift_battle")
    party.set_cards({"B": ["steal"]})
    a_actor, a_num = party.take_turn()  # A 拿到一份
    party.expire()
    b_actor, b_num = party.take_turn()  # B 拿到一份並拆開
    # A 出搶奪卡：事件已寫入後，標記卡片已用的那一步斷線 → 整組重做，事件不能多一筆
    party.set_cards({a_actor: ["steal"]})
    party.fake.fail_once.append(("cards", "update"))
    r = party.card(a_actor, {"card": "steal"})
    assert r.status_code == 200, r.get_json()
    assert party.gift(b_num)["holder_player_id"] == party.ids[a_actor]
    assert party.gift(a_num)["holder_player_id"] == party.ids[b_actor]
    assert len(_events(party, "steal")) == 1


def test_retry_transient_gives_up():
    from db import retry_transient

    calls = []

    def boom():
        calls.append(1)
        raise httpx.RemoteProtocolError("Server disconnected")

    with pytest.raises(httpx.RemoteProtocolError):
        retry_transient(boom, attempts=3, delay=0)
    assert len(calls) == 3


def test_supabase_http_client_uses_http1():
    from db import _http_client

    client = _http_client()
    assert client._transport._pool._http2 is False
    assert client._transport._pool._http1 is True
