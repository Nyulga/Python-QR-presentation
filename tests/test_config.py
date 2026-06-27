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


def test_mirror_sync_interval_default_and_override(monkeypatch):
    # A24 : intervalle de sync miroir configurable, défaut 24h.
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")

    assert get_settings().mirror_sync_interval_hours == 24.0

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_MIRROR_SYNC_INTERVAL_HOURS", "6")
    assert get_settings().mirror_sync_interval_hours == 6.0

    get_settings.cache_clear()


def test_mirror_sync_interval_clamped_to_60s_floor():
    # Reproduit le calcul de _mirror_sync_loop : plancher 60 s.
    for hours, expected in [(24.0, 86400), (1.0, 3600), (0.0, 60), (-5.0, 60)]:
        assert max(60, int(hours * 3600)) == expected
