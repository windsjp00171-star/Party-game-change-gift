(function () {
  "use strict";
  const code = PR.pageCode();
  const playerKey = PR.keys.player(code);
  const token = PR.takeTokenFromHash(playerKey) || PR.storage.get(playerKey);

  if (!token) {
    window.location.replace("/join/" + code);
    return;
  }

  const gameView = document.getElementById("game-view");
  const boardView = document.getElementById("board-view");
  const msg = document.getElementById("msg");
  let sync = null;

  async function submitChoice(choiceId) {
    msg.textContent = "";
    try {
      const state = await PR.request("POST", "/api/rooms/" + code + "/respond", {
        headers: { "X-Player-Token": token },
        body: { choice_player_id: choiceId },
      });
      if (navigator.vibrate) { try { navigator.vibrate(30); } catch (e) { /* 不支援就略過 */ } }
      sync.accept(state);
    } catch (e) {
      msg.textContent = e.message;
      sync.refresh();
      throw e;
    }
  }

  const battleView = document.getElementById("battle-view");
  const awardsView = document.getElementById("awards-view");
  let votePick = null;
  let voteKey = null;

  function renderAwards(state) {
    const a = state.awards || { step: "card" };  // 派對結束後沒有頒獎資料，只顯示簽名卡
    const mine = state.me.awards || {};
    const q = function (s) { return awardsView.querySelector(s); };
    const final = state.phase === "ended" || a.step === "card";
    PartyAwards.renderAward(q(".award-box"), final ? null : a.award);
    q(".won").hidden = !mine.won;
    const voting = a.step === "voting";
    q(".vote-panel").hidden = !(voting && !mine.voted);
    q(".voted").hidden = !(voting && mine.voted);
    q(".final-card").hidden = !final;
    if (final) PartyAwards.showCard(code, q(".card-image"), q(".card-link"));
    if (voting && !mine.voted) {
      if (voteKey !== state.step_no) { voteKey = state.step_no; votePick = null; }
      const grid = q(".vote-numbers");
      const submit = q(".vote-submit");
      grid.replaceChildren();
      (mine.options || []).forEach(function (o) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "number-btn" + (votePick === o.number ? " picked" : "");
        b.textContent = o.number;
        b.setAttribute("aria-label", o.number + " 號（現在在 " + o.holder + " 手上）");
        b.addEventListener("click", function () {
          votePick = o.number;
          grid.querySelectorAll(".number-btn").forEach(function (x) { x.classList.remove("picked"); });
          b.classList.add("picked");
          submit.disabled = false;
        });
        grid.appendChild(b);
      });
      submit.disabled = votePick === null;
      submit.onclick = async function () {
        submit.disabled = true;
        msg.textContent = "";
        try {
          sync.accept(await PR.request("POST", "/api/rooms/" + code + "/awards/vote", {
            headers: { "X-Player-Token": token }, body: { number: votePick },
          }));
        } catch (e) {
          msg.textContent = e.message;
          submit.disabled = false;
        }
      };
    }
  }
  let lastState = null;

  async function battlePost(path, body) {
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/" + path, {
        headers: { "X-Player-Token": token },
        body: Object.assign({ expected_step: lastState.step_no }, body),
      });
      if (navigator.vibrate) { try { navigator.vibrate(40); } catch (e) { /* 不支援就略過 */ } }
      sync.accept(r.state);
    } catch (e) {
      msg.textContent = e.message;
      sync.refresh();
      throw e;
    }
  }
  const battleActions = {
    pick: function (number) { return battlePost("gift/pick", { number: number }).catch(function () {}); },
    play: function (body) { return battlePost("gift/card", body); },
  };

  // 手機上的小慶祝：猜中、拿到道具卡、得獎（每個步驟只放一次）
  const celebrated = {};
  function phoneMoments(prev, s) {
    const me = s.me;
    if (!prev || !me) return;
    if (s.phase_intro && s.phase !== prev.phase) FX.phaseIntro(s.phase_intro, 2200);
    const once = function (key, fn) { if (!celebrated[key]) { celebrated[key] = true; fn(); } };
    if (me.game && me.game.correct && s.game && s.game.step === "revealing") {
      once("q" + s.step_no, function () { FX.celebrate(); FX.buzz(60); });
    }
    if (s.phase === "deal_cards" && prev.phase !== "deal_cards") {
      once("deal", function () { FX.celebrate(); FX.buzz(60); });
    }
    if (me.awards && me.awards.won) once("a" + s.step_no, function () { FX.celebrate(); FX.buzz([60, 60, 120]); });
    // 只要變成「輪到你」就震一下（每個步驟一次）
    if (me.status && me.status.kind === "act") once("act" + s.step_no, function () { FX.buzz([80, 60, 80]); });
  }

  // 等大家作答／投票時，有人送出就重拿狀態，讓「還在等誰」即時更新（錯開時間避免大家同時打）
  let progressPending = false;
  function onProgress() {
    const st = lastState && lastState.me && lastState.me.status;
    if (!st || !st.progress || progressPending) return;
    progressPending = true;
    window.setTimeout(function () { progressPending = false; sync.refresh(); }, 400 + Math.random() * 1200);
  }

  sync = startSync(code, {
    onProgress: onProgress,
    headers: function () { return { "X-Player-Token": token }; },
    onState: function (state) {
      const me = state.me;
      if (me && me.onboarding_step !== "done") {
        // 還沒完成入場（例如中途加入、簽到一半關掉）：回入場流程
        window.location.replace("/join/" + code);
        return;
      }
      PartyView.renderBasics(state);
      PartyView.renderInstruction(me ? me.instruction : null, state);
      PartyView.renderStatus(document.getElementById("my-status"), me ? me.status : null);
      if (me) {
        PartyView.setText("me", me.nickname);
        document.getElementById("me-avatar").replaceChildren(PartyView.avatarImg(me.avatar, "me"));
        PartyView.renderGiftTags(document.getElementById("gift-tags"), me.gifts);
      }
      document.getElementById("lobby-view").hidden = state.phase !== "lobby";
      document.getElementById("go-home").hidden = state.phase !== "ended";
      phoneMoments(lastState, state);
      lastState = state;
      PartyRules.update(state.rules);
      const inRules = state.step === "rules" || state.phase === "deal_cards";
      const rulesView = document.getElementById("rules-view");
      rulesView.hidden = !inRules;
      if (inRules) PartyRules.render(rulesView, state.rules);
      const inAwards = (!!state.awards || state.phase === "ended") && !!me;
      awardsView.hidden = !inAwards;
      if (inAwards) renderAwards(state);
      const inBattle = !!state.battle && !!me;
      battleView.hidden = !inBattle;
      if (inBattle) PartyBattle.renderPlayer(state, battleView, battleActions);
      const inGame = !!state.game;
      const inBoard = state.phase === "leaderboard";
      gameView.hidden = !inGame;
      boardView.hidden = !inBoard;
      if (state.step === "rules") { gameView.hidden = true; battleView.hidden = true; }
      document.getElementById("phase-block").hidden = inGame || inBattle || inAwards || inRules || state.phase === "lobby";
      if (inGame && me) PartyGame.renderPlayer(state, gameView, submitChoice);
      if (inBoard) {
        PartyView.setText("my-rank", me && me.rank ? String(me.rank) : "-");
        PartyView.setText("my-score", String(me ? me.score : 0));
        PartyGame.renderBoard(document.getElementById("board"), state.leaderboard, 5);
      }
    },
    onError: function (e) {
      if (e.status === 401) {
        PR.storage.remove(playerKey);
        window.location.replace("/join/" + code);
      }
    },
  });
})();
