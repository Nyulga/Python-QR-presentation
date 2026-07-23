"""Route web /serials/generations : historique paginé des générations (Lot 2).

Vérifie le listing (date, auteur, préfixe, plage, quantité), la pagination,
les liens de re-téléchargement (PDF étiquettes + XLS) et le guard de rôle.

TestClient SANS lifespan (override SQLite), comme test_serials_generate_route.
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


def _seed_user(factory, username, password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def _login(client, username, password):
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def _csrf(client, url="/serials/generate"):
    page = client.get(url)
    assert page.status_code == 200, page.text
    return page, re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


def _generate(client, quantite):
    _, token = _csrf(client)
    response = client.post(
        "/serials/generate",
        data={"csrf_token": token, "prefixe": "", "numero_depart": "", "quantite": str(quantite)},
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text


def test_generations_page_requires_admin_role(client, factory):
    """Un rôle insuffisant (operateur) reçoit un 403 (journalisé)."""
    username, password = _seed_user(factory, "operateur1", role="operateur")
    _login(client, username, password)

    response = client.get("/serials/generations")
    assert response.status_code == 403


@pytest.mark.slow
def test_generations_page_empty_state(client, factory):
    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)

    response = client.get("/serials/generations")
    assert response.status_code == 200
    assert "Aucune génération" in response.text


@pytest.mark.slow
def test_generations_page_lists_generation_with_details(client, factory):
    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)

    _generate(client, 3)

    response = client.get("/serials/generations")
    assert response.status_code == 200
    assert "gen_admin" in response.text
    assert "0000001" in response.text
    assert "0000003" in response.text
    # Liens de re-téléchargement présents (routes existantes, non modifiées).
    assert "/serials/generations/1/export" in response.text
    assert "/serials/generations/1/labels" in response.text


@pytest.mark.slow
def test_generation_labels_pdf_uses_the_configured_pepper(client, factory, monkeypatch):
    """Lot R2 : la route derive le code AVEC le pepper et l'imprime.

    Le pepper vit dans la configuration, jamais dans ``app/domain/labels`` : ce
    test prouve le cablage bout-en-bout (pepper configure => planche PLUS
    fournie que sans pepper, ou la ligne de code est simplement absente).
    """
    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)
    _generate(client, 3)

    sans_pepper = client.get("/serials/generations/1/labels")
    assert sans_pepper.status_code == 200
    assert sans_pepper.headers["content-type"] == "application/pdf"
    assert sans_pepper.content[:4] == b"%PDF"

    monkeypatch.setenv("APSYS_PUBLIC_CODE_PEPPER", "pepper-de-test-non-secret")
    get_settings.cache_clear()
    avec_pepper = client.get("/serials/generations/1/labels")
    assert avec_pepper.status_code == 200
    assert avec_pepper.content[:4] == b"%PDF"
    # Pepper configure => une ligne de texte de plus par etiquette.
    assert len(avec_pepper.content) > len(sans_pepper.content)


@pytest.mark.slow
def test_generation_labels_pdf_ignores_the_legacy_product_param(client, factory):
    """Le parametre ``produit`` reste accepte (liens existants) mais n'imprime plus rien."""
    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)
    _generate(client, 2)

    sans = client.get("/serials/generations/1/labels")
    avec = client.get("/serials/generations/1/labels", params={"produit": "MUZA"})
    assert sans.status_code == avec.status_code == 200
    assert len(sans.content) == len(avec.content)


@pytest.mark.slow
def test_generations_page_paginates_antichronological(client, factory):
    """Tri antichronologique : la génération la plus récente apparaît en page 1."""
    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)

    _generate(client, 2)
    _generate(client, 2)

    response = client.get("/serials/generations")
    assert response.status_code == 200
    # La 2e génération (plus récente, id=2) doit apparaître avant la 1re dans le HTML.
    pos_gen2 = response.text.index("/serials/generations/2/export")
    pos_gen1 = response.text.index("/serials/generations/1/export")
    assert pos_gen2 < pos_gen1


@pytest.mark.slow
def test_generations_page_pagination_controls(client, factory):
    """Au-delà d'une page, les contrôles de pagination apparaissent."""
    from app.domain.repositories import SerialGenerationRepository

    username, password = _seed_user(factory, "gen_admin")
    _login(client, username, password)

    db = factory()
    try:
        from app.domain.models import User

        user = db.query(User).filter_by(username=username).first()
        repo = SerialGenerationRepository(db)
        for i in range(51):
            repo.create(user, "AA", [f"AA{i:05d}"])
        db.commit()
    finally:
        db.close()

    page1 = client.get("/serials/generations")
    assert page1.status_code == 200
    assert "Page 1 / 2" in page1.text

    page2 = client.get("/serials/generations", params={"page": 2})
    assert page2.status_code == 200
    assert "Page 2 / 2" in page2.text
