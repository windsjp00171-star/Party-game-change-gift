import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_KEY"] = ""

import pytest  # noqa: E402

from tests.fake_supabase import FakeSupabase  # noqa: E402


@pytest.fixture
def fake(monkeypatch):
    from engine import lobby, rooms

    db = FakeSupabase()
    db.broadcasts = []
    monkeypatch.setattr(rooms, "supabase", db)
    monkeypatch.setattr(lobby, "supabase", db)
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
