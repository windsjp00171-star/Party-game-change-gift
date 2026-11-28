"""從環境變數（.env）讀設定。所有設定集中在這裡。"""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


def _flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


class Config:
    DEBUG = _flag("FLASK_DEBUG")
    SECRET_KEY = os.environ.get("SECRET_KEY") or ("dev-only-secret" if DEBUG else None)

    SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
    SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")
    SUPABASE_ANON_KEY = os.environ.get("SUPABASE_ANON_KEY", "")
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")

    # CSRF：只用 Flask-WTF 一套。token 不設時效，否則派對進行一小時後所有送出都會失敗。
    WTF_CSRF_TIME_LIMIT = None
    WTF_CSRF_HEADERS = ["X-CSRFToken"]

    # session cookie 保留 24 小時（與房間壽命相同），手機鎖屏、關分頁回來 CSRF 仍有效
    PERMANENT_SESSION_LIFETIME = timedelta(hours=24)
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = not DEBUG
