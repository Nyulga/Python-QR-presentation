"""Signaler et corriger une ligne Legacy — lot « corrections Legacy ».

Trois niveaux, du plus léger au plus intégré :

- **purs (sans Docker)** : la fonction d'empreinte (ce qu'elle prend en compte, ce
  qu'elle ignore), la règle de réapplication cas par cas, la permission nouvelle,
  et l'isolement du périmètre Legacy vis-à-vis de l'application publique ;
- **intégration MariaDB** (testcontainers, auto-skip sans Docker) : le mécanisme
  complet de correction et de réapplication après réimportation, dont le TEST
  CENTRAL (réappliquée, une seule fois) et l'ATOMICITÉ ;
- **routes** (Legacy MariaDB réel + base principale SQLite) : les droits
  (``legacy.consulter`` signale, ``legacy.corriger`` corrige et traite), en
  soumission directe d'URL et pas seulement bouton masqué, l'écran dédié, le rejet
  sans motif, et l'état neutre quand la base Legacy n'est pas configurée.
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
from app.domain.legacy.corrections import (
    CORRECTION_APPLIED,
    CORRECTION_ORPHANED,
    CORRECTION_RESORBED,
    CORRECTION_SUPERSEDED,
    ORPHAN_AMBIGUOUS_MATCH,
    ORPHAN_COLUMN_MISSING,
    ORPHAN_ROW_MISSING,
    ORPHAN_SOURCE_VALUE_CHANGED,
    decide_reapplication,
    row_fingerprint,
)

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_LEGACY_SCRIPTS = _ROOT / "alembic" / "legacy"

_PASSWORD = "Sup3r-Secret-Pwd!"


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


# ═══════════════════════════ 1. Empreinte de ligne (pur) ═══════════════════════════


def test_fingerprint_is_stable_and_ignores_column_order():
    """Même contenu, entêtes présentées dans un autre ordre → MÊME empreinte.

    Sans cette propriété, un simple réordonnancement des colonnes du classeur
    ferait passer orphelines toutes les corrections des lignes sans n° de série.
    """
    a = row_fingerprint("TP458B", {"Modele": "M1", "Couleur": "RAL9005"})
    b = row_fingerprint("TP458B", {"Couleur": "RAL9005", "Modele": "M1"})
    assert a == b
    assert len(a) == 64


def test_fingerprint_depends_on_sheet_and_on_every_cell():
    """La feuille et TOUTES les cellules comptent — y compris les colonnes libres.

    C'est la décision D2 : tout le classeur est corrigeable, donc tout le classeur
    identifie la ligne.
    """
    base = {"Modele": "M1", "Couleur": "RAL9005"}
    reference = row_fingerprint("TP458B", base)
    assert row_fingerprint("MZ200B", base) != reference, "la feuille doit compter"
    assert row_fingerprint("TP458B", {**base, "Couleur": "RAL9006"}) != reference
    assert row_fingerprint("TP458B", {**base, "Extra": ""}) != reference, (
        "une colonne ajoutée, même vide, change le contenu de la ligne"
    )


def test_fingerprint_does_not_confuse_shifted_separators():
    """Deux lignes différentes ne peuvent pas fabriquer la même empreinte en jouant
    sur les séparateurs (encodage préfixé par longueur, cf. ``row_fingerprint``)."""
    assert row_fingerprint("S", {"a": "b|c", "d": "e"}) != row_fingerprint(
        "S", {"a": "b", "c|d": "e"}
    )


def test_fingerprint_treats_none_as_empty_string():
    assert row_fingerprint("S", {"a": None}) == row_fingerprint("S", {"a": ""})


# ═══════════════════════ 2. Règle de réapplication (pur) ═══════════════════════
# Les QUATRE cas du brief + les deux cas de robustesse, sans base : c'est la règle
# qui décide, et elle doit être lisible d'un coup d'œil.


def _decide(candidates):
    return decide_reapplication(
        column_name="Client",
        original_value="KAISER",
        corrected_value="KAISER FRANCE",
        candidates=candidates,
    )


def test_decide_identical_row_is_reapplied():
    assert _decide([{"Client": "KAISER"}]) == (CORRECTION_APPLIED, None)


def test_decide_missing_row_is_orphaned():
    assert _decide([]) == (CORRECTION_ORPHANED, ORPHAN_ROW_MISSING)


def test_decide_source_already_carries_correction_is_resorbed():
    """Le classeur porte déjà la valeur corrigée : NE PAS l'appliquer deux fois."""
    assert _decide([{"Client": "KAISER FRANCE"}]) == (CORRECTION_RESORBED, None)


def test_decide_source_value_changed_is_orphaned_with_its_own_reason():
    """La ligne existe mais sa valeur d'origine a changé.

    Réponse à la question laissée ouverte par le brief : **aucun état nouveau**.
    La correction retombe en ``orphaned``, avec un MOTIF distinct de la ligne
    disparue — le brief exige justement le motif (§3.2). Réappliquer par-dessus une
    source qui a bougé écraserait en silence une correction faite dans le classeur.
    """
    assert _decide([{"Client": "KAISER DEUTSCHLAND"}]) == (
        CORRECTION_ORPHANED,
        ORPHAN_SOURCE_VALUE_CHANGED,
    )


