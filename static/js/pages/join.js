(function () {
  "use strict";
  const code = PR.pageCode();
  const playerKey = PR.keys.player(code);

  // 已經加入過（例如重新掃 QR）就直接回玩家畫面
  if (PR.storage.get(playerKey)) {
    window.location.replace("/play/" + code);
    return;
  }

  const form = document.getElementById("join-form");
  const msg = document.getElementById("msg");
  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    const btn = form.querySelector("button");
    btn.disabled = true;
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/players", {
        body: { nickname: document.getElementById("nickname").value },
      });
      const saved = PR.storage.set(playerKey, r.player_token);
      window.location.replace("/play/" + code + (saved ? "" : "#k=" + encodeURIComponent(r.player_token)));
    } catch (err) {
      msg.textContent = err.message;
      btn.disabled = false;
    }
  });
})();
