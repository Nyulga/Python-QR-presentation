"""Base LEGACY (Lot 4B) : parseur multi-feuilles, extraction, repository, routes.

- Tests PURS (sans Docker) : ``ExcelParser`` (entête = 1re ligne non vide, entêtes
  aplaties, lignes fantômes bornées, multi-feuilles), ``analyze_workbook`` +
  extraction (serial normalisé / client / sheet / data complet), état neutre si
  base Legacy non configurée, refus admin.
- Tests INTÉGRATION (MariaDB testcontainers, auto-skip sans Docker) : repository
  (import multi-feuilles → rows+data fidèles, 2 imports coexistent, remplacement
  ciblé, suppression cascade, staging) et flux 2 temps superadmin (analyse →
  sélection → validation).
"""

from __future__ import annotations

import importlib
import io
import os
import pathlib
import re
import zipfile

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_LEGACY_SCRIPTS = _ROOT / "alembic" / "legacy"


def _wb_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    """Construit un classeur : {feuille: [ligne, ...]} (1re ligne = entêtes)."""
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


# ─────────────────────────── ExcelParser (pur, sans Docker) ───────────────────────────

def test_parser_detects_header_on_first_nonempty_row():
    from app.domain.services import ExcelParser

    # Ligne 1 vide (comme les fichiers INNLED) : entêtes en ligne 2.
    data = _wb_bytes({"TP458B": [[], ["Serial Number", "Client"], ["sn1", "KAISER"]]})
    result = ExcelParser().read_sheet(data, "TP458B")
    assert result.headers == ["Serial Number", "Client"]
    assert result.rows == [{"Serial Number": "sn1", "Client": "KAISER"}]
    # Ligne d'entêtes retenue = ligne 2 (le décor/vide au-dessus est visible).
    assert result.header_row == 2


def test_parser_flattens_multiline_headers():
    from app.domain.services import ExcelParser

    data = _wb_bytes({"MZ200B": [["Serial\nNumber", "N° de\n commande"], ["s1", "C1"]]})
    result = ExcelParser().read_sheet(data, "MZ200B")
    # Retours à la ligne + espaces multiples aplatis en un seul espace.
    assert result.headers == ["Serial Number", "N° de commande"]
    assert result.rows[0]["Serial Number"] == "s1"


def test_parser_stops_after_consecutive_empty_rows():
    from app.domain.services import ExcelParser

    rows = [["Serial"], ["a"], ["b"]] + [[None]] * 5 + [["ghost"]]
    data = _wb_bytes({"S": rows})
    # empty_row_run=3 : lecture stoppée (fin de données) — « ghost » après le trou ignoré.
    result = ExcelParser().read_sheet(data, "S", empty_row_run=3)
    assert result.headers == ["Serial"]
    assert [r["Serial"] for r in result.rows] == ["a", "b"]
    # L'arrêt anti-lignes-fantômes n'est PAS une troncature (fin de données normale).
    assert result.truncated is False


def test_parser_caps_rows_and_flags_truncation():
    from app.domain.services import ExcelParser

    data = _wb_bytes({"S": [["Serial"]] + [[f"n{i}"] for i in range(10)]})
    result = ExcelParser().read_sheet(data, "S", max_rows=4)
    assert len(result.rows) == 4
    # Plafond dur atteint alors qu'il reste des données -> coupure SIGNALÉE.
    assert result.truncated is True
    assert result.truncated_at > 0


def test_parser_zero_loss_synthesizes_header_for_unnamed_column_with_data():
    """Garantie zéro perte : une colonne sans entête mais avec données est conservée."""
    from app.domain.services import ExcelParser

    # Entêtes = 3 colonnes nommées + 1 sans entête (col 4) ; la ligne d'entêtes
    # reste la plus dense (3 non vides) ; une donnée existe dans la col 4 non nommée.
    data = _wb_bytes(
        {"S": [[], ["Serial", "Ref", "Client", ""], ["s1", "", "", "extra"]]}
    )
    result = ExcelParser().read_sheet(data, "S")
    assert result.headers == ["Serial", "Ref", "Client", "colonne_4"]
    # La cellule de la colonne sans entête n'est PAS perdue.
    assert result.rows[0]["colonne_4"] == "extra"