def test_decide_ambiguous_and_missing_column_are_orphaned_never_guessed():
    assert _decide([{"Client": "KAISER"}, {"Client": "KAISER"}]) == (
        CORRECTION_ORPHANED,
        ORPHAN_AMBIGUOUS_MATCH,
    )
    assert _decide([{"Autre": "x"}]) == (CORRECTION_ORPHANED, ORPHAN_COLUMN_MISSING)


# ═══════════════════ 3. Permission et isolement (purs) ═══════════════════


def test_legacy_corriger_is_declared_and_granted_to_no_role():
    """UNE permission nouvelle, dans le domaine Legacy, accordée à AUCUN rôle.

    Le superadmin la détient par code ; le PO la distribuera depuis /admin/roles.
    C'est lui qui décide qui peut faire diverger la base du classeur d'origine.
    """
    from app.domain.permissions import (
        ALL_PERMISSIONS,
        PERMISSIONS_BY_DOMAIN,
        SYSTEM_ROLE_DEFAULT_PERMISSIONS,
    )

    assert "legacy.corriger" in ALL_PERMISSIONS
    legacy_keys = [p.key for p in PERMISSIONS_BY_DOMAIN["Legacy"]]
    assert legacy_keys == ["legacy.consulter", "legacy.administrer", "legacy.corriger"]
    for role, granted in SYSTEM_ROLE_DEFAULT_PERMISSIONS.items():
        assert "legacy.corriger" not in granted, f"{role} ne doit PAS l'avoir au seed"


def test_correction_modules_never_reach_the_public_application():
    """Non-régression d'isolement : aucune ligne Legacy, corrigée ou non, ne peut
    sortir par l'application publique (miroir + portail client).

    Même garde-fou que ``test_legacy_import.py`` pour les modules d'origine, étendu
    aux modules de CE lot : ``app.public_main`` ne doit avoir aucun chemin d'import,
    direct ou transitif, vers eux — le conteneur public ne peut donc matériellement
    pas les atteindre, permissions ou pas.
    """
    from test_portal_isolation import APP_DIR, _collect_transitive_app_imports

    imported = _collect_transitive_app_imports(APP_DIR / "public_main.py")
    forbidden = {
        "app.domain.legacy.corrections",
        "app.domain.legacy_repositories.legacy_corrections",
        "app.application.legacy.corrections",
        "app.web.routes.legacy_corrections",
    }
    offenders = forbidden & imported
    assert not offenders, f"app.public_main dépend de {offenders} : fuite du périmètre Legacy."


def test_mirror_sync_does_not_mention_legacy_tables():
    """Le synchroniseur du miroir public ne connaît AUCUNE table Legacy.

    Vérification textuelle volontairement grossière mais directe : le lot n'a pas à
    ouvrir ``mirror_sync.py``, et ce test échouerait si quelqu'un le faisait un jour
    pour y brancher les corrections.
    """
    source = (_ROOT / "app" / "domain" / "mirror_sync.py").read_text(encoding="utf-8")
    for table in ("legacy_rows", "legacy_row_corrections", "legacy_error_reports"):
        assert table not in source, f"{table} apparaît dans mirror_sync.py"


# ═══════════════════ 4. Intégration MariaDB : le mécanisme ═══════════════════

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ENV_KEYS = (
    "APSYS_LEGACY_DB_HOST", "APSYS_LEGACY_DB_PORT", "APSYS_LEGACY_DB_NAME",
    "APSYS_LEGACY_DB_USER", "APSYS_LEGACY_DB_PASS",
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
        conn.execute(text("DELETE FROM legacy_row_corrections"))
        conn.execute(text("DELETE FROM legacy_error_reports"))
        conn.execute(text("DELETE FROM legacy_rows"))
        conn.execute(text("DELETE FROM legacy_imports"))
        conn.execute(text("DELETE FROM legacy_upload_staging"))
    engine.dispose()


@pytest.fixture()
def repos(legacy_url):
    """(repository des imports, repository des corrections) sur tables VIDES."""
    from app.domain.legacy_repositories.legacy_corrections import (
        SqlLegacyCorrectionRepository,
    )
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    _clean(legacy_url)
    engine = create_engine(legacy_url, pool_pre_ping=True)
    try:
        yield SqlLegacyImportRepository(engine), SqlLegacyCorrectionRepository(engine)
    finally:
        engine.dispose()


# Un classeur à DEUX feuilles : une AVEC n° de série (clé naturelle), une SANS
# (rattachement par empreinte). Les deux chemins de clé sont donc exercés partout.
def _workbook(client="KAISER", couleur="RAL9005"):
    return _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"], ["AA001", "TPN52", client]],
            "SansSerie": [["Modele", "Couleur"], ["M1", couleur]],
        }
    )


def _import(imports_repo, sheets_bytes, name="Archive 2024"):
    from app.application.legacy import import_selected_sheets

    return import_selected_sheets(
        imports_repo, name=name, filename="archive.xlsx", imported_by_username="sup",
        file_bytes=sheets_bytes, selected_sheets=["TP458B", "SansSerie"],
        max_rows=1000, empty_row_run=100,
    )


def _replace(imports_repo, import_id, sheets_bytes, selected=("TP458B", "SansSerie")):
    from app.application.legacy import replace_selected_sheets

    return replace_selected_sheets(
        imports_repo, import_id, filename="archive-v2.xlsx", imported_by_username="sup",
        file_bytes=sheets_bytes, selected_sheets=list(selected),
        max_rows=1000, empty_row_run=100,
    )


