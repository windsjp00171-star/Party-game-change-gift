"""每個人畫面最上方的狀態列：現在輪到我做什麼，或我在等誰、等什麼。

kind：
  act   輪到你（要動手）
  wait  等待中（等別人或主持人）
  done  完成（派對結束）
progress：{"done": n, "total": n}（等大家作答、投票、入場時）
waiting_for：還沒完成的人（id、暱稱、頭像），最多列 6 位

全部由伺服器依目前的階段算好；手機只負責顯示。
"""


def _people(players: list[dict], ids) -> list[dict]:
    by_id = {p["id"]: p for p in players}
    return [
        {"id": i, "nickname": by_id[i]["nickname"], "avatar": by_id[i].get("avatar")}
        for i in ids if i in by_id
    ][:6]


def _status(kind: str, text: str, progress=None, waiting_for=None) -> dict:
    out = {"kind": kind, "text": text}
    if progress is not None:
        out["progress"] = progress
    if waiting_for:
        out["waiting_for"] = waiting_for
    return out


def player_status(room: dict, players: list[dict], player: dict, game: dict | None, me_game: dict | None,
                  battle: dict | None, me_battle: dict | None, awards: dict | None, me_awards: dict | None) -> dict:
    phase = room["phase"]
    data = room.get("phase_data") or {}
    step = data.get("step")
    names = {p["id"]: p["nickname"] for p in players}
    ready = [p for p in players if p.get("onboarded_at")]
    pid = player["id"]

    if not player.get("onboarded_at"):
        return _status("act", "完成入場：選頭像、簽名、回答 3 題")

    if phase == "lobby":
        pending = [p["id"] for p in players if not p.get("onboarded_at")]
        text = "等大家入場，主持人準備好就開始"
        if pending:
            text = f"等大家入場（還有 {len(pending)} 人在填）"
        return _status("wait", text, {"done": len(ready), "total": len(players)}, _people(players, pending))

    if step == "rules":
        return _status("wait", "等主持人說明規則")

    # ---------- 猜猜這是誰、誰最可能 ----------
    if game:
        if step == "asking":
            if me_game and me_game.get("is_author"):
                return _status("wait", "這題是你的，看大家猜就好")
            if me_game and me_game.get("can_answer"):
                return _status("act", "輪到你！選一個人，按「送出」")
            answered = set(game.get("answered_ids") or [])
            pending = [p["id"] for p in game.get("options", []) if p["id"] not in answered and p["id"] != pid]
            text = f"你已作答，還在等 {len(pending)} 人" if pending else "大家都答完了，等揭曉"
            return _status("wait", text, {"done": game.get("answered", 0), "total": game.get("total", 0)},
                           _people(players, pending))
        if step == "revealing":
            last = (data.get("prompt_no") or 0) >= (data.get("prompt_count") or 0)
            return _status("wait", "等主持人看排行榜" if last else "等主持人按「下一題」")
        return _status("wait", "等主持人跳過這個遊戲")

    if phase == "leaderboard":
        return _status("wait", "等主持人開始下一個遊戲")

    # ---------- 發卡、交換禮物 ----------
    if phase == "deal_cards":
        return _status("wait", "看看你拿到的卡，等主持人開始交換")
    if battle and phase == "gift_battle":
        actor = data.get("actor_player_id")
        actor_name = names.get(actor, "")
        is_actor = actor == pid
        number = data.get("gift_number")
        if step == "picking":
            if is_actor:
                return _status("act", "輪到你！選一份禮物號碼")
            return _status("wait", f"等 {actor_name} 選禮物", waiting_for=_people(players, [actor]))
        if step == "opening":
            if is_actor:
                return _status("act", f"去拿 {number} 號，當眾拆開！")
            return _status("wait", f"等 {actor_name} 拆開 {number} 號", waiting_for=_people(players, [actor]))
        if step in ("card_window", "last_chance"):
            if me_battle and me_battle.get("options"):
                return _status("act", "出卡時間！要不要出卡？最快的那張生效")
            return _status("wait", "出卡時間，看看誰會出手⋯")
        if step == "resolving":
            touched = set((battle.get("result") or {}).get("numbers") or [])
            mine = {g["number"] for g in (me_battle or {}).get("gifts", [])}
            if touched & mine:
                return _status("act", "你的禮物有變動！照大螢幕交換實體禮物")
            return _status("wait", "大家照螢幕交換禮物，等主持人按「下一位」")
        if step == "done":
            return _status("wait", "交換結束，等主持人開始頒獎")
        return _status("wait", "等主持人繼續")

    # ---------- 頒獎 ----------
    if awards:
        if step == "voting":
            if me_awards and not me_awards.get("voted"):
                return _status("act", "投票！哪一份禮物最棒？")
            return _status("wait", "你已投票，等大家投完",
                           {"done": awards.get("answered", 0), "total": awards.get("total", 0)})
        if step == "card":
            return _status("done", "謝謝你來！可以下載全體簽名卡留念")
        if me_awards and me_awards.get("won"):
            return _status("done", "你得獎了！🏆")
        return _status("wait", "等主持人頒下一個獎")

    if phase == "ended":
        return _status("done", "派對結束，謝謝你來！")
    return _status("wait", "等主持人繼續")


def host_status(room: dict, players: list[dict], host_action: str | None, ready: bool,
                game: dict | None, awards: dict | None) -> dict:
    """主持人：該按按鈕時是「輪到你」，否則說明在等誰。"""
    data = room.get("phase_data") or {}
    step = data.get("step")
    if room["phase"] == "ended" or not host_action:
        return _status("done", "派對結束，辛苦了！")
    if game and step == "asking":
        return _status("wait", "等大家作答（也可以提前結束）",
                       {"done": game.get("answered", 0), "total": game.get("total", 0)})
    if awards and step == "voting":
        return _status("wait", "等大家投票（也可以提前結束）",
                       {"done": awards.get("answered", 0), "total": awards.get("total", 0)})
    if room["phase"] == "gift_battle" and step in ("card_window", "last_chance"):
        return _status("wait", "出卡時間，等倒數結束（也可以提前結束）")
    if not ready:
        names = {p["id"]: p["nickname"] for p in players}
        actor = data.get("actor_player_id")
        return _status("wait", host_action.rstrip("⋯"), waiting_for=_people(players, [actor]) if actor in names else None)
    if room["phase"] == "lobby":
        pending = [p["id"] for p in players if not p.get("onboarded_at")]
        done = len(players) - len(pending)
        if pending:
            return _status("wait", f"等大家入場（還有 {len(pending)} 人在填），到齊就按「{host_action}」",
                           {"done": done, "total": len(players)}, _people(players, pending))
    return _status("act", f"輪到你：按「{host_action}」")
