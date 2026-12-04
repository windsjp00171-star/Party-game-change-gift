// 頒獎畫面與全體簽名卡下載。只用 createElement / textContent。
(function () {
  "use strict";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  // 獎項卡：圖示、獎名、得主、說明
  function renderAward(container, award) {
    container.replaceChildren();
    if (!award) return;
    const card = el("div", "award-card");
    card.append(el("div", "award-icon", award.icon), el("p", "award-title", award.title));
    const winners = el("div", "award-winners");
    if (!award.winners.length) winners.append(el("span", "award-winner", "從缺"));
    award.winners.forEach(function (w) {
      winners.append(el("span", "award-winner", PartyView.avatarIcon(w.avatar) + " " + w.nickname));
    });
    card.append(winners, el("p", "award-detail", award.detail));
    container.appendChild(card);
  }

  // 全體簽名卡：組成圖片，顯示在 img 並提供下載
  let cache = null;
  async function makeCard(code) {
    if (cache) return cache;
    const r = await PR.request("GET", "/api/rooms/" + code + "/signatures");
    const date = new Date().toLocaleDateString("zh-TW");
    const canvas = Signature.composeCard(r.signatures, PartyView.PEN_COLORS, "Merry Christmas", date + " · 派對房 " + code);
    cache = { url: canvas.toDataURL("image/png"), name: "聖誕簽名卡-" + code + ".png" };
    return cache;
  }

  async function showCard(code, img, link) {
    try {
      const c = await makeCard(code);
      if (img) { img.src = c.url; img.hidden = false; }
      if (link) { link.href = c.url; link.download = c.name; link.hidden = false; }
    } catch (e) { /* 下次狀態更新再試 */ }
  }

  window.PartyAwards = { renderAward: renderAward, showCard: showCard };
})();
