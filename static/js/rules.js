// 規則卡：編號步驟、計分方式、一個例子。大螢幕、主持人、玩家手機共用；手機另有隨時可開的「📖 規則」。
(function () {
  "use strict";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function render(container, rule) {
    container.replaceChildren();
    if (!rule) return;
    const card = el("article", "rules-card");
    card.append(el("h2", "rules-title", rule.title));
    const ol = el("ol", "rules-steps");
    rule.steps.forEach(function (s) { ol.append(el("li", null, s)); });
    card.append(ol);
    if (rule.scoring && rule.scoring.length) {
      const ul = el("ul", "rules-scoring");
      rule.scoring.forEach(function (s) { ul.append(el("li", null, s)); });
      card.append(ul);
    }
    if (rule.example) {
      const ex = el("p", "rules-example");
      ex.append(el("strong", null, "例子："), document.createTextNode(rule.example));
      card.append(ex);
    }
    container.append(card);
  }

  // 「📖 規則」按鈕＋彈出視窗（玩家、主持人用）。有規則時才出現。
  let current = null;
  function setupButton() {
    const btn = document.getElementById("rules-btn");
    const dialog = document.getElementById("rules-dialog");
    if (!btn || !dialog) return;
    btn.addEventListener("click", function () {
      render(dialog.querySelector(".rules-body"), current);
      if (dialog.showModal) dialog.showModal(); else dialog.setAttribute("open", "");
    });
    dialog.querySelector(".rules-close").addEventListener("click", function () {
      if (dialog.close) dialog.close(); else dialog.removeAttribute("open");
    });
  }
  function update(rule) {
    current = rule;
    const btn = document.getElementById("rules-btn");
    if (btn) btn.hidden = !rule;
  }

  document.addEventListener("DOMContentLoaded", setupButton);
  if (document.readyState !== "loading") setupButton();
  window.PartyRules = { render: render, update: update };
})();
