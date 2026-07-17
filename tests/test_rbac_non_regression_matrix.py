"""RBAC (Lot R5) : matrice de non-régression rôles système × routes.

**But du lot : prouver, pas promettre.** Pour chaque garde distinct de la
mission (table `docs/ai/missions/ANNEXE_ROUTE_PERMISSION_R2.md`, produite par
le Lot R2), superadmin/admin/operateur doivent obtenir EXACTEMENT le même
verdict qu'avant la mission RBAC : refusé (403) si le tier système d'origine
(`("superadmin",)`/`ADMIN_ROLES`/`SCAN_ROLES`) ne couvrait pas ce rôle, permis
(tout sauf 403) sinon. Le statut exact (200/303/404…) au-delà de « refusé ou
pas » dépend de la méthode HTTP et des données métier (déjà couvert par le
reste de la suite — 800+ tests) : ce fichier isole la seule question RBAC.

Portée du tableau `ROUTE_MATRIX` : **un représentant par garde distincte**
(couple fichier × permission), pas littéralement chaque route de l'annexe —
l'annexe elle-même groupe déjà des routes identiques (« logs.py (13 routes) »)
car leur code de garde est un copier-coller mécanique du Lot R2 : le risque de
régression est au niveau de la garde, pas de la route individuelle. Les cas
dynamiques (`/products/create`) et le durcissement D5
(`produits.importer`/`legacy.administrer` = aucun rôle seedé) ont chacun leur
test dédié en plus de la matrice.

Complète (sans le remplacer) :
- `tests/test_rbac_permissions_routes.py` (R2) : bascule des guards, non-
  régression ciblée, `access_denied_permission` journalisé, login mobile.
- `tests/test_roles_admin_ui.py` (R3) : CRUD rôles, anti-lockout, protections
  système.
- `tests/test_rbac_permission_templates.py` (R4) : affichage par permission.

⚠️ Cette suite doit tourner **avec Docker démarré** (0 skip) avant le bilan
final de la mission — les tests conteneurs MariaDB (migration 0021,
non-dérive du schéma) ne sont PAS dans ce fichier mais conditionnent la
Definition of Done globale.
"""

from __future__ import annotations

import importlib
import re

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.domain.permissions import SYSTEM_ROLE_DEFAULT_PERMISSIONS
from app.domain.services.permission_resolver import SUPERADMIN_ROLE

SYSTEM_ROLES: tuple[str, ...] = ("superadmin", "admin", "operateur")

# (id, permission, method, path, form_data ou None si GET).
# Un représentant par garde distincte (fichier × permission) de l'annexe R2 —
# voir docstring du module pour la justification du choix de granularité.
ROUTE_MATRIX: list[tuple[str, str, str, str, dict[str, str] | None]] = [
    ("admin_dashboard", "scan.utiliser", "GET", "/admin", None),
    ("shortcuts", "scan.utiliser", "GET", "/raccourcis", None),
    ("manufacturing_finish", "scan.utiliser", "GET", "/fin-fabrication", None),
    ("facturation", "facturation.gerer", "GET", "/facturation", None),
    ("legacy_imports", "legacy.administrer", "GET", "/legacy/imports", None),
    ("legacy_consult", "legacy.consulter", "GET", "/legacy", None),
    ("logistique_index", "logistique.expedier", "GET", "/logistique", None),
    (
        "logistique_bundle_delete",
        "logistique.administrer",
        "POST",
        "/logistique/bundle/AA-MATRIX-0001/delete",
        {},
    ),
    ("bugs_journal", "journal.consulter", "GET", "/admin/bugs", None),
    ("security_events", "journal.consulter", "GET", "/admin/security-events", None),
    ("user_bug_reports", "journal.consulter", "GET", "/admin/user-bug-reports", None),
    (
        "manufacturing_sheet_delete",
        "fabrication.valider",
        "POST",
        "/fin-fabrication/fiches/AA-MATRIX-0001/delete",
        {},
    ),
    ("portal_admin", "portail.administrer", "GET", "/admin/portal", None),
    ("products_list", "produits.consulter", "GET", "/products", None),
    ("products_export", "produits.exporter", "GET", "/products/export", None),
    (
        "products_trash",
        "produits.corbeille",
        "POST",
        "/products/trash",
        {"serial": "AA-MATRIX-0001"},
    ),
    ("products_attributes", "produits.modifier", "GET", "/products/attributes", None),
    ("products_create_free", "produits.creer", "GET", "/products/create", None),
    ("quality_index", "qc.effectuer", "GET", "/quality", None),
    ("quality_procedure_pdf", "qc.effectuer", "GET", "/quality-controls/1/procedure.pdf", None),
    (
        "quality_history_delete",
        "qc.administrer",
        "POST",
        "/quality/history/delete",
        {},
    ),
    ("settings_quality_controls", "qc.administrer", "GET", "/settings/quality-controls", None),
    (
        "referentiel_categories_save",
        "referentiel.gerer",
        "POST",
        "/products/categories",
        {},
    ),
    ("referentiel_import", "produits.importer", "GET", "/products/references/import", None),
    ("serials_manage", "series.generer", "GET", "/serials/manage", None),
    ("settings_public_sheet", "reglages.modifier", "GET", "/settings/public-product-sheet", None),
    ("settings_clients", "reglages.modifier", "GET", "/settings/clients", None),
    ("settings_mirror_sync", "reglages.systeme", "GET", "/settings/mirror-sync", None),
    ("settings_interface", "reglages.systeme", "GET", "/settings/interface", None),
    ("users_page", "utilisateurs.gerer", "GET", "/users", None),
    ("roles_page", "roles.gerer", "GET", "/admin/roles", None),
]


