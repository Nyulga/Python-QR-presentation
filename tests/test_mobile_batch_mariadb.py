"""Atomicité des batchs mobiles PROUVÉE EN BASE (MariaDB) + migration 0023 (C4).

SQLite ne prouve pas un vrai rollback transactionnel de la même façon que le
moteur de production ; ces tests s'exécutent contre une MariaDB éphémère
(testcontainers, auto-skip sans Docker) :

- ``batch.status_transition`` TOUT-OU-RIEN : un élément invalide au milieu ⇒
  AUCUNE écriture (vérifié en base sur une session fraîche) ; lot valide ⇒
  appliqué et persisté ;
- QC multi-produits : échec sur un produit ⇒ les autres restent persistés
  (invariant « atomique par produit, partiel entre produits », via
  ``/api/mobile/quality/save``) ;
- idempotence : le rejeu ne réapplique pas l'opération (une seule ligne
  ``idempotency_keys``, un seul effet en base) ;
- migration 0023 : table + contrainte d'unicité + index créés puis supprimés au
  downgrade.
"""

from __future__ import annotations

import importlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings

pytest_plugins = ["conftest_mariadb"]

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_KEY = "22222222-2222-4222-8222-222222222222"


@pytest.fixture()
def mariadb_mobile_client(test_env, mariadb_engine, monkeypatch):
    """TestClient de l'app branché sur MariaDB via l'override de ``get_db``."""
    from sqlalchemy.orm import sessionmaker
    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth, "_login_guard", LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    )

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _reset(factory):
    from app.domain.models import IdempotencyKey, Product, ProductLog, QualityControl, User

    db = factory()
    try:
        db.query(ProductLog).delete()
        db.query(QualityControl).delete()
        db.query(IdempotencyKey).delete()
        db.query(Product).delete()
        db.query(User).filter(User.username == "mb_user").delete()
        db.commit()
    finally:
        db.close()


def _login(client, factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username="mb_user", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="operateur"))
        db.commit()
    finally:
        db.close()
    return client.post(
        "/api/mobile/login", json={"username": "mb_user", "password": "Sup3r-Secret-Pwd!"}
    ).json()["csrf_token"]


def _add_products(factory, serials, statut="Produit fabriqué", date_fab="2026-01", ordre="OF1"):
    from app.domain.models import Product

    db = factory()
    try:
        for serial in serials:
            db.add(
                Product(
                    serial=serial,
                    produit="Module",
                    statut=statut,
                    date_fab=date_fab,
                    ordre_fabrication=ordre,
                    emplacement="",
                )
            )
        db.commit()
    finally:
        db.close()


def _emplacement(factory, serial):
    from app.domain.models import Product

    db = factory()
    try:
        return db.query(Product).filter_by(serial=serial).one().emplacement
    finally:
        db.close()


def test_batch_status_rejection_writes_nothing_in_db(mariadb_mobile_client):
    client, factory = mariadb_mobile_client
    _reset(factory)
    csrf = _login(client, factory)
    _add_products(factory, ["MB0001", "MB0003"])  # valides
    _add_products(factory, ["MB0002"], statut="Contrôle qualité en cours")  # invalide (au milieu)

    response = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "stock",
            "items": [{"serial": "MB0001"}, {"serial": "MB0002"}, {"serial": "MB0003"}],
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"

    # Atomicité prouvée EN BASE : aucun des valides n'a été mis en stock.
    assert _emplacement(factory, "MB0001") == ""
    assert _emplacement(factory, "MB0003") == ""


