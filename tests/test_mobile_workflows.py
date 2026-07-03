"""Tests de non-régression du contrat des endpoints atelier mobiles (Lot A).

Couvre les parcours critiques jusqu'ici non testés côté API :
- ``GET /api/mobile/scan/check`` (routage next_action) ;
- ``GET /api/mobile/manufacturing`` (contexte fin de fab / stock) ;
- ``POST /api/mobile/manufacturing/save`` (fin de fabrication) ;
- ``POST /api/mobile/manufacturing/stock`` (mise en stock) ;
- ``GET /api/mobile/quality`` (contexte contrôle qualité) ;
- ``POST /api/mobile/quality/save`` (enregistrement contrôle).

Harnais SQLite sans lifespan (cf. test_mobile_logistique / test_mobile_resolve_token).
On fige les invariants de contrat (codes HTTP, forme du payload, pièges batch)
plutôt que les détails d'implémentation, pour rester robuste au refactor SOLID.
"""

from __future__ import annotations

import importlib

import pytest


@pytest.fixture(autouse=True)
def _fresh_login_guard(monkeypatch):
    """Réinitialise le rate-limiter de login (singleton module) à chaque test.

    Sans cela, les connexions répétées depuis la même IP de test épuisent le
    quota et renvoient 429 (cf. test_login_ratelimit pour le pattern monkeypatch).
    """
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


def _login(mobile_client, session_factory, username="mobile_wf", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="operateur"))
        db.commit()
    finally:
        db.close()
    response = mobile_client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200
    return response.json()["csrf_token"]


def _seed_product(
    session_factory,
    *,
    serial,
    produit="Module fini",
    statut="Contrôle qualité en cours",
    emplacement="",
    date_fab="",
    ordre_fabrication="",
):
    from app.domain.models import Product

    db = session_factory()
    try:
        db.add(
            Product(
                serial=serial,
                produit=produit,
                statut=statut,
                emplacement=emplacement,
                date_fab=date_fab,
                ordre_fabrication=ordre_fabrication,
            )
        )
        db.commit()
    finally:
        db.close()


def _seed_quality_ok(session_factory, serial):
    from app.domain.models import QualityControl

    db = session_factory()
    try:
        db.add(
            QualityControl(
                serial=serial,
                resultat="ok",
                controle_visuel="ok",
                controle_fonctionnel="ok",
                controle_etiquette="ok",
            )
        )
        db.commit()
    finally:
        db.close()


def _product(session_factory, serial):
    from app.domain.models import Product

    db = session_factory()
    try:
        return db.query(Product).filter_by(serial=serial).one()
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# scan/check
# --------------------------------------------------------------------------- #

def test_scan_check_requires_auth(mobile_client):
    assert mobile_client.get("/api/mobile/scan/check", params={"sn": "AA0001"}).status_code == 401


def test_scan_check_empty_serial_is_400(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": ""})
    assert response.status_code == 400
    assert response.json()["error"] == "Aucun numero."


def test_scan_check_unknown_serial(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "ZZ9999"})
    assert response.status_code == 200
    assert response.json()["status"] == "new"


def test_scan_check_unassigned_needs_product_type(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    _seed_product(
        sqlite_session_factory,
        serial="UN0001",
        produit="Numéro de série non affecté",
    )
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "UN0001"})
    assert response.status_code == 200
    assert response.json()["needs_product_type"] is True


def test_scan_check_no_overwrite_warning_when_pristine(mobile_client, sqlite_session_factory):
    """Produit affecté sans QC ni statut avancé → pas d'avertissement de réécriture."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="WARN000", statut="Contrôle qualité en cours")
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "WARN000"})
    assert response.status_code == 200
    assert response.json()["warn_quality_overwrite"] is False


def test_scan_check_warns_when_quality_recorded(mobile_client, sqlite_session_factory):
    """QC déjà enregistré (ok/ko) → warn_quality_overwrite=True + raison."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="WARN001", statut="Contrôle qualité en cours")
    _seed_quality_ok(sqlite_session_factory, "WARN001")
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "WARN001"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["warn_quality_overwrite"] is True
    assert payload["warn_quality_reason"]


