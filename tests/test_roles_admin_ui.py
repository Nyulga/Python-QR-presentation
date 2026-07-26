"""RBAC (Lot R3) : page superadmin de gestion des rôles (``/admin/roles``).

Vérifie, sur un client HTTP réel (SQLite en mémoire, sans lifespan) :
- accès réservé à ``roles.gerer`` (superadmin seul, aucun rôle seedé ne le
  détient — R-Q1) ;
- CRUD complet d'un rôle personnalisé (création, permissions cochées,
  renommage, description, suppression) ;
- protections système : ``superadmin`` totalement intouchable, rôles
  historiques (``admin``/``operateur``) ni renommables ni supprimables mais
  permissions modifiables (R-Q3) ;
- suppression bloquée tant qu'un utilisateur porte le rôle ;
- anti-lockout : impossible de rétrograder le dernier superadmin
  (``/users/save``) ;
- renommage d'un rôle personnalisé répercuté sur les utilisateurs qui le
  portent (``users.role``) ;
- sélecteur de rôle dynamique de la page Utilisateurs ;
- chaque mutation de rôle journalisée (``security_events`` /
  ``role_mutation``).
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
def roles_client(monkeypatch):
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


def _csrf_from_roles_page(client) -> str:
    return _extract_csrf(client.get("/admin/roles").text)


def _role_permissions(factory, role_name: str) -> frozenset[str]:
    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        return RoleRepository(db).permission_map().get(role_name, frozenset())
    finally:
        db.close()


def _user_role(factory, username: str) -> str | None:
    from app.domain.repositories import UserRepository

    db = factory()
    try:
        user = UserRepository(db).find_by_username(username)
        return user.role if user else None
    finally:
        db.close()


# --- Accès réservé à roles.gerer --------------------------------------------


def test_roles_page_forbidden_for_admin_and_operateur(roles_client):
    """Non-régression R-Q1 : ni admin ni opérateur n'ont ``roles.gerer``."""
    client, factory = roles_client
    _seed_user(factory, "adm1", "Sup3r-Secret-Pwd!", "admin")
    assert _login_web(client, "adm1", "Sup3r-Secret-Pwd!")
    assert client.get("/admin/roles", follow_redirects=False).status_code == 403


def test_roles_page_accessible_for_superadmin(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup1", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup1", "Sup3r-Secret-Pwd!")
    assert client.get("/admin/roles", follow_redirects=False).status_code == 200


# --- CRUD rôle personnalisé --------------------------------------------------


