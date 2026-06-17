"""Fixtures partagees pour les tests d'integration des routes.

Construit l'application FastAPI avec une base SQLite en memoire (DIP : la
dependance ``get_db`` est substituee), sans toucher a MariaDB ni au schema de
production.
"""

from __future__ import annotations

import importlib

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


@pytest.fixture()
def test_env(monkeypatch):
    """Variables d'environnement minimales pour instancier l'application."""

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    yield
    get_settings.cache_clear()


@pytest.fixture()
def sqlite_session_factory():
    """Base SQLite en memoire avec le schema des modeles SQLAlchemy."""

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    yield factory
    engine.dispose()


@pytest.fixture()
def client(test_env, sqlite_session_factory):
    """TestClient branche sur la base SQLite via l'override de ``get_db``."""

    from starlette.testclient import TestClient

    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = sqlite_session_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
            yield test_client
    finally:
        main.app.dependency_overrides.pop(get_db, None)


@pytest.fixture()
def db_session(sqlite_session_factory):
    session = sqlite_session_factory()
    yield session
    session.close()
