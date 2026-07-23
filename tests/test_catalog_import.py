"""Import catalogue : création de références par fichier CSV/XLSX (Lot 4A).

Couvre les 3 couches :
- ``ExcelParser`` / ``GenericCsvParser`` (domaine, purs, sans logique métier) ;
- ``importer_references_catalogue`` (application : créée / déjà présente / rejetée) ;
- routes ``GET``/``POST /products/references/import`` (droits superadmin, D5).
"""

from __future__ import annotations

import importlib
import io
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings


# ─────────────────────────── ExcelParser (domaine, pur) ───────────────────────────

def _xlsx_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    for row in rows:
        ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def test_excel_parser_normalizes_headers_and_reads_rows():
    from app.domain.services import ExcelParser

    data = _xlsx_bytes(
        ["Sous-Ensemble", "Référence", "Désignation"],
        [["Tete", "TPN52", "Tete T4 CCT"], ["Rallonge", "RAL10", "Rallonge courte"]],
    )
    rows = ExcelParser().parse(data)
    assert rows == [
        {"sous_ensemble": "Tete", "référence": "TPN52", "désignation": "Tete T4 CCT"},
        {"sous_ensemble": "Rallonge", "référence": "RAL10", "désignation": "Rallonge courte"},
    ]


def test_excel_parser_skips_blank_rows_and_handles_numeric_cells():
    from app.domain.services import ExcelParser

    data = _xlsx_bytes(
        ["reference", "designation"],
        [["REF1", "Un"], [None, None], ["REF2", 42]],
    )
    rows = ExcelParser().parse(data)
    assert rows == [
        {"reference": "REF1", "designation": "Un"},
        {"reference": "REF2", "designation": "42"},
    ]


def test_excel_parser_empty_sheet_returns_empty_list():
    from app.domain.services import ExcelParser

    data = _xlsx_bytes(["a", "b"], [])
    assert ExcelParser().parse(data) == []


# ─────────────────────────── GenericCsvParser (domaine, pur) ───────────────────────────

def test_generic_csv_parser_normalizes_headers():
    from app.domain.services import GenericCsvParser

    csv_text = "sous_ensemble;reference;designation\nTete;TPN52;Tete T4 CCT\n"
    rows = GenericCsvParser().parse(csv_text)
    assert rows == [{"sous_ensemble": "Tete", "reference": "TPN52", "designation": "Tete T4 CCT"}]


def test_generic_csv_parser_handles_comma_delimiter_and_bom():
    from app.domain.services import GenericCsvParser

    csv_text = "﻿Reference,Designation\nABC,Un widget\n"
    rows = GenericCsvParser().parse(csv_text)
    assert rows == [{"reference": "ABC", "designation": "Un widget"}]


def test_generic_csv_parser_empty_returns_empty_list():
    from app.domain.services import GenericCsvParser

    assert GenericCsvParser().parse("") == []


# ─────────────────────────── importer_references_catalogue (application) ───────────────────────────

@pytest.fixture()
def catalog_env(sqlite_session_factory):
    from app.core.security import hash_password
    from app.domain.models import Category, ProductFamily, User

    db = sqlite_session_factory()
    family = ProductFamily(name="Muza")
    db.add(family)
    db.flush()
    cat_tete = Category(nom="Tete", family_id=family.id)
    cat_rallonge = Category(nom="Rallonge", family_id=family.id)
    db.add_all([cat_tete, cat_rallonge])
    user = User(username="super1", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="superadmin")
    db.add(user)
    db.commit()
    try:
        yield db, user, cat_tete, cat_rallonge
    finally:
        db.close()


