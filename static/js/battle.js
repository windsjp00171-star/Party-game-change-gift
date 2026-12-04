// 交換禮物大戰的畫面：禮物牆、道具卡、選禮物、出卡。規則都在伺服器，這裡只顯示伺服器給的選項並送出。
// 只用 createElement / textContent。
(function () {
  "use strict";

  const CARD_NAME = { steal: "搶奪卡", shield: "保護卡", swap: "交換卡", push: "塞給你卡" };
  // 道具卡面：向量插畫（static/img/cards/*.svg，由 tools/draw_art.py 產生）
  function cardImg(kind, cls) {
    const img = document.createElement("img");
    img.className = "card-img" + (cls ? " " + cls : "");
    img.src = "/static/img/cards/" + kind + ".svg";
    img.alt = CARD_NAME[kind] || "";
    return img;
  }
  const CARD_HELP = {
    steal: "用你手上的禮物換走它",
    shield: "鎖住你手上的禮物",
    swap: "讓兩個人互換禮物",
    push: "把你的地獄禮物塞給別人",
  };

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function button(cls, text, onClick) {
    const b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }

  // ---------- 禮物牆（大螢幕、主持人） ----------
  function giftTag(g, current, compact) {
    const kindCls = g.kind ? " kind-" + g.kind : " kind-unknown";
    const tag = el("div", "wall-tag" + kindCls + (g.opened ? " opened" : "") + (g.locked ? " locked" : "") +
      (g.number === current ? " current" : "") + (compact ? " compact" : ""));
    tag.dataset.number = String(g.number);
    tag.append(el("span", "wall-number", String(g.number)));
    let who = "未拆";
    if (g.opened) who = g.holder || "—";
    else if (g.picked) who = "拆禮物中";
    tag.append(el("span", "wall-holder", who));
    if (g.shielded) tag.append(el("span", "wall-badge", "保護中"));
    else if (g.locked) tag.append(el("span", "wall-badge", "鎖定"));
    else if (g.times_stolen) tag.append(el("span", "wall-badge", "被搶 " + g.times_stolen + " 次"));
    return tag;
  }

  function renderWall(container, battle, compact) {
    container.replaceChildren();
    battle.gifts.forEach(function (g) { container.appendChild(giftTag(g, battle.gift_number, compact)); });
  }

  function renderCardCounts(container, battle) {
    container.replaceChildren();
    Object.keys(battle.card_counts).forEach(function (k) {
      if (!battle.card_counts[k]) return;
      const chip = el("span", "count-chip card-" + k);
      chip.append(cardImg(k, "mini"), document.createTextNode(" " + battle.card_labels[k] + " ×" + battle.card_counts[k]));
      container.appendChild(chip);
    });
  }

  function renderScreen(state, root) {
    const b = state.battle;
    const q = function (s) { return root.querySelector(s); };
    const meta = [];
    if (b.round_label && b.round_count > 1) meta.push(b.round_label);
    if (b.turn_no && b.step !== "last_chance" && b.step !== "done") meta.push("第 " + b.turn_no + " / " + b.turn_count + " 位");
    q(".battle-meta").textContent = meta.join(" · ");
    const next = (b.up_next || []).map(function (p) { return p.nickname; });
    q(".battle-next").textContent = next.length && b.step !== "last_chance" && b.step !== "done" ? "接下來：" + next.join("、") : "";
    renderWall(q(".wall"), b, false);
    renderCardCounts(q(".card-counts"), b);
  }

  // ---------- 主持人 ----------
  function renderHost(state, root, onPick, onUndo) {
    const b = state.battle;
    const q = function (s) { return root.querySelector(s); };
    renderWall(q(".wall"), b, true);
    const pickBox = q(".host-pick");
    pickBox.replaceChildren();
    pickBox.hidden = b.step !== "picking";
    if (b.step === "picking") {
      pickBox.append(el("p", "muted small", "代選（輪到的人手機不方便時）："));
      const grid = el("div", "number-grid");
      (b.pickable || []).forEach(function (n) {
        grid.appendChild(button("number-btn small", String(n), function () { onPick(n); }));
      });
      pickBox.appendChild(grid);
    }
    const undo = q(".host-undo");
    undo.hidden = state.phase !== "gift_battle";
    undo.disabled = !b.can_undo;
    undo.onclick = onUndo;
  }

  // ---------- 玩家手機 ----------
  function renderMine(root, me) {
    const gifts = root.querySelector(".my-gifts");
    gifts.replaceChildren();
    if (!me.gifts.length) gifts.append(el("p", "muted", "手上還沒有禮物"));
    me.gifts.forEach(function (g) {
      const tag = el("div", "gift-tag kind-" + g.kind + (g.locked ? " locked" : ""));
      tag.append(el("span", "gift-kind", g.locked ? "鎖定" : "手上"), el("span", "gift-number", String(g.number)));
      gifts.appendChild(tag);
    });
    const cards = root.querySelector(".my-cards");
    cards.replaceChildren();
    if (!me.cards.length) cards.append(el("p", "muted", "沒有道具卡了"));
    me.cards.forEach(function (c) {
      const card = el("div", "item-card card-" + c.kind);
      card.append(cardImg(c.kind, "item-icon"), el("span", "item-name", c.label), el("span", "item-help", CARD_HELP[c.kind]));
      cards.appendChild(card);
    });
  }

  // 出卡面板：依伺服器給的 options 產生選項。selection 依步驟保存，重畫時不會被清掉。
  let selection = {};
  let selectionKey = null;

  function renderPlayer(state, root, actions) {
    const b = state.battle;
    const me = state.me.battle;
    renderMine(root, me);
    if (selectionKey !== state.step_no) { selection = {}; selectionKey = state.step_no; }

    const pick = root.querySelector(".pick-panel");
    pick.replaceChildren();
    pick.hidden = !(me.is_actor && b.step === "picking");
    if (!pick.hidden) {
      pick.append(el("p", "g-big", "選一份禮物："));
      const grid = el("div", "number-grid");
      (me.pickable || []).forEach(function (n) {
        grid.appendChild(button("number-btn", String(n), function (ev) {
          ev.currentTarget.disabled = true;
          actions.pick(n);
        }));
      });
      pick.appendChild(grid);
    }

    const panel = root.querySelector(".card-panel");
    panel.replaceChildren();
    const opts = me.options || {};
    const kinds = Object.keys(opts);
    panel.hidden = !kinds.length;
    kinds.forEach(function (kind) { panel.appendChild(cardBlock(kind, opts[kind], actions.play)); });
    const nothing = root.querySelector(".card-none");
    nothing.hidden = !((b.step === "card_window" || b.step === "last_chance") && !kinds.length);
  }

  function choiceRow(label, items, key, multi, onChange) {
    const wrap = el("div", "choice-row");
    wrap.append(el("p", "muted small", label));
    const row = el("div", "number-grid");
    items.forEach(function (it) {
      const picked = multi ? (selection[key] || []).indexOf(it.value) >= 0 : selection[key] === it.value;
      const b = button("number-btn small" + (picked ? " picked" : ""), it.text, function () {
        if (multi) {
          const cur = (selection[key] || []).slice();
          const i = cur.indexOf(it.value);
          if (i >= 0) cur.splice(i, 1); else if (cur.length < 2) cur.push(it.value);
          selection[key] = cur;
        } else {
          selection[key] = it.value;
        }
        onChange();
      });
      row.appendChild(b);
    });
    wrap.appendChild(row);
    return wrap;
  }

  function cardBlock(kind, opt, play) {
    const box = el("div", "play-card card-" + kind);
    function redraw() { box.replaceWith(cardBlock(kind, opt, play)); }
    const title = el("p", "play-title");
    title.append(cardImg(kind, "mini"), document.createTextNode(" " + CARD_NAME[kind]));
    box.append(title);
    const body = { card: kind };
    let ready = true;
    let summary = "";

    if (kind === "steal") {
      if (opt.targets.length === 1) {
        body.target_number = opt.targets[0].number;
        summary = "搶 " + opt.targets[0].holder + " 的 " + opt.targets[0].number + " 號";
      } else {
        box.append(choiceRow("要搶哪一份？", opt.targets.map(function (t) {
          return { value: t.number, text: t.number + " 號（" + t.holder + "）" };
        }), "steal_target", false, redraw));
        body.target_number = selection.steal_target;
        ready = ready && selection.steal_target !== undefined;
      }
      if (opt.give.length > 1) {
        box.append(choiceRow("拿哪一份去換？", opt.give.map(function (n) { return { value: n, text: n + " 號" }; }), "steal_give", false, redraw));
        body.give_number = selection.steal_give;
        ready = ready && selection.steal_give !== undefined;
      } else {
        summary += (summary ? "，" : "") + "用你的 " + opt.give[0] + " 號換";
      }
    } else if (kind === "swap") {
      box.append(choiceRow("選兩份要互換的禮物（不同人）：", opt.gifts.map(function (g) {
        return { value: g.number, text: g.number + " 號（" + g.holder + "）" };
      }), "swap", true, redraw));
      body.gift_numbers = selection.swap || [];
      ready = body.gift_numbers.length === 2;
    } else if (kind === "shield") {
      summary = "鎖住 " + opt.gifts.join("、") + " 號";
    } else if (kind === "push") {
      box.append(choiceRow("塞給誰？", opt.targets.map(function (p) { return { value: p.id, text: p.nickname }; }), "push_target", false, redraw));
      body.target_player_id = selection.push_target;
      ready = selection.push_target !== undefined;
      if (opt.give.length > 1) {
        box.append(choiceRow("塞哪一份？", opt.give.map(function (n) { return { value: n, text: n + " 號" }; }), "push_give", false, redraw));
        body.give_number = selection.push_give;
        ready = ready && selection.push_give !== undefined;
      }
    }
    if (summary) box.append(el("p", "play-summary", summary));
    const go = button("btn big", "出" + CARD_NAME[kind] + "！", function () {
      go.disabled = true;
      play(body).catch(function () { go.disabled = false; });
    });
    go.disabled = !ready;
    box.appendChild(go);
    return box;
  }

  window.PartyBattle = { renderScreen: renderScreen, renderHost: renderHost, renderPlayer: renderPlayer, renderMine: renderMine, renderCardCounts: renderCardCounts };
})();
