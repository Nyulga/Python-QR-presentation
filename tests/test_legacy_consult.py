"""Consultation Legacy + signalement d'erreur (Lot 4C).

- INTÉGRATION (MariaDB testcontainers pour la base Legacy, SQLite pour la
  principale, auto-skip sans Docker) : recherche du repository (serial/référence,
  filtres jeu + feuille), consultation lecture seule (opérateur), colonnes
  dynamiques, vue détail, signalement branché sur ``user_bug_reports`` existant,
  et droits (opérateur : pas d'écriture Legacy → 403, pas de bouton d'admin).
"""

from __future__ import annotations

import importlib
import io
import os
import pathlib
import re

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_LEGACY_SCRIPTS = _ROOT / "alembic" / "legacy"

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer

_ENV_KEYS = (
    "APSYS_LEGACY_DB_HOST", "APSYS_LEGACY_DB_PORT", "APSYS_LEGACY_DB_NAME",
    "APSYS_LEGACY_DB_USER", "APSYS_LEGACY_DB_PASS",
)


def _wb_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(title=name)
        for row in rows:
            ws.append(row)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def legacy_url():
    try:
        container = MySqlContainer("mariadb:11.4.12")
        container.start()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    saved = {key: os.environ.get(key) for key in _ENV_KEYS}
    try:
        url = make_url(container.get_connection_url())
        os.environ.update(
            {
                "APSYS_LEGACY_DB_HOST": url.host or "127.0.0.1",
                "APSYS_LEGACY_DB_PORT": str(url.port or 3306),
                "APSYS_LEGACY_DB_NAME": url.database or "test",
                "APSYS_LEGACY_DB_USER": url.username or "test",
                "APSYS_LEGACY_DB_PASS": url.password or "test",
            }
        )
        get_settings.cache_clear()
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_LEGACY_SCRIPTS))
        command.upgrade(cfg, "head")
        yield get_settings().legacy_database_url
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()
        container.stop()


def _clean(legacy_url):
    engine = create_engine(legacy_url, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM legacy_rows"))
        conn.execute(text("DELETE FROM legacy_imports"))
        conn.execute(text("DELETE FROM legacy_upload_staging"))
    engine.dispose()


def _seed_dataset(legacy_url):
    """Un jeu de données : 2 feuilles, colonnes hétérogènes."""
    from app.application.legacy import import_selected_sheets
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    engine = create_engine(legacy_url, pool_pre_ping=True)
    repo = SqlLegacyImportRepository(engine)
    data = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"],
                       ["AA001", "TPN52", "KAISER"], ["AA002", "RAL10", "STOCK"]],
            "MZ200B": [["Serial Number", "Couleur"], ["MZ001", "RAL9005"]],
        }
    )
    created = import_selected_sheets(
        repo, name="Archive 2024", filename="archive.xlsm", imported_by_username="sup",
        file_bytes=data, selected_sheets=["TP458B", "MZ200B"], max_rows=1000, empty_row_run=100,
    )
    engine.dispose()
    return created


def _seed_large_dataset(legacy_url, row_count: int):
    """Jeu de données volumineux : ``row_count`` lignes sur une seule feuille.

    Insertion directe via le repository (pas de génération Excel) : plus rapide
    pour un volume de test — couverture transverse « legacy volumineux » (Lot 5).
    """
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    engine = create_engine(legacy_url, pool_pre_ping=True)
    repo = SqlLegacyImportRepository(engine)
    rows = [
        {"sheet": "Gros", "serial": f"S{i:05d}", "reference": "REF1", "designation": None,
         "client": None, "data": {"Serial": f"S{i:05d}"}}
        for i in range(row_count)
    ]
    created = repo.create_import(
        name="Volumineux", filename="gros.xlsx", imported_by_username="sup",
        headers={"Gros": ["Serial"]}, rows=rows,
    )
    engine.dispose()
    return created


# ─────────────────────────── Repository : recherche (4C) ───────────────────────────

@pytest.fixture()
def repo(legacy_url):
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    _clean(legacy_url)
    engine = create_engine(legacy_url, pool_pre_ping=True)
    try:
        yield SqlLegacyImportRepository(engine)
    finally:
        engine.dispose()


def test_search_by_serial_and_reference(repo, legacy_url):
    created = _seed_dataset(legacy_url)
    # Recherche par n° de série (normalisé en base).
    assert repo.count_search("AA001") == 1
    assert repo.search_rows("AA001")[0].serial == "AA001"
    # Recherche par référence.
    assert repo.count_search("RAL10") == 1
    assert repo.search_rows("RAL10")[0].reference == "RAL10"
    # Filtre par feuille.
    assert repo.count_search("", created.id, "MZ200B") == 1
    assert repo.search_rows("", created.id, "MZ200B")[0].serial == "MZ001"


def test_get_row_returns_full_data(repo, legacy_url):
    _seed_dataset(legacy_url)
    row = repo.search_rows("AA001")[0]
    fetched = repo.get_row(row.id)
    assert fetched is not None
    assert fetched.data == {"SN/Base": "AA001", "Référence": "TPN52", "Client": "KAISER"}


# ─────────────────────────── Routes (dual DB) ───────────────────────────

@pytest.fixture()
def client(legacy_url, monkeypatch):
    from app.core.database import get_db
    from app.domain.legacy_db import legacy_engine
    from app.domain.models import Base

    monkeypatch.setenv("APSYS_SECRET_KEY", "legacy-consult-tests-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    get_settings.cache_clear()
    legacy_engine.cache_clear()
    _clean(legacy_url)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    from starlette.testclient import TestClient

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000)), factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        legacy_engine.cache_clear()
        get_settings.cache_clear()


