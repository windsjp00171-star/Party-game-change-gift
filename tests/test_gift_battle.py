"""里程碑 4：發道具卡、輪流拆禮物、出卡時間、最後機會、撤回、三種交換模式。"""
from datetime import datetime, timedelta, timezone

import pytest

from tests.test_lobby import _join, _onboard, _room

NAMES = ("A", "B", "C", "D")
SCORES = {"A": 300, "B": 200, "C": 100, "D": 0}


def _state(client, code, token=None):
    headers = {"X-Player-Token": token} if token else {}
    return client.get(f"/api/rooms/{code}/state", headers=headers).get_json()


def _host(client, code, host, path="advance", body=None):
    step = _state(client, code)["step_no"]
    r = client.post(f"/api/rooms/{code}/{path}", json={"expected_step": step, **(body or {})},
                    headers={"X-Host-Token": host})
    return r


def _player(client, code, token, path, body=None, step=None):
    step = _state(client, code)["step_no"] if step is None else step
    return client.post(f"/api/rooms/{code}/{path}", json={"expected_step": step, **(body or {})},
                       headers={"X-Player-Token": token})


class Party:
    def __init__(self, client, fake, mode="classic", names=NAMES):
        created = _room(client, mode)
        self.c, self.fake = client, fake
        self.code, self.host = created["code"], created["host_token"]
        self.tok = {}
        for n in names:
            self.tok[n] = _join(client, self.code, n)
            _onboard(client, self.code, self.tok[n])
        for p in fake.tables["players"]:
            p["score"] = SCORES.get(p["nickname"], 0)
        self.ids = {p["nickname"]: p["id"] for p in fake.tables["players"]}

    @property
    def room(self):
        return self.fake.tables["rooms"][0]

    @property
    def data(self):
        return self.room["phase_data"]

    def state(self, name=None):
        return _state(self.c, self.code, self.tok[name] if name else None)

    def next(self):
        r = _host(self.c, self.code, self.host)
        assert r.status_code == 200, r.get_json()
        return r.get_json()["state"]

    def go_to(self, phase):
        """一路推進到指定階段；交換禮物會跳過開頭的規則說明。"""
        st = self.state()
        while st["phase"] != phase:
            st = self.next()
        if phase == "gift_battle" and st["battle"]["step"] == "rules":
            st = self.next()
        return st

    def set_cards(self, cards):
        """把發好的卡換成指定的（測試用）：{"A": ["steal"], ...}"""
        self.fake.tables["cards"] = []
        for n, kinds in cards.items():
            for k in kinds:
                self.fake.tables["cards"].append(
                    {"id": f"card-{n}-{k}-{len(self.fake.tables['cards'])}", "room_id": self.room["id"],
                     "player_id": self.ids[n], "kind": k, "used_at": None,
                     "created_at": datetime.now(timezone.utc).isoformat()})

    def gift(self, number):
        return next(g for g in self.fake.tables["gifts"] if g["number"] == number)

    def own_gift(self, name, kind=None):
        return next(g for g in self.fake.tables["gifts"]
                    if g["giver_player_id"] == self.ids[name] and (kind is None or g["kind"] == kind))

    def pick(self, name, number):
        return _player(self.c, self.code, self.tok[name], "gift/pick", {"number": number})

    def card(self, name, body, step=None):
        return _player(self.c, self.code, self.tok[name], "gift/card", body, step)

    def actor(self):
        return next(n for n, i in self.ids.items() if i == self.data["actor_player_id"])

    def take_turn(self, number=None):
        """輪到的人選一份（預設：第一個能選的），主持人按已拆。"""
        actor = self.actor()
        if number is None:
            number = self.state(actor)["me"]["battle"]["pickable"][0]
        assert self.pick(actor, number).status_code == 200
        st = self.next()  # 已拆
        assert st["battle"]["step"] == "card_window"
        return actor, number

    def expire(self):
        self.data["deadline"] = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
        self.c.get(f"/api/rooms/{self.code}/version")


@pytest.fixture
def party(client, fake):
    return Party(client, fake)


