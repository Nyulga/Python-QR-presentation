"""Migration 0024 (module SAV / RMA) sur MariaDB réelle (auto-skip sans Docker).

Prouve, sur une base migrée par Alembic de zéro :
- les 5 tables ``rma_*`` sont créées avec leurs index, leurs FK (avec les bonnes
  règles ON DELETE) et la contrainte d'unicité ``(rma_case_id, serial_normalized)`` ;
- la colonne ``rma_attachments.content`` est bien un LONGBLOB (piège des 64 Ko) ;
- le seed des permissions ``rma.*`` est exact par rôle, et cohérent avec le
  registre canonique (le seed est une copie FIGÉE : ce test est le lien qui
  empêche les deux de diverger) ;
- AUCUNE table existante n'est modifiée par cette révision ;
- le **cycle complet upgrade → downgrade → upgrade** est réversible, y compris
  le nettoyage des permissions semées.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.domain.permissions import ALL_PERMISSIONS, SYSTEM_ROLE_DEFAULT_PERMISSIONS

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent

_RMA_TABLES = ("rma_cases", "rma_items", "rma_events", "rma_comments", "rma_attachments")

_PREVIOUS_REVISION = "0023_idempotency_keys"

# Attendus FIGÉS (copie de la migration, écrite à la main ici pour que toute
# divergence casse le test plutôt que de passer inaperçue).
_OPERATEUR_RMA = frozenset({"rma.view", "rma.receive", "rma.diagnose", "rma.add_comments"})
_ADMIN_RMA = _OPERATEUR_RMA | frozenset(
    {
        "rma.create",
        "rma.edit",
        "rma.assign",
        "rma.transition",
        "rma.close",
        "rma.cancel",
        "rma.view_internal_comments",
        "rma.manage_attachments",
        "rma.print_label",
        "rma.export",
    }
)


def _rma_permissions_of(conn, role_name: str) -> frozenset[str]:
    rows = conn.execute(
        text(
            """
            SELECT rp.permission
            FROM role_permissions rp
            JOIN roles r ON r.id = rp.role_id
            WHERE r.name = :name AND rp.permission LIKE 'rma.%'
            """
        ),
        {"name": role_name},
    ).scalars()
    return frozenset(rows)


def _tables(conn) -> set[str]:
    return set(
        conn.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = DATABASE()"
            )
        ).scalars()
    )


def _colonnes(conn, table: str) -> dict[str, tuple[str, str]]:
    """colonne → (type de données, nullable) pour ``table``."""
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


def _foreign_keys(conn, table: str) -> dict[str, tuple[str, str, str]]:
    """colonne → (table cible, colonne cible, règle ON DELETE)."""
    return {
        colonne: (table_cible, colonne_cible, regle)
        for colonne, table_cible, colonne_cible, regle in conn.execute(
            text(
                """
                SELECT k.column_name, k.referenced_table_name, k.referenced_column_name,
                       c.delete_rule
                FROM information_schema.key_column_usage k
                JOIN information_schema.referential_constraints c
                  ON c.constraint_name = k.constraint_name
                 AND c.constraint_schema = k.table_schema
                WHERE k.table_schema = DATABASE() AND k.table_name = :t
                  AND k.referenced_table_name IS NOT NULL
                """
            ),
            {"t": table},
        ).all()
    }


def _index(conn, table: str) -> set[str]:
    return set(
        conn.execute(
            text("SELECT index_name FROM information_schema.statistics WHERE table_schema = "
                 "DATABASE() AND table_name = :t"),
            {"t": table},
        ).scalars()
    )


@pytest.mark.integration
def test_migration_0024_schema_seed_et_cycle_complet(monkeypatch):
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
        monkeypatch.setenv("APSYS_SECRET_KEY", "rma-migration-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            # --- 1) État JUSTE AVANT 0024 : les tables rma_* n'existent pas.
            command.upgrade(cfg, _PREVIOUS_REVISION)
            with engine.connect() as conn:
                avant = _tables(conn)
                assert not (set(_RMA_TABLES) & avant)
                # Empreinte des tables existantes, pour prouver plus bas que la
                # révision ne touche à AUCUNE d'entre elles.
                empreinte_avant = {
                    table: _colonnes(conn, table)
                    for table in sorted(avant)
                    if not table.startswith("alembic")
                }
                permissions_avant = {
                    role: _rma_permissions_of(conn, role)
                    for role in ("superadmin", "admin", "operateur")
                }
            assert permissions_avant == {
                "superadmin": frozenset(),
                "admin": frozenset(),
                "operateur": frozenset(),
            }

            # --- 2) upgrade 0024.
            command.upgrade(cfg, "0024_rma_module")
            with engine.connect() as conn:
                apres = _tables(conn)
                assert set(_RMA_TABLES) <= apres, "table rma_* manquante"

                # 2a) Aucune table existante modifiée (même colonnes, mêmes types).
                empreinte_apres = {
                    table: _colonnes(conn, table) for table in empreinte_avant
                }
                assert empreinte_apres == empreinte_avant, (
                    "la migration 0024 a modifié une table existante"
                )
                # Aucune table supprimée non plus.
                assert avant <= apres

                # 2b) Colonnes clés de rma_cases.
                cases = _colonnes(conn, "rma_cases")
                assert cases["rma_number"] == ("varchar", "NO")
                assert cases["client_id"] == ("int", "NO")
                assert cases["client_name"] == ("varchar", "NO")
                assert cases["status"] == ("varchar", "NO")
                assert cases["public_token"] == ("varchar", "YES")
                assert cases["demande_sav_id"] == ("int", "YES")
                assert cases["resolution"] == ("varchar", "YES")

                # 2c) LONGBLOB (le piège des 64 Ko du BLOB par défaut).
                attachments = _colonnes(conn, "rma_attachments")
                assert attachments["content"] == ("longblob", "NO")

                # 2d) FK et règles ON DELETE.
                fk_cases = _foreign_keys(conn, "rma_cases")
                assert fk_cases["client_id"] == ("clients", "id", "RESTRICT")
                assert fk_cases["assignee_user_id"] == ("users", "id", "SET NULL")
                assert fk_cases["created_by_user_id"] == ("users", "id", "SET NULL")
                assert fk_cases["demande_sav_id"] == ("demandes_sav", "id", "SET NULL")

                fk_items = _foreign_keys(conn, "rma_items")
                assert fk_items["rma_case_id"] == ("rma_cases", "id", "CASCADE")
                assert fk_items["product_id"] == ("Serial_Number", "id", "SET NULL")
                assert fk_items["bundle_id"] == ("bundles", "id", "SET NULL")
                assert fk_items["technician_user_id"] == ("users", "id", "SET NULL")

                for table in ("rma_events", "rma_comments", "rma_attachments"):
                    assert _foreign_keys(conn, table)["rma_case_id"] == (
                        "rma_cases",
                        "id",
                        "CASCADE",
                    )
                assert _foreign_keys(conn, "rma_events")["rma_item_id"] == (
                    "rma_items",
                    "id",
                    "SET NULL",
                )
                assert _foreign_keys(conn, "rma_attachments")["rma_item_id"] == (
                    "rma_items",
                    "id",
                    "SET NULL",
                )

                # 2e) Index de la fiche mission §20 + unicité composite.
                index_cases = _index(conn, "rma_cases")
                assert {
                    "ix_rma_cases_status",
                    "ix_rma_cases_client_id",
                    "ix_rma_cases_assignee_user_id",
                    "ix_rma_cases_opened_at",
                } <= index_cases
                assert {"rma_number", "public_token"} <= index_cases  # UNIQUE
                index_items = _index(conn, "rma_items")
                assert "ix_rma_items_serial_normalized" in index_items
                assert "uq_rma_items_case_serial" in index_items

                # 2f) Seed des permissions, exact par rôle.
                assert _rma_permissions_of(conn, "operateur") == _OPERATEUR_RMA
                assert _rma_permissions_of(conn, "admin") == _ADMIN_RMA
                # superadmin détient tout par CODE : jamais de ligne en base.
                assert _rma_permissions_of(conn, "superadmin") == frozenset()
                # rma.reopen n'est accordée à personne par défaut.
                assert "rma.reopen" not in _ADMIN_RMA | _OPERATEUR_RMA

                # 2g) Le seed FIGÉ de la migration et le registre canonique ne
                #     doivent pas diverger.
                semees = _rma_permissions_of(conn, "operateur") | _rma_permissions_of(
                    conn, "admin"
                )
                assert semees <= ALL_PERMISSIONS
                assert _OPERATEUR_RMA == {
                    k for k in SYSTEM_ROLE_DEFAULT_PERMISSIONS["operateur"] if k.startswith("rma.")
                }
                assert _ADMIN_RMA == {
                    k for k in SYSTEM_ROLE_DEFAULT_PERMISSIONS["admin"] if k.startswith("rma.")
                }

            # --- 3) Le seed est IDEMPOTENT : le rejouer ne crée pas de doublon.
            with engine.begin() as conn:
                doublons_avant = conn.execute(
                    text(
                        "SELECT COUNT(*) FROM role_permissions WHERE permission LIKE 'rma.%'"
                    )
                ).scalar()
            command.downgrade(cfg, _PREVIOUS_REVISION)
            command.upgrade(cfg, "0024_rma_module")
            with engine.connect() as conn:
                doublons_apres = conn.execute(
                    text(
                        "SELECT COUNT(*) FROM role_permissions WHERE permission LIKE 'rma.%'"
                    )
                ).scalar()
            assert doublons_apres == doublons_avant == len(_OPERATEUR_RMA) + len(_ADMIN_RMA)

            # --- 4) Downgrade : tables ET permissions retirées.
            command.downgrade(cfg, _PREVIOUS_REVISION)
            with engine.connect() as conn:
                restantes = _tables(conn)
                assert not (set(_RMA_TABLES) & restantes), "table rma_* survivante"
                assert (
                    conn.execute(
                        text(
                            "SELECT COUNT(*) FROM role_permissions "
                            "WHERE permission LIKE 'rma.%'"
                        )
                    ).scalar()
                    == 0
                ), "permissions rma.* non nettoyées au downgrade"
                # Les tables existantes sont intactes après l'aller-retour.
                assert {
                    table: _colonnes(conn, table) for table in empreinte_avant
                } == empreinte_avant

            # --- 5) Re-upgrade (scénario de restauration) : état identique.
            command.upgrade(cfg, "head")
            with engine.connect() as conn:
                assert set(_RMA_TABLES) <= _tables(conn)
                assert _rma_permissions_of(conn, "operateur") == _OPERATEUR_RMA
                assert _rma_permissions_of(conn, "admin") == _ADMIN_RMA

            # --- 6) Aucune dérive modèles ↔ migration (filet anti-oubli).
            command.check(cfg)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
