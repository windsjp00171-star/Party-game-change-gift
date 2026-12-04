"""房間的下一步是什麼。

「下一步」可能是：同一題從作答中 → 揭曉、揭曉 → 下一題，或換到劇本的下一個階段。
這裡只算出「下一步的 phase 與 phase_data」以及「推進成功後要做的事」（例如計分），
真正的寫入、防重複推進由 engine/rooms.py 的 advance 負責。
"""
from engine import games, playbook
from engine.games import awards, gift_battle
from engine.plan import Plan  # noqa: F401  （其他模組沿用 flow.Plan）


def _base(idx: int) -> dict:
    return {"idx": idx, "step": None, "deadline": None}


def enter_phase(room: dict, idx: int, players: list[dict]) -> Plan:
    seq = playbook.phases(room["script"])
    phase = seq[idx]
    if games.is_quiz(phase):
        return Plan(phase, games.enter(room, phase, _base(idx), players))
    if phase == "deal_cards":
        return Plan(phase, _base(idx), after=lambda r: gift_battle.deal_cards(r, players))
    if phase == awards.MODULE:
        return awards.enter(room, _base(idx), players)
    if phase == gift_battle.MODULE:
        plan = gift_battle.enter(room, _base(idx), players)
        if not _has_cards(room):  # 劇本沒有發卡階段時，進交換禮物前補發
            plan.after = lambda r: gift_battle.deal_cards(r, players)
        return plan
    return Plan(phase, _base(idx))


def _has_cards(room: dict) -> bool:
    return "deal_cards" in playbook.phases(room["script"])


def plan_next(room: dict, players: list[dict], trigger: str = "host") -> Plan | None:
    seq = playbook.phases(room["script"])
    data = room.get("phase_data") or {}
    idx = int(data.get("idx", 0))
    phase = room["phase"]

    if games.is_quiz(phase):
        step = data.get("step")
        if step == "asking":
            prompt_id = data["prompt_id"]
            new_data = {**data, "step": "revealing", "deadline": None}
            return Plan(phase, new_data, after=lambda r: games.finish_prompt(r, phase, prompt_id))
        if step in ("rules", "revealing") and data.get("prompt_no", 0) < data.get("prompt_count", 0):
            from engine.games import quiz

            prompts = quiz.get_prompts(room, phase)
            return Plan(phase, games.start_prompt(room, phase, _base(idx), prompts, data["prompt_no"] + 1))
        # 最後一題揭曉完、或沒有題目：往下一個階段

    if phase == gift_battle.MODULE:
        result = gift_battle.plan_next(room, players, trigger)
        if result == gift_battle.BLOCKED:
            return None
        if result != gift_battle.LEAVE:
            return result

    if phase == awards.MODULE:
        result = awards.plan_next(room, players, trigger)
        if result != awards.LEAVE:
            return result

    if idx >= len(seq) - 1:
        return None
    return enter_phase(room, idx + 1, players)


def host_action(room: dict, players: list[dict] | None = None) -> tuple[str | None, bool]:
    """主持人主按鈕上要寫什麼、現在能不能按。(None, …) 代表沒有下一步了。"""
    seq = playbook.phases(room["script"])
    data = room.get("phase_data") or {}
    idx = int(data.get("idx", 0))
    phase = room["phase"]
    if phase == gift_battle.MODULE:
        label, ready = gift_battle.host_action(room, players)
        if label:
            return label, ready
    if phase == awards.MODULE:
        label = awards.host_action(room)
        if label:
            return label, True
    label = _host_action_label(room, seq, data, idx, phase)
    return label, label is not None


def _host_action_label(room, seq, data, idx, phase) -> str | None:
    if games.is_quiz(phase):
        step = data.get("step")
        if step == "asking":
            return "提前結束，揭曉答案"
        if step == "rules":
            return "規則講完了，開始第 1 題"
        if step in ("rules", "revealing") and data.get("prompt_no", 0) < data.get("prompt_count", 0):
            return "下一題"
    if idx >= len(seq) - 1:
        return None
    return "下一步：" + playbook.PHASE_LABELS[seq[idx + 1]]