def test_parser_header_is_densest_row_not_first_nonempty():
    """Bug réel TP470*/TP472* : cellules parasites en ligne 1 ne sont pas l'entête.

    La ligne 1 porte des cellules parasites (`T4` en colonnes 4-5), la ligne 2 est
    la vraie ligne d'entêtes (plus dense) → c'est elle qui doit être retenue,
    sinon ~10 300 produits seraient perdus.
    """
    from app.domain.services import ExcelParser

    data = _wb_bytes(
        {
            "TP470N": [
                [None, None, None, "T4", "T4"],           # ligne 1 : parasites
                ["Serial Number", "Référence", "Client"],  # ligne 2 : vraies entêtes
                ["sn1", "TPN52", "KAISER"],
                ["sn2", "TPN52", "STOCK"],
            ]
        }
    )
    result = ExcelParser().read_sheet(data, "TP470N")
    assert result.header_row == 2
    assert result.headers[:3] == ["Serial Number", "Référence", "Client"]
    assert [r["Serial Number"] for r in result.rows] == ["sn1", "sn2"]


def test_parser_fidelity_cell_by_cell():
    """Test d'acceptation « fidélité » : data reconstruit == cellules du fichier."""
    from app.domain.services import ExcelParser

    source = ["SN/Base", "Référence", "Client", "Version PCB", "SN/Cell1"]
    values = ["MZ001", "TPN52", "KAISER ", "v3", "cell-a"]
    data = _wb_bytes({"MZ200B": [[], source, values]})
    result = ExcelParser().read_sheet(data, "MZ200B")
    # Chaque cellule est restituée à l'identique (espaces compris pour les valeurs).
    assert result.headers == source
    assert result.rows[0] == dict(zip(source, values, strict=False))


def test_parser_lists_sheet_names():
    from app.domain.services import ExcelParser

    data = _wb_bytes({"A": [["x"]], "B": [["y"]]})
    assert ExcelParser().sheet_names(data) == ["A", "B"]


def test_read_sheet_on_empty_sheet_returns_empty_result():
    """Couverture transverse (Lot 5) : feuille sans aucune ligne (ni entête)."""
    from app.domain.services import ExcelParser
    from openpyxl import Workbook

    wb = Workbook()
    wb.remove(wb.active)
    wb.create_sheet(title="Vide")  # feuille créée mais jamais remplie
    buffer = io.BytesIO()
    wb.save(buffer)
    result = ExcelParser().read_sheet(buffer.getvalue(), "Vide")
    assert result.headers == []
    assert result.rows == []
    assert result.header_row == 0
    assert result.truncated is False


def test_read_sheet_missing_sheet_name_returns_empty_result():
    from app.domain.services import ExcelParser

    data = _wb_bytes({"A": [["Serial"], ["s1"]]})
    result = ExcelParser().read_sheet(data, "Inconnue")
    assert result.headers == []
    assert result.rows == []


def test_read_sheet_handles_date_and_number_cell_types():
    """Couverture transverse (Lot 5) : cellules date/nombre restituées en texte."""
    from datetime import date

    from app.domain.services import ExcelParser

    data = _wb_bytes(
        {
            "S": [
                ["Serial", "Date commande", "Quantite"],
                ["s1", date(2024, 3, 15), 42],
                ["s2", 3.5, 0],
            ]
        }
    )
    result = ExcelParser().read_sheet(data, "S")
    assert result.headers == ["Serial", "Date commande", "Quantite"]
    # Aucune exception ; valeurs converties en texte lisible (garantie zéro perte :
    # data porte une représentation texte, pas l'objet Python d'origine).
    assert result.rows[0]["Quantite"] == "42"
    assert "2024" in result.rows[0]["Date commande"]
    assert result.rows[1]["Date commande"] == "3.5"
    assert result.rows[1]["Quantite"] == "0"


