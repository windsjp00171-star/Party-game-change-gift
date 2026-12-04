// 音效：只在大螢幕播。全部用 WebAudio 即時合成（鈴鐺、鼓聲、拉炮、叮、心跳、號角），
// 不使用任何音效檔，所以沒有授權問題。瀏覽器規定要先有一次點擊才能出聲，所以會先顯示「點一下開啟音效」。
// 主持人可以在控制台一鍵靜音（state.muted）。
(function () {
  "use strict";

  let ctx = null;
  let master = null;
  let muted = false;

  function ready() { return ctx && ctx.state === "running" && !muted; }

  function unlock() {
    try {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return false;
      ctx = ctx || new AC();
      master = master || ctx.createGain();
      master.gain.value = 0.55;
      master.connect(ctx.destination);
      if (ctx.state !== "running") ctx.resume();
      return true;
    } catch (e) {
      return false;
    }
  }

  function tone(freq, start, dur, type, gain, endFreq) {
    const t = ctx.currentTime + start;
    const o = ctx.createOscillator();
    const g = ctx.createGain();
    o.type = type || "sine";
    o.frequency.setValueAtTime(freq, t);
    if (endFreq) o.frequency.exponentialRampToValueAtTime(endFreq, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain || 0.3, t + 0.01);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(master);
    o.start(t);
    o.stop(t + dur + 0.05);
  }

  function noise(start, dur, gain, filterType, freq) {
    const t = ctx.currentTime + start;
    const len = Math.max(1, Math.floor(ctx.sampleRate * dur));
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / len);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    const f = ctx.createBiquadFilter();
    f.type = filterType || "lowpass";
    f.frequency.value = freq || 1200;
    const g = ctx.createGain();
    g.gain.value = gain || 0.4;
    src.connect(f).connect(g).connect(master);
    src.start(t);
  }

  const SOUNDS = {
    // 鈴鐺：幾個不和諧泛音，慢慢衰減
    bell: function () {
      [1, 2.76, 5.4].forEach(function (m, i) { tone(1046 * m, 0, 1.6 - i * 0.4, "sine", 0.22 / (i + 1)); });
      [1, 2.76].forEach(function (m) { tone(1318 * m, 0.18, 1.2, "sine", 0.12); });
    },
    // 叮：保護卡
    ding: function () { tone(1760, 0, 0.9, "sine", 0.3); tone(3520, 0, 0.4, "sine", 0.08); },
    // 拉炮：一聲爆裂加上往下掉的音
    pop: function () { noise(0, 0.18, 0.7, "highpass", 1500); tone(700, 0, 0.25, "triangle", 0.25, 160); },
    // 鼓聲（揭曉前的小鼓滾奏，最後一記重擊）
    drum: function (ms) {
      const n = Math.floor((ms || 900) / 55);
      for (let i = 0; i < n; i++) noise(i * 0.055, 0.05, 0.18 + i / n * 0.3, "bandpass", 900);
      noise(n * 0.055, 0.35, 0.9, "lowpass", 300);
      tone(80, n * 0.055, 0.4, "sine", 0.6, 45);
    },
    // 心跳：倒數最後 5 秒
    heartbeat: function () { tone(62, 0, 0.16, "sine", 0.7, 40); tone(58, 0.18, 0.16, "sine", 0.5, 38); },
    // 搶奪：重擊
    smack: function () { noise(0, 0.25, 0.9, "lowpass", 700); tone(140, 0, 0.3, "square", 0.25, 60); },
    // 咻：交換、塞給你
    whoosh: function () { noise(0, 0.5, 0.5, "bandpass", 2000); tone(400, 0, 0.5, "sine", 0.1, 1200); },
    // 號角：排行榜、頒獎
    fanfare: function () {
      [523, 659, 784, 1046].forEach(function (f, i) { tone(f, i * 0.12, i === 3 ? 0.9 : 0.25, "triangle", 0.25); });
      tone(784, 0.48, 0.9, "triangle", 0.15);
    },
  };

  function play(name, arg) {
    if (!ready() || !SOUNDS[name]) return;
    try { SOUNDS[name](arg); } catch (e) { /* 音效失敗不影響遊戲 */ }
  }

  function setMuted(value) { muted = !!value; }

  // 「點一下開啟音效」按鈕（只有大螢幕頁有）
  const btn = document.getElementById("sound-unlock");
  if (btn) {
    btn.hidden = false;
    const go = function () {
      if (unlock()) { btn.hidden = true; play("bell"); }
    };
    btn.addEventListener("click", go);
    // 大螢幕上任何一次點擊也算
    document.addEventListener("pointerdown", function () { if (!ctx) go(); }, { once: true });
  }

  window.SOUND = { play: play, setMuted: setMuted, unlock: unlock };
})();
