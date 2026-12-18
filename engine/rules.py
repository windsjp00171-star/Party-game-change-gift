"""遊戲規則說明（content/rules.json）。數字（秒數、題數）照這一場的設定帶入。"""
import json
from functools import lru_cache
from pathlib import Path

from engine import lobby, settings

RULES_FILE = Path(__file__).resolve().parent.parent / "content" / "rules.json"


@lru_cache
def all_rules() -> dict:
    with RULES_FILE.open(encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_")}


class _Fill(dict):
    def __missing__(self, key):
        return ""


def _fill(text: str, ctx: dict) -> str:
    try:
        return text.format_map(_Fill(ctx))
    except (ValueError, IndexError):
        return text


def key_for(room: dict) -> str | None:
    """目前階段該看哪一份規則。"""
    phase = room["phase"]
    data = room.get("phase_data") or {}
    if phase in ("guess_who", "most_likely", "deal_cards", "awards"):
        return phase
    if phase == "gift_battle":
        if data.get("rules_key"):
            return data["rules_key"]
        rounds = data.get("rounds") or []
        r = data.get("round_no", 0)
        if rounds and r < len(rounds) and rounds[r].get("kind") == "hell":
            return "gift_battle.hell"
        return "gift_battle." + lobby.gift_mode(room)
    return None


GUIDE_ORDER = ("guess_who", "most_likely", "deal_cards", "gift_battle.classic",
               "gift_battle.heaven_hell_rounds", "gift_battle.hell", "gift_battle.heaven_hell_mixed", "awards")


def guide(script: str = "christmas") -> list[dict]:
    """公開「玩法說明」頁用：所有規則，數字帶入劇本預設值。"""
    out = []
    for key in GUIDE_ORDER:
        phase = key.split(".")[0]
        rule = build({"phase": phase, "script": script, "settings": {}, "phase_data": {}}, key)
        if rule:
            out.append(rule)
    return out


@lru_cache
def faq() -> tuple[dict, ...]:
    with (RULES_FILE.parent / "faq.json").open(encoding="utf-8") as f:
        return tuple(json.load(f)["faq"])


def build(room: dict, key: str | None = None) -> dict | None:
    key = key or key_for(room)
    rule = all_rules().get(key) if key else None
    if not rule:
        return None
    phase = room["phase"]
    p = settings.game_params(room, phase) if phase in ("guess_who", "most_likely") else {}
    battle = settings.game_params(room, "gift_battle")
    awards = settings.game_params(room, "awards")
    ctx = {
        "seconds": p.get("seconds", ""),
        "rounds": p.get("rounds", ""),
        "card_window": battle.get("card_window_seconds", 15),
        "last_chance": battle.get("last_chance_seconds", 30),
        "vote_seconds": awards.get("vote_seconds", 15),
    }
    return {
        "key": key,
        "title": _fill(rule["title"], ctx),
        "steps": [_fill(s, ctx) for s in rule.get("steps", [])],
        "scoring": [_fill(s, ctx) for s in rule.get("scoring", [])],
        "example": _fill(rule.get("example", ""), ctx),
    }
