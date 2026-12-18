"""「現在要做什麼」提示條。

文字放在 content/instructions.json，依「階段.小步驟 → 階段 → _default」的順序找，
同一個時刻依身分給不同的話：大螢幕、主持人、輪到的人、還沒完成入場的人、其他玩家。
遊戲模組只要把 actor_player_id、gift_number、seconds 等寫進 phase_data，提示條就會自動帶出。
"""
import json
from functools import lru_cache
from pathlib import Path

from engine import playbook

TEMPLATE_FILE = Path(__file__).resolve().parent.parent / "content" / "instructions.json"


@lru_cache
def templates() -> dict:
    with TEMPLATE_FILE.open(encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if not k.startswith("_note")}


class _Fill(dict):
    def __missing__(self, key):  # 文字裡寫了不存在的代換：留空，不要讓畫面壞掉
        return ""


def _render(text: str, ctx: dict) -> str:
    try:
        return text.format_map(_Fill(ctx))
    except (ValueError, IndexError):  # 文字裡有不成對的大括號
        return text


def _lookup(phase: str, step: str | None, roles: list[str], ctx: dict) -> dict | None:
    """身分優先：先用最特定的身分（例如 author）在各層找，找不到才退到下一個身分。"""
    keys = ([f"{phase}.{step}"] if step else []) + [phase, "_default"]
    t = templates()
    for role in roles:
        for key in keys:
            entry = t.get(key)
            if entry and role in entry:
                item = entry[role]
                return {"title": _render(item.get("title", ""), ctx), "detail": _render(item.get("detail", ""), ctx)}
    return None


def _context(room: dict, players: list[dict]) -> dict:
    data = room.get("phase_data") or {}
    seq = playbook.phases(room["script"])
    idx = int(data.get("idx", 0))
    names = {p["id"]: p["nickname"] for p in players}
    return {
        "phase": playbook.PHASE_LABELS[room["phase"]],
        "next": playbook.PHASE_LABELS[seq[idx + 1]] if idx + 1 < len(seq) else "",
        "actor": names.get(data.get("actor_player_id"), ""),
        "gift": data.get("gift_number", ""),
        "seconds": data.get("seconds", ""),
        "ready": sum(1 for p in players if p.get("onboarded_at")),
        "total": len(players),
        "next_action": "",
    }


def player_roles(room: dict, player: dict) -> list[str]:
    data = room.get("phase_data") or {}
    roles = []
    if data.get("author_player_id") and data.get("author_player_id") == player["id"]:
        roles.append("author")
    if data.get("actor_player_id") and data.get("actor_player_id") == player["id"]:
        roles.append("actor")
    if not player.get("onboarded_at"):
        roles.append("onboarding")
    roles.append("player")
    return roles


def build(room: dict, players: list[dict], player: dict | None = None, extra: dict | None = None) -> dict:
    """回傳 {"screen": …, "host": …, "me": …}。screen、host 的文字是公開的；me 只有該玩家拿得到。

    extra：遊戲模組提供的代換值（題目、第幾題、答案⋯⋯），只有揭曉後才會含答案。
    """
    ctx = {**_context(room, players), **(extra or {})}
    step = (room.get("phase_data") or {}).get("step")
    phase = room["phase"]
    return {
        "screen": _lookup(phase, step, ["screen"], ctx),
        "host": _lookup(phase, step, ["host"], ctx),
        "host_say": _lookup(phase, step, ["say"], ctx),
        "me": _lookup(phase, step, player_roles(room, player), ctx) if player else None,
    }
