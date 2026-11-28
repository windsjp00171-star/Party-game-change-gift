import os

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_SERVICE_KEY"] = ""

import pytest  # noqa: E402

from tests.fake_supabase import FakeSupabase  # noqa: E402


@pytest.fixture
def fake(monkeypatch):
    import engine.games as games
    from engine import lobby, rooms, settings
    from engine.games import guess_who, quiz

    db = FakeSupabase()
    db.broadcasts = []
    db.progress = []
    for mod in (rooms, lobby, settings, games, quiz, guess_who):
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
