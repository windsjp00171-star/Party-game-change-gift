"""全專案唯一建立 Supabase client 的地方。其他檔案一律 `from db import supabase`。

另外也放「透過 Realtime HTTP 廣播通知版本變更」的函式，讓所有跟 Supabase
打交道的程式碼都集中在這個檔案。
"""
import logging

import requests
from supabase import Client, create_client

from config import Config

log = logging.getLogger(__name__)

supabase: Client | None = None
if Config.SUPABASE_URL and Config.SUPABASE_SERVICE_KEY:
    # 用 service key：繞過 RLS，只有伺服器端持有
    supabase = create_client(Config.SUPABASE_URL, Config.SUPABASE_SERVICE_KEY)
else:
    log.warning("SUPABASE_URL / SUPABASE_SERVICE_KEY 未設定，資料庫功能無法使用")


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