def test_excel_parser_raises_on_corrupted_content():
    """Fichier non-Excel (extension correcte, contenu invalide) : exception propre."""
    from app.domain.services import ExcelParser

    with pytest.raises(Exception):  # noqa: B017 — openpyxl lève selon le type de corruption
        ExcelParser().sheet_names(b"ceci n'est pas un classeur Excel")


def test_analyze_workbook_detects_serial_column_and_counts():
    from app.application.legacy import analyze_workbook

    data = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"], ["sn1", "R1", "KAISER"], ["sn2", "R1", "STOCK"]],
            "INDEX": [["Lien"], ["x"]],
        }
    )
    res = {s.name: s for s in analyze_workbook(data, max_rows=1000, empty_row_run=100)}
    assert res["TP458B"].serial_detected is True
    assert res["TP458B"].serial_column == "SN/Base"
    assert res["TP458B"].row_count == 2
    # Feuille utilitaire : aucune colonne série -> non pré-cochée.
    assert res["INDEX"].serial_detected is False


def test_prepare_sheet_rows_extracts_indexed_and_keeps_full_data():
    from app.application.legacy.imports import _prepare_sheet_rows

    headers = ["SN/Base", "Reference", "Designation", "Client", "SN/Cell1"]
    rows = [
        {"SN/Base": "aa001", "Reference": "TPN52", "Designation": "Tete",
         "Client": "ACME", "SN/Cell1": "sc-1"},
    ]
    prepared = _prepare_sheet_rows("TP458B", headers, rows)
    assert prepared[0]["sheet"] == "TP458B"
    assert prepared[0]["serial"] == "AA001"  # normalize_serial : trim + majuscules
    assert prepared[0]["reference"] == "TPN52"
    assert prepared[0]["designation"] == "Tete"
    assert prepared[0]["client"] == "ACME"
    # data conserve TOUT (dont le n° de série secondaire SN/Cell1 et la valeur brute).
    assert prepared[0]["data"] == rows[0]
    assert prepared[0]["data"]["SN/Cell1"] == "sc-1"
    assert prepared[0]["data"]["SN/Base"] == "aa001"  # original non normalisé


# ─────────────────────────── État neutre / droits (sans Docker) ─────────────────────

