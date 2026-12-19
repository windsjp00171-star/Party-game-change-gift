"""全專案唯一建立 Supabase client 的地方。其他檔案一律 `from db import supabase`。

另外也放「透過 Realtime HTTP 廣播通知版本變更」的函式，讓所有跟 Supabase
打交道的程式碼都集中在這個檔案。
"""
import logging
import time

import httpx
import requests
from supabase import Client, create_client
from supabase.lib.client_options import SyncClientOptions

from config import Config

log = logging.getLogger(__name__)


def _http_client() -> httpx.Client:
    """給 Supabase 用的 HTTP 連線設定。

    supabase-py 預設用 HTTP/2，gunicorn 的多個執行緒會共用同一條連線；那條連線一被
    Supabase 端關掉（閒置或 GOAWAY），同時在跑的請求會一起失敗
    （httpx.RemoteProtocolError: Server disconnected），派對中就會出現 500、資料寫到一半。
    改用 HTTP/1.1：每個請求各用一條連線；閒置超過 15 秒的連線不再重用，避免拿到已被關掉的連線；
    連線階段失敗（請求還沒送出）自動重試 2 次。
    """
    limits = httpx.Limits(max_connections=20, max_keepalive_connections=10, keepalive_expiry=15)
    transport = httpx.HTTPTransport(http2=False, retries=2, limits=limits)
    return httpx.Client(transport=transport, timeout=httpx.Timeout(10.0, connect=5.0), follow_redirects=True)


supabase: Client | None = None
if Config.SUPABASE_URL and Config.SUPABASE_SERVICE_KEY:
    # 用 service key：繞過 RLS，只有伺服器端持有
    supabase = create_client(
        Config.SUPABASE_URL, Config.SUPABASE_SERVICE_KEY, options=SyncClientOptions(httpx_client=_http_client())
    )
else:
    log.warning("SUPABASE_URL / SUPABASE_SERVICE_KEY 未設定，資料庫功能無法使用")


def retry_transient(fn, attempts: int = 3, delay: float = 0.3):
    """遇到暫時性的網路錯誤就重做 fn，最多 attempts 次。

    只能包「重做也不會出錯」的動作（例如把欄位設成固定值、用固定 id 的 upsert），
    不能包加分、新增道具卡這類重做會重複的動作。
    """
    for i in range(attempts):
        try:
            return fn()
        except httpx.TransportError as exc:
            if i == attempts - 1:
                raise
            log.warning("Supabase 連線中斷，第 %d 次重試：%s", i + 1, exc)
            time.sleep(delay * (i + 1))


def room_topic(code: str) -> str:
    return f"room:{code}"


def _broadcast(code: str, event: str, payload: dict) -> bool:
    """透過 Realtime 的 HTTP 廣播送出一則訊息。

    官方文件：https://supabase.com/docs/guides/realtime/broadcast
    （「Broadcast using the REST API」：POST /realtime/v1/api/broadcast，header 帶 apikey）
    Python 版 supabase 套件尚未支援 REST 廣播，所以直接打 HTTP。

    廣播失敗只記 log、不拋錯：裝置還有輪詢會補上。
    """
    if not (Config.SUPABASE_URL and Config.SUPABASE_SERVICE_KEY):
        return False
    headers = {"apikey": Config.SUPABASE_SERVICE_KEY, "Content-Type": "application/json"}
    if Config.SUPABASE_SERVICE_KEY.startswith("eyJ"):
        # 舊版 JWT 格式的 service_role key，supabase-js 也會同時帶 Authorization
        headers["Authorization"] = f"Bearer {Config.SUPABASE_SERVICE_KEY}"
    body = {"messages": [{"topic": room_topic(code), "event": event, "payload": payload}]}
    try:
        resp = requests.post(
            f"{Config.SUPABASE_URL}/realtime/v1/api/broadcast",
            json=body,
            headers=headers,
            timeout=3,
        )
        if resp.status_code >= 300:
            log.warning("Realtime 廣播失敗 %s: %s", resp.status_code, resp.text[:200])
            return False
        return True
    except requests.RequestException as exc:
        log.warning("Realtime 廣播連線失敗: %s", exc)
        return False


def broadcast_version(code: str, version: int) -> bool:
    """通知房間內所有裝置「狀態變了」，只帶 version，不帶任何遊戲內容。"""
    return _broadcast(code, "state_changed", {"version": version})


def broadcast_progress(code: str) -> bool:
    """通知「有人作答了」，不帶任何內容。只有大螢幕和主持人會去拿作答進度；
    玩家手機不理它，避免 30 人同時作答時每支手機都重拿整份狀態。"""
    return _broadcast(code, "progress", {})
