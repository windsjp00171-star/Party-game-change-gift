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
    advanceBtn.disabled = busy || !current.host_action || !current.host_action_ready;
    advanceBtn.textContent = current.host_action || "派對已結束";
    // 派對結束：收起主按鈕，改給「回首頁」
    advanceBtn.hidden = !current.host_action;
    document.getElementById("go-home").hidden = !!current.host_action;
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
    const say = state.instructions.host_say;
    document.getElementById("host-say").hidden = !say || !say.detail;
    PartyView.setText("host-say-text", say ? say.detail : "");
    PartyView.renderStatus(document.getElementById("my-status"), state.host_status);
    renderHostGame(state);
    // 規則說明時，主持人手機上有同一份規則可以照著念
    PartyRules.update(state.rules);
    const hostRules = document.getElementById("host-rules");
    hostRules.hidden = state.step !== "rules";
    if (!hostRules.hidden) PartyRules.render(hostRules, state.rules);
    const hostBattle = document.getElementById("host-battle");
    hostBattle.hidden = !state.battle;
    if (state.battle) {
      PartyBattle.renderHost(state, hostBattle,
        function (n) { hostPost("gift/host-pick", "畫面已更新", { number: n }); },
        function () {
          if (window.confirm("確定要撤回上一步嗎？")) hostPost("gift/undo", "畫面已更新");
        });
    }
    const hostAwards = document.getElementById("host-awards");
    const a = state.awards;
    hostAwards.hidden = !a && state.phase !== "ended";
    if (!hostAwards.hidden) {
      const final = state.phase === "ended" || (a && a.step === "card");
      PartyView.setText("host-award-text", a && a.award ? a.award.icon + " " + a.award.title + "：" +
        (a.award.winners.map(function (w) { return w.nickname; }).join("、") || "從缺") : "");
      PartyView.setText("host-vote-progress", a && a.step === "voting" ? "已投票 " + a.answered + " / " + a.total : "");
      if (final) PartyAwards.showCard(code, null, document.getElementById("host-card-link"));
    }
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
      if (current.host_status && current.host_status.progress) {
        current.host_status = Object.assign({}, current.host_status, { progress: { done: p.answered, total: p.total } });
        PartyView.renderStatus(document.getElementById("my-status"), current.host_status);
      }
    } catch (e) { /* 下次再試 */ }
  }

  async function hostPost(path, okMessage, extra) {
    if (!current || busy) return;
    busy = true;
    renderButtons();
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/" + path, {
        headers: { "X-Host-Token": token },
        body: Object.assign({ expected_step: current.step_no }, extra || {}),
      });
      const done = path === "advance" ? r.advanced : path === "extend" ? r.extended : r.done;
      if (!done) msg.textContent = okMessage;
      busy = false;
      sync.accept(r.state);
    } catch (e) {
      msg.textContent = e.message;
      busy = false;
      renderButtons();
    }
  }

  // 大螢幕一鍵靜音（存在房間設定，大螢幕跟著狀態切換）
  const muteBtn = document.getElementById("mute");
  function renderMute() {
    if (!current) return;
    muteBtn.textContent = current.muted ? "🔇 音效關" : "🔊 音效開";
    muteBtn.setAttribute("aria-pressed", current.muted ? "true" : "false");
  }
  muteBtn.addEventListener("click", async function () {
    if (!current) return;
    muteBtn.disabled = true;
    try {
      await PR.request("POST", "/api/rooms/" + code + "/settings", { headers: { "X-Host-Token": token }, body: { muted: !current.muted } });
      sync.refresh();
    } catch (e) {
      msg.textContent = e.message;
    } finally {
      muteBtn.disabled = false;
    }
  });

  // 亮色模式：場地很亮時控制台切成奶油白底（只影響這支手機，記在 localStorage）
  const themeKey = "partyroom:theme";
  const themeBtn = document.getElementById("theme");
  function applyTheme(light) {
    document.body.classList.toggle("light", light);
    themeBtn.textContent = light ? "🌙 深色" : "☀️ 亮色";
  }
  applyTheme(PR.storage.get(themeKey) === "light");
  themeBtn.addEventListener("click", function () {
    const light = !document.body.classList.contains("light");
    PR.storage.set(themeKey, light ? "light" : "dark");
    applyTheme(light);
  });

  sync = startSync(code, { onState: function (st) { onState(st); renderMute(); }, onProgress: fetchProgress });
  advanceBtn.addEventListener("click", function () { hostPost("advance", "已經有人推進過了，畫面已更新"); });
  extendBtn.addEventListener("click", function () { hostPost("extend", "這一步已經結束了，畫面已更新"); });
})();