@pytest.fixture()
def sqlite_factory(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    for key in ("APSYS_LEGACY_DB_HOST", "APSYS_LEGACY_DB_NAME", "APSYS_LEGACY_DB_USER"):
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()

    from app.domain.legacy_db import legacy_engine
    from app.domain.models import Base

    legacy_engine.cache_clear()
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    legacy_engine.cache_clear()
    get_settings.cache_clear()


def _client_for(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    from starlette.testclient import TestClient

    return main, TestClient(main.app, client=("127.0.0.1", 50000))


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


@pytest.mark.slow
def test_page_shows_neutral_state_when_legacy_not_configured(sqlite_factory):
    _seed_user(sqlite_factory, "sup", "superadmin")
    main, client = _client_for(sqlite_factory)
    try:
        _login(client, "sup")
        resp = client.get("/legacy/imports")
        assert resp.status_code == 200
        assert "non configurée" in resp.text
    finally:
        main.app.dependency_overrides.clear()


def test_admin_role_forbidden_on_legacy_page(sqlite_factory):
    _seed_user(sqlite_factory, "adm", "admin")
    main, client = _client_for(sqlite_factory)
    try:
        _login(client, "adm")
        assert client.get("/legacy/imports").status_code == 403
    finally:
        main.app.dependency_overrides.clear()


def test_public_main_never_reaches_legacy_database_or_routes():
    """Isolation apsys_qr_legacy (audit C6, surface 1) : aucun chemin d'import,
    direct ou transitif, de ``app.public_main`` vers le moteur Legacy ou les
    routes qui l'exposent — le conteneur public ne peut matériellement jamais
    toucher la base Legacy, permissions ou pas. Réutilise le garde-fou générique
    (``app.web.routes`` entier interdit, cf. ``test_portal_isolation.py`` — les
    routes Legacy y vivent) et ajoute une vérification directe et nommée sur le
    module Legacy lui-même, au plus près du libellé de la surface auditée."""
    from test_portal_isolation import APP_DIR, _collect_transitive_app_imports

    imported = _collect_transitive_app_imports(APP_DIR / "public_main.py")
    offenders = {
        m
        for m in imported
        if m == "app.domain.legacy_db"
        or m.startswith("app.domain.legacy_db.")
        or m in ("app.web.routes.legacy_admin", "app.web.routes.legacy_consult")
    }
    assert not offenders, (
        f"app.public_main dépend de {offenders} : fuite du module Legacy vers "
        "l'application publique."
    )


# ─────────────────────────── Intégration MariaDB (testcontainers) ───────────────

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ENV_KEYS = (
    "APSYS_LEGACY_DB_HOST",
    "APSYS_LEGACY_DB_PORT",
    "APSYS_LEGACY_DB_NAME",
    "APSYS_LEGACY_DB_USER",
    "APSYS_LEGACY_DB_PASS",
)


@pytest.fixture(scope="module")
def legacy_url():
    """Base Legacy MariaDB migrée à head (chaîne legacy) — partagée par le module."""
    try:
        container = start_mariadb_container()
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
        # Corrections et signalements d'abord (FK vers legacy_imports).
        conn.execute(text("DELETE FROM legacy_row_corrections"))
        conn.execute(text("DELETE FROM legacy_error_reports"))
        conn.execute(text("DELETE FROM legacy_rows"))
        conn.execute(text("DELETE FROM legacy_imports"))
        conn.execute(text("DELETE FROM legacy_upload_staging"))
    engine.dispose()


@pytest.fixture()
def legacy_repo(legacy_url):
    """Repository Legacy neuf sur tables VIDES."""
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    _clean(legacy_url)
    engine = create_engine(legacy_url, pool_pre_ping=True)
    try:
        yield SqlLegacyImportRepository(engine)
    finally:
        engine.dispose()


def _import(repo, name, sheets_bytes, selected):
    from app.application.legacy import import_selected_sheets

    return import_selected_sheets(
        repo, name=name, filename=f"{name}.xlsx", imported_by_username="sup",
        file_bytes=sheets_bytes, selected_sheets=selected, max_rows=1000, empty_row_run=100,
    )


def test_import_multisheet_stores_rows_and_full_data(legacy_repo):
    data = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Reference", "Client"], ["sn1", "TPN52", "KAISER"]],
            "MZ200B": [["Serial Number", "Couleur"], ["mz1", "RAL9005"]],
            "INDEX": [["Lien"], ["x"]],
        }
    )
    created = _import(legacy_repo, "Classeur1", data, ["TP458B", "MZ200B"])
    assert created.row_count == 2
    # headers stockés PAR FEUILLE (colonnes différentes).
    assert set(created.headers) == {"TP458B", "MZ200B"}
    assert created.headers["MZ200B"] == ["Serial Number", "Couleur"]

    rows = {r.sheet: r for r in legacy_repo.list_rows(created.id)}
    assert rows["TP458B"].serial == "SN1"  # normalisé
    assert rows["TP458B"].reference == "TPN52"
    assert rows["TP458B"].client == "KAISER"
    assert rows["TP458B"].data == {"SN/Base": "sn1", "Reference": "TPN52", "Client": "KAISER"}
    assert rows["MZ200B"].serial == "MZ1"


def test_two_imports_coexist_independently(legacy_repo):
    a = _import(legacy_repo, "JeuA", _wb_bytes({"S": [["Serial"], ["a1"], ["a2"]]}), ["S"])
    b = _import(legacy_repo, "JeuB", _wb_bytes({"S": [["Serial", "Ref"], ["b1", "R1"]]}), ["S"])
    by_id = {imp.id: imp for imp in legacy_repo.list_imports()}
    assert by_id[a.id].row_count == 2
    assert by_id[b.id].row_count == 1


