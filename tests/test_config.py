from app.core.config import get_settings


def test_settings_accept_comma_separated_lists(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "localhost,127.0.0.1,intranet.local")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8,192.168.0.0/16")
    monkeypatch.setenv("APSYS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")

    settings = get_settings()

    assert settings.allowed_hosts == ["localhost", "127.0.0.1", "intranet.local"]
    assert settings.allowed_networks == ["127.0.0.0/8", "192.168.0.0/16"]
    assert settings.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]

    get_settings.cache_clear()
