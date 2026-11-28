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
  const msg = document.getElementById("msg");
  let current = null;
  let busy = false;

  function onState(state) {
    current = state;
    PartyView.renderBasics(state);
    PartyView.renderInstruction(state.instructions.host, state);
    advanceBtn.disabled = busy || !state.next_phase_label;
    advanceBtn.textContent = state.next_phase_label ? "下一步：" + state.next_phase_label : "派對已結束";
  }

  const sync = startSync(code, { onState: onState });

  advanceBtn.addEventListener("click", async function () {
    if (!current || busy) return;
    busy = true;
    advanceBtn.disabled = true;
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/advance", {
        headers: { "X-Host-Token": token },
        body: { expected_index: current.phase_index },
      });
      if (!r.advanced) msg.textContent = "已經有人推進過了，畫面已更新";
      busy = false;
      sync.accept(r.state);
    } catch (e) {
      msg.textContent = e.message;
      busy = false;
      if (current) onState(current);
    }
  });
})();
