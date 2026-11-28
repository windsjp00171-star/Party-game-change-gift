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

  sync = startSync(code, {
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
      if (me) {
        PartyView.setText("me", me.nickname);
        PartyView.setText("me-avatar", PartyView.avatarIcon(me.avatar));
        PartyView.renderGiftTags(document.getElementById("gift-tags"), me.gifts);
      }
      document.getElementById("lobby-view").hidden = state.phase !== "lobby";
      lastState = state;
      const inBattle = !!state.battle && !!me;
      battleView.hidden = !inBattle;
      if (inBattle) PartyBattle.renderPlayer(state, battleView, battleActions);
      const inGame = !!state.game;
      const inBoard = state.phase === "leaderboard";
      gameView.hidden = !inGame;
      boardView.hidden = !inBoard;
      document.getElementById("phase-block").hidden = inGame || inBattle;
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
