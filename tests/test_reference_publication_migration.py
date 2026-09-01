"""Migration 0025 (politique de publication par référence) sur MariaDB réelle.

Auto-skip sans Docker (même patron que tests/test_rma_migration.py). Prouve,
sur une base migrée par Alembic de zéro puis peuplée à la révision 0024 :

- la table ``reference_publication_fields`` est créée (colonnes, FK CASCADE,
  index, contrainte UNIQUE) sans toucher aucune table existante ;
- la REPRISE DE DONNÉES (§16) génère, pour CHAQUE référence (active OU
  archivée), la publication EFFECTIVE d'aujourd'hui :
  * config personnalisée : clés inconnues et ``sensitive`` (``commentaire``)
    écartées, ``serial``/``product_serial`` forcés, ``publish_reference``
    décoché → pas d'identité de référence, ``publish_sav_contact`` ABSENT du
    JSON → True (défaut R2), ``custom:<id>`` limité aux champs existants et
    actifs, ``nameplate_specs`` si le gabarit de plaque est activé ;
  * install neuve (aucune clé ``app_settings``) : les DÉFAUTS de
    ``public_product_sheet_settings()`` — le cœur du §16 (aucun changement
    visible clients) ;
  * repli legacy ``nameplate_identity`` (ancien format) pour ``enabled`` ;
- le cycle complet upgrade → downgrade → upgrade est réversible (le test
  rejoue l'upgrade avec TROIS configurations successives) ;
- ``alembic check`` ne détecte aucune dérive modèles ↔ migrations à head.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent

_PREVIOUS_REVISION = "0024_rma_module"
_REVISION = "0025_reference_publication"

# Config PERSONNALISÉE du scénario 1 (volontairement sale : clé inconnue,
# ``commentaire`` sensible, doublon, ids de champs perso inactif/inexistant).
_CUSTOM_SETTINGS_TEMPLATE = (
    '{"fields": ["statut", "commentaire", "cle_inconnue", "client", "statut"], '
    '"custom_field_ids": [%(active_id)d, %(inactive_id)d, 999999], '
    '"bundle_fields": ["emplacement", "product_serial", "commentaire", "bogus"], '
    '"publish_reference": false}'
)

# Attendus FIGÉS (écrits à la main : toute divergence doit casser le test).
_EXPECTED_SHEET_CUSTOM = [
    "serial",
    "statut",
    "client",
    "sav_contact",  # clé publish_sav_contact ABSENTE du JSON → True (défaut R2)
    "custom:%(active_id)d",
    "nameplate_specs",  # gabarit nameplate_template.enabled = true
]
_EXPECTED_BUNDLE_CUSTOM = ["emplacement", "product_serial"]

_EXPECTED_SHEET_DEFAULT = [
    "serial",
    "product_family",
    "sous_ensemble",
    "statut",
    "reference_code",
    "reference_designation",
    "sav_contact",
]
_EXPECTED_BUNDLE_DEFAULT = [
    "product_serial",
    "product_family",
    "sous_ensemble",
    "ordre_fabrication",
    "statut",
    "emplacement",
    "date_fab",
]


def _colonnes(conn, table: str) -> dict[str, tuple[str, str]]:
    return {
        nom: (type_donnees, nullable)
        for nom, type_donnees, nullable in conn.execute(
            text(
                "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = :t"
            ),
            {"t": table},
        ).all()
    }


def _policy(conn, reference_id: int) -> dict[str, list[str]]:
    rows = conn.execute(
        text(
            "SELECT surface, field_key FROM reference_publication_fields "
            "WHERE reference_id = :rid ORDER BY id"
        ),
        {"rid": reference_id},
    ).all()
    grouped: dict[str, list[str]] = {}
    for surface, key in rows:
        grouped.setdefault(surface, []).append(key)
    return grouped


def _reference_ids(conn) -> list[int]:
    return [
        int(v)
        for v in conn.execute(text("SELECT id FROM product_references ORDER BY id")).scalars()
    ]


@pytest.mark.integration
def test_migration_0025_reprise_et_cycle_complet(monkeypatch):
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
        monkeypatch.setenv("APSYS_SECRET_KEY", "reference-publication-secret-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            # --- 0) État à 0024 : catalogue + config globale personnalisée.
            command.upgrade(cfg, _PREVIOUS_REVISION)
            with engine.begin() as conn:
                conn.execute(text("INSERT INTO product_families (name) VALUES ('Muza')"))
                family_id = conn.execute(text("SELECT id FROM product_families")).scalar()
                conn.execute(
                    text(
                        "INSERT INTO sous_ensemble_produit (nom, family_id) "
                        "VALUES ('Caisson Muza', :fid)"
                    ),
                    {"fid": family_id},
                )
                category_id = conn.execute(
                    text("SELECT id FROM sous_ensemble_produit")
                ).scalar()
                # 3 références : 2 actives + 1 ARCHIVÉE (la reprise couvre tout).
                for code, active in (("TPN52", 1), ("TPN53", 1), ("OLD01", 0)):
                    conn.execute(
                        text(
                            "INSERT INTO product_references "
                            "(sous_ensemble_id, family_id, code, is_active) "
                            "VALUES (:cid, :fid, :code, :active)"
                        ),
                        {"cid": category_id, "fid": family_id, "code": code, "active": active},
                    )
                # Champs perso : un actif, un inactif (seul l'actif est repris).
                conn.execute(
                    text(
                        "INSERT INTO product_custom_fields (field_key, label, is_active) "
                        "VALUES ('couleur', 'Couleur', 1), ('ancien', 'Ancien', 0)"
                    )
                )
                active_id = conn.execute(
                    text("SELECT id FROM product_custom_fields WHERE field_key = 'couleur'")
                ).scalar()
                inactive_id = conn.execute(
                    text("SELECT id FROM product_custom_fields WHERE field_key = 'ancien'")
                ).scalar()
                conn.execute(
                    text(
                        "INSERT INTO app_settings (setting_key, setting_value) "
                        "VALUES ('public_product_sheet_settings', :value), "
                        "('nameplate_template', '{\"enabled\": true, \"sections\": []}')"
                    ),
                    {
                        "value": _CUSTOM_SETTINGS_TEMPLATE
                        % {"active_id": active_id, "inactive_id": inactive_id}
                    },
                )
                empreinte_avant = _colonnes(conn, "product_references")

            # --- 1) upgrade 0025 : reprise « config personnalisée ».
            command.upgrade(cfg, _REVISION)
            expected_sheet = [
                key % {"active_id": active_id} if "%" in key else key
                for key in _EXPECTED_SHEET_CUSTOM
            ]
            with engine.connect() as conn:
                ref_ids = _reference_ids(conn)
                assert len(ref_ids) == 3
                for rid in ref_ids:  # actives ET archivée
                    assert _policy(conn, rid) == {
                        "product_sheet": expected_sheet,
                        "bundle": _EXPECTED_BUNDLE_CUSTOM,
                    }, f"reprise inattendue pour la référence {rid}"
                # Table existante intouchée + FK CASCADE + UNIQUE en place.
                assert _colonnes(conn, "product_references") == empreinte_avant
                cols = _colonnes(conn, "reference_publication_fields")
                assert cols["reference_id"] == ("int", "NO")
                assert cols["surface"] == ("varchar", "NO")
                assert cols["field_key"] == ("varchar", "NO")
                assert cols["created_at"] == ("datetime", "NO")
                fk = conn.execute(
                    text(
                        """
                        SELECT c.delete_rule
                        FROM information_schema.key_column_usage k
                        JOIN information_schema.referential_constraints c
                          ON c.constraint_name = k.constraint_name
                         AND c.constraint_schema = k.table_schema
                        WHERE k.table_schema = DATABASE()
                          AND k.table_name = 'reference_publication_fields'
                          AND k.referenced_table_name = 'product_references'
                        """
                    )
                ).scalar()
                assert fk == "CASCADE"
                index_names = set(
                    conn.execute(
                        text(
                            "SELECT index_name FROM information_schema.statistics "
                            "WHERE table_schema = DATABASE() "
                            "AND table_name = 'reference_publication_fields'"
                        )
                    ).scalars()
                )
                assert "ix_reference_publication_fields_reference_id" in index_names
                assert "uq_reference_publication_fields_key" in index_names

            # --- 2) downgrade : table retirée, catalogue intact.
            command.downgrade(cfg, _PREVIOUS_REVISION)
            with engine.begin() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert "reference_publication_fields" not in tables
                assert _colonnes(conn, "product_references") == empreinte_avant
                # Scénario 2 : INSTALL NEUVE (aucune clé app_settings).
                conn.execute(
                    text(
                        "DELETE FROM app_settings WHERE setting_key IN "
                        "('public_product_sheet_settings', 'nameplate_template')"
                    )
                )

            # --- 3) upgrade REJOUÉ : reprise « défauts » (§16, cœur du lot).
            command.upgrade(cfg, _REVISION)
            with engine.connect() as conn:
                for rid in _reference_ids(conn):
                    assert _policy(conn, rid) == {
                        "product_sheet": _EXPECTED_SHEET_DEFAULT,
                        "bundle": _EXPECTED_BUNDLE_DEFAULT,
                    }

            # --- 4) Repli LEGACY du gabarit de plaque (``nameplate_identity``).
            command.downgrade(cfg, _PREVIOUS_REVISION)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO app_settings (setting_key, setting_value) "
                        "VALUES ('nameplate_identity', '{\"enabled\": true, \"fields\": []}')"
                    )
                )
            command.upgrade(cfg, _REVISION)
            with engine.connect() as conn:
                for rid in _reference_ids(conn):
                    assert _policy(conn, rid)["product_sheet"] == (
                        _EXPECTED_SHEET_DEFAULT + ["nameplate_specs"]
                    )

            # --- 5) head + aucune dérive modèles ↔ migrations.
            command.upgrade(cfg, "head")
            command.check(cfg)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