def _row(imports_repo, import_id, sheet):
    return next(r for r in imports_repo.list_rows(import_id, limit=500) if r.sheet == sheet)


def _correct(corrections_repo, row_id, column, value, username="corrector"):
    from app.application.legacy import correct_row_value

    return correct_row_value(
        corrections_repo, row_id=row_id, column_name=column, new_value=value,
        acting_username=username,
    )


# --- Le choix d'architecture : la valeur corrigée est CHERCHABLE ----------------


def test_correcting_indexed_field_makes_row_findable_by_corrected_value(repos):
    """Corriger un n° de série ⇒ la ligne se retrouve par le n° CORRIGÉ.

    C'est LE test qui justifie le sens choisi (§3.1) : la valeur corrigée est écrite
    dans ``legacy_rows``, colonne indexée comprise. Si l'on avait gardé la table
    intacte en affichant la correction par jointure, la ligne serait devenue
    introuvable par son numéro corrigé — l'inverse du but.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")

    code, correction_id = _correct(corrections_repo, row.id, "SN/Base", "AA009")
    assert code == "ok"
    assert correction_id is not None

    # Retrouvée par la valeur CORRIGÉE (recherche indexée existante, non modifiée).
    found = imports_repo.search_rows("AA009")
    assert [r.serial for r in found] == ["AA009"]
    assert found[0].data["SN/Base"] == "AA009"
    # L'ancienne valeur n'est plus celle de la ligne...
    assert imports_repo.search_rows("AA001") == []
    # ...mais elle est CONSERVÉE : la valeur d'origine du classeur n'est jamais perdue.
    corrections = corrections_repo.corrections_for_row(
        import_id=created.id, sheet="TP458B", fingerprint=found[0].original_fingerprint
    )
    assert len(corrections) == 1
    assert corrections[0].original_value == "AA001"
    assert corrections[0].corrected_value == "AA009"
    assert corrections[0].status == CORRECTION_APPLIED
    assert corrections[0].corrected_by_username == "corrector"
    # ``match_serial`` = n° du CLASSEUR, pas le corrigé : c'est lui qu'on retrouvera
    # dans le fichier réimporté.
    assert corrections[0].match_serial == "AA001"


def test_correcting_a_free_column_keeps_the_original(repos):
    """D2 : les colonnes libres sont corrigeables, pas seulement les 4 indexées."""
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "SansSerie")

    assert _correct(corrections_repo, row.id, "Couleur", "RAL7016")[0] == "ok"

    after = imports_repo.get_row(row.id)
    assert after.data["Couleur"] == "RAL7016"
    assert after.data["Modele"] == "M1", "les autres colonnes ne bougent pas"
    corrections = corrections_repo.corrections_for_row(
        import_id=created.id, sheet="SansSerie", fingerprint=after.original_fingerprint
    )
    assert (corrections[0].original_value, corrections[0].corrected_value) == (
        "RAL9005", "RAL7016"
    )
    # Ligne sans n° de série -> rattachement par EMPREINTE, pas par n°.
    assert corrections[0].match_serial is None
    assert corrections[0].row_fingerprint == after.original_fingerprint


def test_unknown_column_is_refused_and_value_already_set_is_a_no_op(repos):
    """Une colonne absente du classeur ne peut pas être inventée par le formulaire."""
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")

    assert _correct(corrections_repo, row.id, "ColonneInventee", "x")[0] == "unknown_column"
    assert _correct(corrections_repo, row.id, "Client", "KAISER")[0] == "unchanged"
    assert _correct(corrections_repo, 999999, "Client", "x")[0] == "row_not_found"
    assert corrections_repo.list_corrections() == []


# --- LE TEST CENTRAL (D1) ------------------------------------------------------


def test_correction_is_reapplied_exactly_once_after_identical_reimport(repos):
    """TEST CENTRAL : corriger, puis réimporter le MÊME contenu ⇒ réappliquée, UNE fois.

    ``replace_import`` fait ``DELETE FROM legacy_rows`` puis réinsère : les
    ``legacy_rows.id`` changent. La correction doit survivre — et ne pas se
    dupliquer en base au passage.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    serial_row = _row(imports_repo, created.id, "TP458B")
    free_row = _row(imports_repo, created.id, "SansSerie")

    assert _correct(corrections_repo, serial_row.id, "Client", "KAISER FRANCE")[0] == "ok"
    assert _correct(corrections_repo, free_row.id, "Couleur", "RAL7016")[0] == "ok"
    assert len(corrections_repo.list_corrections()) == 2

    report = _replace(imports_repo, created.id, _workbook())
    assert report is not None
    assert (report.reapplied, report.orphaned, report.resorbed) == (2, 0, 0)

    # Les identifiants de ligne ont bien changé (le piège que le lot devait éviter).
    new_serial_row = _row(imports_repo, created.id, "TP458B")
    assert new_serial_row.id != serial_row.id

    # Les valeurs corrigées sont de nouveau là...
    assert new_serial_row.data["Client"] == "KAISER FRANCE"
    assert new_serial_row.client == "KAISER FRANCE", "la colonne INDEXÉE aussi"
    assert imports_repo.search_rows("KAISER FRANCE")[0].id == new_serial_row.id
    assert _row(imports_repo, created.id, "SansSerie").data["Couleur"] == "RAL7016"

    # ...et il n'y a toujours QUE 2 corrections en base : aucune duplication.
    all_corrections = corrections_repo.list_corrections()
    assert len(all_corrections) == 2
    assert {c.status for c in all_corrections} == {CORRECTION_APPLIED}

    # Idempotence : une deuxième réimportation identique ne duplique pas davantage.
    second = _replace(imports_repo, created.id, _workbook())
    assert (second.reapplied, second.orphaned, second.resorbed) == (2, 0, 0)
    assert len(corrections_repo.list_corrections()) == 2


