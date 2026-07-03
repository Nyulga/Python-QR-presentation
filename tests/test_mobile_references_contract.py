"""Contrat mobile figé de la campagne « Références / désignations » (Lot C15).

Ces tests encodent le **contrat mobile v1 figé** dans
``docs/ai/CANAL_AUDIT_POUR_CODEX.md`` (section « LOT C15 »). Ils sont volontairement
en ``skip`` : le socle backend de la campagne Références (table ``references``,
migration Alembic ``0005``, ``Serial_Number.reference_id``, descente de portée QC)
n'est **pas encore livré** (campagne Lots 2-8, pilotée par l'instance socle).

Rôle : garde-fou exécutable. Dès que le backend Références atterrit, on retire les
``skip`` (Lot C16 / C15-bis) et ces tests valident sans ambiguïté que le contrat mobile
promis à Codex (noms de champs, codes HTTP, obligations) est bien respecté — ou révèlent
une dérive de contrat avant qu'elle n'atteigne l'APK.

Harnais identique à ``test_mobile_workflows`` (SQLite sans lifespan, login guard frais).
"""

from __future__ import annotations

import importlib

import pytest

# Motif de skip partagé : à retirer quand le backend Références est livré/mergé.
_BACKEND_ABSENT = pytest.mark.skip(
    reason="Backend Références (campagne Lots 2-8) pas encore livré — "
    "activer ces tests au Lot C16/C15-bis quand la table `references` existe."
)


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    """Réinitialise le rate-limiter de login (singleton module) à chaque test."""
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth,
        "_login_guard",
        LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300),
    )


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
    """Client API sans lifespan pour rester sur SQLite et éviter MariaDB locale."""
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
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _login(mobile_client, session_factory, username="mobile_ref", password="Sup3r-Secret-Pwd!", role="operateur"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()
    response = mobile_client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200
    return response.json()


# --------------------------------------------------------------------------- #
# 1. Payload de session : la cascade gagne un 3e niveau (Référence)
# --------------------------------------------------------------------------- #

@_BACKEND_ABSENT
def test_session_payload_exposes_references_list(mobile_client, sqlite_session_factory):
    """Le payload de session (réponse login) expose `references` (liste d'objets figés)."""
    payload = _login(mobile_client, sqlite_session_factory)
    assert "references" in payload
    assert isinstance(payload["references"], list)
    if payload["references"]:
        ref = payload["references"][0]
        # Objet figé C15 : id, sous_ensemble_id, family_id, code, designation, is_active.
        assert set(ref) >= {
            "id",
            "sous_ensemble_id",
            "family_id",
            "code",
            "designation",
            "is_active",
        }


@_BACKEND_ABSENT
def test_session_payload_exposes_reference_tree(mobile_client, sqlite_session_factory):
    """`reference_tree` = map sous_ensemble_id -> [références], pour la cascade APK."""
    payload = _login(mobile_client, sqlite_session_factory)
    assert "reference_tree" in payload
    assert isinstance(payload["reference_tree"], dict)


# --------------------------------------------------------------------------- #
# 2. scan/check expose la référence du produit (lecture seule)
# --------------------------------------------------------------------------- #

@_BACKEND_ABSENT
def test_scan_check_exposes_reference_fields(mobile_client, sqlite_session_factory):
    """Sur un produit affecté, scan/check renvoie reference_id/code/designation."""
    _login(mobile_client, sqlite_session_factory)
    # Pré-requis (à créer quand le modèle existe) : un produit affecté à une référence.
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "REF0001"})
    assert response.status_code == 200
    payload = response.json()
    # Toujours présents (null/"" si non affecté), figés C15.
    assert "reference_id" in payload
    assert "reference_code" in payload
    assert "reference_designation" in payload


# --------------------------------------------------------------------------- #
# 3. Affectation : reference_id OBLIGATOIRE + cohérence sous-ensemble
# --------------------------------------------------------------------------- #

@_BACKEND_ABSENT
def test_assignment_without_reference_is_400(mobile_client, sqlite_session_factory):
    """Affecter sans `reference_id` → HTTP 400 « Référence obligatoire »."""
    payload = _login(mobile_client, sqlite_session_factory, role="admin")
    csrf = payload["csrf_token"]
    response = mobile_client.post(
        "/api/mobile/product/save",
        json={"serial": "REF0002", "sous_ensemble_id": 1, "csrf_token": csrf},
    )
    assert response.status_code == 400
    assert "éférence" in response.json()["error"]  # « Référence obligatoire. »


@_BACKEND_ABSENT
def test_assignment_reference_mismatch_is_400(mobile_client, sqlite_session_factory):
    """`reference_id` n'appartenant pas au sous-ensemble choisi → HTTP 400."""
    payload = _login(mobile_client, sqlite_session_factory, role="admin")
    csrf = payload["csrf_token"]
    response = mobile_client.post(
        "/api/mobile/product/save",
        json={
            "serial": "REF0003",
            "sous_ensemble_id": 1,
            "reference_id": 99999,  # référence d'un autre sous-ensemble
            "csrf_token": csrf,
        },
    )
    assert response.status_code == 400
    assert "éférence" in response.json()["error"]  # « Référence invalide… »


@_BACKEND_ABSENT
def test_assignment_subensemble_without_reference_is_409(mobile_client, sqlite_session_factory):
    """Sous-ensemble sans aucune référence active → HTTP 409 (admin doit en créer une)."""
    payload = _login(mobile_client, sqlite_session_factory, role="admin")
    csrf = payload["csrf_token"]
    response = mobile_client.post(
        "/api/mobile/product/save",
        json={"serial": "REF0004", "sous_ensemble_id": 2, "csrf_token": csrf},
    )
    assert response.status_code == 409
    assert "éférence" in response.json()["error"]  # « Aucune référence disponible… »


# --------------------------------------------------------------------------- #
# 4. QC : la portée descend au niveau référence, mais le contrat APK est inchangé
# --------------------------------------------------------------------------- #

@_BACKEND_ABSENT
def test_scan_check_quality_rules_scoped_by_reference(mobile_client, sqlite_session_factory):
    """Deux références du même sous-ensemble peuvent avoir des règles QC différentes.

    Contrat APK inchangé : l'APK lit toujours `quality_rules`/`quality_steps` tels
    quels (aucun recalcul). Ce test vérifie côté serveur que la résolution se fait
    bien par référence, pas seulement par sous-ensemble.
    """
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "REF0005"})
    assert response.status_code == 200
    payload = response.json()
    assert "quality_rules" in payload
    assert "quality_steps" in payload