def test_import_creates_new_reference(catalog_env):
    from app.application.catalogue import importer_references_catalogue
    from app.domain.repositories import ReferenceRepository

    db, user, cat_tete, _ = catalog_env
    rows = [{"sous_ensemble": "Tete", "reference": "TPN52", "designation": "Tete T4 CCT"}]
    summary = importer_references_catalogue(db, user, rows)
    assert [r["code"] for r in summary["created"]] == ["TPN52"]
    assert summary["already_present"] == []
    assert summary["rejected"] == []
    ref = ReferenceRepository(db).by_code("TPN52")
    assert ref is not None
    assert ref["designation"] == "Tete T4 CCT"
    assert ref["sous_ensemble_id"] == cat_tete.id


def test_import_does_not_overwrite_existing_designation(catalog_env):
    """Une référence déjà présente n'est PAS modifiée (pas d'écrasement silencieux)."""
    from app.application.catalogue import importer_references_catalogue
    from app.domain.repositories import ReferenceRepository

    db, user, cat_tete, _ = catalog_env
    ReferenceRepository(db).add(cat_tete.id, "TPN52", "Designation originale")
    db.commit()

    rows = [{"sous_ensemble": "Tete", "reference": "TPN52", "designation": "NOUVELLE designation"}]
    summary = importer_references_catalogue(db, user, rows)
    assert summary["created"] == []
    assert [r["code"] for r in summary["already_present"]] == ["TPN52"]

    ref = ReferenceRepository(db).by_code("TPN52")
    assert ref["designation"] == "Designation originale"


def test_import_rejects_unknown_sous_ensemble(catalog_env):
    from app.application.catalogue import importer_references_catalogue

    db, user, _, _ = catalog_env
    rows = [{"sous_ensemble": "Inconnu", "reference": "XYZ", "designation": "Test"}]
    summary = importer_references_catalogue(db, user, rows)
    assert summary["created"] == []
    assert len(summary["rejected"]) == 1
    assert "introuvable" in summary["rejected"][0]["reason"]
    # L'import ne crée JAMAIS de sous-ensemble.
    from app.domain.models import Category

    assert db.query(Category).filter_by(nom="Inconnu").first() is None


def test_import_rejects_missing_code_or_subset(catalog_env):
    from app.application.catalogue import importer_references_catalogue

    db, user, _, _ = catalog_env
    rows = [
        {"sous_ensemble": "Tete", "reference": "", "designation": "Sans code"},
        {"sous_ensemble": "", "reference": "NOSUB", "designation": "Sans sous-ensemble"},
    ]
    summary = importer_references_catalogue(db, user, rows)
    assert summary["created"] == []
    assert len(summary["rejected"]) == 2
    assert "Code" in summary["rejected"][0]["reason"]
    assert "Sous-ensemble" in summary["rejected"][1]["reason"]


def test_import_rejects_duplicate_within_file(catalog_env):
    from app.application.catalogue import importer_references_catalogue

    db, user, _, _ = catalog_env
    rows = [
        {"sous_ensemble": "Tete", "reference": "DUP1", "designation": "Premiere"},
        {"sous_ensemble": "Tete", "reference": "DUP1", "designation": "Seconde"},
    ]
    summary = importer_references_catalogue(db, user, rows)
    assert [r["code"] for r in summary["created"]] == ["DUP1"]
    assert len(summary["rejected"]) == 1
    assert "Doublon" in summary["rejected"][0]["reason"]


def test_import_mixed_creates_present_and_rejected(catalog_env):
    from app.application.catalogue import importer_references_catalogue
    from app.domain.repositories import ReferenceRepository

    db, user, cat_tete, cat_rallonge = catalog_env
    ReferenceRepository(db).add(cat_tete.id, "EXIST1", "Deja la")
    db.commit()

    rows = [
        {"sous_ensemble": "Tete", "reference": "NEW1", "designation": "Nouvelle"},
        {"sous_ensemble": "Tete", "reference": "EXIST1", "designation": "Ignoree"},
        {"sous_ensemble": "Fantome", "reference": "BAD1", "designation": "x"},
        {"sous_ensemble": "Rallonge", "reference": "NEW2", "designation": "Autre"},
    ]
    summary = importer_references_catalogue(db, user, rows)
    assert sorted(r["code"] for r in summary["created"]) == ["NEW1", "NEW2"]
    assert [r["code"] for r in summary["already_present"]] == ["EXIST1"]
    assert [r["code"] for r in summary["rejected"]] == ["BAD1"]


