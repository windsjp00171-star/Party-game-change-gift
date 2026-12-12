// 各畫面共用的顯示：目前階段、進度、人數、名單、頭像。只用 textContent，不用 innerHTML。
(function () {
  "use strict";

  // 頭像：向量插畫（static/img/avatars/*.svg，由 tools/draw_art.py 產生）。key 與 engine/avatars.py 一致。
  const AVATARS = ["tree", "star", "bell", "gift", "snowman", "reindeer", "stocking", "candy", "snowflake", "mitten", "cocoa", "cookie"];
  const AVATAR_LABELS = {
    tree: "聖誕樹", star: "星星", bell: "鈴鐺", gift: "禮物", snowman: "雪人", reindeer: "麋鹿",
    stocking: "聖誕襪", candy: "糖果", snowflake: "雪花", mitten: "手套", cocoa: "熱可可", cookie: "薑餅",
  };
  const PEN_COLORS = ["#D7263D", "#1B4332", "#2D5DA8", "#7A3E9D", "#B85C00", "#0F766E", "#C2185B"];
  const GIFT_KIND_LABEL = { normal: "禮物", heaven: "天堂禮物", hell: "地獄禮物" };

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  // 頭像圖片元素；cls 決定大小（見 theme.css 的 .avatar-img）
  function avatarImg(key, cls) {
    const img = document.createElement("img");
    img.className = "avatar-img" + (cls ? " " + cls : "");
    img.src = "/static/img/avatars/" + (AVATARS.indexOf(key) >= 0 ? key : "star") + ".svg";
    img.alt = AVATAR_LABELS[key] || "";
    img.decoding = "async";
    return img;
  }

  // 頭像＋文字（名單、得票、排行榜⋯⋯）
  function withAvatar(el, key, text) {
    el.replaceChildren(avatarImg(key), document.createTextNode(" " + text));
    return el;
  }

  // 燈串進度條：整晚每個階段一顆燈泡，玩到哪裡亮到哪裡
  function renderStageTrack(state) {
    const track = document.getElementById("stage-track");
    if (!track || !state.phases) return;
    track.replaceChildren();
    state.phases.forEach(function (ph, i) {
      const li = document.createElement("li");
      li.className = "stage-step" + (i < state.phase_index ? " done" : "") + (i === state.phase_index ? " current" : "");
      const bulb = document.createElement("span");
      bulb.className = "stage-bulb b" + (i % 4);
      const label = document.createElement("span");
      label.className = "stage-label";
      label.textContent = ph.short;
      li.append(bulb, label);
      if (i === state.phase_index) li.setAttribute("aria-current", "step");
      track.appendChild(li);
    });
  }

  // 入場等待畫面：已入場朋友的頭像
  function renderFriends(state) {
    const box = document.getElementById("friends");
    if (!box) return;
    box.replaceChildren();
    state.players.filter(function (p) { return p.ready; }).forEach(function (p) {
      const f = document.createElement("span");
      f.className = "friend";
      const name = document.createElement("span");
      name.textContent = p.nickname;
      f.append(avatarImg(p.avatar), name);
      box.appendChild(f);
    });
  }

  // 狀態列：輪到你（act）／等待中（wait）／完成（done），等待時列出還沒完成的人
  const STATUS_ICON = { act: "👉", wait: "⏳", done: "✅" };
  function renderStatus(el, status) {
    if (!el) return;
    el.hidden = !status;
    if (!status) return;
    const key = status.kind + "|" + status.text + "|" + JSON.stringify(status.progress || null) + "|" +
      (status.waiting_for || []).map(function (p) { return p.id; }).join(",");
    if (el.dataset.key === key) return;
    const fresh = el.dataset.kind !== status.kind;
    el.dataset.key = key;
    el.dataset.kind = status.kind;
    el.replaceChildren();
    const icon = document.createElement("span");
    icon.className = "status-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = STATUS_ICON[status.kind] || "";
    const body = document.createElement("div");
    body.className = "status-body";
    const text = document.createElement("p");
    text.className = "status-text";
    text.textContent = status.text;
    body.appendChild(text);
    const who = status.waiting_for || [];
    let faces = null;
    if (who.length) {
      faces = document.createElement("span");
      faces.className = "status-faces";
      who.forEach(function (p) {
        const img = avatarImg(p.avatar, "tiny");
        img.alt = p.nickname;
        img.title = p.nickname;
        faces.appendChild(img);
      });
    }
    if (faces && !status.progress) {
      // 只等某一位（例如輪到誰選禮物）：頭像放在文字前面同一行
      const line = document.createElement("div");
      line.className = "status-line";
      body.replaceChildren(line);
      line.append(faces, text);
    } else if (status.progress) {
      const meta = document.createElement("div");
      meta.className = "status-meta";
      if (faces) meta.appendChild(faces);
      if (status.progress.total) {
        const bar = document.createElement("span");
        bar.className = "status-progress";
        const fill = document.createElement("span");
        fill.style.width = Math.round(100 * status.progress.done / status.progress.total) + "%";
        bar.appendChild(fill);
        const n = document.createElement("span");
        n.className = "status-count";
        n.textContent = status.progress.done + " / " + status.progress.total;
        meta.append(bar, n);
      }
      body.appendChild(meta);
    }
    el.append(icon, body);
    if (fresh && window.FX && FX.pop) FX.pop(el);
  }

  function renderBasics(state) {
    renderStageTrack(state);
    renderFriends(state);
    setText("phase", state.phase_label);
    setText(
      "phase-progress",
      "第 " + (state.phase_index + 1) + " / " + state.phase_count + " 階段" +
        (state.next_phase_label ? "，下一個：" + state.next_phase_label : "")
    );
    setText("count", String(state.player_count));
    setText("ready-count", String(state.ready_count));
    setText("gift-mode", state.gift_mode_label);
    const list = document.getElementById("players");
    if (list) {
      list.replaceChildren();
      state.players.forEach(function (p) {
        const li = document.createElement("li");
        withAvatar(li, p.avatar, p.nickname + (p.ready ? " ✓" : "（入場中）"));
        if (!p.ready) li.classList.add("pending");
        list.appendChild(li);
      });
    }
  }

  // 禮物號碼吊牌（手機用）
  function renderGiftTags(container, gifts) {
    container.replaceChildren();
    gifts.forEach(function (g) {
      const tag = document.createElement("div");
      tag.className = "gift-tag kind-" + g.kind;
      const label = document.createElement("span");
      label.className = "gift-kind";
      label.textContent = GIFT_KIND_LABEL[g.kind] || "禮物";
      const num = document.createElement("span");
      num.className = "gift-number";
      num.textContent = g.number;
      tag.append(label, num);
      container.appendChild(tag);
    });
  }

  // ---------- 「現在要做什麼」提示條與倒數 ----------
  // 倒數用伺服器時間校正：每次拿到 state 就記下「伺服器時間 − 本機時間」的差。
  let clockOffset = 0;
  let deadlineMs = null;
  let ticker = null;

  function tick() {
    const el = document.getElementById("countdown");
    if (!el) return;
    if (deadlineMs === null) { el.hidden = true; return; }
    const left = Math.max(0, Math.ceil((deadlineMs - (Date.now() + clockOffset)) / 1000));
    el.hidden = false;
    el.textContent = String(left);
    el.classList.toggle("urgent", left <= 5);
  }

  function renderInstruction(instr, state) {
    const box = document.getElementById("instruction");
    if (!box) return;
    box.hidden = !instr;
    if (instr) {
      setText("instr-title", instr.title);
      setText("instr-detail", instr.detail);
    }
    if (state.server_time) clockOffset = Date.parse(state.server_time) - Date.now();
    deadlineMs = state.deadline ? Date.parse(state.deadline) : null;
    if (!ticker) ticker = window.setInterval(tick, 250);
    tick();
  }

  window.PartyView = {
    renderInstruction: renderInstruction,
    AVATARS: AVATARS, AVATAR_LABELS: AVATAR_LABELS, PEN_COLORS: PEN_COLORS,
    setText: setText, avatarImg: avatarImg, renderStatus: renderStatus, withAvatar: withAvatar, renderBasics: renderBasics, renderGiftTags: renderGiftTags,
  };
})();
