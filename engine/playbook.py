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


# 換到新遊戲時，大螢幕與手機上的開場卡
PHASE_INTRO = {
    "guess_who": {"icon": "🕵️", "tagline": "這句話是誰寫的？猜中 +100"},
    "most_likely": {"icon": "👉", "tagline": "全場投票，誰最像？"},
    "deal_cards": {"icon": "🃏", "tagline": "每人一張道具卡，先別給別人看"},
    "gift_battle": {"icon": "🎁", "tagline": "拆禮物、出卡、搶禮物！"},
    "awards": {"icon": "🏆", "tagline": "今晚的得獎者是⋯⋯"},
}


def intro(key: str, phase: str) -> dict | None:
    """開場卡：第幾關、標題、圖示、一句話。不是遊戲階段（入場、排行榜、結束）就回傳 None。"""
    if phase not in PHASE_INTRO:
        return None
    games = [p for p in phases(key) if p in PHASE_INTRO]
    return {"no": games.index(phase) + 1, "count": len(games), "title": PHASE_LABELS[phase], **PHASE_INTRO[phase]}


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
