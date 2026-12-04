"""里程碑 5：頒獎（自動獎、最佳送禮人投票、簽名卡）。"""
import uuid
from datetime import datetime, timedelta, timezone

from tests.test_gift_battle import Party, party  # noqa: F401  （共用 fixture）


def _now():
    return datetime.now(timezone.utc).isoformat()


def _finish_battle(p: Party, holders: dict[int, str] | None = None):
    """直接把交換禮物設成結束：所有禮物已拆，holders 指定誰拿幾號（預設拿自己帶的）。"""
    for g in p.fake.tables["gifts"]:
        g["opened"] = True
        g["holder_player_id"] = g["giver_player_id"]
    for number, name in (holders or {}).items():
        p.gift(number)["holder_player_id"] = p.ids[name]
    p.room["phase"] = "gift_battle"
    p.room["phase_data"] = {"idx": 6, "step": "done", "step_no": 100, "rounds": [], "history": []}


def _event(p: Party, kind, actor=None, data=None, event_id=None):
    eid = event_id or str(uuid.uuid4())
    p.fake.tables.setdefault("gift_events", []).append(
        {"id": eid, "room_id": p.room["id"], "kind": kind, "actor_player_id": p.ids.get(actor),
         "gift_id": None, "target_player_id": None, "data": data or {}, "created_at": _now()})
    return eid


def _guess_who_history(p: Party):
    """猜猜這是誰：A 的答案，B 猜中，C、D 被騙。"""
    prompt_id = str(uuid.uuid4())
    p.fake.tables.setdefault("prompts", []).append(
        {"id": prompt_id, "room_id": p.room["id"], "module": "guess_who", "seq": 1, "text": "x",
         "owner_player_id": p.ids["A"], "status": "revealed", "context": None, "created_at": _now()})
    for voter, choice in (("B", "A"), ("C", "B"), ("D", "B")):
        p.fake.tables.setdefault("responses", []).append(
            {"id": str(uuid.uuid4()), "room_id": p.room["id"], "prompt_id": prompt_id,
             "player_id": p.ids[voter], "choice_player_id": p.ids[choice], "created_at": _now()})


def _vote(p: Party, name, number):
    return p.c.post(f"/api/rooms/{p.code}/awards/vote", json={"number": number},
                    headers={"X-Player-Token": p.tok[name]})


def test_full_awards_ceremony(party):
    p = party
    _guess_who_history(p)
    king = p.own_gift("C")["number"]
    _event(p, "steal", "B", {"take": king, "give": 1})
    _event(p, "steal", "B", {"take": king, "give": 2})
    other = p.own_gift("A")["number"]
    undone = _event(p, "steal", "C", {"take": other, "give": king})
    _event(p, "steal", "C", {"take": other, "give": king})
    _event(p, "undo", data={"undoes": undone})  # C 有一次被撤回，只算 1 次
    _finish_battle(p)

    st = p.next()
    assert st["phase"] == "awards"
    seen, details = [], {}
    while st["awards"]["step"] == "award":
        a = st["awards"]["award"]
        seen.append((a["key"], [w["nickname"] for w in a["winners"]]))
        details[a["key"]] = a["detail"]
        assert st["instructions"]["screen"]["title"].startswith(a["title"])
        st = p.next()
    assert seen == [("king_gift", ["C"]), ("thief", ["B"]), ("mind_reader", ["B"]), ("poker_face", ["A"])]
    assert "被搶了 2 次" in details["king_gift"] and "C 帶來的" in details["king_gift"]
    assert "搶了 2 次" in details["thief"]
    assert "騙過了 2 個人" in details["poker_face"]

    # 最佳送禮人投票
    assert st["awards"]["step"] == "voting" and st["deadline"]
    me = p.state("A")["me"]["awards"]
    own = p.own_gift("A")["number"]
    assert own not in [o["number"] for o in me["options"]]
    assert _vote(p, "A", own).status_code == 400  # 不能投自己帶的
    d_gift = p.own_gift("D")["number"]
    for voter in ("A", "B", "C"):
        assert _vote(p, voter, d_gift).status_code == 200
    assert _vote(p, "A", d_gift).status_code == 409  # 不能重投
    assert _vote(p, "D", p.own_gift("A")["number"]).status_code == 200
    # 投票中：公開資料只有「幾個人投了」，看不到誰投哪份、也看不到送禮人
    voting = p.state()["awards"]
    assert voting["answered"] == 4 and "award" not in voting
    assert set(voting["options"][0]) == {"number", "holder"}

    st = p.next()  # 揭曉
    assert st["awards"]["step"] == "vote_result"
    winners = [w["nickname"] for w in st["awards"]["award"]["winners"]]
    assert winners == ["D"] and "3 票" in st["awards"]["award"]["detail"]
    assert p.state("D")["me"]["awards"]["won"] is True
    assert p.state("A")["me"]["awards"]["won"] is False

    st = p.next()
    assert st["awards"]["step"] == "card" and st["host_action"] == "下一步：結束"
    st = p.next()
    assert st["phase"] == "ended" and st["host_action"] is None


def test_awards_skip_when_nobody_qualifies(party):
    _finish_battle(party)
    st = party.next()
    assert st["awards"]["step"] == "voting"  # 沒有人搶、沒玩猜猜這是誰：直接投票


def test_vote_timer_reveals(party):
    _finish_battle(party)
    party.next()
    assert _vote(party, "B", party.own_gift("A")["number"]).status_code == 200
    party.data["deadline"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    party.c.get(f"/api/rooms/{party.code}/version")
    st = party.state()
    assert st["awards"]["step"] == "vote_result"
    assert [w["nickname"] for w in st["awards"]["award"]["winners"]] == ["A"]
    late = _vote(party, "C", party.own_gift("A")["number"])
    assert late.status_code == 409


def test_hell_king(client, fake):
    p = Party(client, fake, "heaven_hell_rounds")
    hell_d = p.own_gift("D", "hell")["number"]
    hell_c = p.own_gift("C", "hell")["number"]
    _finish_battle(p, {hell_d: "A", hell_c: "A"})
    a_hell = p.own_gift("A", "hell")["number"]  # A 自己的地獄禮物也還在手上
    st = p.next()
    award = st["awards"]["award"]
    assert award["key"] == "hell_king" and [w["nickname"] for w in award["winners"]] == ["A"]
    assert "3 份" in award["detail"] and a_hell
    # 天堂地獄版只投天堂禮物
    while st["awards"]["step"] != "voting":
        st = p.next()
    options = p.state("B")["me"]["awards"]["options"]
    assert all(p.gift(o["number"])["kind"] == "heaven" for o in options)


def test_vote_outside_voting_rejected(party):
    assert _vote(party, "A", 1).status_code == 409
