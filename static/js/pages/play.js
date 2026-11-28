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
      PartyView.renderBasics(state);
      if (state.me) PartyView.setText("me", state.me.nickname);
    },
    onError: function (e) {
      if (e.status === 401) {
        // 伺服器不認得這個 token（例如房間重開了）：清掉，回加入頁
        PR.storage.remove(playerKey);
        window.location.replace("/join/" + code);
      }
    },
  });
})();