def test_replace_touches_only_target(legacy_repo):
    from app.application.legacy import replace_selected_sheets

    a = _import(legacy_repo, "JeuA", _wb_bytes({"S": [["Serial"], ["a1"], ["a2"]]}), ["S"])
    b = _import(legacy_repo, "JeuB", _wb_bytes({"S": [["Serial"], ["b1"]]}), ["S"])

    # ``replace_selected_sheets`` renvoie désormais le BILAN de réapplication des
    # corrections (lot « corriger une ligne Legacy ») au lieu d'un booléen : None
    # signifie « jeu de données inconnu ». Ici aucune correction n'existe, donc
    # tous les compteurs sont à zéro.
    ok = replace_selected_sheets(
        legacy_repo, a.id, filename="new.xlsx", imported_by_username="sup",
        file_bytes=_wb_bytes({"S2": [["Serial", "Extra"], ["a9", "z"]]}), selected_sheets=["S2"],
        max_rows=1000, empty_row_run=100,
    )
    assert ok is not None
    assert (ok.reapplied, ok.orphaned, ok.resorbed) == (0, 0, 0)
    a_after = legacy_repo.get_import(a.id)
    assert a_after.row_count == 1
    assert set(a_after.headers) == {"S2"}
    assert legacy_repo.list_rows(a.id)[0].serial == "A9"
    assert legacy_repo.count_rows(b.id) == 1  # B intact


def test_delete_cascades_rows(legacy_repo):
    a = _import(legacy_repo, "JeuA", _wb_bytes({"S": [["Serial"], ["a1"], ["a2"], ["a3"]]}), ["S"])
    assert legacy_repo.count_rows(a.id) == 3
    assert legacy_repo.delete_import(a.id) is True
    assert legacy_repo.count_rows(a.id) == 0
    assert legacy_repo.get_import(a.id) is None


def test_staging_round_trip_and_purge(legacy_repo):
    legacy_repo.stage_upload(
        token="tok-123", name="X", filename="x.xlsx", content=b"PKZIP", uploaded_by_username="sup"
    )
    staged = legacy_repo.get_staged_upload("tok-123")
    assert staged is not None
    assert staged.content == b"PKZIP"
    assert staged.name == "X"
    legacy_repo.delete_staged_upload("tok-123")
    assert legacy_repo.get_staged_upload("tok-123") is None
    # Purge : rien à supprimer (TTL très large) — best-effort, ne lève pas.
    assert legacy_repo.purge_expired_staging(60) == 0


# ─────────────────────────── Flux 2 temps superadmin (dual DB) ──────────────────

@pytest.fixture()
def legacy_client(legacy_url, monkeypatch):
    """TestClient intranet (SQLite principale) + Legacy MariaDB réel branché."""
    from app.core.database import get_db
    from app.domain.legacy_db import legacy_engine
    from app.domain.models import Base

    monkeypatch.setenv("APSYS_SECRET_KEY", "legacy-admin-tests-secret-key-0123456789")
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


def test_two_step_import_end_to_end(legacy_client):
    client, factory = legacy_client
    _seed_user(factory, "sup", "superadmin")
    _login(client, "sup")

    page = client.get("/legacy/imports")
    assert page.status_code == 200
    assert "non configurée" not in page.text  # base bien branchée
    token_form = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)

    data = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Client"], ["sn1", "KAISER"], ["sn2", "STOCK"]],
            "INDEX": [["Lien"], ["x"]],
        }
    )
    # Étape 1 : analyse.
    analyze = client.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token_form, "name": "INNLED 2024"},
        files={"legacy_file": ("innled.xlsx", data,
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert analyze.status_code == 200
    assert "TP458B" in analyze.text and "INDEX" in analyze.text
    token = re.search(r'name="token" value="([^"]+)"', analyze.text).group(1)
    csrf2 = re.search(r'name="csrf_token" value="([^"]+)"', analyze.text).group(1)

    # Étape 2 : validation (on ne retient que TP458B).
    confirm = client.post(
        "/legacy/imports/confirm",
        data={"csrf_token": csrf2, "token": token, "name": "INNLED 2024", "sheets[]": "TP458B"},
        follow_redirects=True,
    )
    assert confirm.status_code == 200
    assert "INNLED 2024" in confirm.text
    assert "2 ligne" in confirm.text


def test_admin_cannot_analyze(legacy_client):
    client, factory = legacy_client
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/products/attributes").text
    ).group(1)
    resp = client.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token, "name": "X"},
        files={"legacy_file": ("x.xlsx", b"PK", "application/octet-stream")},
    )
    assert resp.status_code == 403


