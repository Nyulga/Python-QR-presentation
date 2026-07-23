"""Intégration de la route web ``POST /logistique/ship`` après extraction du cas
d'usage ``expedier_produits`` (couche application).

Prouve le câblage route → use-case de bout en bout (login, CSRF, expédition,
redirection) : la route ne fait plus que présentation + délégation, la
transaction vit dans ``app/application/logistique/expedier_produits.py``.
Réutilise les fixtures ``client`` / ``sqlite_session_factory`` de conftest.
"""

from __future__ import annotations

import re

import pytest


def _seed_user(factory, username="ship_user", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


@pytest.mark.slow
def test_web_ship_route_ships_selected_product(client, sqlite_session_factory):
    """La route expédie le produit coché : statut « Expédié » et redirection 303."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, SHIPPED_STATUS, STOCK_LOCATION
    from app.domain.models import Product

    username, password = _seed_user(sqlite_session_factory)
    db = sqlite_session_factory()
    try:
        # « client » est le seul champ système logistique obligatoire par défaut :
        # on le renseigne pour que la validation _prepare passe.
        db.add(
            Product(
                serial="WS0001",
                produit="T4",
                statut=FINISHED_MANUFACTURING_STATUS,
                emplacement=STOCK_LOCATION,
                client="ACME",
            )
        )
        db.commit()
    finally:
        db.close()

    login = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    page = client.get("/logistique")
    assert page.status_code == 200
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/logistique/ship",
        data={
            "csrf_token": token,
            "serial[]": "WS0001",
            "order_number": "CMD-SHIP-1",
            "logistique_sysfield_client_batch": "ACME",
        },
        follow_redirects=False,
    )
    assert response.status_code in (302, 303), response.text
    assert "/logistique" in response.headers["location"]

    db = sqlite_session_factory()
    try:
        product = db.query(Product).filter_by(serial="WS0001").one()
        assert product.statut == SHIPPED_STATUS
    finally:
        db.close()


@pytest.mark.slow
def test_web_ship_route_blocks_without_order_number(client, sqlite_session_factory):
    """Numéro de commande manquant : la validation bloque, aucune expédition."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION
    from app.domain.models import Product

    username, password = _seed_user(sqlite_session_factory)
    db = sqlite_session_factory()
    try:
        db.add(
            Product(
                serial="WS0002",
                produit="T4",
                statut=FINISHED_MANUFACTURING_STATUS,
                emplacement=STOCK_LOCATION,
                client="ACME",
            )
        )
        db.commit()
    finally:
        db.close()

    login = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert login.status_code == 200, login.text
    page = client.get("/logistique")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    response = client.post(
        "/logistique/ship",
        data={"csrf_token": token, "serial[]": "WS0002"},  # pas de order_number
        follow_redirects=False,
    )
    assert response.status_code in (302, 303)

    db = sqlite_session_factory()
    try:
        product = db.query(Product).filter_by(serial="WS0002").one()
        # Non expédié : statut inchangé.
        assert product.statut == FINISHED_MANUFACTURING_STATUS
    finally:
        db.close()
