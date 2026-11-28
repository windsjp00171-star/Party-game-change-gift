// 破冰遊戲（猜猜這是誰、誰最可能）與排行榜的畫面。所有判定都在伺服器，這裡只負責顯示與送出選擇。
// 只用 createElement / textContent，不用 innerHTML。
(function () {
  "use strict";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function nameOf(state, id) {
    const p = state.players.find(function (x) { return x.id === id; });
    return p ? p.nickname : "";
  }

  function avatarOf(state, id) {
    const p = state.players.find(function (x) { return x.id === id; });
    return PartyView.avatarIcon(p ? p.avatar : null);
  }

  function renderPrompt(game, contextEl, textEl) {
    const prompt = game.prompt || {};
    contextEl.textContent = game.module === "guess_who" && prompt.context ? "原題：" + prompt.context : "";
    contextEl.hidden = !contextEl.textContent;
    textEl.textContent = game.module === "guess_who" && prompt.text ? "「" + prompt.text + "」" : (prompt.text || "");
  }

  // ---------- 大螢幕 ----------
  // 作答中：大家的頭像，已作答的亮起來。揭曉：得票長條，答案／得主高亮。
  function renderScreen(state, root) {
    const game = state.game;
    const q = function (sel) { return root.querySelector(sel); };
    renderPrompt(game, q(".g-context"), q(".g-text"));
    const avatars = q(".g-avatars");
    const bars = q(".g-bars");
    avatars.replaceChildren();
    bars.replaceChildren();
    avatars.hidden = game.step !== "asking";
    bars.hidden = game.step !== "revealing";
    q(".g-empty").hidden = game.step !== "empty";

    if (game.step === "asking") {
      const lit = new Set(game.answered_ids || []);
      game.options.forEach(function (o) {
        const chip = el("div", "g-avatar" + (lit.has(o.id) ? " lit" : ""));
        chip.dataset.id = o.id;
        chip.append(el("span", "g-icon", PartyView.avatarIcon(o.avatar)), el("span", "g-name", o.nickname));
        avatars.appendChild(chip);
      });
    }
    if (game.step === "revealing") {
      const r = game.reveal;
      const highlight = new Set(r.winner_ids || (r.answer_id ? [r.answer_id] : []));
      const max = Math.max(1, ...Object.values(r.counts));
      const rows = game.options
        .map(function (o) { return { o: o, n: r.counts[o.id] || 0 }; })
        .sort(function (a, b) { return b.n - a.n || (highlight.has(b.o.id) - highlight.has(a.o.id)); });
      rows.forEach(function (row, i) {
        if (row.n === 0 && !highlight.has(row.o.id)) return;
        const line = el("div", "g-bar-row" + (highlight.has(row.o.id) ? " win" : ""));
        line.style.setProperty("--delay", i * 0.12 + "s");
        const label = el("span", "g-bar-label", PartyView.avatarIcon(row.o.avatar) + " " + row.o.nickname);
        const track = el("span", "g-bar-track");
        const fill = el("span", "g-bar-fill");
        fill.style.setProperty("--w", (row.n / max) * 100 + "%");
        track.appendChild(fill);
        line.append(label, track, el("span", "g-bar-count", row.n + " 票"));
        bars.appendChild(line);
      });
      if (!bars.childElementCount) bars.appendChild(el("p", "muted", "這題沒有人作答"));
    }
  }

  // 只更新「誰已作答」，不重畫整個畫面（收到 progress 時用）
  function applyProgress(root, progress) {
    const lit = new Set(progress.answered_ids);
    root.querySelectorAll(".g-avatar").forEach(function (chip) {
      chip.classList.toggle("lit", lit.has(chip.dataset.id));
    });
  }

  // ---------- 玩家手機 ----------
  // onSubmit(choiceId) 回傳 Promise；送出前先選、再按確認，避免手滑。
  function renderPlayer(state, root, onSubmit) {
    const game = state.game;
    const me = state.me.game || {};
    const q = function (sel) { return root.querySelector(sel); };
    renderPrompt(game, q(".g-context"), q(".g-text"));
    q(".g-prompt").hidden = !(game.step === "asking" || game.step === "revealing");
    const grid = q(".g-choices");
    const submit = q(".g-submit");
    const status = q(".g-status");
    const key = state.step_no;

    // 同一題重畫時保留還沒送出的選擇
    if (root.dataset.key !== String(key)) {
      root.dataset.key = String(key);
      root.dataset.picked = "";
    }
    grid.replaceChildren();
    grid.hidden = !me.can_answer;
    submit.hidden = !me.can_answer;
    status.replaceChildren();

    if (me.can_answer) {
      (me.choices || []).forEach(function (o) {
        const b = el("button", "g-choice" + (root.dataset.picked === o.id ? " picked" : ""));
        b.type = "button";
        b.append(el("span", "g-icon", PartyView.avatarIcon(o.avatar)), el("span", "g-name", o.nickname));
        b.addEventListener("click", function () {
          root.dataset.picked = o.id;
          grid.querySelectorAll(".g-choice").forEach(function (x) { x.classList.remove("picked"); });
          b.classList.add("picked");
          submit.disabled = false;
        });
        grid.appendChild(b);
      });
      submit.disabled = !root.dataset.picked;
      submit.onclick = function () {
        if (!root.dataset.picked) return;
        submit.disabled = true;
        onSubmit(root.dataset.picked).catch(function () { submit.disabled = false; });
      };
      return;
    }

    if (game.step === "asking") {
      if (me.is_author) status.append(el("p", "g-big", "這題是你的，保持撲克臉！"));
      else if (me.my_choice) status.append(el("p", "g-big", "你選了 " + nameOf(state, me.my_choice)), el("p", "muted", "等揭曉⋯"));
    }
    if (game.step === "revealing") {
      const r = game.reveal;
      let line;
      if (me.is_author) {
        const fooled = me.fooled || 0;
        line = fooled > 0 ? "你騙過了 " + fooled + " 個人！" : "沒騙到任何人⋯";
      } else if (!me.my_choice) {
        line = "這題你沒作答";
      } else if (me.correct) {
        line = game.module === "guess_who" ? "猜中了！" : "投中了！";
      } else {
        line = game.module === "guess_who"
          ? "沒猜中，是 " + nameOf(state, r.answer_id)
          : "沒投中，得主是 " + (r.winner_ids || []).map(function (id) { return nameOf(state, id); }).join("、");
      }
      status.append(el("p", "g-big", line));
      if (me.delta) status.append(el("p", "g-delta", "+" + me.delta));
    }
  }

  // ---------- 排行榜 ----------
  function renderBoard(list, board, limit) {
    list.replaceChildren();
    board.slice(0, limit).forEach(function (row, i) {
      const li = el("li", "board-row" + (row.rank === 1 ? " first" : ""));
      li.style.setProperty("--delay", (limit - i) * 0.1 + "s");
      li.append(
        el("span", "board-rank", String(row.rank)),
        el("span", "board-name", PartyView.avatarIcon(row.avatar) + " " + row.nickname),
        el("span", "board-score", String(row.score))
      );
      list.appendChild(li);
    });
  }

  window.PartyGame = {
    renderScreen: renderScreen, applyProgress: applyProgress, renderPlayer: renderPlayer, renderBoard: renderBoard,
    nameOf: nameOf, avatarOf: avatarOf,
  };
})();
