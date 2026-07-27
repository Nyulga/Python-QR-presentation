"""Route web /serials/generate : génération automatique par défaut.

Vérifie que, sans préfixe ni numéro de départ, la génération produit la série
canonique ``IN-000001``, ``IN-000002``… et qu'un second appel enchaîne la suite ;
et qu'un départ tombant dans la plage du parc historique est refusé en bloc.

TestClient SANS lifespan (override SQLite), comme test_delivery_notes.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_admin(factory, username="gen_admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="admin"))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, username, password):
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def _serials(factory):
    from app.domain.models import Product

    db = factory()
    try:
        return sorted(s for (s,) in db.query(Product.serial).all())
    finally:
        db.close()


def _csrf(client):
    page = client.get("/serials/generate")
    assert page.status_code == 200, page.text
    return page, re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


@pytest.mark.slow
def test_generate_page_marks_prefix_optional(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)

    page, _ = _csrf(client)

    # Le préfixe et le numéro de départ ne sont plus obligatoires.
    assert 'name="prefixe"' in page.text
    assert 'required' not in re.search(r'name="prefixe"[^>]*>', page.text).group(0)


@pytest.mark.slow
def test_generate_without_prefix_applies_the_default_prefix(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    response = client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "", "numero_depart": "", "quantite": "3"},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text
    assert _serials(factory) == ["IN-000001", "IN-000002", "IN-000003"]


@pytest.mark.slow
def test_generate_without_prefix_continues_sequence(client, factory):
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "", "numero_depart": "", "quantite": "2"},
        follow_redirects=False,
    )
    _, token = _csrf(client)
    client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "", "numero_depart": "", "quantite": "2"},
        follow_redirects=False,
    )

    assert _serials(factory) == ["IN-000001", "IN-000002", "IN-000003", "IN-000004"]


@pytest.mark.slow
def test_generate_on_a_legacy_prefix_is_refused_below_the_floor(client, factory):
    """Bout en bout : un depart dans la plage historique est refuse, rien n'est cree."""
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    response = client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "A", "numero_depart": "000123", "quantite": "2"},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text
    assert _serials(factory) == []

    # Le message de refus nomme le premier numero autorise.
    page = client.get("/serials/generate")
    assert "A900001" in page.text


@pytest.mark.slow
def test_large_generation_keeps_session_cookie_small(client, factory):
    """BUG-1 (recette prod) : un gros lot ne doit PAS gonfler le cookie de session
    (sinon le reverse proxy renvoie une page d'erreur). Les résultats sont
    reconstruits depuis la base à l'affichage, pas stockés en session."""
    username, password = _seed_admin(factory)
    _login(client, username, password)

    _, token = _csrf(client)
    response = client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "", "numero_depart": "", "quantite": "50"},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text

    # Le Set-Cookie de session reste petit (l'ancienne version y stockait les 50
    # lignes de résultat avec leurs URLs → plusieurs Ko).
    set_cookie = response.headers.get("set-cookie", "")
    assert len(set_cookie) < 2000, f"cookie de session trop gros ({len(set_cookie)} o)"

    # La page de résultat affiche bien les 50 numéros (reconstruits depuis la base).
    page = client.get("/serials/generate")
    assert page.status_code == 200
    assert "IN-000001" in page.text
    assert "IN-000050" in page.text
