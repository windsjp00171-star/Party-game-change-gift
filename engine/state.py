"""組出 GET /api/rooms/<code>/state 的內容。

只放公開資訊；屬於某位玩家自己的資訊（入場進度、要回答的題目、禮物號碼、自己選了誰）放在 me 底下，
只有帶著該玩家 token 的請求才拿得到。匿名答案的作者、誰選了誰，在揭曉前永遠不放進來。
"""
from datetime import datetime, timezone

from engine import flow, games, instructions, lobby, playbook, rooms, rules, settings, status
from engine.games import awards, gift_battle


def leaderboard(players: list[dict]) -> list[dict]:
    """完成入場的玩家依分數排名；同分同名次。"""
    ranked = sorted(
        (p for p in players if p.get("onboarded_at")),
        key=lambda p: (-(p.get("score") or 0), p.get("created_at") or ""),
    )
    out, last_score, last_rank = [], None, 0
    for i, p in enumerate(ranked, start=1):
        score = p.get("score") or 0
        rank = last_rank if score == last_score else i
        out.append({"id": p["id"], "nickname": p["nickname"], "avatar": p.get("avatar"), "score": score, "rank": rank})
        last_score, last_rank = score, rank
    return out


def build_state(room: dict, player: dict | None = None) -> dict:
    seq = playbook.phases(room["script"])
    data = room.get("phase_data") or {}
    idx = int(data.get("idx", 0))
    players = rooms.list_players(room)
    next_phase = seq[idx + 1] if idx + 1 < len(seq) else None
    mode = lobby.gift_mode(room)
    host_action, host_ready = flow.host_action(room, players)
    game, me_game, game_ctx = games.view(room, players, player)
    battle, me_battle, battle_ctx = gift_battle.view(room, players, player)
    award_view, me_awards, awards_ctx = awards.view(room, players, player)
    rule = rules.build(room)
    instr = instructions.build(
        room, players, player,
        {**game_ctx, **battle_ctx, **awards_ctx, "next_action": host_action or "",
         "rules_title": rule["title"] if rule else ""},
    )
    board = leaderboard(players)
    me = None
    if player:
        me = _me(room, player, instr["me"], me_game, board, me_battle, me_awards)
        me["status"] = status.player_status(room, players, player, game, me_game,
                                            battle, me_battle, award_view, me_awards)
    return {
        "code": room["code"],
        "version": room["version"],
        "step_no": rooms.step_no(room),
        "phase": room["phase"],
        "phase_label": playbook.PHASE_LABELS[room["phase"]],
        "phase_index": idx,
        "phase_count": len(seq),
        "phases": [{"key": k, "short": playbook.PHASE_SHORT[k]} for k in seq],
        "next_phase_label": playbook.PHASE_LABELS[next_phase] if next_phase else None,
        "host_action": host_action,
        "host_action_ready": host_ready,
        "step": data.get("step"),
        "deadline": data.get("deadline"),
        "server_time": datetime.now(timezone.utc).isoformat(),
        "gift_mode": mode,
        "muted": settings.muted(room),
        "gift_mode_label": lobby.GIFT_MODE_LABELS[mode],
        "players": [
            {"id": p["id"], "nickname": p["nickname"], "avatar": p.get("avatar"), "ready": bool(p.get("onboarded_at"))}
            for p in players
        ],
        "player_count": len(players),
        "ready_count": sum(1 for p in players if p.get("onboarded_at")),
        "leaderboard": board,
        "rules": rule,
        "game": game,
        "battle": battle,
        "awards": award_view,
        "instructions": {"screen": instr["screen"], "host": instr["host"], "host_say": instr["host_say"]},
        "phase_intro": playbook.intro(room["script"], room["phase"]),
        "host_status": status.host_status(room, players, host_action, host_ready, game, award_view),
        "me": me,
    }


def _me(room: dict, player: dict, instruction: dict | None, me_game: dict | None, board: list[dict],
        me_battle: dict | None = None, me_awards: dict | None = None) -> dict:
    step = lobby.onboarding_step(player)
    mine = next((b for b in board if b["id"] == player["id"]), None)
    me = {
        "id": player["id"],
        "nickname": player["nickname"],
        "avatar": player.get("avatar"),
        "onboarding_step": step,
        "instruction": instruction,
        "gifts": lobby.player_gifts(player) if step == "done" else [],
        "score": mine["score"] if mine else 0,
        "rank": mine["rank"] if mine else None,
        "game": me_game,
        "battle": me_battle,
        "awards": me_awards,
    }
    if step == "answers":
        me["questions"] = [{"key": q["key"], "text": q["text"]} for q in lobby.questions_for(room, player)]
    return me