def test_reapplication_survives_a_correction_on_the_serial_itself(repos):
    """Deux corrections sur la MÊME ligne, dont le n° de série : les deux reviennent.

    Piège réel : si l'on appliquait les corrections une par une, corriger le n° de
    série déplacerait la clé de rattachement et la seconde correction de cette
    ligne serait déclarée orpheline à tort. La résolution se fait donc AVANT toute
    écriture.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")

    assert _correct(corrections_repo, row.id, "SN/Base", "AA009")[0] == "ok"
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    report = _replace(imports_repo, created.id, _workbook())
    assert (report.reapplied, report.orphaned, report.resorbed) == (2, 0, 0)
    after = _row(imports_repo, created.id, "TP458B")
    assert after.serial == "AA009"
    assert after.data["SN/Base"] == "AA009"
    assert after.data["Client"] == "KAISER FRANCE"


# --- Les autres cas de réimportation ------------------------------------------


def test_reimport_without_the_row_orphans_the_correction_and_never_deletes_it(repos):
    """Ligne disparue ⇒ ``orphaned`` avec motif, JAMAIS supprimée."""
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    # Nouveau classeur : la feuille TP458B ne porte plus cette ligne.
    gone = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"], ["ZZ999", "TPN52", "AUTRE"]],
            "SansSerie": [["Modele", "Couleur"], ["M1", "RAL9005"]],
        }
    )
    report = _replace(imports_repo, created.id, gone)
    assert (report.reapplied, report.orphaned, report.resorbed) == (0, 1, 0)

    corrections = corrections_repo.list_corrections()
    assert len(corrections) == 1, "la correction n'est JAMAIS supprimée"
    assert corrections[0].status == CORRECTION_ORPHANED
    assert corrections[0].orphan_reason == ORPHAN_ROW_MISSING
    # Et la valeur d'origine reste lisible : rien n'est perdu.
    assert corrections[0].original_value == "KAISER"
    assert corrections[0].corrected_value == "KAISER FRANCE"


def test_reimport_where_the_workbook_already_carries_the_value_marks_it_resorbed(repos):
    """Le classeur porte déjà la valeur corrigée ⇒ résorbée, PAS appliquée deux fois."""
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    report = _replace(imports_repo, created.id, _workbook(client="KAISER FRANCE"))
    assert (report.reapplied, report.orphaned, report.resorbed) == (0, 0, 1)

    corrections = corrections_repo.list_corrections()
    assert len(corrections) == 1
    assert corrections[0].status == CORRECTION_RESORBED
    assert corrections[0].orphan_reason is None
    # La ligne porte bien la valeur (venue du classeur, pas de la correction).
    assert _row(imports_repo, created.id, "TP458B").data["Client"] == "KAISER FRANCE"


def test_reimport_where_the_source_value_changed_orphans_with_its_own_reason(repos):
    """Valeur d'origine changée à la source ⇒ ``orphaned`` / ``source_value_changed``.

    Le cas que le brief laissait sans réponse explicite : aucun état nouveau, un
    MOTIF distinct. On ne réapplique pas par-dessus une donnée source qui a bougé.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    report = _replace(imports_repo, created.id, _workbook(client="KAISER DEUTSCHLAND"))
    assert (report.reapplied, report.orphaned, report.resorbed) == (0, 1, 0)
    correction = corrections_repo.list_corrections()[0]
    assert correction.status == CORRECTION_ORPHANED
    assert correction.orphan_reason == ORPHAN_SOURCE_VALUE_CHANGED
    # La valeur du classeur est respectée : on n'a rien écrasé.
    assert _row(imports_repo, created.id, "TP458B").data["Client"] == "KAISER DEUTSCHLAND"


def test_row_without_serial_is_reattached_by_fingerprint(repos):
    """Ligne SANS n° de série : rattachement par empreinte, réappliqué correctement.

    Et quand le contenu ORIGINAL de cette ligne change, l'empreinte ne correspond
    plus : la correction devient orpheline au lieu d'aller se poser sur une autre
    ligne — on ne devine jamais.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "SansSerie")
    assert _correct(corrections_repo, row.id, "Couleur", "RAL7016")[0] == "ok"

    # Réimportation à l'identique : l'empreinte retrouve la ligne.
    report = _replace(imports_repo, created.id, _workbook())
    assert (report.reapplied, report.orphaned, report.resorbed) == (1, 0, 0)
    assert _row(imports_repo, created.id, "SansSerie").data["Couleur"] == "RAL7016"

    # Contenu original modifié (le modèle change) : l'empreinte ne colle plus.
    moved = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"], ["AA001", "TPN52", "KAISER"]],
            "SansSerie": [["Modele", "Couleur"], ["M2", "RAL9005"]],
        }
    )
    report = _replace(imports_repo, created.id, moved)
    assert (report.reapplied, report.orphaned, report.resorbed) == (0, 1, 0)
    correction = corrections_repo.list_corrections()[0]
    assert correction.status == CORRECTION_ORPHANED
    assert correction.orphan_reason == ORPHAN_ROW_MISSING
    assert _row(imports_repo, created.id, "SansSerie").data["Couleur"] == "RAL9005"


def test_orphaned_corrections_are_not_silently_resurrected(repos):
    """Une correction orpheline ne se remet PAS en marche toute seule.

    Décision : la réapplication ne considère que les corrections ``applied``. Une
    orpheline demande une décision humaine (elle est affichée pour ça) ; la
    réappliquer d'office à la faveur d'une réimportation ultérieure serait
    exactement le genre d'écriture silencieuse que ce lot bannit.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"
    _replace(imports_repo, created.id, _workbook(client="KAISER DEUTSCHLAND"))
    assert corrections_repo.list_corrections()[0].status == CORRECTION_ORPHANED

    # Le classeur revient à son état initial : la correction reste orpheline.
    report = _replace(imports_repo, created.id, _workbook())
    assert (report.reapplied, report.orphaned, report.resorbed) == (0, 0, 0)
    assert corrections_repo.list_corrections()[0].status == CORRECTION_ORPHANED
    assert _row(imports_repo, created.id, "TP458B").data["Client"] == "KAISER"


