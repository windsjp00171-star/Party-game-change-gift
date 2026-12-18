// 特效：彩帶、金粉、畫面震動、貼紙蓋章、金色泡泡、拋物線飛行、聚光燈、數字跑分。
// 用 GSAP 做有物理感的動作（彈簧、過衝回彈、拋物線），canvas-confetti 做粒子。
// 尊重「減少動態效果」設定；舊筆電（核心數少）自動減少粒子數量。函式庫沒載到時安靜略過，不影響遊戲。
(function () {
  "use strict";

  const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const lowEnd = (navigator.hardwareConcurrency || 4) <= 4;
  const CAP = lowEnd ? 60 : 140; // 一次最多粒子數
  const COLORS = ["#D7263D", "#F2C14E", "#FFF8E7", "#FF8FAB", "#2D6A4F"];
  const GOLD = ["#F2C14E", "#FFD77A", "#FFF1C2"];

  const gsapOk = function () { return !reduced && !!window.gsap; };

  function burst(opts) {
    if (reduced || !window.confetti) return;
    const o = Object.assign({ particleCount: 60, colors: COLORS, disableForReducedMotion: true }, opts);
    o.particleCount = Math.min(o.particleCount, CAP);
    window.confetti(o);
  }

  function originOf(el) {
    const r = el.getBoundingClientRect();
    return { x: (r.left + r.width / 2) / window.innerWidth, y: (r.top + r.height / 2) / window.innerHeight };
  }

  // 揭曉、得獎：彩帶從兩側噴出
  function sideCannons() {
    burst({ particleCount: 90, angle: 60, spread: 60, startVelocity: 60, origin: { x: 0, y: 0.8 } });
    burst({ particleCount: 90, angle: 120, spread: 60, startVelocity: 60, origin: { x: 1, y: 0.8 } });
  }

  // 頒獎：紙花雨
  function rain(ms) {
    if (reduced || !window.confetti) return;
    const end = Date.now() + (ms || 2500);
    (function frame() {
      burst({ particleCount: lowEnd ? 3 : 6, startVelocity: 0, ticks: 300, gravity: 0.6, spread: 360,
        origin: { x: Math.random(), y: -0.05 }, scalar: 1.1 });
      if (Date.now() < end) requestAnimationFrame(frame);
    })();
  }

  // 簽名寫完、拆禮物：一點金粉
  function goldDust(el) {
    if (!el) return;
    burst({ particleCount: 28, spread: 80, startVelocity: 20, gravity: 0.7, scalar: 0.6, ticks: 120, colors: GOLD, origin: originOf(el) });
  }

  // 手機上的小慶祝
  function celebrate() {
    burst({ particleCount: 50, spread: 90, startVelocity: 35, origin: { x: 0.5, y: 0.7 } });
  }

  // 「啵」一下彈起：預備（縮）→ 動作（過衝放大）→ 餘韻（回彈）
  function pop(el, big) {
    if (!el || !gsapOk()) return;
    window.gsap.fromTo(el, { scale: big ? 0.5 : 0.85 }, { scale: 1, duration: big ? 0.9 : 0.6, ease: "elastic.out(1, 0.45)", clearProps: "scale" });
  }

  // 畫面震動（搶奪卡）
  function shake(el) {
    const target = el || document.querySelector("main") || document.body;
    if (!gsapOk()) return;
    window.gsap.timeline({ defaults: { duration: 0.05, ease: "none" } })
      .to(target, { x: -16, y: 4 }).to(target, { x: 14, y: -6 }).to(target, { x: -10, y: 3 })
      .to(target, { x: 8, y: -2 }).to(target, { x: -4, y: 0 }).to(target, { x: 0, y: 0, clearProps: "x,y" });
  }

  function centerOf(el) {
    const r = el.getBoundingClientRect();
    return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
  }

  // 「被搶了！」貼紙從天而降、啪地蓋上
  function sticker(text, el) {
    if (!el || reduced || !window.gsap) return;
    const c = centerOf(el);
    const s = document.createElement("div");
    s.className = "fx-sticker";
    s.textContent = text;
    document.body.appendChild(s);
    const w = s.offsetWidth, h = s.offsetHeight;
    window.gsap.set(s, { left: c.x - w / 2, top: c.y - h / 2 });
    window.gsap.timeline({ onComplete: function () { s.remove(); } })
      .fromTo(s, { scale: 3.2, rotation: -28, opacity: 0 }, { scale: 1, rotation: -9, opacity: 1, duration: 0.32, ease: "back.out(2.6)" })
      .to(s, { scale: 1.06, duration: 0.08, yoyo: true, repeat: 1 })
      .to(s, { opacity: 0, y: -20, duration: 0.5, delay: 2.2, ease: "power2.in" });
  }

  // 保護卡：金色泡泡罩彈出
  function bubble(el) {
    if (!el || reduced || !window.gsap) return;
    const c = centerOf(el);
    const size = Math.max(c.w, c.h) * 1.6;
    const b = document.createElement("div");
    b.className = "fx-bubble";
    Object.assign(b.style, { width: size + "px", height: size + "px", left: c.x - size / 2 + "px", top: c.y - size / 2 + "px" });
    document.body.appendChild(b);
    window.gsap.timeline({ onComplete: function () { b.remove(); } })
      .fromTo(b, { scale: 0, opacity: 0.4 }, { scale: 1, opacity: 1, duration: 0.7, ease: "elastic.out(1, 0.4)" })
      .to(b, { scale: 1.08, duration: 0.6, yoyo: true, repeat: 1, ease: "sine.inOut" })
      .to(b, { opacity: 0, scale: 1.3, duration: 0.5 });
  }

  // 沿拋物線飛過去（禮物盒、卡片）。arc > 0 往上拱，< 0 往下拱。
  function fly(icon, fromPt, toPt, arc, delay) {
    if (reduced || !window.gsap) return Promise.resolve();
    const f = document.createElement("div");
    f.className = "fx-flyer";
    if (icon.charAt(0) === "/") {  // 圖片路徑（例如搶奪卡卡面）
      const img = document.createElement("img");
      img.src = icon;
      img.alt = "";
      img.className = "fx-flyer-img";
      f.appendChild(img);
    } else {
      f.textContent = icon;
    }
    document.body.appendChild(f);
    const peak = Math.min(fromPt.y, toPt.y) - (arc || 160);
    return new Promise(function (resolve) {
      window.gsap.set(f, { left: fromPt.x - 32, top: fromPt.y - 32 });
      window.gsap.timeline({ delay: delay || 0, onComplete: function () { f.remove(); resolve(); } })
        .to(f, { left: (fromPt.x + toPt.x) / 2 - 32, duration: 0.45, ease: "none" }, 0)
        .to(f, { top: peak - 32, duration: 0.45, ease: "power2.out" }, 0)
        .to(f, { left: toPt.x - 32, duration: 0.45, ease: "none" }, 0.45)
        .to(f, { top: toPt.y - 32, duration: 0.45, ease: "power2.in" }, 0.45)
        .to(f, { rotation: 360 * (toPt.x > fromPt.x ? 1 : -1), duration: 0.9, ease: "none" }, 0);
    });
  }

  // 搶奪卡：卡片從畫面一側劃出弧線撞上禮物
  function strike(el) {
    if (!el) return Promise.resolve();
    const c = centerOf(el);
    return fly("/static/img/cards/steal.svg", { x: -40, y: window.innerHeight * 0.85 }, c, 220);
  }

  // 交換卡：兩個禮物盒在空中交叉飛過
  function crossSwap(a, b) {
    if (!a || !b) return;
    const ca = centerOf(a), cb = centerOf(b);
    fly("🎁", ca, cb, 200);
    fly("🎁", cb, ca, -120);
  }

  // 頒獎：聚光燈掃過，停在得獎卡片上
  function spotlight(el) {
    if (reduced || !window.gsap) return;
    const s = document.createElement("div");
    s.className = "fx-spotlight";
    document.body.appendChild(s);
    const target = el ? (centerOf(el).x / window.innerWidth) * 100 : 50;
    const state = { x: 8 };
    window.gsap.timeline({ onComplete: function () { s.remove(); } })
      .to(state, { x: 92, duration: 0.7, ease: "sine.inOut", onUpdate: function () { s.style.setProperty("--sx", state.x + "%"); } })
      .to(state, { x: target, duration: 0.5, ease: "back.out(1.6)", onUpdate: function () { s.style.setProperty("--sx", state.x + "%"); } })
      .to(s, { opacity: 0, duration: 0.6, delay: 0.5 });
  }

  // 分數跑上去
  function countUp(el, to, ms) {
    if (!el) return;
    if (!gsapOk()) { el.textContent = String(to); return; }
    const o = { v: 0 };
    window.gsap.to(o, { v: to, duration: (ms || 1200) / 1000, ease: "power3.out", onUpdate: function () { el.textContent = String(Math.round(o.v)); } });
  }

  // 手機短震動（Android 支援；iPhone 瀏覽器不支援就略過）
  function buzz(ms) {
    if (navigator.vibrate) { try { navigator.vibrate(ms || 40); } catch (e) { /* 不支援 */ } }
  }

  // 換到新遊戲：一張吊牌從上面掉下來、晃兩下再飛走（「第 2 關 · 誰最可能」）
  function phaseIntro(intro, holdMs) {
    if (!intro) return;
    const old = document.querySelector(".fx-intro");
    if (old) old.remove();
    const wrap = document.createElement("div");
    wrap.className = "fx-intro";
    wrap.setAttribute("aria-hidden", "true");
    const card = document.createElement("div");
    card.className = "fx-intro-card";
    const parts = [
      ["fx-intro-no", "第 " + intro.no + " 關 / 共 " + intro.count + " 關"],
      ["fx-intro-icon", intro.icon],
      ["fx-intro-title", intro.title],
      ["fx-intro-tag", intro.tagline],
    ];
    parts.forEach(function (p) {
      const el = document.createElement("p");
      el.className = p[0];
      el.textContent = p[1];
      card.appendChild(el);
    });
    wrap.appendChild(card);
    document.body.appendChild(wrap);
    const hold = (holdMs || 2600) / 1000;
    const done = function () { wrap.remove(); };
    wrap.addEventListener("click", done);
    if (!gsapOk()) { window.setTimeout(done, hold * 1000 + 400); return; }
    window.gsap.timeline({ onComplete: done })
      .fromTo(wrap, { opacity: 0 }, { opacity: 1, duration: 0.25 })
      .fromTo(card, { y: -window.innerHeight * 0.7, rotation: -14 },
        { y: 0, rotation: 0, duration: 1.1, ease: "elastic.out(1, 0.45)" }, 0)
      .to(card, { rotation: 2.5, duration: 0.5, yoyo: true, repeat: 1, ease: "sine.inOut" })
      .to(card, { y: -window.innerHeight * 0.8, rotation: 8, duration: 0.45, ease: "back.in(1.6)" }, "+=" + Math.max(0.2, hold - 1.6))
      .to(wrap, { opacity: 0, duration: 0.25 }, "-=0.2");
  }

  window.FX = {
    phaseIntro: phaseIntro,
    reduced: reduced, lowEnd: lowEnd, burst: burst, sideCannons: sideCannons, rain: rain, goldDust: goldDust,
    celebrate: celebrate, pop: pop, shake: shake, sticker: sticker, bubble: bubble, fly: fly, strike: strike,
    crossSwap: crossSwap, spotlight: spotlight, countUp: countUp, buzz: buzz,
  };
})();
