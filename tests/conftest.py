import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_KEY"] = ""

import pytest  # noqa: E402

from tests.fake_supabase import FakeSupabase  # noqa: E402


@pytest.fixture
def fake(monkeypatch):
    import sys

    import engine.games as games
    import engine.state  # noqa: F401  （確保所有 engine 模組都已載入）
    from engine import rooms

    db = FakeSupabase()
    db.broadcasts = []
    db.progress = []
    # 每個 `from db import supabase` 的 engine 模組都換成假資料庫
    for name, mod in list(sys.modules.items()):
        if name.startswith("engine") and hasattr(mod, "supabase"):
            monkeypatch.setattr(mod, "supabase", db)
    monkeypatch.setattr(games, "broadcast_progress", lambda code: db.progress.append(code) or True)
    monkeypatch.setattr(rooms, "broadcast_version", lambda code, v: db.broadcasts.append((code, v)) or True)
    return db


@pytest.fixture
def app(fake):
    from app import create_app

    application = create_app()
    application.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
    return application


@pytest.fixture
def client(app):
    return app.test_client()