def test_correcting_a_correction_keeps_the_workbook_value_as_origin(repos):
    """On corrige une correction par une NOUVELLE entrée ; rien n'est effacé.

    Et la nouvelle entrée hérite de la valeur du CLASSEUR : sans cela, la
    réapplication se comparerait à une valeur intermédiaire jamais présente dans le
    fichier et déclarerait la correction orpheline à tort.
    """
    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")

    assert _correct(corrections_repo, row.id, "Client", "KAISER FR")[0] == "ok"
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    corrections = corrections_repo.list_corrections()
    assert len(corrections) == 2, "la trace précédente n'est jamais effacée"
    latest, previous = corrections  # tri par id décroissant
    assert (latest.status, latest.original_value, latest.corrected_value) == (
        CORRECTION_APPLIED, "KAISER", "KAISER FRANCE"
    )
    assert (previous.status, previous.original_value, previous.corrected_value) == (
        CORRECTION_SUPERSEDED, "KAISER", "KAISER FR"
    )

    # Réimportation à l'identique : c'est bien la DERNIÈRE valeur qui est reposée.
    report = _replace(imports_repo, created.id, _workbook())
    assert (report.reapplied, report.orphaned, report.resorbed) == (1, 0, 0)
    assert _row(imports_repo, created.id, "TP458B").data["Client"] == "KAISER FRANCE"


def test_row_imported_before_this_lot_gets_its_fingerprint_frozen_on_first_correction(
    repos, legacy_url
):
    """Ligne d'AVANT ce lot (``original_fingerprint`` NULL) : corrigeable, et réappliquée.

    La migration 0002 ajoute la colonne NULLABLE **sans backfill** — pas de UPDATE
    lourd sur les dizaines de milliers de lignes de production. C'est sans danger
    précisément parce qu'une ligne insérée avant ce lot n'a, par construction, aucune
    correction : son ``data`` courant EST le contenu du classeur. L'empreinte est
    donc calculée et FIGÉE à la première correction — avant d'écrire la valeur
    corrigée, sinon elle ne serait plus celle du classeur.

    Ce test reproduit la situation en insérant la ligne en SQL direct, comme l'a fait
    l'import d'avant le lot.
    """
    imports_repo, corrections_repo = repos
    engine = create_engine(legacy_url, pool_pre_ping=True)
    try:
        with engine.begin() as conn:
            result = conn.execute(
                text(
                    "INSERT INTO legacy_imports (name, filename, row_count, headers) "
                    'VALUES (:n, :f, 1, \'{"TP458B": ["SN/Base", "Client"]}\')'
                ),
                {"n": "Archive ancienne", "f": "ancien.xlsx"},
            )
            import_id = int(result.lastrowid)
            conn.execute(
                text(
                    "INSERT INTO legacy_rows (import_id, sheet, serial, client, data) "
                    'VALUES (:i, \'TP458B\', \'AA001\', \'KAISER\', '
                    '\'{"SN/Base": "AA001", "Client": "KAISER"}\')'
                ),
                {"i": import_id},
            )
    finally:
        engine.dispose()

    row = _row(imports_repo, import_id, "TP458B")
    assert row.original_fingerprint is None, "état de départ : aucune empreinte"

    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"
    after = imports_repo.get_row(row.id)
    assert after.original_fingerprint is not None, "l'empreinte est figée à la correction"
    # Figée sur le contenu DU CLASSEUR, pas sur la ligne déjà corrigée.
    assert after.original_fingerprint == row_fingerprint(
        "TP458B", {"SN/Base": "AA001", "Client": "KAISER"}
    )
    assert after.data["Client"] == "KAISER FRANCE"

    # Et la correction se réapplique bien à la réimportation.
    report = _replace(
        imports_repo,
        import_id,
        _wb_bytes({"TP458B": [["SN/Base", "Client"], ["AA001", "KAISER"]]}),
        selected=("TP458B",),
    )
    assert (report.reapplied, report.orphaned, report.resorbed) == (1, 0, 0)
    assert _row(imports_repo, import_id, "TP458B").data["Client"] == "KAISER FRANCE"


# --- ATOMICITÉ ----------------------------------------------------------------


