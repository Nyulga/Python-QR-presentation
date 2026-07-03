"""Happy-path *write* de ``POST /api/mobile/quality/save`` sur MariaDB réelle.

Ce parcours ne peut pas tourner sur SQLite : l'enregistrement du contrôle passe
par un upsert MySQL (``mysql_insert().on_duplicate_key_update``, quality.py:672).
On le teste donc de bout en bout (routage + session + CSRF + upsert + transition
de statut) contre une MariaDB éphémère (testcontainers).

Auto-skip si Docker est absent (cf. conftest_mariadb.py). Les chemins d'erreur
de quality/save (400, produit non affecté) restent couverts en SQLite dans
tests/test_mobile_workflows.py.
"""

from __future__ import annotations

import importlib

import pytest

# Enregistre les fixtures MariaDB (mariadb_engine) auprès de pytest.
pytest_plugins = ["conftest_mariadb"]


@pytest.fixture()
def mariadb_mobile_client(test_env, mariadb_engine, monkeypatch):
    """TestClient de l'app branché sur MariaDB via l'override de ``get_db``.

    Réinitialise aussi le rate-limiter de login (singleton module) pour éviter
    un 429 si d'autres tests ont déjà consommé le quota depuis la même IP.
    """
    from sqlalchemy.orm import sessionmaker
    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.core.login_rate_guard import LoginRateGuard

    api_auth = importlib.import_module("app.api.routes.auth")
    monkeypatch.setattr(
        api_auth,
        "_login_guard",
        LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300),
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


def _login(client, factory, username="mariadb_qc", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="operateur"))
        db.commit()
    finally:
        db.close()
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return response.json()["csrf_token"]


def test_quality_save_records_control_end_to_end(mariadb_mobile_client):
    """Contrôle legacy (visuel/fonctionnel/étiquette) → upsert persisté + statut mis à jour."""
    from app.domain.models import Product, QualityControl

    client, factory = mariadb_mobile_client
    csrf = _login(client, factory)

    serial = "QSAVE-001"
    db = factory()
    try:
        db.add(Product(serial=serial, produit="Module fini", statut="Contrôle qualité en cours"))
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/mobile/quality/save",
        json={
            "csrf_token": csrf,
            "items": [
                {
                    "serial": serial,
                    "controle_visuel": "ok",
                    "controle_fonctionnel": "ok",
                    "controle_etiquette": "ok",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json()["message"].startswith("1 controle(s)")

    db = factory()
    try:
        controls = db.query(QualityControl).filter_by(serial=serial).all()
        assert len(controls) == 1
        assert controls[0].controle_visuel == "ok"
        # Le produit a quitté le statut initial (transition pilotée par le serveur).
        product = db.query(Product).filter_by(serial=serial).one()
        assert product.statut != "Contrôle qualité en cours"
    finally:
        db.close()


def test_quality_save_logs_overwrite_when_already_advanced(mariadb_mobile_client):
    """Rescan QC d'un produit déjà « Produit fabriqué » → log de réécriture tracé."""
    from app.domain.models import Product, ProductLog

    client, factory = mariadb_mobile_client
    csrf = _login(client, factory, username="mariadb_qc2")

    serial = "QSAVE-002"
    db = factory()
    try:
        db.add(Product(serial=serial, produit="Module fini", statut="Produit fabriqué"))
        db.commit()
    finally:
        db.close()

    response = client.post(
        "/api/mobile/quality/save",
        json={
            "csrf_token": csrf,
            "items": [{"serial": serial, "controle_visuel": "ok"}],
        },
    )
    assert response.status_code == 200

    db = factory()
    try:
        overwrite_logs = (
            db.query(ProductLog)
            .filter_by(serial=serial, action="controle_qualite_reecriture")
            .all()
        )
        assert len(overwrite_logs) == 1
    finally:
        db.close()
