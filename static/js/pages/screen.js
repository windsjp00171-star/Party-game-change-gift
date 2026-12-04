// 大螢幕。入場階段顯示「全體簽名聖誕卡」：新簽名照原速一筆一筆寫上去；其他階段先顯示目前階段。
(function () {
  "use strict";
  const code = PR.pageCode();
  const lobbyView = document.getElementById("lobby-view");
  const phaseView = document.getElementById("phase-view");
  const grid = document.getElementById("sig-grid");
  const shown = {}; // player_id → 已經畫在卡片上
  let fetching = false;
  let fetchAgain = false;
  let replayQueue = Promise.resolve();

  document.getElementById("card-date").textContent = new Date().toLocaleDateString("zh-TW");

  function colorFor(index) {
    return PartyView.PEN_COLORS[index % PartyView.PEN_COLORS.length];
  }

  function addSignature(sig, index, animate) {
    const cell = document.createElement("figure");
    cell.className = "sig-cell";
    cell.style.setProperty("--tilt", ((index * 37) % 7) - 3 + "deg");
    const canvas = document.createElement("canvas");
    canvas.className = "sig-canvas";
    canvas.setAttribute("role", "img");
    canvas.setAttribute("aria-label", sig.nickname + " 的簽名");
    const cap = document.createElement("figcaption");
    cap.textContent = PartyView.avatarIcon(sig.avatar) + " " + sig.nickname;
    cell.append(canvas, cap);
    grid.appendChild(cell);
    if (animate) {
      cell.classList.add("arriving");
      replayQueue = replayQueue.then(function () {
        return Signature.replay(canvas, sig.strokes, colorFor(index), 3500).then(function () {
          cell.classList.remove("arriving");
          Moments.signatureLanded(cell);
        });
      });
    } else {
      Signature.drawStatic(canvas, sig.strokes, colorFor(index));
    }
  }

  async function refreshSignatures(firstLoad) {
    if (fetching) { fetchAgain = true; return; }
    fetching = true;
    try {
      const r = await PR.request("GET", "/api/rooms/" + code + "/signatures");
      r.signatures.forEach(function (sig, i) {
        if (shown[sig.player_id]) return;
        shown[sig.player_id] = true;
        addSignature(sig, i, !firstLoad);
      });
      document.getElementById("sig-empty").hidden = r.signatures.length > 0;
    } catch (e) {
      /* 下一次狀態更新會再試 */
    } finally {
      fetching = false;
      if (fetchAgain) { fetchAgain = false; refreshSignatures(false); }
    }
  }

  // ---------- 遊戲：作答進度（誰已作答）另外拿，不必重拿整份狀態 ----------
  const gameView = document.getElementById("game-view");
  const boardView = document.getElementById("board-view");
  const battleView = document.getElementById("battle-view");
  const awardsView = document.getElementById("awards-view");
  const rulesView = document.getElementById("rules-view");
  let current = null;
  let progressTimer = null;
  let sync = null;

  async function fetchProgress() {
    const voting = current && current.awards && current.awards.step === "voting";
    if (voting) { sync.refresh(); return; }
    if (!current || !current.game || current.game.step !== "asking") return;
    try {
      const p = await PR.request("GET", "/api/rooms/" + code + "/progress");
      if (p.step_no !== current.step_no) { sync.refresh(); return; }
      PartyGame.applyProgress(gameView, p);
    } catch (e) { /* 下次再試 */ }
  }

  function setProgressPolling(on) {
    if (on && !progressTimer) progressTimer = window.setInterval(fetchProgress, 3000);
    if (!on && progressTimer) { window.clearInterval(progressTimer); progressTimer = null; }
  }

  function renderAwards(state) {
    const a = state.awards;
    PartyAwards.renderAward(awardsView.querySelector(".award-box"), a.award);
    const box = awardsView.querySelector(".vote-box");
    box.hidden = a.step !== "voting";
    if (a.step === "voting") {
      const wall = box.querySelector(".vote-wall");
      wall.replaceChildren();
      a.options.forEach(function (o) {
        const tag = document.createElement("div");
        tag.className = "wall-tag opened";
        const n = document.createElement("span"); n.className = "wall-number"; n.textContent = o.number;
        const h = document.createElement("span"); h.className = "wall-holder"; h.textContent = o.holder;
        tag.append(n, h);
        wall.appendChild(tag);
      });
      box.querySelector(".vote-progress").textContent = "已投票 " + a.answered + " / " + a.total;
    }
  }

  let firstLoad = true;
  sync = startSync(code, {
    onProgress: fetchProgress,
    onState: function (state) {
      current = state;
      PartyView.renderBasics(state);
      PartyView.renderInstruction(state.instructions.screen, state);
      const showCard = state.phase === "ended" || !!(state.awards && state.awards.step === "card");
      const inLobby = state.phase === "lobby" || showCard;
      document.getElementById("lobby-side").hidden = showCard;
      if (showCard) PartyAwards.showCard(code, null, document.getElementById("card-download"));
      const inGame = !!state.game;
      const inBoard = state.phase === "leaderboard";
      const inBattle = !!state.battle;
      const inAwards = !!state.awards && !showCard;
      awardsView.hidden = !inAwards;
      if (inAwards) renderAwards(state);
      lobbyView.hidden = !inLobby;
      gameView.hidden = !inGame;
      boardView.hidden = !inBoard;
      battleView.hidden = !inBattle;
      // 規則說明：遊戲開始前一律先秀規則；發卡時規則和卡片數量一起秀
      const inRules = state.step === "rules" || state.phase === "deal_cards";
      rulesView.hidden = !inRules;
      document.body.classList.toggle("rules-mode", inRules);
      if (inRules) PartyRules.render(rulesView, state.rules);
      if (state.step === "rules") { gameView.hidden = true; battleView.hidden = true; }
      phaseView.hidden = inLobby || inGame || inBoard || inBattle || inAwards || inRules;
      if (inBattle) PartyBattle.renderScreen(state, battleView);
      if (inGame) PartyGame.renderScreen(state, gameView);
      if (inBoard) PartyGame.renderBoard(document.getElementById("board"), state.leaderboard, 10);
      Moments.onState(state);
      setProgressPolling((inGame && state.game.step === "asking") || (inAwards && state.awards.step === "voting"));
      if (state.gift_mode !== "classic") {
        document.getElementById("gift-reminder").textContent =
          "手機上會出現你的天堂、地獄禮物號碼，請寫在吊牌上";
      }
      refreshSignatures(firstLoad);
      firstLoad = false;
    },
  });
})();
