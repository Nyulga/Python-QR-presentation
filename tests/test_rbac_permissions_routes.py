"""RBAC (Lot R2) : bascule des guards vers les permissions — tests de bout en bout.

Vérifie, sur des routes représentatives (web, API mobile) :
- un rôle PERSONNALISÉ n'obtient que ce que ses permissions autorisent ;
- le login mobile est conditionné à ``mobile.acces`` (LE fix critique du lot) ;
- un refus de permission est journalisé (``access_denied_permission``) ;
- les 3 rôles système gardent leur comportement (non-régression : opérateur bloqué
  sur une route admin, admin autorisé).

TestClient intranet sur SQLite, sans lifespan (pas de MariaDB requise). Le listener
``after_create`` de conftest.py sème déjà les 3 rôles système ; on ajoute ici les
rôles personnalisés testés.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


@pytest.fixture()
def rbac_client(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    # Les événements de sécurité ouvrent leur propre session via SessionLocal :
    # on la branche sur la même base pour pouvoir les relire.
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
            yield test_client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_role(factory, name: str, permissions: tuple[str, ...]) -> None:
    from app.domain.models import Role, RolePermission

    db = factory()
    try:
        role = Role(name=name, is_system=False)
        db.add(role)
        db.flush()
        for permission in permissions:
            db.add(RolePermission(role_id=role.id, permission=permission))
        db.commit()
    finally:
        db.close()


def _seed_user(factory, username: str, password: str, role: str) -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    return match.group(1) if match else ""


def _login_web(client, username: str, password: str) -> bool:
    csrf = _extract_csrf(client.get("/").text)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303


# --- Web : rôle personnalisé restreint -------------------------------------


def test_custom_role_web_access_follows_permissions(rbac_client):
    """Un rôle « lecteur » (produits.consulter seulement) voit la liste produits
    mais est refusé sur l'export (produits.exporter)."""
    client, factory = rbac_client
    _seed_role(factory, "lecteur", ("produits.consulter",))
    _seed_user(factory, "lecteur1", "Sup3r-Secret-Pwd!", "lecteur")
    assert _login_web(client, "lecteur1", "Sup3r-Secret-Pwd!")

    assert client.get("/products", follow_redirects=False).status_code == 200
    # Export réservé à produits.exporter (que ce rôle n'a pas) → 403.
    assert client.get("/products/export", follow_redirects=False).status_code == 403


def test_custom_role_without_legacy_permission_denied_everywhere(rbac_client):
    """RBAC Legacy (audit C6, surface 8) : un rôle personnalisé qui ne détient
    NI ``legacy.consulter`` NI ``legacy.administrer`` ne voit ni n'atteint rien
    sur le périmètre Legacy — consultation, détail de ligne, signalement,
    administration.

    Invariant jusqu'ici jamais exercé côté refus pour ``legacy.consulter`` : les
    3 rôles système (superadmin/admin/opérateur) ont TOUS cette permission par
    défaut (cf. ``_OPERATEUR_DEFAULT_PERMISSIONS``), donc la matrice de
    non-régression RBAC (``test_rbac_non_regression_matrix.py``, qui ne teste
    que les 3 rôles système) ne pouvait jamais faire échouer cette garde
    précise — seul un rôle réellement personnalisé, sans AUCUNE permission
    Legacy, le peut."""
    client, factory = rbac_client
    _seed_role(factory, "sans_legacy", ("produits.consulter",))
    _seed_user(factory, "sl1", "Sup3r-Secret-Pwd!", "sans_legacy")
    assert _login_web(client, "sl1", "Sup3r-Secret-Pwd!")

    assert client.get("/legacy", follow_redirects=False).status_code == 403
    assert client.get("/legacy/imports", follow_redirects=False).status_code == 403
    assert client.get("/legacy/rows/1", follow_redirects=False).status_code == 403

    csrf = _extract_csrf(client.get("/products").text)
    resp = client.post(
        "/legacy/report-error",
        data={"csrf_token": csrf, "row_id": "1", "description": "test"},
        follow_redirects=False,
    )
    assert resp.status_code == 403


