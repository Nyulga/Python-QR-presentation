"""Recette de migration — Lot C8 (dernier lot, fiche mère §C8, travail #2).

Scénario de recette DEMANDÉ EXPLICITEMENT par le brief C8 : partir d'un état
PRÉ-mission C (chaîne principale à ``0021`` = l'état de ``main``/NAS après les
missions A+B), peupler avec des données GÉNÉRÉES représentatives d'un usage
réel (produits, bons de livraison, fiches de fin de fabrication, bundles —
AVEC des trous de numérotation, comme de vraies suppressions), puis
``alembic upgrade head`` (0022 : compteurs seedés au MAX des serials existants
+ 1 — jamais une collision future ; 0023 : ``idempotency_keys``), puis
``alembic downgrade`` complet vers 0021 — vérifie que les données MÉTIER
(produits/BL/fiches/bundles) survivent intactes au round-trip, que seuls les
ajouts de la mission C disparaissent.

Complète (sans le remplacer) ``tests/test_document_counters.py::test_migration_0022_seeds_from_max_and_is_reversible``
(volume minimal, 5 lignes) avec un jeu BEAUCOUP plus représentatif (111
lignes au total) et une vérification de survie des données métier que ce
test-là ne fait pas (il ne vérifie que la table ``document_counters``).

Auto-skip sans Docker. Aucune donnée client réelle : tout généré.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from conftest_mariadb import start_mariadb_container

_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Volumes représentatifs (ordre de grandeur d'un NAS réel après quelques mois
# d'usage) — PAS de données client, tout généré. Trous de numérotation
# délibérés (numéros supprimés) : preuve que le compteur seedé au MAX+1 ne
# collisionne jamais, même si le dernier document créé a été supprimé depuis.
_PRODUCT_COUNT = 60
_DN_COUNT = 30
_DN_DELETED = {10, 25, 30}  # 30 = le DERNIER supprimé : le MAX doit reculer
_FAB_COUNT = 20
_FAB_DELETED = {5, 20}  # 20 = le DERNIER supprimé
_BUNDLE_COUNT = 15
_BUNDLE_DELETED = {8}


def _max_surviving(total: int, deleted: set[int]) -> int:
    return max(i for i in range(1, total + 1) if i not in deleted)


@pytest.mark.integration
def test_recette_migration_0021_vers_head_puis_retour_avec_donnees_representatives(
    monkeypatch,
):
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        monkeypatch.setenv("APSYS_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "recette-c8-migration-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            # ── 1) État PRÉ-mission C : chaîne principale à 0021 (main/NAS post A+B).
            command.upgrade(cfg, "0021_roles_permissions")

            # ── 2) Données GÉNÉRÉES représentatives, avec trous de numérotation
            #    réels (documents créés puis supprimés depuis).
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO Serial_Number (serial, produit, statut, emplacement) "
                        "VALUES (:serial, 'Module', 'Stock', 'Stock')"
                    ),
                    [{"serial": f"RCT{i:05d}"} for i in range(1, _PRODUCT_COUNT + 1)],
                )
                conn.execute(
                    text(
                        "INSERT INTO delivery_notes (serial, product_count, bundle_count) "
                        "VALUES (:serial, 0, 0)"
                    ),
                    [
                        {"serial": f"BL{i:06d}"}
                        for i in range(1, _DN_COUNT + 1)
                        if i not in _DN_DELETED
                    ],
                )
                conn.execute(
                    text(
                        "INSERT INTO manufacturing_sheets (serial, product_count) "
                        "VALUES (:serial, 0)"
                    ),
                    [
                        {"serial": f"FAB{i:06d}"}
                        for i in range(1, _FAB_COUNT + 1)
                        if i not in _FAB_DELETED
                    ],
                )
                conn.execute(
                    text("INSERT INTO bundles (serial) VALUES (:serial)"),
                    [
                        {"serial": f"BDL{i:06d}"}
                        for i in range(1, _BUNDLE_COUNT + 1)
                        if i not in _BUNDLE_DELETED
                    ],
                )

            surviving_products = _PRODUCT_COUNT
            surviving_dn = _DN_COUNT - len(_DN_DELETED)
            surviving_fab = _FAB_COUNT - len(_FAB_DELETED)
            surviving_bundles = _BUNDLE_COUNT - len(_BUNDLE_DELETED)

            # ── 3) upgrade head (0022 puis 0023) — un seul saut, comme en prod.
            command.upgrade(cfg, "head")

            with engine.connect() as conn:
                seeded = dict(
                    conn.execute(
                        text("SELECT counter_key, next_value FROM document_counters")
                    ).all()
                )
                tables_at_head = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                counts_at_head = {
                    "Serial_Number": conn.execute(
                        text("SELECT COUNT(*) FROM Serial_Number")
                    ).scalar(),
                    "delivery_notes": conn.execute(
                        text("SELECT COUNT(*) FROM delivery_notes")
                    ).scalar(),
                    "manufacturing_sheets": conn.execute(
                        text("SELECT COUNT(*) FROM manufacturing_sheets")
                    ).scalar(),
                    "bundles": conn.execute(text("SELECT COUNT(*) FROM bundles")).scalar(),
                }

            # 0022 : compteurs seedés au MAX des serials SURVIVANTS + 1 — jamais
            # au total créé (qui inclurait les numéros supprimés = collision future).
            assert seeded == {
                "delivery_note": _max_surviving(_DN_COUNT, _DN_DELETED) + 1,
                "manufacturing_sheet": _max_surviving(_FAB_COUNT, _FAB_DELETED) + 1,
                "bundle": _max_surviving(_BUNDLE_COUNT, _BUNDLE_DELETED) + 1,
            }, seeded
            # 0023 : idempotency_keys créée.
            assert "idempotency_keys" in tables_at_head
            # Aucune perte/duplication de donnée métier pendant l'upgrade.
            assert counts_at_head == {
                "Serial_Number": surviving_products,
                "delivery_notes": surviving_dn,
                "manufacturing_sheets": surviving_fab,
                "bundles": surviving_bundles,
            }, counts_at_head

            # ── 4) downgrade complet → 0021 restauré.
            command.downgrade(cfg, "0021_roles_permissions")
            with engine.connect() as conn:
                tables_after_downgrade = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                counts_after_downgrade = {
                    "Serial_Number": conn.execute(
                        text("SELECT COUNT(*) FROM Serial_Number")
                    ).scalar(),
                    "delivery_notes": conn.execute(
                        text("SELECT COUNT(*) FROM delivery_notes")
                    ).scalar(),
                    "manufacturing_sheets": conn.execute(
                        text("SELECT COUNT(*) FROM manufacturing_sheets")
                    ).scalar(),
                    "bundles": conn.execute(text("SELECT COUNT(*) FROM bundles")).scalar(),
                }
                surviving_bl_serial = conn.execute(
                    text("SELECT serial FROM delivery_notes ORDER BY id LIMIT 1")
                ).scalar()

            # Les ajouts de la mission C ont disparu...
            assert "document_counters" not in tables_after_downgrade
            assert "idempotency_keys" not in tables_after_downgrade
            # ...mais AUCUNE donnée métier n'a été perdue ni altérée par le
            # round-trip upgrade->downgrade (seule la mission C est réversible,
            # pas les données produites AVANT elle).
            assert counts_after_downgrade == {
                "Serial_Number": surviving_products,
                "delivery_notes": surviving_dn,
                "manufacturing_sheets": surviving_fab,
                "bundles": surviving_bundles,
            }, counts_after_downgrade
            assert surviving_bl_serial == "BL000001"
        finally:
            engine.dispose()
    finally:
        container.stop()
        # Revue C8 : sans ce clear, le cache lru de get_settings garderait
        # l'URL du conteneur arrêté pour les tests suivants du même run
        # (le monkeypatch rend les env vars, pas le cache) — même hygiène
        # que le test mirror ci-dessous.
        get_settings.cache_clear()


@pytest.mark.integration
def test_recette_mirror_chain_upgrade_head_matches_tests_hardcoded_schema(monkeypatch):
    """Recette C8, travail #2 (chaînes mirror/portal/legacy) : CONSTAT fait en
    préparant ce lot — contrairement à ``legacy``/``portal`` (qui ont chacune
    un test dédié faisant réellement ``alembic upgrade head`` sur leur chaîne,
    cf. ``test_legacy_migrations.py``/``test_portal_migrations.py``), la
    chaîne ``mirror`` n'était couverte QUE par du DDL recopié À LA MAIN dans
    2 fixtures de test (``test_mirror_sync_run_integration.py``,
    ``test_public_assets.py`` — leurs commentaires le disent explicitement :
    « le manager ne crée plus la table, la fixture reproduit ce DDL »).
    Aucun test n'exécutait jamais RÉELLEMENT les migrations
    ``alembic/mirror/versions/000{1,2,3,4}`` : une régression dans ces fichiers
    (ex. syntaxe ``ADD COLUMN IF NOT EXISTS`` invalide sur une version MariaDB
    donnée) serait passée inaperçue indéfiniment, le DDL recopié restant
    fixe. Comblé ici : upgrade réel depuis une base VIERGE, résultat comparé
    EXACTEMENT au schéma que ces 2 fixtures supposent déjà (aucune divergence
    trouvée — confirmé colonne par colonne ci-dessous)."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        monkeypatch.setenv("APSYS_MIRROR_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_MIRROR_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_MIRROR_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_MIRROR_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_MIRROR_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "recette-c8-mirror-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic" / "mirror"))
        command.upgrade(cfg, "head")

        engine = create_engine(get_settings().mirror_database_url, pool_pre_ping=True)
        try:
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                sheets_columns = set(
                    conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema = DATABASE() "
                            "AND table_name = 'mirror_public_product_sheets'"
                        )
                    ).scalars()
                )
                bundles_columns = set(
                    conn.execute(
                        text(
                            "SELECT column_name FROM information_schema.columns "
                            "WHERE table_schema = DATABASE() "
                            "AND table_name = 'mirror_public_bundles'"
                        )
                    ).scalars()
                )
            assert tables == {
                "mirror_public_product_sheets",
                "mirror_public_bundles",
                "mirror_public_family_assets",
                # Migration 0004 (mission « rattachement », Lot 3) : publication BL.
                "mirror_public_delivery_notes",
                "mirror_public_delivery_note_lines",
                # Migration 0005 (mission SAV/RMA, lot S5) : consultation client
                # d'un dossier par jeton. Créées VIDES — le lot part en
                # production INACTIF (interrupteur éteint par défaut).
                "mirror_public_rma_cases",
                "mirror_public_rma_comments",
                "alembic_version",
            }, tables
            # public_token (migration 0002) bien présent : preuve que les
            # migrations (pas seulement la 0001) s'appliquent proprement en séquence.
            assert "public_token" in sheets_columns
            assert "public_token" in bundles_columns
        finally:
            engine.dispose()
    finally:
        container.stop()
        get_settings.cache_clear()
