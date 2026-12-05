"""設定值從後台貼上時常多帶換行或空白，要自動去掉。"""
import importlib


def test_env_values_are_stripped(monkeypatch):
    import config

    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co/\n")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "  sb_publishable_xyz\n")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "sb_secret_xyz\r\n")
    monkeypatch.setenv("SECRET_KEY", " s3cret \n")
    reloaded = importlib.reload(config)
    try:
        assert reloaded.Config.SUPABASE_URL == "https://abc.supabase.co"
        assert reloaded.Config.SUPABASE_ANON_KEY == "sb_publishable_xyz"
        assert reloaded.Config.SUPABASE_SERVICE_KEY == "sb_secret_xyz"
        assert reloaded.Config.SECRET_KEY == "s3cret"
    finally:
        monkeypatch.undo()
        importlib.reload(config)
