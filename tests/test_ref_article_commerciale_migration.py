"""Migration 0026 (références commerciales) sur MariaDB réelle.

Auto-skip sans Docker (même patron que tests/test_reference_publication_migration.py).
Prouve, sur une base migrée par Alembic de zéro puis peuplée à la révision 0025 :

- les 3 tables commerciales sont créées (colonnes, FK CASCADE, index, UNIQUE)
  et ``product_references.commercial_reference_id`` est ajoutée NOT NULL + FK
  RESTRICT — SANS toucher les colonnes existantes (migration purement additive,
  AUCUN changement de type : contrainte PO + piège archive) ;
- le SEED copie CHAQUE référence (active OU archivée) en commerciale (code,
  désignation, is_active, sort_order), la lie, et copie ses lignes de
  publication ET ses specs de plaque vers les tables commerciales — les lignes
  d'origine restant STRICTEMENT intactes (aucune donnée effacée/altérée) ;
- RESTRICT : une commerciale liée ne peut pas être supprimée ;
- le cycle upgrade → downgrade → upgrade est réversible (le downgrade retire
  UNIQUEMENT les objets 0026, les données article restent intactes) ;
- ``alembic check`` ne détecte aucune dérive modèles ↔ migrations à head.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent

_PREVIOUS_REVISION = "0025_reference_publication"
_REVISION = "0026_commercial_references"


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


def _rows(conn, sql: str, **params):
    return conn.execute(text(sql), params).all()


@pytest.mark.integration
def test_migration_0026_seed_et_cycle_complet(monkeypatch):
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
        monkeypatch.setenv("APSYS_SECRET_KEY", "commercial-references-secret-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            # --- 0) État à 0025 : catalogue (2 actives + 1 archivée), avec
            # publication éditée + specs plaque sur TPN52 (matière du seed).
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
                for code, designation, active, sort_order in (
                    ("TPN52", "Tête T4 CCT", 1, 2),
                    ("TPN53", "Tête T4 RVB", 1, 5),
                    ("OLD01", "", 0, 0),
                ):
                    conn.execute(
                        text(
                            "INSERT INTO product_references "
                            "(sous_ensemble_id, family_id, code, designation, is_active, sort_order) "
                            "VALUES (:cid, :fid, :code, :designation, :active, :sort_order)"
                        ),
                        {
                            "cid": category_id,
                            "fid": family_id,
                            "code": code,
                            "designation": designation,
                            "active": active,
                            "sort_order": sort_order,
                        },
                    )
                tpn52_id = conn.execute(
                    text("SELECT id FROM product_references WHERE code = 'TPN52'")
                ).scalar()
                # Politique ÉDITÉE (différente de la reprise 0025 par défaut) +
                # specs plaque — le seed doit copier EXACTEMENT ces lignes.
                conn.execute(
                    text(
                        "DELETE FROM reference_publication_fields WHERE reference_id = :rid"
                    ),
                    {"rid": tpn52_id},
                )
                for surface, key in (
                    ("product_sheet", "serial"),
                    ("product_sheet", "statut"),
                    ("product_sheet", "nameplate_specs"),
                    ("bundle", "product_serial"),
                ):
                    conn.execute(
                        text(
                            "INSERT INTO reference_publication_fields "
                            "(reference_id, surface, field_key) VALUES (:rid, :surface, :key)"
                        ),
                        {"rid": tpn52_id, "surface": surface, "key": key},
                    )
                for index, (label, value) in enumerate(
                    (("Alimentation", "230 V ~ 50 Hz"), ("Puissance", "240 W"))
                ):
                    conn.execute(
                        text(
                            "INSERT INTO reference_nameplate_specs "
                            "(reference_id, label, value, sort_order) "
                            "VALUES (:rid, :label, :value, :sort_order)"
                        ),
                        {"rid": tpn52_id, "label": label, "value": value, "sort_order": index},
                    )
                empreinte_avant = _colonnes(conn, "product_references")
                pub_avant = _rows(
                    conn,
                    "SELECT reference_id, surface, field_key "
                    "FROM reference_publication_fields ORDER BY id",
                )
                specs_avant = _rows(
                    conn,
                    "SELECT reference_id, label, value, sort_order "
                    "FROM reference_nameplate_specs ORDER BY id",
                )

            # --- 1) upgrade 0026 : seed copie + lien + satellites.
            command.upgrade(cfg, _REVISION)
            with engine.connect() as conn:
                # Chaque article (active OU archivée) a SA commerciale copie, liée.
                links = _rows(
                    conn,
                    """
                    SELECT p.code, p.designation, p.is_active, p.sort_order,
                           c.code, c.designation, c.is_active, c.sort_order
                    FROM product_references p
                    JOIN commercial_references c ON c.id = p.commercial_reference_id
                    ORDER BY p.id
                    """,
                )
                assert len(links) == 3
                for (p_code, p_des, p_act, p_sort, c_code, c_des, c_act, c_sort) in links:
                    assert (p_code, p_des, p_act, p_sort) == (c_code, c_des, c_act, c_sort)
                # Lien NOT NULL.
                cols = _colonnes(conn, "product_references")
                assert cols["commercial_reference_id"] == ("int", "NO")
                # Colonnes existantes STRICTEMENT intactes (purement additif).
                assert {
                    k: v for k, v in cols.items() if k != "commercial_reference_id"
                } == empreinte_avant
                # Lignes d'origine (publication + plaque article) intactes.
                assert _rows(
                    conn,
                    "SELECT reference_id, surface, field_key "
                    "FROM reference_publication_fields ORDER BY id",
                ) == pub_avant
                assert _rows(
                    conn,
                    "SELECT reference_id, label, value, sort_order "
                    "FROM reference_nameplate_specs ORDER BY id",
                ) == specs_avant
                # Copie publication/plaque de TPN52 sur SA commerciale.
                com_tpn52 = conn.execute(
                    text(
                        "SELECT commercial_reference_id FROM product_references "
                        "WHERE code = 'TPN52'"
                    )
                ).scalar()
                assert _rows(
                    conn,
                    "SELECT surface, field_key FROM commercial_reference_publication_fields "
                    "WHERE reference_id = :cid ORDER BY id",
                    cid=com_tpn52,
                ) == [
                    ("product_sheet", "serial"),
                    ("product_sheet", "statut"),
                    ("product_sheet", "nameplate_specs"),
                    ("bundle", "product_serial"),
                ]
                assert _rows(
                    conn,
                    "SELECT label, value, sort_order FROM commercial_reference_nameplate_specs "
                    "WHERE reference_id = :cid ORDER BY sort_order, id",
                    cid=com_tpn52,
                ) == [("Alimentation", "230 V ~ 50 Hz", 0), ("Puissance", "240 W", 1)]
                # FK des satellites commerciaux = CASCADE ; lien article = RESTRICT.
                fk_rules = dict(
                    _rows(
                        conn,
                        """
                        SELECT k.table_name, c.delete_rule
                        FROM information_schema.key_column_usage k
                        JOIN information_schema.referential_constraints c
                          ON c.constraint_name = k.constraint_name
                         AND c.constraint_schema = k.table_schema
                        WHERE k.table_schema = DATABASE()
                          AND k.referenced_table_name = 'commercial_references'
                        """,
                    )
                )
                assert fk_rules["commercial_reference_publication_fields"] == "CASCADE"
                assert fk_rules["commercial_reference_nameplate_specs"] == "CASCADE"
                assert fk_rules["product_references"] == "RESTRICT"
                index_names = set(
                    conn.execute(
                        text(
                            "SELECT index_name FROM information_schema.statistics "
                            "WHERE table_schema = DATABASE() "
                            "AND table_name = 'commercial_reference_publication_fields'"
                        )
                    ).scalars()
                )
                assert "ix_commercial_reference_publication_fields_reference_id" in index_names
                assert "uq_commercial_reference_publication_fields_key" in index_names

            # --- 2) RESTRICT prouvé : supprimer une commerciale liée échoue.
            with pytest.raises(IntegrityError):
                with engine.begin() as conn:
                    conn.execute(
                        text("DELETE FROM commercial_references WHERE code = 'TPN52'")
                    )

            # --- 3) downgrade : objets 0026 retirés, données article intactes.
            command.downgrade(cfg, _PREVIOUS_REVISION)
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert "commercial_references" not in tables
                assert "commercial_reference_publication_fields" not in tables
                assert "commercial_reference_nameplate_specs" not in tables
                assert _colonnes(conn, "product_references") == empreinte_avant
                assert _rows(
                    conn,
                    "SELECT reference_id, surface, field_key "
                    "FROM reference_publication_fields ORDER BY id",
                ) == pub_avant
                assert _rows(
                    conn,
                    "SELECT reference_id, label, value, sort_order "
                    "FROM reference_nameplate_specs ORDER BY id",
                ) == specs_avant

            # --- 4) upgrade REJOUÉ (réversibilité) + head + zéro dérive.
            command.upgrade(cfg, "head")
            command.check(cfg)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