@pytest.fixture()
def matrix_client(monkeypatch):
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


def _is_denied(role: str, permission: str) -> bool:
    """Verdict RBAC attendu (superadmin court-circuite, comme ``PermissionResolver``)."""

    if role == SUPERADMIN_ROLE:
        return False
    return permission not in SYSTEM_ROLE_DEFAULT_PERMISSIONS.get(role, frozenset())


# --- Matrice paramétrée ------------------------------------------------------


@pytest.mark.parametrize("role", SYSTEM_ROLES)
@pytest.mark.parametrize(
    "case_id,permission,method,path,form_data",
    ROUTE_MATRIX,
    ids=[case[0] for case in ROUTE_MATRIX],
)
def test_route_permission_matrix(
    matrix_client, role, case_id, permission, method, path, form_data
):
    client, factory = matrix_client
    username = f"mx_{role[:4]}_{case_id}"[:40]
    _seed_user(factory, username, "Sup3r-Secret-Pwd!", role)
    assert _login_web(client, username, "Sup3r-Secret-Pwd!")

    if method == "GET":
        resp = client.get(path, follow_redirects=False)
    else:
        csrf = _extract_csrf(client.get("/admin").text)
        payload = {"csrf_token": csrf, **(form_data or {})}
        resp = client.post(path, data=payload, follow_redirects=False)

    if _is_denied(role, permission):
        assert resp.status_code == 403, (
            f"{case_id} ({method} {path}) : {role} devrait être refusé "
            f"(permission {permission!r} absente), obtenu {resp.status_code}."
        )
    else:
        assert resp.status_code != 403, (
            f"{case_id} ({method} {path}) : {role} devrait être autorisé "
            f"(détient {permission!r}), refusé à tort (403)."
        )


# --- Cas dynamique : /products/create (scan.utiliser si n°, produits.creer sinon) --


def test_products_create_dynamic_guard_scanned_serial(matrix_client):
    """Un n° scanné = opération d'atelier (``scan.utiliser``) : opérateur autorisé."""
    client, factory = matrix_client
    _seed_user(factory, "mx_dyn_ope", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "mx_dyn_ope", "Sup3r-Secret-Pwd!")
    resp = client.get("/products/create", params={"sn": "AA-MATRIX-0002"}, follow_redirects=False)
    assert resp.status_code != 403


def test_products_create_dynamic_guard_free_creation(matrix_client):
    """Création libre (pas de n°) = acte d'administration (``produits.creer``) :
    l'opérateur (qui n'a pas ``produits.creer``) est refusé."""
    client, factory = matrix_client
    _seed_user(factory, "mx_dyn_ope2", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "mx_dyn_ope2", "Sup3r-Secret-Pwd!")
    resp = client.get("/products/create", follow_redirects=False)
    assert resp.status_code == 403


# --- Consigne D5 : produits.importer / legacy.administrer = aucun rôle seedé --


def test_d5_produits_importer_refused_for_all_seeded_roles(matrix_client):
    """D5 : ni admin ni opérateur ne détiennent ``produits.importer`` (superadmin
    par code uniquement) — durcissement volontaire, pas une régression."""
    client, factory = matrix_client
    for role in ("admin", "operateur"):
        _seed_user(factory, f"mx_d5_{role}", "Sup3r-Secret-Pwd!", role)
        assert _login_web(client, f"mx_d5_{role}", "Sup3r-Secret-Pwd!")
        resp = client.get("/products/references/import", follow_redirects=False)
        assert resp.status_code == 403, f"{role} ne doit PAS pouvoir importer le catalogue (D5)."
        client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/admin").text)})


def test_d5_legacy_administrer_refused_for_all_seeded_roles(matrix_client):
    client, factory = matrix_client
    for role in ("admin", "operateur"):
        _seed_user(factory, f"mx_d5b_{role}", "Sup3r-Secret-Pwd!", role)
        assert _login_web(client, f"mx_d5b_{role}", "Sup3r-Secret-Pwd!")
        resp = client.get("/legacy/imports", follow_redirects=False)
        assert resp.status_code == 403, f"{role} ne doit PAS administrer la base Legacy (D5)."
        client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/admin").text)})


# --- Rôle personnalisé de bout en bout ---------------------------------------