def test_permission_denied_is_logged(rbac_client):
    """Le refus de permission est journalisé en ``access_denied_permission``."""
    from app.domain.repositories import SecurityEventRepository

    client, factory = rbac_client
    _seed_role(factory, "lecteur2", ("produits.consulter",))
    _seed_user(factory, "lecteur2u", "Sup3r-Secret-Pwd!", "lecteur2")
    assert _login_web(client, "lecteur2u", "Sup3r-Secret-Pwd!")

    assert client.get("/products/export", follow_redirects=False).status_code == 403

    db = factory()
    try:
        events = SecurityEventRepository(db).list_recent()
        assert any(e["event_type"] == "access_denied_permission" for e in events)
    finally:
        db.close()


def test_operateur_non_regression_web(rbac_client):
    """Non-régression : opérateur autorisé en consultation, refusé sur l'export admin."""
    client, factory = rbac_client
    _seed_user(factory, "ope_reg", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "ope_reg", "Sup3r-Secret-Pwd!")
    # /products = produits.consulter → opérateur autorisé.
    assert client.get("/products", follow_redirects=False).status_code == 200
    # /products/export = produits.exporter (admin-only) → opérateur refusé.
    assert client.get("/products/export", follow_redirects=False).status_code == 403


def test_admin_non_regression_web(rbac_client):
    """Non-régression : admin autorisé sur l'export produits."""
    client, factory = rbac_client
    _seed_user(factory, "adm_reg", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm_reg", "Sup3r-Secret-Pwd!")
    assert client.get("/products/export", follow_redirects=False).status_code == 200


# --- Mobile : login conditionné à mobile.acces ------------------------------


def test_custom_role_with_mobile_access_can_login(rbac_client):
    client, factory = rbac_client
    _seed_role(factory, "mobiliste", ("mobile.acces", "scan.utiliser"))
    _seed_user(factory, "mob1", "Sup3r-Secret-Pwd!", "mobiliste")

    resp = client.post(
        "/api/mobile/login", json={"username": "mob1", "password": "Sup3r-Secret-Pwd!"}
    )
    assert resp.status_code == 200
    assert resp.json()["user"]["role"] == "mobiliste"


def test_custom_role_without_mobile_access_is_refused(rbac_client):
    """Fix critique : sans ``mobile.acces``, un rôle custom ne peut PAS se connecter
    à l'app mobile (mais existe côté web)."""
    client, factory = rbac_client
    _seed_role(factory, "webonly", ("produits.consulter",))
    _seed_user(factory, "web1", "Sup3r-Secret-Pwd!", "webonly")

    resp = client.post(
        "/api/mobile/login", json={"username": "web1", "password": "Sup3r-Secret-Pwd!"}
    )
    assert resp.status_code == 403


def test_system_roles_still_login_mobile(rbac_client):
    """Non-régression : les 3 rôles système gardent l'accès mobile (mobile.acces)."""
    client, factory = rbac_client
    for role in ("superadmin", "admin", "operateur"):
        _seed_user(factory, f"{role}_mob", "Sup3r-Secret-Pwd!", role)
        resp = client.post(
            "/api/mobile/login",
            json={"username": f"{role}_mob", "password": "Sup3r-Secret-Pwd!"},
        )
        assert resp.status_code == 200, f"{role} devrait pouvoir se connecter"


def test_custom_role_mobile_api_permission_enforced(rbac_client):
    """Un rôle mobile sans ``series.generer`` est refusé sur la génération de séries."""
    client, factory = rbac_client
    _seed_role(factory, "mob_ope", ("mobile.acces", "scan.utiliser"))
    _seed_user(factory, "mobope1", "Sup3r-Secret-Pwd!", "mob_ope")

    assert (
        client.post(
            "/api/mobile/login",
            json={"username": "mobope1", "password": "Sup3r-Secret-Pwd!"},
        ).status_code
        == 200
    )
    # /api/mobile/serials/generate exige series.generer → 403 pour ce rôle.
    assert client.get("/api/mobile/serials/generate").status_code == 403
