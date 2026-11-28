"""猜猜這是誰：大螢幕秀出一則入場時寫的匿名答案，大家猜是誰寫的。

計分：猜中 +100；答案作者每騙過一個人 +20。
作者就是題目的 owner，引擎會擋下作者作答，並在大螢幕上替他假裝「已作答」，避免洩漏。
"""
import json
import random
from functools import lru_cache
from pathlib import Path

from db import supabase
from engine.games import quiz
from engine.rooms import RoomError

MODULE = "guess_who"
CORRECT_POINTS = 100
FOOLED_POINTS = 20
QUESTION_FILE = Path(__file__).resolve().parent.parent.parent / "content" / "intro_questions.json"


@lru_cache
def _question_text() -> dict:
    with QUESTION_FILE.open(encoding="utf-8") as f:
        return {q["key"]: q["text"] for q in json.load(f)["questions"]}


def setup(room: dict, params: dict, players: list[dict]) -> list[dict]:
    """出題：從匿名答案中挑題，盡量平均分到不同作者身上。至少要 2 位完成入場的玩家。"""
    existing = quiz.get_prompts(room, MODULE)
    if existing:
        return existing
    eligible = {p["id"] for p in quiz.eligible_players(players)}
    if len(eligible) < 2:
        return []
    res = (
        supabase.table("intro_answers")
        .select("id,player_id,question_key,answer")
        .eq("room_id", room["id"])
        .execute()
    )
    by_author: dict[str, list[dict]] = {}
    for a in res.data or []:
        if a["player_id"] in eligible:
            by_author.setdefault(a["player_id"], []).append(a)
    rng = random.SystemRandom()
    for answers in by_author.values():
        rng.shuffle(answers)
    authors = list(by_author)
    rng.shuffle(authors)

    picked = []
    rounds = int(params.get("rounds", 8))
    while len(picked) < rounds and any(by_author.values()):
        for author in authors:  # 輪流從每位作者拿一題
            if by_author[author] and len(picked) < rounds:
                picked.append(by_author[author].pop())
    titles = _question_text()
    rows = [
        {
            "room_id": room["id"],
            "module": MODULE,
            "seq": i + 1,
            "text": a["answer"],
            "context": titles.get(a["question_key"], ""),
            "owner_player_id": a["player_id"],
            "source_answer_id": a["id"],
        }
        for i, a in enumerate(picked)
    ]
    return quiz.insert_prompts(room, MODULE, rows)


def accept(room: dict, prompt: dict, player: dict, choice_player_id: str, players: list[dict]) -> str:
    """檢查作答：只能選完成入場的其他玩家（選自己一定錯，直接擋掉）。"""
    eligible = {p["id"] for p in quiz.eligible_players(players)}
    if choice_player_id not in eligible:
        raise RoomError("請從名單中選一個人")
    if choice_player_id == player["id"]:
        raise RoomError("不是你寫的啦，選別人")
    return choice_player_id


def reveal(room: dict, prompt: dict, rows: list[dict]) -> dict:
    counts = quiz.vote_counts(rows)
    return {
        "answer_id": prompt["owner_player_id"],
        "counts": counts,
        "correct_ids": [r["player_id"] for r in rows if r["choice_player_id"] == prompt["owner_player_id"]],
    }


def score(room: dict, prompt: dict, rows: list[dict]) -> dict[str, int]:
    author = prompt["owner_player_id"]
    deltas: dict[str, int] = {}
    for r in rows:
        if r["choice_player_id"] == author:
            deltas[r["player_id"]] = deltas.get(r["player_id"], 0) + CORRECT_POINTS
        elif author:
            deltas[author] = deltas.get(author, 0) + FOOLED_POINTS
    return deltas
