"""Routes web SAV / RMA (lot S3a) : liste, création, détail, actions.

Vérifie le patron de sécurité OBLIGATOIRE (permission sur CHAQUE route, CSRF sur
CHAQUE POST, erreur métier -> flash jamais 500), le cycle liste -> création ->
détail, et les actions de cycle de vie.

Bases : SQLite en mémoire (les 3 rôles système sont semés par le listener
``conftest`` ; on ajoute un rôle SANS permission RMA pour les tests de refus).
Connexion via ``/login`` web (aucune permission requise pour se connecter),
contrairement au login mobile qui exige ``mobile.acces``.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

# Tests HTTP dominés par le hachage de mot de passe (connexion réelle) : marqués
# ``slow`` comme ``test_clients_routes`` pour rester hors de la boucle de dev
# rapide, mais toujours joués dans ``-m unit`` et la suite complète.
pytestmark = pytest.mark.slow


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


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------
_PWD = "Sup3r-Secret-Pwd!"


def _seed_user(factory, username, role):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(username=username, password_hash=hash_password(_PWD), role=role)
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def _seed_role_without_rma(factory, name="sansrma"):
    """Rôle personnalisé qui peut se connecter mais n'a AUCUNE permission RMA."""
    from app.domain.models import Role

    db = factory()
    try:
        if db.query(Role).filter(Role.name == name).first() is None:
            db.add(Role(name=name, is_system=False))
            db.commit()
    finally:
        db.close()
    return name


def _seed_client(factory, nom="ACME"):
    from app.domain.models import Client

    db = factory()
    try:
        row = Client(nom=nom)
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def _seed_product(factory, serial="SN0001", statut="En stock"):
    from app.domain.models import Product

    db = factory()
    try:
        row = Product(serial=serial, produit="Luminaire", statut=statut)
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def _seed_case(factory, client_id, client_name, *, status="OPEN", assignee_user_id=None):
    """Crée un dossier directement (repo) pour peupler la liste sans passer par HTTP."""
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        case = RmaRepository(db).create_case(
            year=2026, client_id=client_id, client_name=client_name, status=status
        )
        if assignee_user_id is not None:
            case.assignee_user_id = assignee_user_id
        db.commit()
        return case.id, case.rma_number
    finally:
        db.close()


def _login(client, username):
    """Connexion via le formulaire web (pas de permission requise pour /login)."""
    home = client.get("/")
    token = re.search(r'name="csrf_token" value="([^"]+)"', home.text).group(1)
    resp = client.post(
        "/login",
        data={"csrf_token": token, "username": username, "password": _PWD},
        follow_redirects=False,
    )
    assert resp.status_code == 303, resp.text


def _csrf(client, path):
    page = client.get(path)
    assert page.status_code == 200, page.text
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


# ---------------------------------------------------------------------------
# Liste — permission + rendu
# ---------------------------------------------------------------------------
def test_liste_non_connecte_redirige(client):
    resp = client.get("/sav/dossiers", follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert resp.headers["location"] == "/"


def test_liste_refuse_sans_permission(client, factory):
    role = _seed_role_without_rma(factory)
    _seed_user(factory, "norma", role)
    _login(client, "norma")
    resp = client.get("/sav/dossiers")
    assert resp.status_code == 403


def test_liste_ok_avec_permission(client, factory):
    # L'opérateur détient rma.view (seed système).
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory, "ACME")
    _, number = _seed_case(factory, cid, "ACME")
    _login(client, "op")
    resp = client.get("/sav/dossiers")
    assert resp.status_code == 200
    assert number in resp.text
    assert "ACME" in resp.text


def test_liste_filtre_statut(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory, "ACME")
    _, ouvert = _seed_case(factory, cid, "ACME", status="OPEN")
    _, brouillon = _seed_case(factory, cid, "ACME", status="DRAFT")
    _login(client, "adm")

    resp = client.get("/sav/dossiers", params={"status": "OPEN"})
    assert resp.status_code == 200
    assert ouvert in resp.text
    assert brouillon not in resp.text


