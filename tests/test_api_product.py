"""Tests d'integration de l'API produit (scan QR public et scan admin).

L'endpoint public ``/api/product`` est accessible sans authentification tant
que ``public_qr_enabled`` est vrai (valeur par defaut). ``/api/admin-scan``
exige une session valide.
"""

from __future__ import annotations


def _seed_product(session_factory, serial="GLA00001", produit="Capteur", statut="Stock"):
    from app.domain.models import Product

    db = session_factory()
    try:
        db.add(Product(serial=serial, produit=produit, statut=statut, date_fab="2026-01"))
        db.commit()
    finally:
        db.close()


def _seed_user(session_factory, username="alice", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def test_product_requires_serial(client):
    response = client.get("/api/product")
    assert response.status_code == 400


def test_product_rejects_invalid_serial(client):
    response = client.get("/api/product", params={"sn": "??!!"})
    assert response.status_code == 400


def test_product_unknown_serial_returns_not_found(client):
    response = client.get("/api/product", params={"sn": "GLA99999"})
    assert response.status_code == 200
    assert response.json() == {"not_found": True, "serial": "GLA99999"}


def test_product_known_serial_returns_public_fields(client, sqlite_session_factory):
    _seed_product(sqlite_session_factory)

    response = client.get("/api/product", params={"sn": "GLA00001"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["serial"] == "GLA00001"
    assert payload["produit"] == "Capteur"
    assert payload["statut"] == "Stock"
    # l'endpoint public n'expose pas de champs sensibles
    assert "client" not in payload
    assert "commentaire" not in payload


def test_product_serial_is_normalized_to_uppercase(client, sqlite_session_factory):
    _seed_product(sqlite_session_factory, serial="GLA00002", produit="Carte")

    response = client.get("/api/product", params={"sn": "gla00002"})
    assert response.status_code == 200
    assert response.json()["serial"] == "GLA00002"


def test_admin_scan_requires_authentication(client):
    response = client.get("/api/admin-scan", params={"sn": "GLA00001"})
    assert response.status_code == 401


def test_admin_scan_after_login_returns_status_payload(client, sqlite_session_factory):
    username, password = _seed_user(sqlite_session_factory, username="scan_admin")
    _seed_product(sqlite_session_factory)

    login = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert login.status_code == 200

    response = client.get("/api/admin-scan", params={"sn": "GLA00001"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "already_assigned"
    assert payload["user"] == username
