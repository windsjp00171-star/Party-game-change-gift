(function () {
  "use strict";
  const code = PR.pageCode();
  const hostKey = PR.keys.host(code);
  const token = PR.takeTokenFromHash(hostKey) || PR.storage.get(hostKey);

  if (!token) {
    document.getElementById("no-host").hidden = false;
    return;
  }
  document.getElementById("host-ui").hidden = false;

  const advanceBtn = document.getElementById("advance");
  const extendBtn = document.getElementById("extend");
  const hostGame = document.getElementById("host-game");
  const msg = document.getElementById("msg");
  let current = null;
  let busy = false;
  let sync = null;
  let progressTimer = null;

  function renderButtons() {
    if (!current) return;
    advanceBtn.disabled = busy || !current.host_action;
    advanceBtn.textContent = current.host_action || "派對已結束";
    extendBtn.hidden = !current.deadline;
    extendBtn.disabled = busy;
  }

  function renderHostGame(state) {
    const game = state.game;
    hostGame.hidden = !game || !game.prompt;
    if (hostGame.hidden) return;
    const prompt = game.prompt;
    let text = (game.module === "guess_who" ? "「" + prompt.text + "」" : prompt.text);
    if (game.step === "revealing" && game.reveal.answer_id) {
      text += " → " + PartyGame.nameOf(state, game.reveal.answer_id);
    }
    PartyView.setText("host-prompt", text);
    if (game.step === "asking") {
      PartyView.setText("host-progress", "已作答 " + game.answered + " / " + game.total);
    } else {
      PartyView.setText("host-progress", "");
    }
  }

  function onState(state) {
    current = state;
    PartyView.renderBasics(state);
    PartyView.renderInstruction(state.instructions.host, state);
    renderHostGame(state);
    renderButtons();
    const asking = !!(state.game && state.game.step === "asking");
    if (asking && !progressTimer) progressTimer = window.setInterval(fetchProgress, 3000);
    if (!asking && progressTimer) { window.clearInterval(progressTimer); progressTimer = null; }
  }

  async function fetchProgress() {
    if (!current || !current.game || current.game.step !== "asking") return;
    try {
      const p = await PR.request("GET", "/api/rooms/" + code + "/progress");
      if (p.step_no !== current.step_no) { sync.refresh(); return; }
      PartyView.setText("host-progress", "已作答 " + p.answered + " / " + p.total);
    } catch (e) { /* 下次再試 */ }
  }

  async function hostPost(path, okMessage) {
    if (!current || busy) return;
    busy = true;
    renderButtons();
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/" + path, {
        headers: { "X-Host-Token": token },
        body: { expected_step: current.step_no },
      });
      const done = path === "advance" ? r.advanced : r.extended;
      if (!done) msg.textContent = okMessage;
      busy = false;
      sync.accept(r.state);
    } catch (e) {
      msg.textContent = e.message;
      busy = false;
      renderButtons();
    }
  }

  sync = startSync(code, { onState: onState, onProgress: fetchProgress });
  advanceBtn.addEventListener("click", function () { hostPost("advance", "已經有人推進過了，畫面已更新"); });
  extendBtn.addEventListener("click", function () { hostPost("extend", "這一步已經結束了，畫面已更新"); });
})();