def test_import_multi_sous_ensembles_attaches_correct_category(catalog_env):
    """Couverture transverse (Lot 5) : un fichier avec plusieurs sous-ensembles

    crée chaque référence sous le BON sous-ensemble (pas de contamination croisée
    entre lignes traitées dans la même passe).
    """
    from app.application.catalogue import importer_references_catalogue
    from app.domain.repositories import ReferenceRepository

    db, user, cat_tete, cat_rallonge = catalog_env
    rows = [
        {"sous_ensemble": "Tete", "reference": "T1", "designation": "Une tete"},
        {"sous_ensemble": "Rallonge", "reference": "R1", "designation": "Une rallonge"},
        {"sous_ensemble": "Tete", "reference": "T2", "designation": "Autre tete"},
        {"sous_ensemble": "Rallonge", "reference": "R2", "designation": "Autre rallonge"},
    ]
    summary = importer_references_catalogue(db, user, rows)
    assert len(summary["created"]) == 4

    refs = ReferenceRepository(db)
    assert refs.by_code("T1")["sous_ensemble_id"] == cat_tete.id
    assert refs.by_code("T2")["sous_ensemble_id"] == cat_tete.id
    assert refs.by_code("R1")["sous_ensemble_id"] == cat_rallonge.id
    assert refs.by_code("R2")["sous_ensemble_id"] == cat_rallonge.id


# ─────────────────────────── Routes (droits + bout en bout) ───────────────────────────

@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_user(factory, username, role, password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
        return username, password
    finally:
        db.close()


def _seed_role(factory, name, permissions):
    from app.domain.models import Role, RolePermission

    db = factory()
    try:
        role = Role(name=name, is_system=False)
        db.add(role)
        db.flush()
        for permission in permissions:
            db.add(RolePermission(role_id=role.id, permission=permission))
        db.commit()
    finally:
        db.close()


def _seed_category(factory, name="Tete"):
    from app.domain.models import Category, ProductFamily

    db = factory()
    try:
        family = ProductFamily(name="Muza")
        db.add(family)
        db.flush()
        cat = Category(nom=name, family_id=family.id)
        db.add(cat)
        db.commit()
    finally:
        db.close()


def _login(client, username, password):
    r = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text


@pytest.mark.slow
def test_import_page_requires_superadmin_not_just_admin(client, factory):
    """D5 : l'import de fichier est réservé au superadmin, un admin est refusé."""
    username, password = _seed_user(factory, "adm1", role="admin")
    _login(client, username, password)
    assert client.get("/products/references/import").status_code == 403
    # CSRF valide (page accessible à l'admin) pour isoler le refus de rôle du
    # refus CSRF : la garde POST vérifie le jeton avant le rôle (comme le
    # reste de referentiel.py), donc un jeton absent renverrait 419, pas 403.
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/products/attributes").text
    ).group(1)
    assert (
        client.post("/products/references/import", data={"csrf_token": token}).status_code
        == 403
    )


@pytest.mark.slow
def test_import_page_accessible_to_superadmin(client, factory):
    username, password = _seed_user(factory, "sup1", role="superadmin")
    _login(client, username, password)
    resp = client.get("/products/references/import")
    assert resp.status_code == 200
    assert "csrf_token" in resp.text


@pytest.mark.slow
def test_import_link_hidden_for_admin_visible_for_superadmin(client, factory):
    """Le bouton d'import n'apparaît dans le référentiel que pour le superadmin."""
    _seed_category(factory, "Tete")
    admin_user, admin_pwd = _seed_user(factory, "adm2", role="admin")
    _login(client, admin_user, admin_pwd)
    admin_page = client.get("/products/attributes")
    assert admin_page.status_code == 200
    assert "/products/references/import" not in admin_page.text

    super_user, super_pwd = _seed_user(factory, "sup2", role="superadmin")
    _login(client, super_user, super_pwd)
    super_page = client.get("/products/attributes")
    assert super_page.status_code == 200
    assert "/products/references/import" in super_page.text


