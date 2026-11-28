"""組出 GET /api/rooms/<code>/state 的內容。

只放公開資訊；屬於某位玩家自己的資訊（入場進度、要回答的題目、禮物號碼）放在 me 底下，
只有帶著該玩家 token 的請求才拿得到。匿名答案永遠不放進來。
"""
from datetime import datetime, timezone

from engine import instructions, lobby, playbook, rooms


def build_state(room: dict, player: dict | None = None) -> dict:
    seq = playbook.phases(room["script"])
    data = room.get("phase_data") or {}
    idx = int(data.get("idx", 0))
    players = rooms.list_players(room)
    next_phase = seq[idx + 1] if idx + 1 < len(seq) else None
    mode = lobby.gift_mode(room)
    instr = instructions.build(room, players, player)
    return {
        "code": room["code"],
        "version": room["version"],
        "phase": room["phase"],
        "phase_label": playbook.PHASE_LABELS[room["phase"]],
        "phase_index": idx,
        "phase_count": len(seq),
        "next_phase_label": playbook.PHASE_LABELS[next_phase] if next_phase else None,
        "step": data.get("step"),
        "deadline": data.get("deadline"),
        "server_time": datetime.now(timezone.utc).isoformat(),
        "gift_mode": mode,
        "gift_mode_label": lobby.GIFT_MODE_LABELS[mode],
        "players": [
            {"id": p["id"], "nickname": p["nickname"], "avatar": p.get("avatar"), "ready": bool(p.get("onboarded_at"))}
            for p in players
        ],
        "player_count": len(players),
        "ready_count": sum(1 for p in players if p.get("onboarded_at")),
        "instructions": {"screen": instr["screen"], "host": instr["host"]},
        "me": _me(player, instr["me"]) if player else None,
    }


def _me(player: dict, instruction: dict | None) -> dict:
    step = lobby.onboarding_step(player)
    me = {
        "id": player["id"],
        "nickname": player["nickname"],
        "avatar": player.get("avatar"),
        "onboarding_step": step,
        "instruction": instruction,
        "gifts": lobby.player_gifts(player) if step == "done" else [],
    }
    if step == "answers":
        me["questions"] = [{"key": q["key"], "text": q["text"]} for q in lobby.questions_for(player)]
    return me
