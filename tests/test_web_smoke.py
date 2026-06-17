import importlib

from app.core.config import get_settings


def test_home_page_renders_without_database_query(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    main = importlib.import_module("app.main")

    from starlette.testclient import TestClient

    response = TestClient(main.app, client=("127.0.0.1", 50000)).get("/")

    assert response.status_code == 200
    assert "Recherche produit QR" in response.text

    get_settings.cache_clear()