def test_create_role_with_permissions(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup2", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup2", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    resp = client.post(
        "/admin/roles/save",
        data={
            "csrf_token": csrf,
            "name": "controleur",
            "description": "Contrôle qualité terrain",
            "permissions": ["scan.utiliser", "qc.effectuer"],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _role_permissions(factory, "controleur") == {"scan.utiliser", "qc.effectuer"}


def test_create_role_duplicate_name_rejected(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup3", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup3", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "doublon", "description": "", "permissions": []},
    )
    resp = client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "doublon", "description": "", "permissions": []},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert "existe" in resp.headers["location"]

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        roles = [r.name for r in RoleRepository(db).all()]
        assert roles.count("doublon") == 1
    finally:
        db.close()


def _role_id(factory, name: str) -> int:
    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        role = RoleRepository(db).find_by_name(name)
        return role.id
    finally:
        db.close()


def test_rename_custom_role_updates_attributed_users(roles_client):
    """Renommer un rôle personnalisé répercute ``users.role`` des porteurs."""
    client, factory = roles_client
    _seed_user(factory, "sup4", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup4", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    client.post(
        "/admin/roles/save",
        data={
            "csrf_token": csrf,
            "name": "logisticien",
            "description": "",
            "permissions": ["logistique.expedier"],
        },
    )
    _seed_user(factory, "log1", "Sup3r-Secret-Pwd!", "logisticien")
    role_id = _role_id(factory, "logisticien")

    resp = client.post(
        "/admin/roles/update",
        data={
            "csrf_token": csrf,
            "role_id": role_id,
            "name": "logistique-terrain",
            "description": "Renommé",
            "permissions": ["logistique.expedier"],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _user_role(factory, "log1") == "logistique-terrain"
    assert _role_permissions(factory, "logistique-terrain") == {"logistique.expedier"}


def test_delete_custom_role_without_users(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup5", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup5", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "temporaire", "description": "", "permissions": []},
    )
    role_id = _role_id(factory, "temporaire")

    resp = client.post(
        "/admin/roles/delete",
        data={"csrf_token": csrf, "role_id": role_id},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        assert RoleRepository(db).find_by_name("temporaire") is None
    finally:
        db.close()


def test_delete_custom_role_with_users_is_blocked(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup6", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup6", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "porte", "description": "", "permissions": []},
    )
    _seed_user(factory, "porteur1", "Sup3r-Secret-Pwd!", "porte")
    role_id = _role_id(factory, "porte")

    client.post("/admin/roles/delete", data={"csrf_token": csrf, "role_id": role_id})

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        assert RoleRepository(db).find_by_name("porte") is not None
    finally:
        db.close()


# --- Protections système ------------------------------------------------


def test_superadmin_role_is_fully_locked(roles_client):
    """Le rôle superadmin n'est ni modifiable ni supprimable."""
    client, factory = roles_client
    _seed_user(factory, "sup7", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup7", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)
    role_id = _role_id(factory, "superadmin")

    update_resp = client.post(
        "/admin/roles/update",
        data={
            "csrf_token": csrf,
            "role_id": role_id,
            "name": "not-superadmin",
            "description": "hack",
            "permissions": [],
        },
        follow_redirects=False,
    )
    assert update_resp.status_code == 303

    delete_resp = client.post(
        "/admin/roles/delete",
        data={"csrf_token": csrf, "role_id": role_id},
        follow_redirects=False,
    )
    assert delete_resp.status_code == 303

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        role = RoleRepository(db).find_by_name("superadmin")
        assert role is not None
        assert role.description != "hack"
    finally:
        db.close()


def test_system_role_name_cannot_be_changed_but_permissions_can(roles_client):
    """R-Q3 : les permissions d'``admin``/``operateur`` sont modifiables, pas leur nom."""
    client, factory = roles_client
    _seed_user(factory, "sup8", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup8", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)
    role_id = _role_id(factory, "operateur")

    resp = client.post(
        "/admin/roles/update",
        data={
            "csrf_token": csrf,
            "role_id": role_id,
            "name": "renamed-operateur",  # ignoré : rôle système
            "description": "Opérateur terrain",
            "permissions": ["scan.utiliser", "produits.consulter", "qc.effectuer"],
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        repo = RoleRepository(db)
        assert repo.find_by_name("operateur") is not None
        assert repo.find_by_name("renamed-operateur") is None
    finally:
        db.close()
    assert _role_permissions(factory, "operateur") == {
        "scan.utiliser",
        "produits.consulter",
        "qc.effectuer",
    }


def test_system_role_cannot_be_deleted(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup9", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup9", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)
    role_id = _role_id(factory, "admin")

    resp = client.post(
        "/admin/roles/delete",
        data={"csrf_token": csrf, "role_id": role_id},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        assert RoleRepository(db).find_by_name("admin") is not None
    finally:
        db.close()


# --- Anti-lockout (page Utilisateurs) ---------------------------------------


def test_last_superadmin_cannot_be_demoted(roles_client):
    client, factory = roles_client
    _seed_user(factory, "seul_super", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "seul_super", "Sup3r-Secret-Pwd!")
    csrf = _extract_csrf(client.get("/users").text)

    resp = client.post(
        "/users/save",
        data={
            "csrf_token": csrf,
            "username": "seul_super",
            "password": "Autre-Pwd-Valide1!",
            "role": "operateur",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _user_role(factory, "seul_super") == "superadmin"


def test_second_superadmin_can_be_demoted(roles_client):
    """Non-régression : rétrograder un superadmin non-dernier reste possible.

    Le chemin a changé en 1.39.0 : ``/users/save`` est un UPSERT qui écrase le
    mot de passe du compte visé, ce qui permettait de reprendre un superadmin
    en le « recréant » — il refuse désormais tout compte superadmin existant.
    La rétrogradation passe par l'action dédiée ``/users/change-role``, qui ne
    touche pas au mot de passe. Le besoin métier (rétrograder un superadmin
    quand il en reste un autre) est inchangé, et vérifié ici de bout en bout.
    """
    client, factory = roles_client
    _seed_user(factory, "super_a", "Sup3r-Secret-Pwd!", "superadmin")
    _seed_user(factory, "super_b", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "super_a", "Sup3r-Secret-Pwd!")
    csrf = _extract_csrf(client.get("/users").text)

    # L'ancien chemin (upsert) est fermé, sans effet sur le compte visé.
    refused = client.post(
        "/users/save",
        data={
            "csrf_token": csrf,
            "username": "super_b",
            "password": "Autre-Pwd-Valide1!",
            "role": "operateur",
        },
        follow_redirects=False,
    )
    assert refused.status_code == 303
    assert _user_role(factory, "super_b") == "superadmin"

    from app.domain.repositories import UserRepository

    db = factory()
    try:
        target_id = UserRepository(db).find_by_username("super_b").id
    finally:
        db.close()

    resp = client.post(
        "/users/change-role",
        data={"csrf_token": csrf, "user_id": target_id, "role": "operateur"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _user_role(factory, "super_b") == "operateur"


# --- Sélecteur de rôle dynamique (page Utilisateurs) ------------------------


def test_users_page_lists_custom_roles_in_selector(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup10", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup10", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)
    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "invite", "description": "", "permissions": []},
    )

    resp = client.get("/users")
    assert 'value="invite"' in resp.text


def test_users_save_accepts_custom_role(roles_client):
    client, factory = roles_client
    _seed_user(factory, "sup11", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup11", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)
    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "invite2", "description": "", "permissions": []},
    )

    users_csrf = _extract_csrf(client.get("/users").text)
    resp = client.post(
        "/users/save",
        data={
            "csrf_token": users_csrf,
            "username": "invite2_user",
            "password": "Sup3r-Secret-Pwd!",
            "role": "invite2",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _user_role(factory, "invite2_user") == "invite2"


# --- Journalisation (security_events) ---------------------------------------


def test_role_mutations_are_logged(roles_client):
    from app.domain.repositories import SecurityEventRepository

    client, factory = roles_client
    _seed_user(factory, "sup12", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "sup12", "Sup3r-Secret-Pwd!")
    csrf = _csrf_from_roles_page(client)

    client.post(
        "/admin/roles/save",
        data={"csrf_token": csrf, "name": "journalise", "description": "", "permissions": []},
    )
    role_id = _role_id(factory, "journalise")
    client.post(
        "/admin/roles/update",
        data={
            "csrf_token": csrf,
            "role_id": role_id,
            "name": "journalise",
            "description": "maj",
            "permissions": ["scan.utiliser"],
        },
    )
    client.post("/admin/roles/delete", data={"csrf_token": csrf, "role_id": role_id})

    db = factory()
    try:
        events = [e for e in SecurityEventRepository(db).list_recent() if e["event_type"] == "role_mutation"]
        actions = {e["message"] for e in events}
        assert len(events) == 3
        assert any("créé" in m for m in actions)
        assert any("modifié" in m for m in actions)
        assert any("supprimé" in m for m in actions)
    finally:
        db.close()