def test_deal_cards_top3_get_extra_steal(party):
    party.go_to("deal_cards")
    cards = party.fake.tables["cards"]
    per = {n: [c["kind"] for c in cards if c["player_id"] == i] for n, i in party.ids.items()}
    assert [len(per[n]) for n in NAMES] == [2, 2, 2, 1]
    for n in ("A", "B", "C"):
        assert "steal" in per[n]
    st = party.state("A")
    assert len(st["me"]["battle"]["cards"]) == 2 and st["battle"]["step"] == "dealt"
    party.next()  # 進交換禮物：不會再發一次
    assert len(party.fake.tables["cards"]) == 7


def test_order_is_high_score_first_and_pick_rules(party):
    party.go_to("gift_battle")
    assert party.actor() == "A"
    st = party.state("A")
    own = party.own_gift("A")["number"]
    assert own not in st["me"]["battle"]["pickable"]  # 不能選自己帶的
    assert party.pick("B", 2).status_code == 409  # 還沒輪到 B
    assert party.pick("A", own).status_code == 400
    other = st["me"]["battle"]["pickable"][0]
    assert party.pick("A", other).status_code == 200
    st = party.state()
    assert st["battle"]["step"] == "opening" and st["host_action"].startswith(f"{other} 號已拆")
    assert st["battle"]["gifts"][other - 1]["picked"] is True
    party.next()
    assert party.gift(other)["opened"] is True and party.data["deadline"]


def test_host_can_pick_for_actor(party):
    party.go_to("gift_battle")
    st = party.state()
    assert st["host_action_ready"] is False  # 選禮物時主按鈕不能按
    number = st["battle"]["pickable"][0]
    r = _host(party.c, party.code, party.host, "gift/host-pick", {"number": number})
    assert r.status_code == 200 and r.get_json()["state"]["battle"]["step"] == "opening"


def test_no_card_moves_to_next_actor(party):
    party.go_to("gift_battle")
    party.take_turn()
    party.expire()
    assert party.state()["battle"]["step"] == "picking" and party.actor() == "B"


def test_steal_first_card_wins_and_locks_after_two(party):
    party.go_to("gift_battle")
    party.set_cards({"A": ["steal"], "B": ["steal"], "C": ["steal"]})
    a_actor, first = party.take_turn()       # A 拆
    party.expire()
    _, second = party.take_turn()            # B 拆
    # B 拆的禮物：A 想搶，A 手上有禮物；C 手上沒禮物不能搶
    assert "steal" not in party.state("C")["me"]["battle"]["options"]
    step = party.state()["step_no"]
    assert party.card("A", {"card": "steal"}, step).status_code == 200
    r = party.card("C", {"card": "steal"}, step)  # 同一個出卡時間，慢了一步
    assert r.status_code == 409
    assert party.gift(second)["holder_player_id"] == party.ids["A"]
    assert party.gift(first)["holder_player_id"] == party.ids["B"]
    st = party.state()
    assert st["battle"]["step"] == "resolving" and "A 用搶奪卡" in st["battle"]["result"]["text"]
    assert "搶奪卡" not in [c["label"] for c in party.state("A")["me"]["battle"]["cards"]]
    party.next()  # 下一位
    # 再被搶一次就鎖定
    party.take_turn()  # C 拆
    party.gift(second)["times_stolen"] = 1
    party.data.update(step="card_window", gift_number=second, gift_id=party.gift(second)["id"])
    assert party.card("B", {"card": "steal"}).status_code == 200
    assert party.gift(second)["times_stolen"] == 2
    assert party.state()["battle"]["gifts"][second - 1]["locked"] is True


def test_shield_blocks_steal_and_swap(party):
    party.go_to("gift_battle")
    party.set_cards({"A": ["shield"], "B": ["steal", "swap"], "C": ["swap"]})
    _, a_gift = party.take_turn()
    assert party.card("A", {"card": "shield"}).status_code == 200  # A 保護自己的禮物
    party.next()
    _, b_gift = party.take_turn()
    party.data["gift_number"] = a_gift  # 假裝剛拆的是 A 那份，B 想搶
    r = party.card("B", {"card": "steal"})
    assert r.status_code == 400 and "鎖住" in r.get_json()["error"]
    party.data["gift_number"] = b_gift
    party.expire()
    _, c_gift = party.take_turn()
    r = party.card("D", {"card": "swap", "gift_numbers": [a_gift, b_gift]})
    assert r.status_code == 400  # D 沒有交換卡
    r = party.card("C", {"card": "swap", "gift_numbers": [a_gift, b_gift]})
    assert r.status_code == 400 and "鎖住" in r.get_json()["error"]


