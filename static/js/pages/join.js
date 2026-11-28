// 入場流程：暱稱 → 頭像 → 簽名 → 匿名三題 → 禮物號碼。每一步由伺服器回傳的 onboarding_step 決定。
(function () {
  "use strict";
  const code = PR.pageCode();
  const playerKey = PR.keys.player(code);
  const msg = document.getElementById("msg");
  let token = PR.takeTokenFromHash(playerKey) || PR.storage.get(playerKey);
  let pad = null;

  function headers() { return { "X-Player-Token": token }; }

  function show(step) {
    document.querySelectorAll(".step").forEach(function (el) { el.hidden = el.id !== "step-" + step; });
    msg.textContent = "";
    window.scrollTo(0, 0);
  }

  function render(state) {
    const me = state.me;
    if (!me) { show("nickname"); return; }
    const step = me.onboarding_step;
    show(step);
    if (step === "avatar") renderAvatars(me.avatar);
    if (step === "signature" && !pad) {
      pad = Signature.Pad(document.getElementById("sig-pad"), "#3A2A1A");
    }
    if (step === "answers") renderQuestions(me.questions);
    if (step === "done") renderDone(state);
  }

  async function load() {
    if (!token) { show("nickname"); return; }
    try {
      render(await PR.request("GET", "/api/rooms/" + code + "/state", { headers: headers() }));
    } catch (e) {
      if (e.status === 401) {
        PR.storage.remove(playerKey);
        token = null;
        show("nickname");
      } else {
        msg.textContent = e.message;
      }
    }
  }

  async function send(path, body, btn) {
    if (btn) btn.disabled = true;
    msg.textContent = "";
    try {
      render(await PR.request("POST", "/api/rooms/" + code + "/me/" + path, { headers: headers(), body: body }));
    } catch (e) {
      msg.textContent = e.message;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // ---------- 暱稱 ----------
  document.getElementById("nickname-form").addEventListener("submit", async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector("button");
    btn.disabled = true;
    msg.textContent = "";
    try {
      const r = await PR.request("POST", "/api/rooms/" + code + "/players", {
        body: { nickname: document.getElementById("nickname").value },
      });
      token = r.player_token;
      PR.storage.set(playerKey, token);
      await load();
    } catch (err) {
      msg.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  // ---------- 頭像 ----------
  function renderAvatars(selected) {
    const grid = document.getElementById("avatar-grid");
    if (grid.childElementCount) return;
    Object.keys(PartyView.AVATARS).forEach(function (key) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "avatar-btn" + (key === selected ? " selected" : "");
      b.setAttribute("aria-label", PartyView.AVATAR_LABELS[key]);
      b.textContent = PartyView.AVATARS[key];
      b.addEventListener("click", function () { send("avatar", { avatar: key }, b); });
      grid.appendChild(b);
    });
  }

  // ---------- 簽名 ----------
  document.getElementById("sig-clear").addEventListener("click", function () { if (pad) pad.clear(); });
  document.getElementById("sig-done").addEventListener("click", function (e) {
    if (!pad || pad.pointCount() < 2) { msg.textContent = "請先用手指簽名"; return; }
    send("signature", { strokes: pad.strokes() }, e.currentTarget);
  });

  // ---------- 三題 ----------
  function renderQuestions(questions) {
    const box = document.getElementById("answers-fields");
    if (box.childElementCount) return;
    questions.forEach(function (q, i) {
      const wrap = document.createElement("div");
      wrap.className = "card";
      const label = document.createElement("label");
      label.htmlFor = "ans-" + i;
      label.textContent = (i + 1) + ". " + q.text;
      const input = document.createElement("textarea");
      input.id = "ans-" + i;
      input.name = q.key;
      input.maxLength = 60;
      input.rows = 2;
      input.required = true;
      wrap.append(label, input);
      box.appendChild(wrap);
    });
  }
  document.getElementById("answers-form").addEventListener("submit", function (e) {
    e.preventDefault();
    const answers = {};
    e.target.querySelectorAll("textarea").forEach(function (t) { answers[t.name] = t.value; });
    send("answers", { answers: answers }, e.target.querySelector("button"));
  });

  // ---------- 完成 ----------
  function renderDone(state) {
    PartyView.renderGiftTags(document.getElementById("gift-tags"), state.me.gifts);
    document.getElementById("gift-hint").textContent =
      state.gift_mode === "classic"
        ? "寫好之後把禮物放到禮物區。"
        : "天堂號碼寫在好禮物上、地獄號碼寫在爛禮物上，再放到禮物區。";
  }

  load();
})();