def test_admin_cannot_confirm_import(legacy_client):
    """D5 sur TOUTES les surfaces d'écriture Legacy : /confirm aussi (pas que /analyze)."""
    client, factory = legacy_client
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/products/attributes").text
    ).group(1)
    resp = client.post(
        "/legacy/imports/confirm",
        data={"csrf_token": token, "token": "forged-token", "sheets[]": "X"},
    )
    assert resp.status_code == 403


def test_admin_cannot_delete_import(legacy_client):
    """D5 sur TOUTES les surfaces d'écriture Legacy : /delete aussi."""
    client, factory = legacy_client
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/products/attributes").text
    ).group(1)
    resp = client.post("/legacy/imports/1/delete", data={"csrf_token": token})
    assert resp.status_code == 403


def test_analyze_rejects_corrupted_xlsx_content(legacy_client):
    """Fichier .xlsx (bonne extension) mais contenu corrompu -> erreur propre, pas 500."""
    client, factory = legacy_client
    _seed_user(factory, "sup", "superadmin")
    _login(client, "sup")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/legacy/imports").text
    ).group(1)
    resp = client.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token, "name": "Corrompu"},
        files={"legacy_file": ("corrompu.xlsx", b"pas un vrai classeur excel du tout",
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "illisible" in resp.text.lower() or "corrompu" in resp.text.lower()


def test_analyze_rejects_zip_bomb_through_the_real_route(legacy_client):
    """Bornes import (audit C6, surface 3) : une archive ``.xlsx`` dont le volume
    décompressé explose est refusée PROPREMENT par la vraie route d'analyse (pas
    de 500) — preuve de bout en bout que le garde-fou C2 (``excel_guard``, déjà
    testé en isolation sur le parseur nu dans ``test_excel_guard.py``) est bien
    câblé sur le flux Legacy complet (upload HTTP -> staging -> analyse)."""
    client, factory = legacy_client
    _seed_user(factory, "sup", "superadmin")
    _login(client, "sup")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/legacy/imports").text
    ).group(1)

    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
        # 60 Mo de zéros -> quelques dizaines de Ko compressés (taux ~1000) :
        # même patron que test_zip_bomb_rejected_before_expansion.
        archive.writestr("[Content_Types].xml", b"0" * (60 * 1024 * 1024))

    resp = client.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token, "name": "Bombe"},
        files={"legacy_file": ("bombe.xlsx", bomb.getvalue(),
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert "illisible" in resp.text.lower() or "corrompu" in resp.text.lower()


def test_analyze_surfaces_row_truncation_through_the_real_route(legacy_client, monkeypatch):
    """Bornes import (audit C6, surface 3) : au-delà de ``max_rows``, la lecture
    est tronquée PROPREMENT (pas d'erreur) et le dépassement est SIGNALÉ à
    l'écran de sélection AVANT toute confirmation — preuve de bout en bout, pas
    seulement sur le parseur nu (cf. ``test_parser_caps_rows_and_flags_truncation``)."""
    import app.web.routes.legacy_admin as legacy_admin_module

    client, factory = legacy_client
    _seed_user(factory, "sup", "superadmin")
    _login(client, "sup")
    token = re.search(
        r'name="csrf_token" value="([^"]+)"', client.get("/legacy/imports").text
    ).group(1)

    monkeypatch.setattr(legacy_admin_module.settings, "legacy_max_rows_per_sheet", 3)

    data = _wb_bytes({"S": [["Serial"]] + [[f"n{i}"] for i in range(10)]})
    resp = client.post(
        "/legacy/imports/analyze",
        data={"csrf_token": token, "name": "Tronque"},
        files={"legacy_file": ("tronque.xlsx", data,
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert resp.status_code == 200
    # Avertissement visible sur l'écran de sélection (template legacy/analyze.html),
    # AVANT toute confirmation d'import — jamais une erreur 500.
    assert "coupée à la ligne" in resp.text