def test_swap_two_other_players(party):
    party.go_to("gift_battle")
    party.set_cards({"D": ["swap"]})
    _, a_gift = party.take_turn()
    party.expire()
    _, b_gift = party.take_turn()
    assert party.card("D", {"card": "swap", "gift_numbers": [a_gift, b_gift]}).status_code == 200
    assert party.gift(a_gift)["holder_player_id"] == party.ids["B"]
    assert party.gift(b_gift)["holder_player_id"] == party.ids["A"]


def test_last_chance_steal_any_then_done(party):
    party.go_to("gift_battle")
    party.set_cards({"D": ["steal"]})
    for _ in range(4):
        party.take_turn()
        party.expire()
    st = party.state("D")
    assert st["battle"]["step"] == "last_chance" and st["deadline"]
    targets = [t["number"] for t in st["me"]["battle"]["options"]["steal"]["targets"]]
    assert len(targets) == 3  # D 以外三個人的禮物都能搶
    d_gift = next(g["number"] for g in party.fake.tables["gifts"] if g["holder_player_id"] == party.ids["D"])
    assert party.card("D", {"card": "steal", "target_number": targets[0]}).status_code == 200
    assert party.gift(targets[0])["holder_player_id"] == party.ids["D"]
    assert party.gift(d_gift)["holder_player_id"] != party.ids["D"]
    st = party.state()
    assert st["host_action"] == "換好了，結束交換"
    st = party.next()
    assert st["battle"]["step"] == "done"
    assert party.next()["phase"] == "awards"


def test_undo_card_and_pick(party):
    party.go_to("gift_battle")
    party.set_cards({"A": ["steal"]})
    _, first = party.take_turn()
    party.expire()
    _, second = party.take_turn()
    assert party.card("A", {"card": "steal"}).status_code == 200
    assert party.state()["battle"]["can_undo"] is True
    r = _host(party.c, party.code, party.host, "gift/undo")
    st = r.get_json()["state"]
    assert st["battle"]["step"] == "card_window"  # 回到出卡時間，重新倒數
    assert datetime.fromisoformat(st["deadline"]) > datetime.now(timezone.utc)
    assert party.gift(second)["holder_player_id"] == party.ids["B"]
    assert party.gift(first)["holder_player_id"] == party.ids["A"]
    assert party.gift(second)["times_stolen"] == 0
    assert [c["used_at"] for c in party.fake.tables["cards"]] == [None]  # 卡退回
    kinds = [e["kind"] for e in party.fake.tables["gift_events"]]
    assert kinds[-1] == "undo" and "steal" in kinds  # 紀錄只新增
    # 再撤回一次：回到 B 選禮物之前
    _host(party.c, party.code, party.host, "gift/undo")
    st = party.state()
    assert st["battle"]["step"] == "picking" and party.actor() == "B"
    assert party.gift(second)["holder_player_id"] is None
    # 再撤回一次：回到 A 選禮物之前
    _host(party.c, party.code, party.host, "gift/undo")
    assert party.state()["battle"]["step"] == "picking" and party.actor() == "A"
    assert party.gift(first)["holder_player_id"] is None and party.gift(first)["opened"] is False
    # 玩家不能撤回
    r = _player(party.c, party.code, party.tok["A"], "gift/undo")
    assert r.status_code == 403


def test_giver_is_never_exposed(party):
    party.go_to("gift_battle")
    party.take_turn()
    body = party.c.get(f"/api/rooms/{party.code}/state").get_data(as_text=True)
    assert "giver" not in body