def test_failed_reapplication_rolls_back_the_whole_reimport(repos, monkeypatch):
    """Si la réapplication échoue, la réimportation ENTIÈRE est annulée.

    On ne laisse jamais un jeu de données à moitié corrigé : ni les lignes
    supprimées, ni les nouvelles insérées, ni les métadonnées modifiées.
    """
    import app.domain.legacy_repositories.legacy_imports as imports_module

    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    before_rows = imports_repo.count_rows(created.id)
    before_filename = imports_repo.get_import(created.id).filename

    def _boom(*_args, **_kwargs):
        raise RuntimeError("réapplication en échec (simulée)")

    monkeypatch.setattr(imports_module, "reapply_corrections", _boom)
    with pytest.raises(RuntimeError):
        _replace(imports_repo, created.id, _workbook(client="AUTRE CLIENT"))

    # Tout est resté en place : lignes, contenu corrigé, métadonnées.
    assert imports_repo.count_rows(created.id) == before_rows
    assert imports_repo.get_import(created.id).filename == before_filename
    kept = imports_repo.get_row(row.id)
    assert kept is not None, "la ligne d'origine n'a pas été supprimée"
    assert kept.data["Client"] == "KAISER FRANCE"
    assert corrections_repo.list_corrections()[0].status == CORRECTION_APPLIED


# --- Signalements : cycle de vie ----------------------------------------------


def test_report_lifecycle_and_reject_requires_a_reason(repos):
    from app.application.legacy import (
        pending_reports_count,
        report_row_error,
        treat_error_report,
    )

    imports_repo, corrections_repo = repos
    created = _import(imports_repo, _workbook())
    row = _row(imports_repo, created.id, "TP458B")

    report_id = report_row_error(
        imports_repo, corrections_repo, row_id=row.id,
        description="Le client est faux.", reported_by_username="op",
    )
    assert report_id is not None
    assert report_row_error(
        imports_repo, corrections_repo, row_id=999999, description="x",
        reported_by_username="op",
    ) is None
    assert pending_reports_count(corrections_repo) == 1

    # Rejet SANS motif : refusé, le signalement reste à traiter.
    assert treat_error_report(
        corrections_repo, report_id, status="rejected", resolution_note="   ",
        acting_username="corrector",
    ) == (False, "note_required")
    assert corrections_repo.get_report(report_id).status == "pending"

    # État inconnu : refusé aussi (on ne peut pas remettre un signalement à pending).
    assert treat_error_report(
        corrections_repo, report_id, status="pending", resolution_note="x",
        acting_username="corrector",
    )[1] == "bad_status"

    # « traité » sans motif est permis (la correction elle-même fait la preuve).
    assert treat_error_report(
        corrections_repo, report_id, status="treated", resolution_note="",
        acting_username="corrector",
    ) == (True, "")
    treated = corrections_repo.get_report(report_id)
    assert treated.status == "treated"
    assert treated.treated_by_username == "corrector"
    assert pending_reports_count(corrections_repo) == 0


# ═══════════════════ 5. Routes : droits, écran, état neutre ═══════════════════