def _seed_user(factory, username, role):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password("Sup3r-Secret-Pwd!"), role=role))
        db.commit()
    finally:
        db.close()


def _login(client, username):
    r = client.post("/api/mobile/login", json={"username": username, "password": "Sup3r-Secret-Pwd!"})
    assert r.status_code == 200, r.text


def test_operator_can_consult_and_search(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)

    page = tc.get("/legacy")
    assert page.status_code == 200
    assert "AA001" in page.text and "MZ001" in page.text
    # Recherche par référence.
    filtered = tc.get("/legacy", params={"q": "RAL10"})
    assert "AA002" in filtered.text and "AA001" not in filtered.text


def test_dynamic_columns_when_dataset_and_sheet_selected(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    created = _seed_dataset(legacy_url)

    resp = tc.get("/legacy", params={"import_id": created.id, "sheet": "TP458B"})
    assert resp.status_code == 200
    # Colonnes dynamiques = entêtes exactes de la feuille TP458B.
    assert "SN/Base" in resp.text and "Référence" in resp.text and "Client" in resp.text


def test_operator_sees_no_admin_write_link(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    page = tc.get("/legacy")
    assert page.status_code == 200
    # Pas de lien de gestion des imports (écriture) pour l'opérateur.
    assert "/legacy/imports" not in page.text


def test_admin_does_not_see_manage_link(client, legacy_url):
    """Arbitrage revue R4 (mission RBAC) — remplace ``test_admin_sees_manage_link``.

    Depuis la mission A, le bouton « Gérer les imports » s'affichait pour admin
    alors que ``/legacy/imports`` lui est INTERDIT (superadmin only, D5) : un
    bouton cul-de-sac consacré par l'ancien test. L'affichage suit désormais la
    permission réelle (``legacy.administrer``) : seuls les rôles qui peuvent
    ouvrir la page voient le bouton. Les DROITS d'accès, eux, sont inchangés
    (admin → 403 avant comme après)."""
    tc, factory = client
    _seed_user(factory, "adm", "admin")
    _login(tc, "adm")
    _seed_dataset(legacy_url)
    page = tc.get("/legacy")
    assert page.status_code == 200
    assert "/legacy/imports" not in page.text


def test_superadmin_sees_manage_link(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "sup", "superadmin")
    _login(tc, "sup")
    _seed_dataset(legacy_url)
    page = tc.get("/legacy")
    assert "/legacy/imports" in page.text


def test_row_detail_shows_all_columns(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    row_id = int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))
    detail = tc.get(f"/legacy/rows/{row_id}")
    assert detail.status_code == 200
    assert "SN/Base" in detail.text and "Client" in detail.text


def test_pagination_on_large_dataset(client, legacy_url):
    """Couverture transverse (Lot 5) : historique Legacy volumineux, pagination.

    150 lignes (> _PER_PAGE=100) : la page 1 est pleine, la page 2 porte le
    reliquat, avec les indicateurs de pagination cohérents.
    """
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_large_dataset(legacy_url, 150)

    page1 = tc.get("/legacy")
    assert page1.status_code == 200
    assert "Page 1 / 2" in page1.text
    assert "S00000" in page1.text  # 1re ligne (tri par id croissant)

    page2 = tc.get("/legacy", params={"page": 2})
    assert page2.status_code == 200
    assert "Page 2 / 2" in page2.text
    assert "S00149" in page2.text  # dernière ligne, absente de la page 1
    assert "S00000" not in page2.text


def test_operator_can_report_error_creates_bug_report(client, legacy_url):
    from app.domain.repositories.user_bug_report import UserBugReportRepository

    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    row_id = int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))
    detail = tc.get(f"/legacy/rows/{row_id}")
    token = re.search(r'name="csrf_token" value="([^"]+)"', detail.text).group(1)

    resp = tc.post(
        "/legacy/report-error",
        data={
            "csrf_token": token, "row_id": row_id, "serial": "AA001", "reference": "TPN52",
            "dataset_name": "Archive 2024", "sheet": "TP458B",
            "description": "Le client indiqué est faux.", "return_page": f"/legacy/rows/{row_id}",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    # Un signalement a bien été créé dans le système EXISTANT (base principale).
    db = factory()
    try:
        assert UserBugReportRepository(db).count() == 1
    finally:
        db.close()


def test_operator_report_requires_description(client, legacy_url):
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    row_id = int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', tc.get(f"/legacy/rows/{row_id}").text
    ).group(1)
    resp = tc.post(
        "/legacy/report-error",
        data={"csrf_token": token, "row_id": row_id, "description": "",
              "return_page": f"/legacy/rows/{row_id}"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    from app.domain.repositories.user_bug_report import UserBugReportRepository

    db = factory()
    try:
        assert UserBugReportRepository(db).count() == 0  # rien créé sans description
    finally:
        db.close()


def test_operator_cannot_write_legacy(client, legacy_url):
    """L'écriture Legacy (import/suppression) reste superadmin → opérateur 403.

    Le CSRF est vérifié AVANT le rôle : on fournit donc un jeton valide (issu du
    formulaire de signalement, accessible à l'opérateur) pour isoler le refus de
    rôle (403) du refus CSRF (419).
    """
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    row_id = int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', tc.get(f"/legacy/rows/{row_id}").text
    ).group(1)
    # POST d'écriture (analyse d'import) en opérateur → refus de rôle.
    resp = tc.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token, "name": "X"},
        files={"legacy_file": ("x.xlsx", b"PK", "application/octet-stream")},
    )
    assert resp.status_code == 403