def test_heaven_hell_rounds(client, fake):
    p = Party(client, fake, "heaven_hell_rounds")
    p.go_to("gift_battle")
    st = p.state()
    assert st["battle"]["round_label"] == "天堂回合" and p.actor() == "A"
    assert all(p.gift(n)["kind"] == "heaven" for n in st["battle"]["pickable"])
    for _ in range(4):
        p.take_turn()
        p.expire()
    st = p.state()
    assert st["battle"]["step"] == "rules" and st["rules"]["key"] == "gift_battle.hell"
    assert st["host_action"] == "規則講完了，開始地獄回合"
    st = p.next()
    assert st["battle"]["round_label"] == "地獄回合" and p.actor() == "D"  # 低分先拆
    pushes = [c for c in fake.tables["cards"] if c["kind"] == "push"]
    assert sorted(c["player_id"] for c in pushes) == sorted(p.ids[n] for n in ("B", "C", "D"))
    assert all(p.gift(n)["kind"] == "hell" for n in st["battle"]["pickable"])
    # 地獄回合：D 拆了之後把它塞給 A
    p.set_cards({"D": ["push"], "A": ["shield"]})
    _, d_hell = p.take_turn()
    assert p.card("D", {"card": "push", "target_player_id": p.ids["A"]}).status_code == 200
    assert p.gift(d_hell)["holder_player_id"] == p.ids["A"]
    assert "硬塞給了 A" in p.state()["battle"]["result"]["text"]


def test_push_blocked_by_shield_and_only_in_hell(client, fake):
    p = Party(client, fake, "heaven_hell_rounds")
    p.go_to("gift_battle")
    p.set_cards({"A": ["push"]})
    p.take_turn()
    r = p.card("A", {"card": "push", "target_player_id": p.ids["B"]})
    assert r.status_code == 409  # 天堂回合不能塞
    p.expire()
    for _ in range(3):
        p.take_turn()
        p.expire()
    p.next()  # 地獄回合規則說明
    # 地獄回合：C 先拆並保護，D 想塞給 C
    p.set_cards({"C": ["shield"], "D": ["push"]})
    _, d_hell = p.take_turn()            # D 拆
    p.expire()
    p.take_turn()                        # C 拆
    assert p.card("C", {"card": "shield"}).status_code == 200
    p.next()
    p.take_turn()                        # B 拆
    r = p.card("D", {"card": "push", "target_player_id": p.ids["C"]})
    assert r.status_code == 400 and "保護卡" in r.get_json()["error"]


def test_mixed_mode_two_laps_and_hidden_kind(client, fake):
    p = Party(client, fake, "heaven_hell_mixed", names=("A", "B"))
    p.go_to("gift_battle")
    st = p.state()
    assert st["battle"]["round_count"] == 2
    assert all(g["kind"] is None for g in st["battle"]["gifts"])  # 拆開前看不出好壞
    p.set_cards({"A": ["steal"]})
    p.take_turn()
    p.expire()
    _, b1 = p.take_turn()
    p.expire()
    p.take_turn()                     # A 第二圈：手上會有兩份
    p.expire()
    _, b2 = p.take_turn()             # B 第二圈拆最後一份
    st = p.state("A")
    assert len(st["me"]["battle"]["gifts"]) == 2
    opt = st["me"]["battle"]["options"]["steal"]
    assert len(opt["give"]) == 2
    r = p.card("A", {"card": "steal"})
    assert r.status_code == 400 and "哪一份" in r.get_json()["error"]
    give = opt["give"][0]
    assert p.card("A", {"card": "steal", "give_number": give}).status_code == 200
    assert p.gift(b2)["holder_player_id"] == p.ids["A"]
    assert p.gift(give)["holder_player_id"] == p.ids["B"]
    assert p.state()["battle"]["gifts"][b2 - 1]["kind"] in ("heaven", "hell")


def test_card_after_deadline_rejected(party):
    party.go_to("gift_battle")
    party.set_cards({"A": ["steal"]})
    party.take_turn()
    party.expire()
    party.take_turn()
    party.data["deadline"] = (datetime.now(timezone.utc) - timedelta(seconds=3)).isoformat()
    assert party.card("A", {"card": "steal"}).status_code == 409