def test_batch_status_success_persists_in_db(mariadb_mobile_client):
    client, factory = mariadb_mobile_client
    _reset(factory)
    csrf = _login(client, factory)
    _add_products(factory, ["MB0101", "MB0102"])

    response = client.post(
        "/api/mobile/batch/status",
        json={"csrf_token": csrf, "target": "stock", "items": [{"serial": "MB0101"}, {"serial": "MB0102"}]},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert _emplacement(factory, "MB0101") == "Stock"
    assert _emplacement(factory, "MB0102") == "Stock"


def test_batch_status_idempotent_replay_applies_once(mariadb_mobile_client):
    client, factory = mariadb_mobile_client
    _reset(factory)
    csrf = _login(client, factory)
    _add_products(factory, ["MB0201"])

    body = {"csrf_token": csrf, "target": "stock", "items": [{"serial": "MB0201"}]}
    first = client.post("/api/mobile/batch/status", json=body, headers={"Idempotency-Key": _KEY})
    replay = client.post("/api/mobile/batch/status", json=body, headers={"Idempotency-Key": _KEY})
    assert first.status_code == replay.status_code == 200
    assert replay.headers["X-Idempotent-Replayed"] == "true"
    assert replay.text == first.text

    from app.domain.models import IdempotencyKey, ProductLog

    db = factory()
    try:
        assert db.query(IdempotencyKey).filter_by(idempotency_key=_KEY).count() == 1
        # L'entrée en stock n'a été journalisée qu'UNE fois (pas de double effet).
        assert db.query(ProductLog).filter_by(action="stock_entry").count() == 1
    finally:
        db.close()


def test_batch_return_sav_all_or_nothing_in_db(mariadb_mobile_client):
    """Addendum C4 : retour SAV tout-ou-rien prouvé EN BASE + motif journalisé."""
    from app.domain.models import ProductLog

    client, factory = mariadb_mobile_client
    _reset(factory)
    csrf = _login(client, factory)
    _add_products(factory, ["SV9001", "SV9002"], statut="Expédié")

    # 1) Un produit non expédié ⇒ rejet global, aucune transition en base.
    _add_products(factory, ["SV9003"], statut="Stock")
    rejected = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "return_sav",
            "items": [{"serial": "SV9001"}, {"serial": "SV9003"}],
        },
    )
    assert rejected.json()["status"] == "rejected"
    db = factory()
    try:
        from app.domain.models import Product

        assert db.query(Product).filter_by(serial="SV9001").one().statut == "Expédié"
    finally:
        db.close()

    # 2) Lot homogène expédié ⇒ transition SAV appliquée + motif journalisé.
    ok = client.post(
        "/api/mobile/batch/status",
        json={
            "csrf_token": csrf,
            "target": "return_sav",
            "motif": "retour client",
            "items": [{"serial": "SV9001"}, {"serial": "SV9002"}],
        },
    )
    assert ok.json()["status"] == "ok"
    db = factory()
    try:
        from app.domain.models import Product

        assert db.query(Product).filter_by(serial="SV9001").one().statut == "SAV"
        assert db.query(Product).filter_by(serial="SV9002").one().statut == "SAV"
        log = (
            db.query(ProductLog)
            .filter_by(serial="SV9001", action="status_changed")
            .order_by(ProductLog.id.desc())
            .first()
        )
        assert log is not None and "retour client" in (log.nouvelle_valeur or "")
    finally:
        db.close()


def test_quality_save_partial_between_products(mariadb_mobile_client):
    """QC multi-produits : échec sur un produit ⇒ l'autre reste persisté."""
    from app.domain.models import Product, QualityControl

    client, factory = mariadb_mobile_client
    _reset(factory)
    csrf = _login(client, factory)

    db = factory()
    try:
        db.add(Product(serial="QP0001", produit="Module fini", statut="Contrôle qualité en cours"))
        # Produit NON affecté → l'item sera en erreur (sous-ensemble requis).
        db.add(Product(serial="QP0002", produit="Numéro de série non affecté", statut="Contrôle qualité en cours"))
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/mobile/quality/save",
        json={
            "csrf_token": csrf,
            "items": [
                {"serial": "QP0001", "controle_visuel": "ok", "controle_fonctionnel": "ok", "controle_etiquette": "ok"},
                {"serial": "QP0002", "controle_visuel": "ok"},
            ],
        },
    )
    assert response.status_code == 200
    assert response.json()["errors"]  # QP0002 en erreur

    db = factory()
    try:
        # Le produit valide a bien son contrôle persisté (partiel entre produits).
        assert db.query(QualityControl).filter_by(serial="QP0001").count() == 1
        # Le produit fautif n'a rien enregistré.
        assert db.query(QualityControl).filter_by(serial="QP0002").count() == 0
    finally:
        db.close()


@pytest.mark.integration
def test_migration_0023_creates_and_reverts():
    """Migration 0023 : table + unicité + index créés à l'upgrade, retirés au downgrade."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        import os

        os.environ.update(
            APSYS_DB_HOST=url.host or "127.0.0.1",
            APSYS_DB_PORT=str(url.port or 3306),
            APSYS_DB_NAME=url.database or "test",
            APSYS_DB_USER=url.username or "test",
            APSYS_DB_PASS=url.password or "test",
            APSYS_SECRET_KEY="idempotency-migration-secret-key-0123456789",
        )
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        import pathlib

        root = pathlib.Path(__file__).resolve().parent.parent
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            command.upgrade(cfg, "0023_idempotency_keys")
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert "idempotency_keys" in tables
                # Contrainte d'unicité (scope_user_id, endpoint, idempotency_key).
                uniques = set(
                    conn.execute(
                        text(
                            "SELECT constraint_name FROM information_schema.table_constraints "
                            "WHERE table_schema = DATABASE() AND table_name = 'idempotency_keys' "
                            "AND constraint_type = 'UNIQUE'"
                        )
                    ).scalars()
                )
                assert "uq_idempotency_scope_key" in uniques
                # Index de purge sur expires_at.
                indexes = set(
                    conn.execute(
                        text(
                            "SELECT index_name FROM information_schema.statistics "
                            "WHERE table_schema = DATABASE() AND table_name = 'idempotency_keys'"
                        )
                    ).scalars()
                )
                assert "ix_idempotency_expires_at" in indexes

            command.downgrade(cfg, "0022_document_counters")
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert "idempotency_keys" not in tables
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
