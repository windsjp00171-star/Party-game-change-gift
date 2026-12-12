// 狀態同步：廣播（快）＋每 10 秒輪詢 version（保險）＋回到前景／網路恢復立刻重拿。
// 頁面只要提供 onState(state)，不用管狀態從哪個管道來。
(function () {
  "use strict";

  const POLL_MS = 10000;
  const RT_LABEL = {
    SUBSCRIBED: "即時連線中",
    CONNECTING: "連線中⋯",
    CHANNEL_ERROR: "重新連線中⋯",
    TIMED_OUT: "重新連線中⋯",
    CLOSED: "重新連線中⋯",
    UNAVAILABLE: "輪詢模式",
  };

  function startSync(code, opts) {
    const getHeaders = opts.headers || function () { return {}; };
    const statusEl = document.getElementById("sync-status");
    let known = -1;
    let inflight = false;
    let again = false;
    let rtStatus = "CONNECTING";
    let lastSync = null;
    let lastError = null;
    let unsubscribe = null;

    // 角落的小圓點：綠＝即時連線、黃＝重連或輪詢、紅＝連不上伺服器。細節放在 title（長按／滑過可看）。
    function render() {
      if (!statusEl) return;
      const state = lastError ? "bad" : (rtStatus === "SUBSCRIBED" ? "ok" : "warn");
      statusEl.dataset.state = state;
      statusEl.textContent = lastError ? "連不上伺服器，重試中⋯" : (RT_LABEL[rtStatus] || rtStatus);
      const detail = [RT_LABEL[rtStatus] || rtStatus];
      if (known >= 0) detail.push("版本 " + known);
      if (lastSync) detail.push("最後同步 " + lastSync.toLocaleTimeString());
      if (lastError) detail.push(lastError);
      statusEl.title = detail.join(" · ");
    }

    async function refresh() {
      if (inflight) { again = true; return; }
      inflight = true;
      try {
        const state = await PR.request("GET", "/api/rooms/" + code + "/state", { headers: getHeaders() });
        lastError = null;
        lastSync = new Date();
        if (state.version >= known) {
          known = state.version;
          opts.onState(state);
        }
      } catch (e) {
        lastError = e.message;
        if (opts.onError) opts.onError(e);
      } finally {
        inflight = false;
        render();
        if (again) { again = false; refresh(); }
      }
    }

    async function poll() {
      if (document.hidden) return;
      try {
        const r = await PR.request("GET", "/api/rooms/" + code + "/version");
        if (r.version > known) {
          refresh();
        } else {
          lastError = null;
          lastSync = new Date();
          render();
        }
      } catch (e) {
        lastError = e.message;
        render();
      }
    }

    function connect() {
      if (unsubscribe) unsubscribe();
      rtStatus = "CONNECTING";
      unsubscribe = PartyRealtime.subscribe(
        code,
        function (v) { if (v > known) refresh(); },
        function (status) {
          rtStatus = status;
          render();
          // 剛連上（或重連成功）時補拿一次，避免斷線期間漏掉的廣播
          if (status === "SUBSCRIBED") refresh();
        },
        opts.onProgress
      );
    }

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) return;
      if (rtStatus !== "SUBSCRIBED" && rtStatus !== "UNAVAILABLE") connect();
      refresh();
    });
    window.addEventListener("online", function () { connect(); refresh(); });
    window.addEventListener("pageshow", function (e) { if (e.persisted) refresh(); });
    window.setInterval(poll, POLL_MS);

    connect();
    refresh();
    render();
    return { refresh: refresh, accept: function (state) {
      // 自己剛送出的動作回傳了新狀態時直接套用，不必等廣播
      if (state.version >= known) { known = state.version; opts.onState(state); render(); }
    } };
  }

  window.startSync = startSync;
})();