@pytest.fixture()
def client(legacy_url, monkeypatch):
    """TestClient intranet (base principale SQLite) + base Legacy MariaDB réelle."""
    from app.core.database import get_db
    from app.domain.legacy_db import legacy_engine
    from app.domain.models import Base

    monkeypatch.setenv("APSYS_SECRET_KEY", "legacy-corrections-tests-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    get_settings.cache_clear()
    legacy_engine.cache_clear()
    _clean(legacy_url)

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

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
        db.add(User(username=username, password_hash=hash_password(_PASSWORD), role=role))
        db.commit()
    finally:
        db.close()


def _seed_role(factory, name, permissions):
    """Rôle SUR MESURE avec ses cases cochées (comme le ferait /admin/roles)."""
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


def _csrf(html):
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "jeton CSRF introuvable dans la page"
    return match.group(1)


def _login(tc, username):
    csrf = _csrf(tc.get("/").text)
    resp = tc.post(
        "/login",
        data={"username": username, "password": _PASSWORD, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303, resp.text


def _seed_dataset(legacy_url):
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    engine = create_engine(legacy_url, pool_pre_ping=True)
    try:
        return _import(SqlLegacyImportRepository(engine), _workbook())
    finally:
        engine.dispose()


def _repos_for(legacy_url):
    from app.domain.legacy_repositories.legacy_corrections import (
        SqlLegacyCorrectionRepository,
    )
    from app.domain.legacy_repositories.legacy_imports import SqlLegacyImportRepository

    engine = create_engine(legacy_url, pool_pre_ping=True)
    return SqlLegacyImportRepository(engine), SqlLegacyCorrectionRepository(engine)


def _first_row_id(tc):
    return int(re.search(r"/legacy/rows/(\d+)", tc.get("/legacy").text).group(1))


def test_operator_can_report_but_can_neither_correct_nor_treat(client, legacy_url):
    """Un opérateur (``legacy.consulter`` seule) SIGNALE, mais ne corrige ni ne traite.

    Refus vérifié **en soumission directe d'URL**, pas seulement bouton masqué : le
    CSRF est fourni (jeton légitime issu du formulaire de signalement) pour isoler
    le refus de PERMISSION (403) du refus CSRF (419).
    """
    tc, factory = client
    _seed_user(factory, "op", "operateur")
    _login(tc, "op")
    _seed_dataset(legacy_url)
    row_id = _first_row_id(tc)
    detail = tc.get(f"/legacy/rows/{row_id}")
    assert detail.status_code == 200
    token = _csrf(detail.text)

    # Signaler : autorisé (demande du PO).
    reported = tc.post(
        "/legacy/report-error",
        data={"csrf_token": token, "row_id": row_id, "description": "Client faux.",
              "return_page": f"/legacy/rows/{row_id}"},
        follow_redirects=True,
    )
    assert reported.status_code == 200
    _imports_repo, corrections_repo = _repos_for(legacy_url)
    assert corrections_repo.count_reports() == 1
    report_id = corrections_repo.list_reports()[0].id

    # Corriger : REFUSÉ.
    assert tc.post(
        f"/legacy/rows/{row_id}/correct",
        data={"csrf_token": token, "column": "Client", "value": "PIRATE"},
        follow_redirects=False,
    ).status_code == 403
    # Traiter : REFUSÉ.
    assert tc.post(
        f"/legacy/corrections/{report_id}/treat",
        data={"csrf_token": token, "status": "treated", "resolution_note": "ok"},
        follow_redirects=False,
    ).status_code == 403
    # L'écran de traitement : REFUSÉ.
    assert tc.get("/legacy/corrections", follow_redirects=False).status_code == 403

    # Rien n'a bougé : ni la ligne, ni le signalement.
    assert corrections_repo.get_report(report_id).status == "pending"
    assert corrections_repo.list_corrections() == []
    assert _imports_repo.get_row(row_id).data["Client"] == "KAISER"
    # Et aucun bouton de correction ne lui est proposé.
    assert "/correct" not in detail.text
    assert "/legacy/corrections" not in detail.text


def test_custom_role_with_legacy_corriger_sees_and_can(client, legacy_url):
    """Rôle SUR MESURE portant ``legacy.corriger`` : il VOIT et il PEUT.

    La promesse RBAC tenue jusqu'au bout — une permission cochée produit la
    fonction, entrée de menu comprise. C'est exactement là que le défaut de 1.42.0
    s'était logé (route gardée, lien inexistant).
    """
    tc, factory = client
    _seed_role(factory, "correcteur", ("legacy.consulter", "legacy.corriger"))
    _seed_user(factory, "corr", "correcteur")
    _login(tc, "corr")
    created = _seed_dataset(legacy_url)
    row_id = _first_row_id(tc)

    # L'entrée de menu existe, et la page s'ouvre.
    assert "/legacy/corrections" in tc.get("/legacy").text
    queue = tc.get("/legacy/corrections")
    assert queue.status_code == 200

    detail = tc.get(f"/legacy/rows/{row_id}")
    assert f"/legacy/rows/{row_id}/correct" in detail.text
    token = _csrf(detail.text)
    corrected = tc.post(
        f"/legacy/rows/{row_id}/correct",
        data={"csrf_token": token, "column": "Client", "value": "KAISER FRANCE",
              "return_page": f"/legacy/rows/{row_id}"},
        follow_redirects=True,
    )
    assert corrected.status_code == 200
    # La fiche montre la valeur corrigée, le marqueur, et la valeur d'origine.
    assert "KAISER FRANCE" in corrected.text
    assert "corrigé" in corrected.text
    assert "KAISER" in corrected.text
    assert "volontairement" in corrected.text.lower(), (
        "la page doit DIRE que la valeur diffère volontairement du classeur"
    )

    _imports_repo, corrections_repo = _repos_for(legacy_url)
    stored = corrections_repo.list_corrections()
    assert len(stored) == 1
    assert (stored[0].original_value, stored[0].corrected_value) == ("KAISER", "KAISER FRANCE")
    assert stored[0].import_id == created.id


def test_custom_role_without_legacy_corriger_neither_sees_nor_can(client, legacy_url):
    """Le même rôle SANS la permission : ne voit pas, ne peut pas (route incluse)."""
    tc, factory = client
    _seed_role(factory, "lecteur_legacy", ("legacy.consulter",))
    _seed_user(factory, "lect", "lecteur_legacy")
    _login(tc, "lect")
    _seed_dataset(legacy_url)
    row_id = _first_row_id(tc)

    page = tc.get("/legacy")
    assert page.status_code == 200
    assert "/legacy/corrections" not in page.text
    detail = tc.get(f"/legacy/rows/{row_id}")
    assert "/correct" not in detail.text
    assert tc.get("/legacy/corrections", follow_redirects=False).status_code == 403
    assert tc.post(
        f"/legacy/rows/{row_id}/correct",
        data={"csrf_token": _csrf(detail.text), "column": "Client", "value": "X"},
        follow_redirects=False,
    ).status_code == 403


def test_orphaned_corrections_and_counter_are_visible_on_the_screen(client, legacy_url):
    """Les corrections non réappliquées APPARAISSENT dans l'écran, avec leur motif.

    Sans cet affichage, une réimportation les ferait disparaître de la vue de tout
    le monde — c'est le premier point à ne pas manquer du lot.
    """
    tc, factory = client
    _seed_role(factory, "correcteur2", ("legacy.consulter", "legacy.corriger"))
    _seed_user(factory, "corr2", "correcteur2")
    _login(tc, "corr2")
    created = _seed_dataset(legacy_url)
    imports_repo, corrections_repo = _repos_for(legacy_url)
    row = _row(imports_repo, created.id, "TP458B")
    assert _correct(corrections_repo, row.id, "Client", "KAISER FRANCE")[0] == "ok"

    # Réimportation où la ligne a disparu : la correction devient orpheline.
    gone = _wb_bytes(
        {
            "TP458B": [[], ["SN/Base", "Référence", "Client"], ["ZZ999", "TPN52", "AUTRE"]],
            "SansSerie": [["Modele", "Couleur"], ["M1", "RAL9005"]],
        }
    )
    report = _replace(imports_repo, created.id, gone)
    assert report.orphaned == 1

    screen = tc.get("/legacy/corrections")
    assert screen.status_code == 200
    assert "KAISER FRANCE" in screen.text, "la correction orpheline est listée"
    # Les apostrophes sont échappées par Jinja (``&#39;``) : on cherche donc des
    # fragments qui n'en portent pas, pour ne pas tester l'échappement HTML.
    assert "1 correction(s)" in screen.text
    assert "pas pu être réappliquées" in screen.text
    assert "existe plus dans le classeur réimporté" in screen.text, "le MOTIF est affiché"


def test_pending_reports_badge_counts_in_the_menu(client, legacy_url):
    """Compteur des signalements à traiter au menu, comme « Journal des bugs »."""
    tc, factory = client
    _seed_role(factory, "correcteur3", ("legacy.consulter", "legacy.corriger"))
    _seed_user(factory, "corr3", "correcteur3")
    _login(tc, "corr3")
    created = _seed_dataset(legacy_url)
    imports_repo, corrections_repo = _repos_for(legacy_url)
    row = _row(imports_repo, created.id, "TP458B")
    corrections_repo.create_report(
        import_id=created.id, sheet=row.sheet, serial=row.serial, row_id=row.id,
        description="Client faux.", reported_by_username="op",
    )

    page = tc.get("/legacy")
    assert page.status_code == 200
    assert "signalement(s) Legacy a traiter" in page.text


def test_reject_without_reason_is_refused_through_the_route(client, legacy_url):
    """Rejet sans motif refusé PAR LA ROUTE : un rejet muet ne vaut rien pour qui signale."""
    tc, factory = client
    _seed_role(factory, "correcteur4", ("legacy.consulter", "legacy.corriger"))
    _seed_user(factory, "corr4", "correcteur4")
    _login(tc, "corr4")
    created = _seed_dataset(legacy_url)
    _imports_repo, corrections_repo = _repos_for(legacy_url)
    report_id = corrections_repo.create_report(
        import_id=created.id, sheet="TP458B", serial="AA001", row_id=None,
        description="Client faux.", reported_by_username="op",
    )

    screen = tc.get("/legacy/corrections")
    token = _csrf(screen.text)
    refused = tc.post(
        f"/legacy/corrections/{report_id}/treat",
        data={"csrf_token": token, "status": "rejected", "resolution_note": "  "},
        follow_redirects=True,
    )
    assert refused.status_code == 200
    assert "doit être motivé" in refused.text
    assert corrections_repo.get_report(report_id).status == "pending"

    # Avec motif : accepté, et le motif est visible pour celui qui a signalé.
    accepted = tc.post(
        f"/legacy/corrections/{report_id}/treat",
        data={"csrf_token": token, "status": "rejected",
              "resolution_note": "Le classeur est juste, erreur de lecture."},
        follow_redirects=True,
    )
    assert accepted.status_code == 200
    stored = corrections_repo.get_report(report_id)
    assert stored.status == "rejected"
    assert stored.resolution_note == "Le classeur est juste, erreur de lecture."
    assert "erreur de lecture" in accepted.text


# --- État neutre quand la base Legacy n'est pas configurée --------------------


@pytest.fixture()
def client_without_legacy(monkeypatch):
    """TestClient intranet SANS base Legacy configurée (fonctionnalité éteinte)."""
    from app.core.database import get_db
    from app.domain.legacy_db import legacy_engine
    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "legacy-off-tests-secret-key-0123456789")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    get_settings.cache_clear()
    legacy_engine.cache_clear()

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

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


@pytest.mark.slow
def test_screens_show_a_neutral_state_when_legacy_is_not_configured(client_without_legacy):
    """Base Legacy absente ⇒ état NEUTRE, aucune exception, démarrage intact.

    Convention Legacy (``legacy_engine()`` renvoie ``None``) : « non configurée » =
    fonctionnalité éteinte, jamais une erreur. Le badge de menu vaut 0 sans tenter
    de requête, et l'écran des corrections s'affiche vide.
    """
    tc, factory = client_without_legacy
    _seed_user(factory, "sup", "superadmin")
    _login(tc, "sup")

    screen = tc.get("/legacy/corrections")
    assert screen.status_code == 200
    assert "non configurée" in screen.text
    assert "Traceback" not in screen.text

    # Le badge ne s'affiche pas (compteur à 0), et le menu ne casse pas.
    assert "signalement(s) Legacy a traiter" not in screen.text

    # Signaler / corriger sur une base absente : message propre, pas de 500.
    token = _csrf(screen.text)
    for path, payload in (
        ("/legacy/report-error", {"row_id": "1", "description": "x"}),
        ("/legacy/rows/1/correct", {"column": "Client", "value": "x"}),
    ):
        resp = tc.post(path, data={"csrf_token": token, **payload}, follow_redirects=True)
        assert resp.status_code == 200, path
        assert "Traceback" not in resp.text
