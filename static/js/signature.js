// 簽名：手機上的簽名板（錄下筆畫座標與時間），以及大螢幕上照原速重播。
// 座標一律正規化到 0～1（以簽名框的寬、高為準），框的比例固定 2:1。
(function () {
  "use strict";

  const ASPECT = 2; // 寬 / 高
  const MIN_STEP = 0.004; // 太近的點不記，減少資料量

  function setupCanvas(canvas) {
    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    return { ctx: ctx, w: rect.width, h: rect.height };
  }

  function strokePath(ctx, pts, w, h, width, color) {
    if (!pts.length) return;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = width;
    if (pts.length === 1) {
      ctx.beginPath();
      ctx.arc(pts[0][0] * w, pts[0][1] * h, width / 2, 0, Math.PI * 2);
      ctx.fill();
      return;
    }
    ctx.beginPath();
    ctx.moveTo(pts[0][0] * w, pts[0][1] * h);
    for (let i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0] * w, pts[i][1] * h);
    ctx.stroke();
  }

  // ---------- 手機簽名板 ----------
  function Pad(canvas, color) {
    let strokes = [];
    let current = null;
    let t0 = null;
    let view = setupCanvas(canvas);
    const penWidth = function () { return Math.max(3, view.w / 90); };

    function redraw() {
      view.ctx.clearRect(0, 0, view.w, view.h);
      strokes.forEach(function (s) { strokePath(view.ctx, s, view.w, view.h, penWidth(), color); });
    }

    function point(e) {
      const rect = canvas.getBoundingClientRect();
      const x = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
      const y = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
      if (t0 === null) t0 = performance.now();
      return [Math.round(x * 10000) / 10000, Math.round(y * 10000) / 10000, Math.round(performance.now() - t0)];
    }

    canvas.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      canvas.setPointerCapture(e.pointerId);
      current = [point(e)];
      strokes.push(current);
      redraw();
    });
    canvas.addEventListener("pointermove", function (e) {
      if (!current) return;
      e.preventDefault();
      const p = point(e);
      const last = current[current.length - 1];
      if (Math.hypot(p[0] - last[0], (p[1] - last[1]) / ASPECT) < MIN_STEP) return;
      current.push(p);
      strokePath(view.ctx, current.slice(-2), view.w, view.h, penWidth(), color);
    });
    const end = function () { current = null; };
    canvas.addEventListener("pointerup", end);
    canvas.addEventListener("pointercancel", end);
    window.addEventListener("resize", function () { view = setupCanvas(canvas); redraw(); });

    return {
      strokes: function () { return strokes; },
      pointCount: function () { return strokes.reduce(function (n, s) { return n + s.length; }, 0); },
      clear: function () { strokes = []; t0 = null; redraw(); },
    };
  }

  // ---------- 大螢幕重播 ----------
  // 照原本的速度一筆一筆畫出來；整體最長 maxMs（太慢的簽名會等比例加速）。
  function replay(canvas, strokes, color, maxMs) {
    const view = setupCanvas(canvas);
    const width = Math.max(2.5, view.w / 70);
    const last = strokes[strokes.length - 1];
    const total = Math.max(1, last[last.length - 1][2]);
    const scale = Math.min(1, (maxMs || 3500) / total);
    return new Promise(function (resolve) {
      const start = performance.now();
      function frame(now) {
        const t = (now - start) / scale;
        view.ctx.clearRect(0, 0, view.w, view.h);
        strokes.forEach(function (s) {
          const visible = s.filter(function (p) { return p[2] <= t; });
          strokePath(view.ctx, visible, view.w, view.h, width, color);
        });
        if (t < total) requestAnimationFrame(frame);
        else resolve();
      }
      requestAnimationFrame(frame);
    });
  }

  function drawStatic(canvas, strokes, color) {
    const view = setupCanvas(canvas);
    const width = Math.max(2.5, view.w / 70);
    strokes.forEach(function (s) { strokePath(view.ctx, s, view.w, view.h, width, color); });
  }

  // ---------- 全體簽名卡（下載成 PNG） ----------
  // sigs：/api/rooms/<code>/signatures 的結果；colors：與大螢幕相同順序的筆色。回傳 canvas。
  function composeCard(sigs, colors, title, subtitle) {
    const W = 1600, PAD = 70, COLS = sigs.length > 12 ? 5 : 4;
    const cellW = (W - PAD * 2) / COLS, sigH = cellW / ASPECT, cellH = sigH + 56;
    const rows = Math.max(1, Math.ceil(sigs.length / COLS));
    const H = 260 + rows * cellH + PAD;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#FFF8E7";
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "#D7263D";
    ctx.lineWidth = 10;
    ctx.strokeRect(24, 24, W - 48, H - 48);
    ctx.fillStyle = "#D7263D";
    ctx.font = "800 96px system-ui, -apple-system, 'Noto Sans TC', sans-serif";
    ctx.fillText(title, PAD, 150);
    ctx.fillStyle = "#7A5C3E";
    ctx.font = "400 34px system-ui, -apple-system, 'Noto Sans TC', sans-serif";
    ctx.fillText(subtitle, PAD, 210);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    sigs.forEach(function (sig, i) {
      const x = PAD + (i % COLS) * cellW, y = 250 + Math.floor(i / COLS) * cellH;
      ctx.save();
      ctx.translate(x + 10, y);
      sig.strokes.forEach(function (st) { strokePath(ctx, st, cellW - 20, sigH, Math.max(3, cellW / 70), colors[i % colors.length]); });
      ctx.restore();
      ctx.fillStyle = "#5A4632";
      ctx.font = "400 28px system-ui, -apple-system, 'Noto Sans TC', sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(sig.nickname, x + cellW / 2, y + sigH + 40);
      ctx.textAlign = "start";
    });
    return canvas;
  }

  window.Signature = { Pad: Pad, replay: replay, drawStatic: drawStatic, composeCard: composeCard, ASPECT: ASPECT };
})();
