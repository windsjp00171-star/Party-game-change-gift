// 三種畫面共用的顯示：目前階段、進度、人數、名單。只用 textContent，不用 innerHTML。
(function () {
  "use strict";

  function setText(id, text) {
    const el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function renderBasics(state) {
    setText("phase", state.phase_label);
    setText(
      "phase-progress",
      "第 " + (state.phase_index + 1) + " / " + state.phase_count + " 階段" +
        (state.next_phase_label ? "，下一個：" + state.next_phase_label : "")
    );
    setText("count", String(state.player_count));
    const list = document.getElementById("players");
    if (list) {
      list.replaceChildren();
      state.players.forEach(function (p) {
        const li = document.createElement("li");
        li.textContent = p.nickname;
        list.appendChild(li);
      });
    }
  }

  window.PartyView = { setText: setText, renderBasics: renderBasics };
})();
