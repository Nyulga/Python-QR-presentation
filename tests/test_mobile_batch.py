"""Contrat des endpoints BATCH mobiles 1.2 (durcissement C4) — SQLite.

Fige le format de réponse unique (``{status, results:[…]}``) et l'atomicité par
invariant métier (docs/api/MOBILE_API_1_2.md) :
- ``batch.scan_check`` : LECTURE, succès PARTIEL, ``results[]`` aligné sur l'entrée ;
- ``batch.status_transition`` : TOUT-OU-RIEN, un élément invalide ⇒ aucune écriture.

L'atomicité *prouvée en base MariaDB* (rollback réel) est dans
tests/test_mobile_batch_mariadb.py ; ici on prouve le format, l'ordre, l'écho
``client_item_id`` et la non-écriture sur rejet (visible aussi en SQLite).

Harnais SQLite sans lifespan (cf. test_mobile_workflows).
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )


@pytest.fixture()
def mobile_client(test_env, sqlite_session_factory):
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
        yield client, sqlite_session_factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _login(client, factory, username="batch", role="operateur"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password("Sup3r-Secret-Pwd!"), role=role))
        db.commit()
    finally:
        db.close()
    return client.post(
        "/api/mobile/login", json={"username": username, "password": "Sup3r-Secret-Pwd!"}
    ).json()["csrf_token"]


def _seed(factory, serial, statut="Produit fabriqué", date_fab="2026-01", ordre="OF1", emplacement=""):
    from app.domain.models import Product

    db = factory()
    try:
        db.add(
            Product(
                serial=serial,
                produit="Module",
                statut=statut,
                date_fab=date_fab,
                ordre_fabrication=ordre,
                emplacement=emplacement,
            )
        )
        db.commit()
    finally:
        db.close()


def _product(factory, serial):
    from app.domain.models import Product

    db = factory()
    try:
        return db.query(Product).filter_by(serial=serial).one()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# batch scan/check — lecture, succès partiel
# --------------------------------------------------------------------------- #

def test_batch_scan_check_rejects_unauthenticated(mobile_client):
    # Non authentifié : rejeté (CSRF vérifié avant l'auth, comme tous les POST
    # mobiles → 419 ; jamais un 200 ni un 5xx).
    client, _ = mobile_client
    status = client.post(
        "/api/mobile/batch/scan/check", json={"items": [{"serial": "SC0001"}]}
    ).status_code
    assert status in (401, 419)


def test_batch_scan_check_empty_items_is_400(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)
    assert (
        client.post("/api/mobile/batch/scan/check", json={"csrf_token": csrf, "items": []}).status_code
        == 400
    )


def test_batch_scan_check_partial_results_preserve_order(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "SC0001", statut="Stock", emplacement="Stock")

    response = client.post(
        "/api/mobile/batch/scan/check",
        json={
            "csrf_token": csrf,
            "items": [
                {"client_item_id": "a", "serial": "SC0001"},
                {"client_item_id": "b", "serial": "ZZ9999"},  # inconnu = lecture OK (status new)
                {"client_item_id": "c", "serial": ""},  # invalide → erreur par élément
            ],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "partial"  # au moins un élément en erreur
    results = payload["results"]
    # results[] aligné EXACTEMENT sur l'ordre d'entrée + écho client_item_id.
    assert [r["client_item_id"] for r in results] == ["a", "b", "c"]
    assert results[0]["status"] == "ok" and results[0]["data"]["status"] == "already_assigned"
    assert results[1]["status"] == "ok" and results[1]["data"]["status"] == "new"
    assert results[2]["status"] == "error" and results[2]["error_code"] == "invalid_serial"


# --------------------------------------------------------------------------- #
# batch status — tout-ou-rien
# --------------------------------------------------------------------------- #

def test_batch_status_all_valid_applies(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "TS0001")
    _seed(factory, "TS0002")

    response = client.post(
        "/api/mobile/batch/status",
        json={"csrf_token": csrf, "target": "stock", "items": [{"serial": "TS0001"}, {"serial": "TS0002"}]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["applied"] == 2
    assert all(r["status"] == "ok" for r in payload["results"])
    assert _product(factory, "TS0001").emplacement == "Stock"
    assert _product(factory, "TS0002").emplacement == "Stock"


def test_batch_status_one_invalid_writes_nothing(mobile_client):
    """Un seul élément invalide au milieu ⇒ AUCUNE écriture (tout-ou-rien)."""
    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "TS0001")  # valide (Produit fabriqué + fiche)
    _seed(factory, "TS0002", statut="Contrôle qualité en cours")  # mauvais statut
    _seed(factory, "TS0003")  # valide

    response = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "stock",
            "items": [{"serial": "TS0001"}, {"serial": "TS0002"}, {"serial": "TS0003"}],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "rejected"
    statuses = {r["serial"]: r["status"] for r in payload["results"]}
    assert statuses == {"TS0001": "not_applied", "TS0002": "error", "TS0003": "not_applied"}
    codes = {r["serial"]: r["error_code"] for r in payload["results"]}
    assert codes["TS0002"] == "wrong_status"
    # Preuve : AUCUN des produits valides n'a bougé en stock.
    assert _product(factory, "TS0001").emplacement == ""
    assert _product(factory, "TS0003").emplacement == ""


def test_batch_status_unknown_target_is_400(mobile_client):
    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "TS0001")
    response = client.post(
        "/api/mobile/batch/status",
        json={"csrf_token": csrf, "target": "teleport", "items": [{"serial": "TS0001"}]},
    )
    assert response.status_code == 400
    assert response.json()["error_code"] == "batch_target_unsupported"


# --------------------------------------------------------------------------- #
# batch status — retour SAV (addendum C4)
# --------------------------------------------------------------------------- #

def test_batch_return_sav_transitions_shipped_products(mobile_client):
    """Addendum C4 : un lot EXPÉDIÉ passe en SAV, avec motif journalisé par produit."""
    from app.domain.models import ProductLog

    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "SV0001", statut="Expédié", emplacement="Client")
    _seed(factory, "SV0002", statut="Expédié", emplacement="Client")

    response = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "return_sav",
            "motif": "coque cassee",
            "items": [{"serial": "SV0001"}, {"serial": "SV0002", "motif": "ecran HS"}],
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert _product(factory, "SV0001").statut == "SAV"
    assert _product(factory, "SV0002").statut == "SAV"

    # Motif journalisé (motif de ligne prioritaire sur le motif de lot).
    db = factory()
    try:
        log = (
            db.query(ProductLog)
            .filter_by(serial="SV0002", action="status_changed")
            .order_by(ProductLog.id.desc())
            .first()
        )
        assert log is not None
        assert "ecran HS" in (log.nouvelle_valeur or "")
    finally:
        db.close()


def test_batch_return_sav_rejects_non_shipped_all_or_nothing(mobile_client):
    """Un produit non expédié dans le lot ⇒ rejet global, aucune transition."""
    client, factory = mobile_client
    csrf = _login(client, factory)
    _seed(factory, "SV0101", statut="Expédié", emplacement="Client")
    _seed(factory, "SV0102", statut="Stock", emplacement="Stock")  # pas expédié

    response = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "return_sav",
            "items": [{"serial": "SV0101"}, {"serial": "SV0102"}],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "rejected"
    codes = {r["serial"]: r["error_code"] for r in payload["results"]}
    assert codes["SV0102"] == "wrong_status"
    # Aucune écriture : le produit expédié n'a PAS basculé en SAV.
    assert _product(factory, "SV0101").statut == "Expédié"


def test_scan_check_shipped_exposes_secondary_actions(mobile_client):
    """Le contexte de scan d'un produit expédié porte ``secondary_actions``."""
    client, factory = mobile_client
    _login(client, factory)
    _seed(factory, "SV0201", statut="Expédié", emplacement="Client")
    payload = client.get("/api/mobile/scan/check", params={"sn": "SV0201"}).json()
    assert payload["secondary_actions"] == ["return_sav"]
