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
          cell.classList.add("pop");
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

  let firstLoad = true;
  startSync(code, {
    onState: function (state) {
      PartyView.renderBasics(state);
      PartyView.renderInstruction(state.instructions.screen, state);
      const inLobby = state.phase === "lobby";
      lobbyView.hidden = !inLobby;
      phaseView.hidden = inLobby;
      if (state.gift_mode !== "classic") {
        document.getElementById("gift-reminder").textContent =
          "手機上會出現你的天堂、地獄禮物號碼，請寫在吊牌上";
      }
      refreshSignatures(firstLoad);
      firstLoad = false;
    },
  });
})();
