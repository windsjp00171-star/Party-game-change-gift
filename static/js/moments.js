// 大螢幕的「關鍵瞬間」：比對前後兩份狀態，決定要放哪個特效和音效。
// 狀態永遠以伺服器為準；這裡只負責「演」，漏演（例如斷線回來）也不影響遊戲。
(function () {
  "use strict";

  let prev = null;
  let lastBeat = null;

  function q(sel) { return document.querySelector(sel); }
  function tagOf(number) { return number == null ? null : q('#battle-view .wall-tag[data-number="' + number + '"]'); }
  function key(s) { return s ? s.step_no : -1; }

  // ---------- 飄雪（燈串在 CSS） ----------
  function startSnow() {
    const canvas = document.getElementById("snow");
    if (!canvas || FX.reduced) return;
    const ctx = canvas.getContext("2d");
    const flakes = [];
    const N = FX.lowEnd ? 30 : 60;
    function resize() { canvas.width = window.innerWidth; canvas.height = window.innerHeight; }
    resize();
    window.addEventListener("resize", resize);
    for (let i = 0; i < N; i++) {
      flakes.push({ x: Math.random(), y: Math.random(), r: 1 + Math.random() * 2.5, v: 0.0004 + Math.random() * 0.0008, s: Math.random() * 6 });
    }
    (function frame(t) {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "rgba(255, 248, 231, 0.75)";
      flakes.forEach(function (f) {
        f.y += f.v;
        if (f.y > 1.02) { f.y = -0.02; f.x = Math.random(); }
        const x = (f.x + Math.sin((t || 0) / 2000 + f.s) * 0.01) * canvas.width;
        ctx.beginPath();
        ctx.arc(x, f.y * canvas.height, f.r, 0, Math.PI * 2);
        ctx.fill();
      });
      requestAnimationFrame(frame);
    })();
  }

  // ---------- 倒數最後 5 秒：心跳 ----------
  function startHeartbeat() {
    window.setInterval(function () {
      const el = document.getElementById("countdown");
      if (!el || el.hidden) { lastBeat = null; return; }
      const n = parseInt(el.textContent, 10);
      if (n >= 1 && n <= 5 && n !== lastBeat) {
        lastBeat = n;
        SOUND.play("heartbeat");
      }
      if (n > 5) lastBeat = null;
    }, 200);
  }

  // ---------- 各階段的瞬間 ----------
  function quiz(p, s) {
    const g = s.game, pg = p && p.game;
    if (!g) return;
    if (g.step === "asking" && (!pg || pg.prompt_no !== g.prompt_no || pg.module !== g.module)) {
      SOUND.play("bell");
      FX.pop(q("#game-view .prompt-card"), true);
    }
    if (g.step === "revealing" && pg && pg.step === "asking") {
      // 鼓聲 → 卡片翻面 → 彩帶從兩側噴出
      const view = q("#game-view");
      view.classList.add("drumroll");
      SOUND.play("drum", 900);
      window.setTimeout(function () {
        view.classList.remove("drumroll");
        const card = q("#game-view .prompt-card");
        if (window.gsap && !FX.reduced && card) {
          window.gsap.fromTo(card, { rotationX: 0 }, { rotationX: 360, duration: 0.8, ease: "back.out(1.4)", clearProps: "rotationX" });
        }
        FX.sideCannons();
        SOUND.play("pop");
      }, 950);
    }
  }

  function battle(p, s) {
    const b = s.battle, pb = p && p.battle;
    if (!b) return;
    if (b.step === "dealt" && (!pb || pb.step !== "dealt")) {
      SOUND.play("fanfare");
      document.querySelectorAll("#battle-view .count-chip").forEach(function (c, i) {
        window.setTimeout(function () { FX.pop(c, true); }, i * 180);
      });
    }
    if (b.step === "picking" && (!pb || pb.actor_id !== b.actor_id || pb.step !== "picking")) SOUND.play("bell");
    if (b.step === "card_window" && pb && pb.step === "opening") {
      const tag = tagOf(b.gift_number);
      SOUND.play("pop");
      FX.pop(tag, true);
      FX.goldDust(tag);
    }
    if (b.step === "last_chance" && (!pb || pb.step !== "last_chance")) { SOUND.play("bell"); FX.shake(); }
    const r = b.result;
    if (b.step === "resolving" && r && (!pb || pb.step !== "resolving")) {
      const tag = tagOf(r.focus);
      if (r.kind === "steal") {
        FX.strike(tag).then(function () { SOUND.play("smack"); FX.shake(); FX.sticker("被搶了！", tag); });
      } else if (r.kind === "shield") {
        SOUND.play("ding");
        r.numbers.forEach(function (n) { FX.bubble(tagOf(n)); });
      } else if (r.kind === "swap") {
        SOUND.play("whoosh");
        FX.crossSwap(tagOf(r.numbers[0]), tagOf(r.numbers[1]));
      } else if (r.kind === "push") {
        SOUND.play("whoosh");
        window.setTimeout(function () { SOUND.play("smack"); FX.sticker("塞給你！", tag); }, 300);
      }
    }
    if (b.step === "done" && (!pb || pb.step !== "done")) { SOUND.play("fanfare"); FX.rain(2500); }
  }

  function awards(p, s) {
    const a = s.awards, pa = p && p.awards;
    if (!a) return;
    const changed = !pa || pa.pos !== a.pos || pa.step !== a.step;
    if (!changed) return;
    if (a.step === "award" || a.step === "vote_result") {
      // 聚光燈掃過 → 獎盃彈出 → 紙花雨
      const card = q("#awards-view .award-card");
      SOUND.play("drum", 700);
      FX.spotlight(card);
      window.setTimeout(function () {
        FX.pop(q("#awards-view .award-icon"), true);
        SOUND.play("fanfare");
        FX.rain(2200);
      }, 1200);
    }
    if (a.step === "voting") SOUND.play("bell");
    if (a.step === "card") { SOUND.play("fanfare"); FX.sideCannons(); }
  }

  function onState(s) {
    SOUND.setMuted(s.muted);
    if (prev && key(prev) === key(s) && prev.version === s.version) return;
    try {
      if (prev) {
        if (s.phase === "leaderboard" && prev.phase !== "leaderboard") {
          SOUND.play("fanfare");
          document.querySelectorAll("#board .board-score").forEach(function (el) { FX.countUp(el, parseInt(el.textContent, 10) || 0, 1400); });
        }
        if (s.phase === "ended" && prev.phase !== "ended") { FX.rain(4000); SOUND.play("fanfare"); }
        if (s.phase_intro && s.phase !== prev.phase) { FX.phaseIntro(s.phase_intro, 3400); SOUND.play("whoosh"); }
        quiz(prev, s);
        battle(prev, s);
        awards(prev, s);
      }
    } catch (e) { /* 特效出錯不影響遊戲 */ }
    prev = s;
  }

  // 新簽名寫完：「啵」一下＋金粉
  function signatureLanded(cell) {
    SOUND.play("pop");
    FX.pop(cell, true);
    FX.goldDust(cell);
  }

  startSnow();
  startHeartbeat();
  window.Moments = { onState: onState, signatureLanded: signatureLanded };
})();
