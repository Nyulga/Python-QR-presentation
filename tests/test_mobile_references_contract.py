"""Contrat mobile Références (points a/b du contrat C15) — v2.40.0.

Fige la forme des endpoints ``/api/mobile/*`` dont l'APK (lot M20) a besoin :
- (a) session (``login`` / ``me``) : ``references`` (liste à plat) + ``reference_tree``
  (map ``sous_ensemble_id -> [références actives]``) ; archivées exclues ;
- (b) ``GET /scan/check`` : ``reference_id`` / ``reference_code`` /
  ``reference_designation`` **au niveau racine**, toujours présents (``null`` / ``""``
  tant que le n° n'est pas affecté).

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
        api_auth,
        "_login_guard",
        LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300),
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
        yield client
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        client.close()


def _login(mobile_client, session_factory, username="mobile_ref", password="Sup3r-Secret-Pwd!"):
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
    return response.json()


def _seed_reference(session_factory, *, category_id, category_name, code, designation, is_active=True):
    from conftest import commercial_ref_id

    from app.domain.models import Category, Reference

    db = session_factory()
    try:
        if not db.query(Category).filter_by(id=category_id).first():
            db.add(Category(id=category_id, nom=category_name))
            db.flush()
        db.add(
            Reference(
                sous_ensemble_id=category_id,
                code=code,
                designation=designation,
                # v1.2.0 : lien commercial NOT NULL (le contrat mobile, lui,
                # reste 100 % article — aucune modification APK).
                commercial_reference_id=commercial_ref_id(db, code, designation),
                is_active=is_active,
            )
        )
        db.commit()
        return db.query(Reference).filter_by(code=code).one().id
    finally:
        db.close()


def _seed_product(session_factory, *, serial, produit="Tête T4", statut="Contrôle qualité en cours", reference_id=None):
    from app.domain.models import Product

    db = session_factory()
    try:
        db.add(Product(serial=serial, produit=produit, statut=statut, reference_id=reference_id))
        db.commit()
    finally:
        db.close()


def _seed_category(session_factory, *, category_id, nom):
    from app.domain.models import Category

    db = session_factory()
    try:
        if not db.query(Category).filter_by(id=category_id).first():
            db.add(Category(id=category_id, nom=nom))
            db.commit()
    finally:
        db.close()


def _save(mobile_client, csrf, **payload):
    return mobile_client.post("/api/mobile/product/save", json={"csrf_token": csrf, **payload})


# --------------------------------------------------------------------------- #
# Point c : référence obligatoire à l'affectation (400 / 400 / 409)
# --------------------------------------------------------------------------- #

def test_save_requires_reference_when_subset_has_references(mobile_client, sqlite_session_factory):
    _seed_reference(sqlite_session_factory, category_id=2, category_name="Tête T4", code="TP458N", designation="T4")
    _seed_product(sqlite_session_factory, serial="PC0001")  # non affecté
    csrf = _login(mobile_client, sqlite_session_factory)["csrf_token"]
    r = _save(mobile_client, csrf, serial="PC0001", sous_ensemble_id="2")  # pas de reference_id
    assert r.status_code == 400
    assert "obligatoire" in r.json()["error"].lower()


def test_save_rejects_reference_from_other_subset(mobile_client, sqlite_session_factory):
    _seed_reference(sqlite_session_factory, category_id=2, category_name="Tête T4", code="TP458N", designation="T4")
    _seed_product(sqlite_session_factory, serial="PC0002")
    csrf = _login(mobile_client, sqlite_session_factory)["csrf_token"]
    r = _save(mobile_client, csrf, serial="PC0002", sous_ensemble_id="2", reference_id=99999)
    assert r.status_code == 400
    assert "invalide" in r.json()["error"].lower()


def test_save_409_when_subset_has_no_active_reference(mobile_client, sqlite_session_factory):
    _seed_category(sqlite_session_factory, category_id=5, nom="Sous-ensemble sans réf")
    _seed_product(sqlite_session_factory, serial="PC0003")
    csrf = _login(mobile_client, sqlite_session_factory)["csrf_token"]
    r = _save(mobile_client, csrf, serial="PC0003", sous_ensemble_id="5")
    assert r.status_code == 409
    assert "aucune référence" in r.json()["error"].lower()


def test_save_archived_reference_still_counts_as_no_active(mobile_client, sqlite_session_factory):
    # Sous-ensemble dont la seule référence est archivée => 409 (aucune ACTIVE).
    _seed_reference(sqlite_session_factory, category_id=6, category_name="Tête T3", code="TPARX", designation="x", is_active=False)
    _seed_product(sqlite_session_factory, serial="PC0004")
    csrf = _login(mobile_client, sqlite_session_factory)["csrf_token"]
    r = _save(mobile_client, csrf, serial="PC0004", sous_ensemble_id="6")
    assert r.status_code == 409


# --------------------------------------------------------------------------- #
# (a) session : references + reference_tree
# --------------------------------------------------------------------------- #

def test_login_session_exposes_reference_cascade(mobile_client, sqlite_session_factory):
    _seed_reference(
        sqlite_session_factory, category_id=2, category_name="Tête T4",
        code="TP458N", designation="T4 - Tête 4 spots CCT",
    )
    payload = _login(mobile_client, sqlite_session_factory)

    assert "references" in payload and "reference_tree" in payload
    assert "TP458N" in [r["code"] for r in payload["references"]]

    # arbre indexé par sous_ensemble_id (clé JSON sérialisée en chaîne)
    node = payload["reference_tree"].get("2") or payload["reference_tree"].get(2)
    assert node and any(r["code"] == "TP458N" for r in node)

    # objet référence figé (C15)
    ref = payload["references"][0]
    for key in ("id", "sous_ensemble_id", "family_id", "code", "designation", "is_active"):
        assert key in ref


def test_login_session_excludes_archived_reference(mobile_client, sqlite_session_factory):
    _seed_reference(
        sqlite_session_factory, category_id=3, category_name="Tête T3",
        code="TPARCH", designation="archivée", is_active=False,
    )
    payload = _login(mobile_client, sqlite_session_factory)
    assert "TPARCH" not in [r["code"] for r in payload["references"]]


# --------------------------------------------------------------------------- #
# (b) scan/check : champs référence au niveau racine
# --------------------------------------------------------------------------- #

def test_scan_check_exposes_reference_fields_when_assigned(mobile_client, sqlite_session_factory):
    rid = _seed_reference(
        sqlite_session_factory, category_id=2, category_name="Tête T4",
        code="TP458N", designation="T4 - Tête 4 spots CCT",
    )
    _seed_product(sqlite_session_factory, serial="RF0001", reference_id=rid)
    _login(mobile_client, sqlite_session_factory)

    payload = mobile_client.get("/api/mobile/scan/check", params={"sn": "RF0001"}).json()
    assert payload["reference_id"] == rid
    assert payload["reference_code"] == "TP458N"
    assert payload["reference_designation"] == "T4 - Tête 4 spots CCT"


def test_scan_check_reference_fields_present_but_empty_when_unknown(mobile_client, sqlite_session_factory):
    _login(mobile_client, sqlite_session_factory)
    payload = mobile_client.get("/api/mobile/scan/check", params={"sn": "NOPE999"}).json()
    # toujours présents, vides quand rien n'est affecté
    assert payload["reference_id"] is None
    assert payload["reference_code"] == ""
    assert payload["reference_designation"] == ""