@pytest.mark.slow
def test_import_link_follows_permission_for_custom_roles(client, factory):
    """Backlog C7 point 1 : le bouton suit désormais la permission RÉELLE
    (``user_can("produits.importer")``), pas ``user.role == "superadmin"`` en
    dur (même arbitrage que le bouton « Gérer les imports Legacy », revue R4
    mission B) — un rôle personnalisé doté de la permission voit le bouton,
    un rôle personnalisé sans la permission ne le voit pas, même s'il peut
    consulter le référentiel par ailleurs."""
    _seed_category(factory, "Tete")
    # produits.modifier requis pour ATTEINDRE /products/attributes elle-même
    # (garde de la page, product.py:407) ; mobile.acces requis pour
    # /api/mobile/login (qui pose aussi le cookie de session web utilisé ici,
    # fix critique mission RBAC).
    _seed_role(factory, "importeur", ("produits.modifier", "produits.importer", "mobile.acces"))
    _seed_role(factory, "lecteur_sans_import", ("produits.modifier", "mobile.acces"))

    imp_user, imp_pwd = _seed_user(factory, "imp1", role="importeur")
    _login(client, imp_user, imp_pwd)
    imp_page = client.get("/products/attributes")
    assert imp_page.status_code == 200
    assert "/products/references/import" in imp_page.text
    # La route elle-même reste accessible (même permission), cohérence bouton/garde.
    assert client.get("/products/references/import").status_code == 200

    lec_user, lec_pwd = _seed_user(factory, "lec1", role="lecteur_sans_import")
    _login(client, lec_user, lec_pwd)
    lec_page = client.get("/products/attributes")
    assert lec_page.status_code == 200
    assert "/products/references/import" not in lec_page.text
    assert client.get("/products/references/import").status_code == 403


def _csrf(client):
    page = client.get("/products/references/import")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    return token


@pytest.mark.slow
def test_import_csv_end_to_end_creates_reference(client, factory):
    _seed_category(factory, "Tete")
    username, password = _seed_user(factory, "sup3", role="superadmin")
    _login(client, username, password)
    token = _csrf(client)

    csv_content = "sous_ensemble,reference,designation\nTete,TPN99,Une belle tete\n"
    resp = client.post(
        "/products/references/import",
        data={"csrf_token": token},
        files={"catalog_file": ("refs.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200
    assert "TPN99" in resp.text
    assert "Créée" in resp.text or "Créées" in resp.text


@pytest.mark.slow
def test_import_xlsx_end_to_end_creates_reference(client, factory):
    from openpyxl import Workbook

    _seed_category(factory, "Rallonge")
    username, password = _seed_user(factory, "sup4", role="superadmin")
    _login(client, username, password)
    token = _csrf(client)

    wb = Workbook()
    ws = wb.active
    ws.append(["sous_ensemble", "reference", "designation"])
    ws.append(["Rallonge", "RAL77", "Rallonge longue"])
    buffer = io.BytesIO()
    wb.save(buffer)

    resp = client.post(
        "/products/references/import",
        data={"csrf_token": token},
        files={
            "catalog_file": (
                "refs.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp.status_code == 200
    assert "RAL77" in resp.text


@pytest.mark.slow
def test_import_rejects_unsupported_extension(client, factory):
    username, password = _seed_user(factory, "sup5", role="superadmin")
    _login(client, username, password)
    token = _csrf(client)

    resp = client.post(
        "/products/references/import",
        data={"csrf_token": token},
        files={"catalog_file": ("refs.txt", b"n'importe quoi", "text/plain")},
    )
    assert resp.status_code == 200
    assert "non reconnu" in resp.text.lower()
