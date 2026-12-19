"""從環境變數（.env）讀設定。所有設定集中在這裡。"""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


def _env(name: str) -> str:
    """讀環境變數並去掉前後空白與換行（從後台複製貼上時很容易多帶一個換行）。"""
    return os.environ.get(name, "").strip()


def _flag(name: str) -> bool:
    return _env(name).lower() in {"1", "true", "yes", "on"}


class Config:
    DEBUG = _flag("FLASK_DEBUG")
    SECRET_KEY = _env("SECRET_KEY") or ("dev-only-secret" if DEBUG else None)

    SUPABASE_URL = _env("SUPABASE_URL").rstrip("/")
    SUPABASE_SERVICE_KEY = _env("SUPABASE_SERVICE_KEY")
    SUPABASE_ANON_KEY = _env("SUPABASE_ANON_KEY")
    PUBLIC_BASE_URL = _env("PUBLIC_BASE_URL").rstrip("/")
    # Google Search Console 的 HTML 標記驗證碼（只填 content 的值）；不填就不輸出
    GOOGLE_SITE_VERIFICATION = _env("GOOGLE_SITE_VERIFICATION")

    # CSRF：只用 Flask-WTF 一套。token 不設時效，否則派對進行一小時後所有送出都會失敗。
    WTF_CSRF_TIME_LIMIT = None
    WTF_CSRF_HEADERS = ["X-CSRFToken"]

    # session cookie 保留 24 小時（與房間壽命相同），手機鎖屏、關分頁回來 CSRF 仍有效
    PERMANENT_SESSION_LIFETIME = timedelta(hours=24)
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = not DEBUG