def test_liste_recherche_par_client(client, factory):
    _seed_user(factory, "adm", "admin")
    a = _seed_client(factory, "Alpha")
    b = _seed_client(factory, "Beta")
    _, na = _seed_case(factory, a, "Alpha")
    _, nb = _seed_case(factory, b, "Beta")
    _login(client, "adm")

    resp = client.get("/sav/dossiers", params={"q": "Alpha"})
    assert resp.status_code == 200
    assert na in resp.text
    assert nb not in resp.text


# ---------------------------------------------------------------------------
# Création → détail
# ---------------------------------------------------------------------------
def test_create_sans_csrf_refuse(client, factory):
    _seed_user(factory, "adm", "admin")
    _seed_client(factory, "ACME")
    _login(client, "adm")
    resp = client.post(
        "/sav/dossiers/nouveau", data={"client_id": "1"}, follow_redirects=False
    )
    assert resp.status_code == 419


def test_create_csrf_invalide_refuse(client, factory):
    _seed_user(factory, "adm", "admin")
    _seed_client(factory, "ACME")
    _login(client, "adm")
    resp = client.post(
        "/sav/dossiers/nouveau",
        data={"csrf_token": "faux", "client_id": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 419


def test_create_refuse_sans_permission(client, factory):
    # L'opérateur n'a PAS rma.create (mais un CSRF valide : le refus vient de la
    # permission, vérifiée APRÈS le CSRF).
    _seed_user(factory, "op", "operateur")
    _seed_client(factory, "ACME")
    _login(client, "op")
    token = _csrf(client, "/sav/dossiers")
    resp = client.post(
        "/sav/dossiers/nouveau",
        data={"csrf_token": token, "client_id": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 403


def test_create_client_introuvable_flash(client, factory):
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    token = _csrf(client, "/sav/dossiers/nouveau")
    resp = client.post(
        "/sav/dossiers/nouveau",
        data={"csrf_token": token, "client_id": "9999"},
        follow_redirects=False,
    )
    # Erreur métier/validation -> flash (redirection), jamais 500.
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/sav/dossiers/nouveau")


def test_create_avec_produit_initial_passe_en_sav(client, factory):
    from app.domain.models import Product

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory, "ACME")
    _seed_product(factory, serial="SN0001", statut="En stock")
    _login(client, "adm")
    token = _csrf(client, "/sav/dossiers/nouveau")

    resp = client.post(
        "/sav/dossiers/nouveau",
        data={
            "csrf_token": token,
            "client_id": str(cid),
            "item_serial": "sn0001",
            "item_declared_fault": "HS",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        statut = db.query(Product).filter(Product.serial == "SN0001").one().statut
    finally:
        db.close()
    assert statut == "SAV"


def test_create_puis_detail(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory, "ACME")
    _login(client, "adm")
    token = _csrf(client, "/sav/dossiers/nouveau")

    resp = client.post(
        "/sav/dossiers/nouveau",
        data={"csrf_token": token, "client_id": str(cid), "priority": "HIGH", "origin": "INTERNAL"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    location = resp.headers["location"]
    assert location.startswith("/sav/dossiers/")

    detail = client.get(location)
    assert detail.status_code == 200
    assert re.search(r"RMA-\d{4}-\d{6}", detail.text)
    assert "ACME" in detail.text


# ---------------------------------------------------------------------------
# Détail — permission + introuvable
# ---------------------------------------------------------------------------
def test_detail_refuse_sans_permission(client, factory):
    role = _seed_role_without_rma(factory)
    _seed_user(factory, "norma", role)
    cid = _seed_client(factory, "ACME")
    case_id, _ = _seed_case(factory, cid, "ACME")
    _login(client, "norma")
    assert client.get(f"/sav/dossiers/{case_id}").status_code == 403


def test_detail_introuvable_redirige(client, factory):
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    resp = client.get("/sav/dossiers/9999", follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert resp.headers["location"].startswith("/sav/dossiers")


def test_detail_affiche_dossier_et_produits(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory, "ACME")
    case_id, number = _seed_case(factory, cid, "ACME", status="OPEN")
    _login(client, "adm")
    resp = client.get(f"/sav/dossiers/{case_id}")
    assert resp.status_code == 200
    assert number in resp.text
    assert "Journal" in resp.text
    assert "Produits" in resp.text
