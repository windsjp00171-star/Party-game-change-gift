"""劇本：把遊戲模組串成一晚。劇本是設定檔（playbooks/*.json），這裡只負責讀取與展開成階段序列。"""
import json
from functools import lru_cache
from pathlib import Path

PLAYBOOK_DIR = Path(__file__).resolve().parent.parent / "playbooks"

PHASE_LABELS = {
    "lobby": "入場",
    "guess_who": "猜猜這是誰",
    "most_likely": "誰最可能",
    "leaderboard": "排行榜",
    "deal_cards": "發道具卡",
    "gift_battle": "交換禮物大戰",
    "awards": "頒獎",
    "ended": "結束",
}


# 燈串進度條上的簡稱（手機寬度放得下）
PHASE_SHORT = {
    "lobby": "入場",
    "guess_who": "猜猜",
    "most_likely": "最可能",
    "leaderboard": "排行",
    "deal_cards": "發卡",
    "gift_battle": "交換",
    "awards": "頒獎",
    "ended": "結束",
}


@lru_cache
def load(key: str) -> dict:
    path = PLAYBOOK_DIR / f"{key}.json"
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def exists(key: str) -> bool:
    return (PLAYBOOK_DIR / f"{key}.json").is_file()


@lru_cache
def phases(key: str) -> tuple[str, ...]:
    """劇本展開成階段序列：入場 → 各模組（標記 leaderboard_after 的模組後面插排行榜）→ 結束。

    同一個階段名稱（例如 leaderboard）可能出現多次，所以房間用序號 phase_data.idx 記位置。
    """
    seq = ["lobby"]
    for m in load(key)["modules"]:
        seq.append(m["module"])
        if m.get("leaderboard_after"):
            seq.append("leaderboard")
    seq.append("ended")
    for p in seq:
        if p not in PHASE_LABELS:
            raise ValueError(f"劇本 {key} 含未知階段 {p}")
    return tuple(seq)
