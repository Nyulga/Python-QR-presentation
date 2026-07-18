"""Contrat d'idempotence des endpoints batch mutants (durcissement C4).

Exercé via ``POST /api/mobile/batch/status`` (capacité ``idempotency.v1``). Fige
les décisions figées avec Codex (docs/api/MOBILE_API_1_2.md) :
- rejeu (même clé + même corps) → réponse d'origine IDENTIQUE OCTET À OCTET ;
- même clé + corps différent → 409 ``idempotency_payload_mismatch`` ;
- clé expirée → 409 ``idempotency_key_expired`` (jamais de ré-exécution) ;
- scope ``(utilisateur, endpoint)`` : même clé, autre utilisateur → indépendant ;
- clé absente → exécution normale, sans persistance ;
- clé non-UUID → 400 ``idempotency_key_invalid``.

Harnais SQLite sans lifespan (cf. test_mobile_workflows).
"""

from __future__ import annotations

import importlib
from datetime import datetime, timedelta, timezone

import pytest

_KEY = "11111111-1111-4111-8111-111111111111"


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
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
        yield main.app, sqlite_session_factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _new_client(app):
    from starlette.testclient import TestClient

    return TestClient(app, client=("127.0.0.1", 50000))


def _seed_user(factory, username, role="operateur"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password("Sup3r-Secret-Pwd!"), role=role))
        db.commit()
    finally:
        db.close()


def _seed_finished(factory, serial):
    from app.domain.models import Product

    db = factory()
    try:
        db.add(
            Product(
                serial=serial,
                produit="Module",
                statut="Produit fabriqué",
                date_fab="2026-01",
                ordre_fabrication="OF1",
                emplacement="",
            )
        )
        db.commit()
    finally:
        db.close()


def _login(client, factory, username="idem"):
    _seed_user(factory, username)
    csrf = client.post(
        "/api/mobile/login", json={"username": username, "password": "Sup3r-Secret-Pwd!"}
    ).json()["csrf_token"]
    return csrf


def _post_status(client, csrf, serials, key=_KEY):
    headers = {"Idempotency-Key": key} if key is not None else {}
    return client.post(
        "/api/mobile/batch/status",
        json={"csrf_token": csrf, "target": "stock", "items": [{"serial": s} for s in serials]},
        headers=headers,
    )


def test_replay_returns_identical_response(mobile_client):
    app, factory = mobile_client
    client = _new_client(app)
    csrf = _login(client, factory)
    _seed_finished(factory, "IDEM01")

    first = _post_status(client, csrf, ["IDEM01"])
    assert first.status_code == 200
    assert first.headers["X-Idempotent-Replayed"] == "false"

    replay = _post_status(client, csrf, ["IDEM01"])
    assert replay.status_code == 200
    assert replay.headers["X-Idempotent-Replayed"] == "true"
    # Idempotence stricte : la réponse rejouée est stockée, pas recalculée.
    assert replay.text == first.text

    # Et l'opération n'a PAS été appliquée deux fois : un seul log d'entrée en stock.
    from app.domain.models import ProductLog

    db = factory()
    try:
        entries = db.query(ProductLog).filter_by(action="stock_entry").all()
        assert len(entries) == 1
    finally:
        db.close()


def test_same_key_different_payload_conflicts(mobile_client):
    app, factory = mobile_client
    client = _new_client(app)
    csrf = _login(client, factory)
    _seed_finished(factory, "IDEM01")
    _seed_finished(factory, "IDEM02")

    assert _post_status(client, csrf, ["IDEM01"]).status_code == 200
    conflict = _post_status(client, csrf, ["IDEM02"])
    assert conflict.status_code == 409
    assert conflict.json()["error_code"] == "idempotency_payload_mismatch"


def test_expired_key_is_refused(mobile_client):
    app, factory = mobile_client
    client = _new_client(app)
    csrf = _login(client, factory)
    _seed_finished(factory, "IDEM01")

    assert _post_status(client, csrf, ["IDEM01"]).status_code == 200

    # Horloge simulée : on périme la clé stockée (expires_at dans le passé).
    from app.domain.models import IdempotencyKey

    db = factory()
    try:
        row = db.query(IdempotencyKey).filter_by(idempotency_key=_KEY).one()
        row.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
        db.commit()
    finally:
        db.close()

    expired = _post_status(client, csrf, ["IDEM01"])
    assert expired.status_code == 409
    assert expired.json()["error_code"] == "idempotency_key_expired"


def test_key_scope_is_per_user(mobile_client):
    """Même clé, deux utilisateurs → indépendant (pas de rejeu ni conflit croisé)."""
    app, factory = mobile_client
    client_a = _new_client(app)
    client_b = _new_client(app)
    csrf_a = _login(client_a, factory, username="user_a")
    csrf_b = _login(client_b, factory, username="user_b")
    _seed_finished(factory, "AAA001")
    _seed_finished(factory, "BBB001")

    ra = _post_status(client_a, csrf_a, ["AAA001"])
    assert ra.status_code == 200 and ra.headers["X-Idempotent-Replayed"] == "false"

    # Utilisateur B, MÊME clé mais autre corps : indépendant → nouvelle exécution,
    # jamais un 409 de conflit (le scope inclut l'utilisateur).
    rb = _post_status(client_b, csrf_b, ["BBB001"])
    assert rb.status_code == 200
    assert rb.headers["X-Idempotent-Replayed"] == "false"
    assert [r["serial"] for r in rb.json()["results"]] == ["BBB001"]


def test_missing_key_runs_without_persistence(mobile_client):
    app, factory = mobile_client
    client = _new_client(app)
    csrf = _login(client, factory)
    _seed_finished(factory, "IDEM01")

    response = _post_status(client, csrf, ["IDEM01"], key=None)
    assert response.status_code == 200
    assert response.headers["X-Idempotent-Replayed"] == "false"

    from app.domain.models import IdempotencyKey

    db = factory()
    try:
        assert db.query(IdempotencyKey).count() == 0  # aucune clé persistée
    finally:
        db.close()


def test_non_uuid_key_is_rejected(mobile_client):
    app, factory = mobile_client
    client = _new_client(app)
    csrf = _login(client, factory)
    _seed_finished(factory, "IDEM01")
    response = _post_status(client, csrf, ["IDEM01"], key="not-a-uuid")
    assert response.status_code == 400
    assert response.json()["error_code"] == "idempotency_key_invalid"
