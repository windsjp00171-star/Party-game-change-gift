(function () {
  "use strict";
  const msg = document.getElementById("msg");
  const createBtn = document.getElementById("create-room");

  createBtn.addEventListener("click", async function () {
    createBtn.disabled = true;
    msg.textContent = "";
    try {
      const picked = document.querySelector("input[name=gift_mode]:checked");
      const r = await PR.request("POST", "/api/rooms", { body: { gift_mode: picked ? picked.value : "classic" } });
      PR.storage.set(PR.keys.host(r.code), r.host_token);
      // token 同時放在網址 # 後面當備援（# 後面不會送到伺服器），控制台讀到後會立刻清掉
      window.location.href = "/host/" + r.code + "/control#k=" + encodeURIComponent(r.host_token);
    } catch (e) {
      msg.textContent = e.message;
      createBtn.disabled = false;
    }
  });

  document.getElementById("join-form").addEventListener("submit", function (e) {
    e.preventDefault();
    const code = document.getElementById("room-code").value.trim().toUpperCase();
    if (!/^[A-HJ-NP-Z2-9]{6}$/.test(code)) {
      msg.textContent = "房號是 6 碼英文和數字（沒有 0、O、1、I）";
      return;
    }
    window.location.href = "/join/" + code;
  });
})();
