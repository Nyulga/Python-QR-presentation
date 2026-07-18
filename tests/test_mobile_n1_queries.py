"""Preuve anti-N+1 par COMPTAGE de requêtes SQL (durcissement C4).

Deux surfaces mobiles construisaient un payload en bouclant ``values_for_product``
(une requête ``product_custom_field_values`` PAR produit) : la construction des
entrées du bon de livraison (``/mobile/ship``) et de la fiche de fin de
fabrication (``/mobile/manufacturing/save``). Le C4 remplace ces boucles par un
seul ``values_for_products`` (UNE requête pour tout le lot).

Ces tests instrumentent le moteur SQLAlchemy et prouvent :
1. la primitive ``values_for_products`` émet exactement UNE requête, quel que soit
   le nombre d'identifiants (garde de non-régression du mécanisme du correctif) ;
2. sur ``/mobile/manufacturing/save``, ajouter N produits n'ajoute PAS de requête
   de valeurs de champs par produit pour la construction de la fiche — la pente
   par produit est ≤ 1 (lecture de validation résiduelle), pas ≤ 2 comme avec
   l'ancienne double boucle. Cf. STATUS §C4 (mesure avant/après).

Harnais SQLite sans lifespan.
"""

from __future__ import annotations

import importlib

import pytest
from sqlalchemy import event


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


class _CustomValueQueryCounter:
    """Compte les SELECT touchant ``product_custom_field_values`` sur un moteur."""

    def __init__(self, engine):
        self.engine = engine
        self.count = 0

    def __enter__(self):
        event.listen(self.engine, "before_cursor_execute", self._on_exec)
        return self

    def __exit__(self, *exc):
        event.remove(self.engine, "before_cursor_execute", self._on_exec)

    def _on_exec(self, conn, cursor, statement, parameters, context, executemany):
        low = statement.lower()
        if low.lstrip().startswith("select") and "product_custom_field_values" in low:
            self.count += 1


def _engine(factory):
    return factory.kw["bind"]


def test_values_for_products_is_single_query(sqlite_session_factory):
    """``values_for_products([N ids])`` = 1 requête, indépendamment de N.

    C'est le mécanisme sur lequel reposent les deux correctifs d'endpoint : là où
    le code bouclait ``values_for_product`` (N requêtes), il appelle désormais
    cette primitive (1 requête). L'ancien motif aurait donné N.
    """
    from app.domain.models import Product
    from app.domain.repositories import ProductFieldRepository

    db = sqlite_session_factory()
    try:
        ids = []
        for i in range(40):
            p = Product(serial=f"N1{i:04d}", produit="Module", statut="Stock")
            db.add(p)
            db.flush()
            ids.append(p.id)
        db.commit()

        with _CustomValueQueryCounter(_engine(sqlite_session_factory)) as counter:
            ProductFieldRepository(db).values_for_products(ids)
        assert counter.count == 1

        with _CustomValueQueryCounter(_engine(sqlite_session_factory)) as counter:
            ProductFieldRepository(db).values_for_products(ids[:2])
        assert counter.count == 1
    finally:
        db.close()


def _login(client, factory, username="n1", role="operateur"):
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


def _run_manufacturing_save(client, factory, csrf, serials):
    from app.domain.models import Product, QualityControl

    db = factory()
    try:
        for serial in serials:
            db.add(Product(serial=serial, produit="Module", statut="Fiche de fin de fab"))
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

    items = [{"serial": s, "date_fab": "2026-06-01", "ordre_fabrication": "OF-9"} for s in serials]
    with _CustomValueQueryCounter(_engine(factory)) as counter:
        response = client.post(
            "/api/mobile/manufacturing/save", json={"csrf_token": csrf, "items": items}
        )
    assert response.status_code == 200
    assert response.json()["message"].startswith(f"{len(serials)} fiche(s)")
    return counter.count


def test_manufacturing_save_sheet_building_is_not_per_product(mobile_client):
    """La construction de la fiche ne rescanne plus les valeurs par produit.

    On mesure le nombre de requêtes ``product_custom_field_values`` pour 3 puis 6
    produits. Ajouter 3 produits n'ajoute qu'≤ 3 requêtes (la lecture de validation
    résiduelle, 1 par produit) — et NON 6 comme le ferait la double boucle d'avant
    (validation + construction de fiche, 2 par produit). La construction de fiche
    est donc bien passée à UNE requête de lot (``values_for_products``).
    """
    client, factory = mobile_client
    csrf = _login(client, factory)

    small = _run_manufacturing_save(client, factory, csrf, [f"S3{i:04d}" for i in range(3)])
    large = _run_manufacturing_save(client, factory, csrf, [f"S6{i:04d}" for i in range(6)])

    added_products = 6 - 3
    assert (large - small) <= added_products, (small, large)
