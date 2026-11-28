// 主持人自訂題目：每行一題。已開始使用的項目由伺服器回報鎖定，這裡只負責顯示與送出。
(function () {
  "use strict";
  const code = PR.pageCode();
  const hostKey = PR.keys.host(code);
  const token = PR.takeTokenFromHash(hostKey) || PR.storage.get(hostKey);
  const form = document.getElementById("setup-form");
  const msg = document.getElementById("msg");
  const $ = function (id) { return document.getElementById(id); };
  let data = null;

  if (!token) {
    $("no-host").hidden = false;
    return;
  }
  const headers = { "X-Host-Token": token };

  function lines(textarea) {
    return textarea.value.split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
  }

  function updateCounts() {
    const lim = data.limits;
    $("intro-count").textContent = lines($("intro")).length + " 題（需要 " + lim.intro[0] + "～" + lim.intro[1] + " 題，每題最多 " + lim.intro[2] + " 字）";
    $("ml-count").textContent = lines($("ml")).length + " 題（每題最多 " + lim.most_likely[2] + " 字）";
  }

  function setLocked(sectionId, locked) {
    const sec = $(sectionId);
    sec.querySelector(".lock-note").hidden = !locked;
    sec.querySelectorAll("textarea, input, button").forEach(function (el) { el.disabled = locked; });
    sec.classList.toggle("locked", locked);
  }

  function fill(d) {
    data = d;
    $("intro").value = d.intro_questions.join("\n");
    $("ml").value = d.most_likely_questions.join("\n");
    [["gw", "guess_who"], ["ml", "most_likely"]].forEach(function (pair) {
      const r = $(pair[0] + "-rounds"), s = $(pair[0] + "-seconds");
      r.value = d.params[pair[1]].rounds; r.min = d.limits.rounds[0]; r.max = d.limits.rounds[1];
      s.value = d.params[pair[1]].seconds; s.min = d.limits.seconds[0]; s.max = d.limits.seconds[1];
    });
    const modes = $("gift-modes");
    modes.replaceChildren();
    d.gift_modes.forEach(function (m) {
      const key = m.key;
      const label = document.createElement("label");
      label.className = "choice";
      const input = document.createElement("input");
      input.type = "radio"; input.name = "gift_mode"; input.value = key; input.checked = key === d.gift_mode;
      const span = document.createElement("span");
      span.textContent = m.label;
      label.append(input, span);
      modes.appendChild(label);
    });
    setLocked("sec-intro", d.locks.intro_questions);
    setLocked("sec-guess_who", d.locks.guess_who);
    setLocked("sec-most_likely", d.locks.most_likely);
    setLocked("sec-gift_mode", d.locks.gift_mode);
    updateCounts();
  }

  $("intro").addEventListener("input", updateCounts);
  $("ml").addEventListener("input", updateCounts);
  document.querySelectorAll("[data-reset]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      if (btn.dataset.reset === "intro") $("intro").value = data.defaults.intro_questions.join("\n");
      else $("ml").value = data.defaults.most_likely_questions.join("\n");
      updateCounts();
    });
  });

  form.addEventListener("submit", async function (e) {
    e.preventDefault();
    const body = {};
    const locks = data.locks;
    if (!locks.intro_questions) body.intro_questions = lines($("intro"));
    if (!locks.most_likely) body.most_likely_questions = lines($("ml"));
    const params = {};
    if (!locks.guess_who) params.guess_who = { rounds: Number($("gw-rounds").value), seconds: Number($("gw-seconds").value) };
    if (!locks.most_likely) params.most_likely = { rounds: Number($("ml-rounds").value), seconds: Number($("ml-seconds").value) };
    if (Object.keys(params).length) body.params = params;
    const mode = document.querySelector("input[name=gift_mode]:checked");
    if (mode && !locks.gift_mode) body.gift_mode = mode.value;

    const btn = form.querySelector("button[type=submit]");
    btn.disabled = true;
    msg.className = "";
    msg.textContent = "";
    try {
      fill(await PR.request("POST", "/api/rooms/" + code + "/settings", { headers: headers, body: body }));
      msg.className = "ok";
      msg.textContent = "已儲存 ✓";
    } catch (err) {
      msg.className = "error";
      msg.textContent = err.message;
    } finally {
      btn.disabled = false;
    }
  });

  PR.request("GET", "/api/rooms/" + code + "/settings", { headers: headers })
    .then(function (d) { fill(d); form.hidden = false; })
    .catch(function (err) {
      if (err.status === 403) $("no-host").hidden = false;
      else { msg.className = "error"; msg.textContent = err.message; form.hidden = false; }
    });
})();
