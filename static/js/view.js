// 各畫面共用的顯示：目前階段、進度、人數、名單、頭像。只用 textContent，不用 innerHTML。
(function () {
  "use strict";

  // 頭像 key → 暫時用的圖示（里程碑 6 視覺打磨時整組換成插畫）
  const AVATARS = {
    tree: "🎄", star: "⭐", bell: "🔔", gift: "🎁", snowman: "⛄", reindeer: "🦌",
    stocking: "🧦", candy: "🍬", snowflake: "❄️", mitten: "🧤", cocoa: "☕", cookie: "🍪",
  };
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

  function avatarIcon(key) { return AVATARS[key] || "🙂"; }

  function renderBasics(state) {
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
        li.textContent = avatarIcon(p.avatar) + " " + p.nickname + (p.ready ? " ✓" : "（入場中）");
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

  window.PartyView = {
    AVATARS: AVATARS, AVATAR_LABELS: AVATAR_LABELS, PEN_COLORS: PEN_COLORS,
    setText: setText, avatarIcon: avatarIcon, renderBasics: renderBasics, renderGiftTags: renderGiftTags,
  };
})();
