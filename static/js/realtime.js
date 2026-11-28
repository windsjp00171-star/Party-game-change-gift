// 全專案唯一初始化 supabase-js 的檔案。只用來訂閱房間的廣播頻道，不讀寫資料庫。
(function () {
  "use strict";

  let client = null;

  function meta(name) {
    const el = document.querySelector('meta[name="' + name + '"]');
    return el ? el.content : "";
  }

  function getClient() {
    if (client) return client;
    const url = meta("supabase-url");
    const key = meta("supabase-anon-key");
    if (!url || !key || !window.supabase || !window.supabase.createClient) return null;
    client = window.supabase.createClient(url, key, {
      auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
    });
    return client;
  }

  // 訂閱 room:{code}，收到 state_changed 就把 version 交給 onVersion。
  // onProgress（選填）：收到「有人作答了」時呼叫，只有大螢幕、主持人會用。回傳取消訂閱的函式。
  function subscribe(code, onVersion, onStatus, onProgress) {
    const c = getClient();
    if (!c) {
      if (onStatus) onStatus("UNAVAILABLE");
      return function () {};
    }
    const channel = c
      .channel("room:" + code)
      .on("broadcast", { event: "state_changed" }, function (msg) {
        const v = msg && msg.payload ? msg.payload.version : undefined;
        if (typeof v === "number") onVersion(v);
      })
      .on("broadcast", { event: "progress" }, function () {
        if (onProgress) onProgress();
      })
      .subscribe(function (status) {
        if (onStatus) onStatus(status);
      });
    return function () {
      c.removeChannel(channel);
    };
  }

  window.PartyRealtime = { subscribe: subscribe };
})();