def test_custom_role_end_to_end_web_and_mobile(matrix_client):
    """Smoke de bout en bout, EN PASSANT PAR LES VRAIES ROUTES HTTP (pas un
    seed direct en base) — équivalent programmatique du smoke navigateur de la
    fiche (« créer un rôle, cocher 2 permissions, l'affecter, vérifier les
    accès ») : création via ``/admin/roles/save`` (UI R3, superadmin) → cases
    cochées ``logistique.expedier`` + ``mobile.acces`` (2 permissions, comme
    demandé) → affectation à un utilisateur via ``/users/save`` (sélecteur de
    rôle dynamique R3) → connexion web (accès accordés/refusés selon les cases
    cochées) → login mobile OK (``mobile.acces``) → page sans les menus non
    permis."""
    client, factory = matrix_client
    _seed_user(factory, "e2e_admin", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "e2e_admin", "Sup3r-Secret-Pwd!")

    roles_csrf = _extract_csrf(client.get("/admin/roles").text)
    create_role = client.post(
        "/admin/roles/save",
        data={
            "csrf_token": roles_csrf,
            "name": "logisticien_e2e",
            "description": "Smoke R5 : logistique + mobile",
            "permissions": ["logistique.expedier", "mobile.acces"],
        },
        follow_redirects=False,
    )
    assert create_role.status_code == 303

    users_csrf = _extract_csrf(client.get("/users").text)
    create_user = client.post(
        "/users/save",
        data={
            "csrf_token": users_csrf,
            "username": "e2e_logisticien",
            "password": "Sup3r-Secret-Pwd!",
            "role": "logisticien_e2e",
        },
        follow_redirects=False,
    )
    assert create_user.status_code == 303

    client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/admin").text)})
    assert _login_web(client, "e2e_logisticien", "Sup3r-Secret-Pwd!")

    # Accordé : logistique.expedier (case cochée).
    assert client.get("/logistique", follow_redirects=False).status_code != 403
    # Refusé : produits.consulter (case NON cochée).
    assert client.get("/products", follow_redirects=False).status_code == 403
    # Menu REGLES (aucune des 4 permissions du groupe) absent de la page.
    html = client.get("/admin").text
    assert 'href="/products/create"' not in html

    mobile = client.post(
        "/api/mobile/login",
        json={"username": "e2e_logisticien", "password": "Sup3r-Secret-Pwd!"},
    )
    assert mobile.status_code == 200
    assert set(mobile.json()["permissions"]) == {"logistique.expedier", "mobile.acces"}


# --- Anti-lockout rejoué (R3) -------------------------------------------------


def test_anti_lockout_last_superadmin_replayed(matrix_client):
    client, factory = matrix_client
    _seed_user(factory, "mx_seul_super", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "mx_seul_super", "Sup3r-Secret-Pwd!")
    csrf = _extract_csrf(client.get("/users").text)

    resp = client.post(
        "/users/save",
        data={
            "csrf_token": csrf,
            "username": "mx_seul_super",
            "password": "Autre-Pwd-Valide1!",
            "role": "operateur",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    from app.domain.repositories import UserRepository

    db = factory()
    try:
        assert UserRepository(db).find_by_username("mx_seul_super").role == "superadmin"
    finally:
        db.close()


def test_anti_lockout_superadmin_role_undeletable_replayed(matrix_client):
    client, factory = matrix_client
    _seed_user(factory, "mx_super_role", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "mx_super_role", "Sup3r-Secret-Pwd!")
    csrf = _extract_csrf(client.get("/admin/roles").text)

    from app.domain.repositories.role import RoleRepository

    db = factory()
    try:
        role_id = RoleRepository(db).find_by_name("superadmin").id
    finally:
        db.close()

    resp = client.post(
        "/admin/roles/delete",
        data={"csrf_token": csrf, "role_id": role_id},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert RoleRepository(db).find_by_name("superadmin") is not None
    finally:
        db.close()


# --- access_denied_permission journalisé et visible ---------------------------


def test_access_denied_permission_logged_and_visible_in_security_events(matrix_client):
    from app.domain.repositories import SecurityEventRepository

    client, factory = matrix_client
    _seed_user(factory, "mx_denied", "Sup3r-Secret-Pwd!", "operateur")
    assert _login_web(client, "mx_denied", "Sup3r-Secret-Pwd!")
    assert client.get("/products/export", follow_redirects=False).status_code == 403

    # Journalisé...
    db = factory()
    try:
        events = SecurityEventRepository(db).list_recent()
        matching = [e for e in events if e["event_type"] == "access_denied_permission"]
        assert matching
        assert matching[0]["username"] == "mx_denied"
    finally:
        db.close()

    # ...ET visible sur la page superadmin dédiée.
    client.post("/logout", data={"csrf_token": _extract_csrf(client.get("/admin").text)})
    _seed_user(factory, "mx_super_events", "Sup3r-Secret-Pwd!", "superadmin")
    assert _login_web(client, "mx_super_events", "Sup3r-Secret-Pwd!")
    html = client.get("/admin/security-events").text
    assert "access_denied_permission" in html
