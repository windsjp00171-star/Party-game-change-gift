"""誰最可能⋯⋯：全員投一個人（可以投自己），得票最高的人上台。

計分：投給最後得主的人 +50（猜中群眾心理）。同票時並列得主都算。
"""
import json
import random
from functools import lru_cache
from pathlib import Path

from engine.games import quiz
from engine.rooms import RoomError

MODULE = "most_likely"
WINNER_VOTE_POINTS = 50
QUESTION_FILE = Path(__file__).resolve().parent.parent.parent / "content" / "most_likely_questions.json"


@lru_cache
def question_bank() -> tuple[str, ...]:
    with QUESTION_FILE.open(encoding="utf-8") as f:
        return tuple(json.load(f)["questions"])


def setup(room: dict, params: dict, players: list[dict]) -> list[dict]:
    existing = quiz.get_prompts(room, MODULE)
    if existing:
        return existing
    if len(quiz.eligible_players(players)) < 2:
        return []
    bank = list(question_bank())
    picked = random.SystemRandom().sample(bank, min(int(params.get("rounds", 6)), len(bank)))
    rows = [
        {"room_id": room["id"], "module": MODULE, "seq": i + 1, "text": q, "context": None, "owner_player_id": None}
        for i, q in enumerate(picked)
    ]
    return quiz.insert_prompts(room, MODULE, rows)


def accept(room: dict, prompt: dict, player: dict, choice_player_id: str, players: list[dict]) -> str:
    eligible = {p["id"] for p in quiz.eligible_players(players)}
    if choice_player_id not in eligible:
        raise RoomError("請從名單中選一個人")
    return choice_player_id


def _winners(counts: dict[str, int]) -> list[str]:
    if not counts:
        return []
    top = max(counts.values())
    return sorted(pid for pid, n in counts.items() if n == top)


def reveal(room: dict, prompt: dict, rows: list[dict]) -> dict:
    counts = quiz.vote_counts(rows)
    winners = _winners(counts)
    return {
        "winner_ids": winners,
        "counts": counts,
        "correct_ids": [r["player_id"] for r in rows if r["choice_player_id"] in winners],
    }


def score(room: dict, prompt: dict, rows: list[dict]) -> dict[str, int]:
    winners = set(_winners(quiz.vote_counts(rows)))
    return {r["player_id"]: WINNER_VOTE_POINTS for r in rows if r["choice_player_id"] in winners}
