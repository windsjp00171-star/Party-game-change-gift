// 共用工具：localStorage（一律 try/catch）、token 存取、fetch 包裝（帶 CSRF header）。
(function () {
  "use strict";

  // localStorage 失敗（無痕模式、儲存被封鎖）時退回記憶體，至少這次開著的頁面能用
  const memory = {};
  const storage = {
    get(key) {
      try {
        const v = window.localStorage.getItem(key);
        if (v !== null) return v;
      } catch (e) { /* 忽略，改用記憶體 */ }
      return Object.prototype.hasOwnProperty.call(memory, key) ? memory[key] : null;
    },
    set(key, value) {
      memory[key] = value;
      try {
        window.localStorage.setItem(key, value);
        return true;
      } catch (e) {
        return false;
      }
    },
    remove(key) {
      delete memory[key];
      try { window.localStorage.removeItem(key); } catch (e) { /* 忽略 */ }
    },
  };

  const keys = {
    host: (code) => "partyroom:host:" + code,
    player: (code) => "partyroom:player:" + code,
  };

  // 網址 #k=<token> 是 localStorage 不能用時的備援；讀到就存起來並從網址清掉
  function takeTokenFromHash(storageKey) {
    const m = /(?:^#|&)k=([^&]+)/.exec(window.location.hash || "");
    if (!m) return null;
    const token = decodeURIComponent(m[1]);
    storage.set(storageKey, token);
    try {
      history.replaceState(null, "", window.location.pathname + window.location.search);
    } catch (e) { /* 忽略 */ }
    return token;
  }

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  async function request(method, url, options) {
    const opts = options || {};
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    const init = { method: method, headers: headers, credentials: "same-origin", cache: "no-store" };
    if (method !== "GET") headers["X-CSRFToken"] = csrfToken();
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    let resp;
    try {
      resp = await fetch(url, init);
    } catch (e) {
      const err = new Error("連不上伺服器，請檢查網路");
      err.status = 0;
      throw err;
    }
    let data = null;
    try { data = await resp.json(); } catch (e) { /* 非 JSON 回應 */ }
    if (!resp.ok) {
      const err = new Error((data && data.error) || "連線錯誤（" + resp.status + "）");
      err.status = resp.status;
      throw err;
    }
    return data;
  }

  function pageCode() {
    const el = document.querySelector("[data-code]");
    return el ? el.dataset.code : "";
  }

  window.PR = { storage: storage, keys: keys, takeTokenFromHash: takeTokenFromHash, request: request, pageCode: pageCode };
})();