def test_scan_check_warns_when_status_advanced(mobile_client, sqlite_session_factory):
    """Statut avancé (Produit fabriqué) sans QC → avertissement quand même."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="WARN002", statut="Produit fabriqué")
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "WARN002"})
    assert response.status_code == 200
    assert response.json()["warn_quality_overwrite"] is True


def test_scan_check_non_conforming_next_action(mobile_client, sqlite_session_factory):
    """Un produit « Non conforme » route toujours vers next_action=non_conforming."""
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="NC0001", statut="Non conforme")
    response = mobile_client.get("/api/mobile/scan/check", params={"sn": "NC0001"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["needs_product_type"] is False
    assert payload["non_conforming"] is True
    assert payload["next_action"] == "non_conforming"


# --------------------------------------------------------------------------- #
# manufacturing (GET)
# --------------------------------------------------------------------------- #

def test_manufacturing_context_shape(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    response = mobile_client.get("/api/mobile/manufacturing")
    assert response.status_code == 200
    payload = response.json()
    for key in (
        "pending_products",
        "ready_stock_products",
        "production_fields",
        "specific_production_fields_by_serial",
        "finished_manufacturing_status",
        "stock_status",
    ):
        assert key in payload
    assert payload["stock_status"] == "Stock"


# --------------------------------------------------------------------------- #
# manufacturing/save (fin de fabrication)
# --------------------------------------------------------------------------- #

def test_manufacturing_save_missing_items_is_400(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    response = mobile_client.post("/api/mobile/manufacturing/save", json={"csrf_token": csrf})
    assert response.status_code == 400


def test_manufacturing_save_missing_dates_collects_error(mobile_client, sqlite_session_factory):
    """Item sans date/ordre → erreur par ligne, succès partiel (pas d'échec global)."""
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="FF0001")
    response = mobile_client.post(
        "/api/mobile/manufacturing/save",
        json={"csrf_token": csrf, "items": [{"serial": "FF0001", "ordre_fabrication": "OF-1"}]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert any("obligatoires" in err for err in payload["errors"])
    assert payload["message"].startswith("0 fiche(s)")


def test_manufacturing_save_finalizes_when_quality_ok(mobile_client, sqlite_session_factory):
    """CQ OK + statut « Fiche de fin de fab » → fin de fab validée, produit fabriqué."""
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="FF0002", statut="Fiche de fin de fab")
    _seed_quality_ok(sqlite_session_factory, "FF0002")
    response = mobile_client.post(
        "/api/mobile/manufacturing/save",
        json={
            "csrf_token": csrf,
            "items": [
                {"serial": "FF0002", "date_fab": "2026-06-01", "ordre_fabrication": "OF-2"}
            ],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["message"].startswith("1 fiche(s)")
    assert payload["errors"] == []
    product = _product(sqlite_session_factory, "FF0002")
    assert product.statut == "Produit fabriqué"
    assert product.date_fab == "2026-06-01"


# --------------------------------------------------------------------------- #
# manufacturing/stock (mise en stock)
# --------------------------------------------------------------------------- #

def test_manufacturing_stock_missing_items_is_400(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    assert (
        mobile_client.post("/api/mobile/manufacturing/stock", json={"csrf_token": csrf}).status_code
        == 400
    )


def test_manufacturing_stock_rejects_wrong_status(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="ST0001", statut="Contrôle qualité en cours")
    response = mobile_client.post(
        "/api/mobile/manufacturing/stock",
        json={"csrf_token": csrf, "items": [{"serial": "ST0001"}]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert any("statut fin de fabrication requis" in err for err in payload["errors"])
    assert payload["message"].startswith("0 produit(s)")


def test_manufacturing_stock_moves_finished_product(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_product(
        sqlite_session_factory,
        serial="ST0002",
        statut="Produit fabriqué",
        date_fab="2026-06-01",
        ordre_fabrication="OF-3",
    )
    response = mobile_client.post(
        "/api/mobile/manufacturing/stock",
        json={"csrf_token": csrf, "items": [{"serial": "ST0002"}]},
    )
    assert response.status_code == 200
    assert response.json()["message"].startswith("1 produit(s)")
    assert _product(sqlite_session_factory, "ST0002").emplacement == "Stock"


# --------------------------------------------------------------------------- #
# quality (GET + save)
# --------------------------------------------------------------------------- #

def test_quality_context_requires_auth(mobile_client):
    assert mobile_client.get("/api/mobile/quality").status_code == 401


def test_quality_context_shape(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    _seed_product(sqlite_session_factory, serial="QC0001")
    response = mobile_client.get("/api/mobile/quality", params={"sns": "QC0001"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["quality_ok"] == "ok"
    assert [row["serial"] for row in payload["products"]] == ["QC0001"]


def test_quality_save_missing_items_is_400(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    assert (
        mobile_client.post("/api/mobile/quality/save", json={"csrf_token": csrf}).status_code == 400
    )


def test_quality_save_unassigned_product_is_rejected(mobile_client, sqlite_session_factory):
    csrf = _login(mobile_client, sqlite_session_factory)
    _seed_product(
        sqlite_session_factory, serial="QC0002", produit="Numéro de série non affecté"
    )
    response = mobile_client.post(
        "/api/mobile/quality/save",
        json={"csrf_token": csrf, "items": [{"serial": "QC0002", "controle_visuel": "ok"}]},
    )
    assert response.status_code == 200
    assert any("sous-ensemble" in err for err in response.json()["errors"])


# NB : le happy-path *write* de quality/save passe par un upsert MySQL
# (mysql_insert().on_duplicate_key_update, quality.py:672) non exécutable sur
# SQLite. Il est couvert de bout en bout (HTTP) dans
# tests/test_mobile_quality_save_mariadb.py (auto-skip sans Docker).
