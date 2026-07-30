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
from conftest_mariadb import start_mariadb_container  # noqa: E402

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
        # Corrections et signalements d'abord (FK vers legacy_imports) : la cascade
        # les emporterait de toute façon, mais un nettoyage explicite ne dépend pas
        # de l'ordre des DELETE ni du moteur.
        conn.execute(text("DELETE FROM legacy_row_corrections"))
        conn.execute(text("DELETE FROM legacy_error_reports"))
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


# ─────────────── Test de charge + EXPLAIN (audit C6, surfaces 5 et 6) ───────────────


def test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente(repo, legacy_url):
    """Test de charge (surface 6) + EXPLAIN (surface 5), combinés sur le MÊME jeu
    de données pour ne construire le volume qu'une fois.

    Volume : 40 000 lignes générées (ordre de grandeur de la recette réelle
    mission A, ~37 400 lignes réelles), insérées directement par le repository
    (paquets de 500, cf. ``_ROWS_CHUNK``) — pas de génération/parsing Excel, qui
    mesurerait openpyxl plutôt que le chemin base de données visé ici.

    Mémoire : ``resource``/``psutil`` sont indisponibles sur cet environnement
    Windows (vérifié : aucun des deux n'est installé) ; mesure de repli au moyen
    de ``tracemalloc`` (stdlib, portable) sur le pic d'allocations Python durant
    l'import — preuve indirecte mais réelle que l'insertion par paquets ne
    duplique pas le jeu complet en mémoire.

    EXPLAIN : documente le plan réel de la recherche libre (``q``, LIKE '%...%'
    OR-combiné sur 4 colonnes) et du filtre exact (``import_id`` + ``sheet``).
    Un LIKE à joker EN TÊTE ne peut structurellement pas utiliser un index
    B-tree, quel qu'il soit (MariaDB comme n'importe quel moteur SQL) : ce n'est
    PAS un index manquant, c'est une propriété du motif de recherche — donc pas
    un STOP. La preuve que ça reste acceptable est empirique : la recherche
    libre doit rester rapide au volume cible (bornée ci-dessous), pas prouvée
    par le plan seul.

    Pour que le filtre exact soit un test HONNÊTE de l'index (piège constaté à
    l'écriture de ce test : un premier jet filtrait sur l'UNIQUE import de la
    table, où import_id ne réduit rien — 100% de sélectivité nulle — et
    l'optimiseur choisissait alors, À JUSTE TITRE, un scan complet plutôt que
    l'index ; ce n'était pas un index manquant mais un scénario de test
    irréaliste), un second jeu de données PLUS PETIT est semé à côté du gros :
    la navigation réelle (« un jeu parmi plusieurs à l'écran de consultation »,
    cf. ``legacy_consult.py``) filtre TOUJOURS sur un import_id minoritaire.
    """
    import time
    import tracemalloc

    from sqlalchemy import create_engine as _create_engine
    from sqlalchemy import text as _text

    row_count = 40_000
    rows = [
        {
            "sheet": "Gros",
            "serial": f"S{i:06d}",
            "reference": f"REF{i % 500}",
            "designation": "Designation generique",
            "client": f"CLIENT{i % 50}",
            "data": {"Serial": f"S{i:06d}"},
        }
        for i in range(row_count)
    ]

    tracemalloc.start()
    started = time.perf_counter()
    created = repo.create_import(
        name="Charge", filename="charge.xlsx", imported_by_username="sup",
        headers={"Gros": ["Serial"]}, rows=rows,
    )
    import_duration = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    assert created.row_count == row_count
    assert repo.count_rows(created.id) == row_count
    # Bornage large et volontairement généreux (machine de CI/dev quelconque) :
    # l'objectif est de détecter une dérive grossière (boucle O(n²), requête par
    # ligne...), pas de fixer un SLA de production.
    assert import_duration < 120, f"import de {row_count} lignes trop lent : {import_duration:.1f}s"
    peak_mb = peak / (1024 * 1024)
    assert peak_mb < 500, f"pic mémoire Python trop élevé pendant l'import : {peak_mb:.1f} Mo"

    # Second jeu de données, PETIT, à côté du gros — sans lui, filtrer par son
    # propre import_id sur une table à un SEUL import ne réduit rien (0% de
    # sélectivité utile) et l'optimiseur écarte l'index à raison (cf. docstring).
    small = repo.create_import(
        name="Reference", filename="reference.xlsx", imported_by_username="sup",
        headers={"Petit": ["Serial"]},
        rows=[
            {
                "sheet": "Petit", "serial": f"P{i:03d}", "reference": "REFP",
                "designation": None, "client": None, "data": {"Serial": f"P{i:03d}"},
            }
            for i in range(20)
        ],
    )

    # Recherche libre (chemin le moins favorable : 4 colonnes, LIKE à joker en tête).
    started = time.perf_counter()
    total = repo.count_search("REF1")
    hits = repo.search_rows("REF1", limit=100)
    free_text_duration = time.perf_counter() - started
    assert total > 0
    assert len(hits) == min(total, 100)
    assert free_text_duration < 5, (
        f"recherche libre trop lente à {row_count} lignes : {free_text_duration:.2f}s"
    )

    # Filtre exact (jeu + feuille, sans texte libre) sur le PETIT jeu — chemin
    # favorable et réaliste (isoler un import parmi plusieurs), doit rester
    # très rapide (indexé).
    started = time.perf_counter()
    filtered = repo.search_rows("", small.id, "Petit", limit=100)
    filtered_duration = time.perf_counter() - started
    assert len(filtered) == 20
    assert filtered_duration < 1, f"filtre exact trop lent : {filtered_duration:.2f}s"

    # EXPLAIN des deux requêtes, pour preuve écrite du plan (pas d'assertion
    # rigide sur le texte du plan MariaDB, qui varie selon la version — la
    # preuve de fluidité est la mesure de durée ci-dessus).
    engine = _create_engine(legacy_url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            free_text_plan = conn.execute(
                _text(
                    "EXPLAIN SELECT id FROM legacy_rows WHERE "
                    "(serial LIKE :like OR reference LIKE :like "
                    "OR designation LIKE :like OR client LIKE :like)"
                ),
                {"like": "%REF1%"},
            ).mappings().all()
            filtered_plan = conn.execute(
                _text(
                    "EXPLAIN SELECT id FROM legacy_rows WHERE import_id = :id AND sheet = :sheet"
                ),
                {"id": small.id, "sheet": "Petit"},
            ).mappings().all()
    finally:
        engine.dispose()
    assert free_text_plan, "EXPLAIN recherche libre n'a renvoyé aucune ligne de plan."
    assert filtered_plan, "EXPLAIN filtre exact n'a renvoyé aucune ligne de plan."
    # Le filtre exact (import_id + sheet) DOIT utiliser un index (chemin favorable,
    # emprunté par la navigation normale jeu -> feuille) : type "ALL" (scan complet)
    # y signalerait une vraie régression d'index, contrairement à la recherche libre.
    filtered_types = {str(row["type"]).upper() for row in filtered_plan}
    assert filtered_types != {"ALL"}, (
        f"filtre exact (import_id+sheet) fait un scan complet — index manquant/inefficace : "
        f"{filtered_plan}"
    )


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


def test_pagination_hostile_page_values_never_yield_unpaginated_response(client, legacy_url):
    """Pagination (audit C6, surface 4) : ``page`` hostile (0, négatif, énorme,
    non numérique) ne produit JAMAIS une réponse non paginée ni une 500 — bornage
    serveur (``min``/``max`` dans la route + typage FastAPI ``int``), jamais
    exercé jusqu'ici (les tests existants ne couvraient que page=1 et page=2)."""
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_large_dataset(legacy_url, 150)

    # page=0 -> ramené à la page 1 (jamais une page "0" ou tout affiché d'un coup).
    zero = tc.get("/legacy", params={"page": 0})
    assert zero.status_code == 200
    assert "Page 1 / 2" in zero.text

    # page négative -> bornée à la page 1, pas d'erreur.
    negative = tc.get("/legacy", params={"page": -5})
    assert negative.status_code == 200
    assert "Page 1 / 2" in negative.text

    # page énorme -> bornée à la dernière page réelle (2), pas de 404/500 ni de
    # page vide en silence.
    huge = tc.get("/legacy", params={"page": 999999})
    assert huge.status_code == 200
    assert "Page 2 / 2" in huge.text
    assert "S00149" in huge.text

    # page non numérique -> FastAPI type `int` refuse proprement (422), jamais un 500.
    non_numeric = tc.get("/legacy", params={"page": "abc"})
    assert non_numeric.status_code == 422


def _reports_repo(legacy_url):
    from app.domain.legacy_repositories.legacy_corrections import (
        SqlLegacyCorrectionRepository,
    )

    return SqlLegacyCorrectionRepository(create_engine(legacy_url, pool_pre_ping=True))


def test_operator_can_report_error_creates_legacy_report(client, legacy_url):
    """Le signalement écrit désormais dans la FILE Legacy, plus dans le journal des bugs.

    Réécriture de ``test_operator_can_report_error_creates_bug_report`` (lot
    « signaler et corriger une ligne Legacy ») : écrire dans le journal des bugs
    ne changeait rien pour le lecteur suivant — la ligne fausse restait affichée,
    indiscernable d'une ligne juste. Le DROIT de signaler est inchangé
    (``legacy.consulter``, donc l'opérateur), seule la destination change.
    """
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
            "csrf_token": token, "row_id": row_id,
            "description": "Le client indiqué est faux.", "return_page": f"/legacy/rows/{row_id}",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    repo = _reports_repo(legacy_url)
    reports = repo.list_reports()
    assert len(reports) == 1
    assert reports[0].status == "pending"
    assert reports[0].description == "Le client indiqué est faux."
    assert reports[0].reported_by_username == "op"

    # ...et RIEN dans le journal des bugs de la base principale : c'est le point
    # du lot, le signalement en sort.
    db = factory()
    try:
        assert UserBugReportRepository(db).count() == 0
    finally:
        db.close()


def test_report_error_ignores_forged_context_reads_it_from_db(client, legacy_url):
    """Signalement d'erreur (audit C6, surface 7) : le contexte (jeu de données,
    feuille, n° de série) enregistré vient TOUJOURS d'une relecture en base par
    ``row_id`` — jamais des champs du formulaire, qu'un client pourrait forger.

    Durcissement CONSERVÉ par le lot « corriger une ligne Legacy » : seule la
    destination du signalement change (file Legacy au lieu du journal des bugs),
    pas la façon dont le contexte est établi."""
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    created = _seed_dataset(legacy_url)
    row_id = int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))
    detail = tc.get(f"/legacy/rows/{row_id}")
    token = re.search(r'name="csrf_token" value="([^"]+)"', detail.text).group(1)

    resp = tc.post(
        "/legacy/report-error",
        data={
            "csrf_token": token,
            "row_id": row_id,
            # Contexte FORGÉ : ne correspond à AUCUNE valeur réelle de la ligne.
            "serial": "INJECTED-FAKE-SERIAL",
            "reference": "INJECTED-FAKE-REF",
            "import_id": "999999",
            "dataset_name": "Faux jeu de données",
            "sheet": "FeuilleForgee",
            "description": "Description légitime de l'erreur.",
            "return_page": f"/legacy/rows/{row_id}",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200

    reports = _reports_repo(legacy_url).list_reports()
    assert len(reports) == 1
    report = reports[0]
    # Contexte RELU en base : le vrai jeu de données, la vraie feuille, le vrai n°.
    assert report.import_id == created.id
    assert report.sheet == "TP458B"
    assert report.serial == "AA001"
    # AUCUNE valeur forgée du formulaire n'a été reprise.
    assert report.serial != "INJECTED-FAKE-SERIAL"
    assert report.sheet != "FeuilleForgee"
    assert report.import_id != 999999
    # La description, elle, est bien celle saisie (c'est le seul champ libre).
    assert report.description == "Description légitime de l'erreur."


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
    assert _reports_repo(legacy_url).count_reports() == 0  # rien créé sans description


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
