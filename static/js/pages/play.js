(function () {
  "use strict";
  const code = PR.pageCode();
  const playerKey = PR.keys.player(code);
  const token = PR.takeTokenFromHash(playerKey) || PR.storage.get(playerKey);

  if (!token) {
    window.location.replace("/join/" + code);
    return;
  }

  startSync(code, {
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
    },
    onError: function (e) {
      if (e.status === 401) {
        PR.storage.remove(playerKey);
        window.location.replace("/join/" + code);
      }
    },
  });
})();
