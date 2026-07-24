"""Migration 0021 (RBAC) sur MariaDB réelle (testcontainers, auto-skip sans Docker).

Prouve, sur une base migrée par Alembic de zéro à ``head`` :
- les tables ``roles`` / ``role_permissions`` sont créées ;
- ``users.role`` est devenu VARCHAR (plus un Enum) et porte la FK vers ``roles.name`` ;
- le seed reproduit EXACTEMENT la cartographie attendue à ``head`` (non-régression
  des 3 rôles système, seeds 0021 + 0024 cumulés), superadmin sans aucune permission ;
- toutes les permissions semées appartiennent au registre canonique ;
- le downgrade d'un cran retire les 2 tables et rétablit l'Enum.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.domain.permissions import ALL_PERMISSIONS

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Cartographie attendue APRÈS ``upgrade head`` (figée). Le seed de 0021 est
# l'instantané de l'existant d'avant la mission RBAC ; les migrations suivantes
# qui ajoutent un domaine de permissions l'enrichissent, et cette table doit
# suivre — ici, le domaine SAV / RMA semé par 0024.
_OPERATEUR_0021 = frozenset(
    {
        "scan.utiliser",
        "produits.consulter",
        "qc.effectuer",
        "logistique.expedier",
        "mobile.acces",
        "legacy.consulter",
    }
)
_ADMIN_0021 = _OPERATEUR_0021 | frozenset(
    {
        "produits.creer",
        "produits.modifier",
        "produits.corbeille",
        "produits.exporter",
        "series.generer",
        "series.exporter",
        "qc.administrer",
        "fabrication.valider",
        "logistique.administrer",
        "facturation.gerer",
        "referentiel.gerer",
        "reglages.modifier",
        "libelles.editer",
    }
)

# Domaine SAV / RMA semé par la migration 0024 (lot S1) : l'atelier consulte,
# réceptionne, diagnostique et commente ; admin obtient tout le domaine SAUF
# ``rma.reopen`` (réservée au superadmin, qui l'a par code).
_OPERATEUR_RMA_0024 = frozenset(
    {"rma.view", "rma.receive", "rma.diagnose", "rma.add_comments"}
)
_ADMIN_RMA_0024 = _OPERATEUR_RMA_0024 | frozenset(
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

_OPERATEUR = _OPERATEUR_0021 | _OPERATEUR_RMA_0024
_ADMIN = _ADMIN_0021 | _ADMIN_RMA_0024


def _permissions_of(conn, role_name: str) -> frozenset[str]:
    rows = conn.execute(
        text(
            """
            SELECT rp.permission
            FROM role_permissions rp
            JOIN roles r ON r.id = rp.role_id
            WHERE r.name = :name
            """
        ),
        {"name": role_name},
    ).scalars()
    return frozenset(rows)


@pytest.mark.integration
def test_roles_migration_seed_and_reversibility(monkeypatch):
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
        monkeypatch.setenv("APSYS_SECRET_KEY", "roles-migration-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            command.upgrade(cfg, "head")

            with engine.connect() as conn:
                # 1) Tables présentes.
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert {"roles", "role_permissions"} <= tables

                # 2) users.role est un VARCHAR (plus un enum) + FK vers roles.name.
                col_type = conn.execute(
                    text(
                        "SELECT DATA_TYPE FROM information_schema.columns "
                        "WHERE table_schema = DATABASE() AND table_name = 'users' "
                        "AND column_name = 'role'"
                    )
                ).scalar()
                assert col_type == "varchar", f"users.role devrait être varchar, pas {col_type}"

                fk = conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM information_schema.key_column_usage
                        WHERE table_schema = DATABASE()
                          AND table_name = 'users'
                          AND column_name = 'role'
                          AND referenced_table_name = 'roles'
                          AND referenced_column_name = 'name'
                        """
                    )
                ).scalar()
                assert fk == 1, "FK users.role → roles.name manquante"

                # 3) Les 3 rôles système, tous is_system, superadmin sans permission.
                roles = dict(
                    conn.execute(text("SELECT name, is_system FROM roles")).all()
                )
                assert set(roles) == {"superadmin", "admin", "operateur"}
                assert all(bool(flag) for flag in roles.values()), "rôles système non marqués"

                assert _permissions_of(conn, "superadmin") == frozenset()
                assert _permissions_of(conn, "operateur") == _OPERATEUR
                assert _permissions_of(conn, "admin") == _ADMIN

                # 4) Tout ce qui est semé appartient au registre canonique.
                all_seeded = _permissions_of(conn, "operateur") | _permissions_of(conn, "admin")
                assert all_seeded <= ALL_PERMISSIONS

            # 5) Downgrade d'un cran : tables retirées, users.role redevenu enum.
            command.downgrade(cfg, "0020_qc_procedure_pdf_longblob")
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
                assert "roles" not in tables and "role_permissions" not in tables
                col_type = conn.execute(
                    text(
                        "SELECT DATA_TYPE FROM information_schema.columns "
                        "WHERE table_schema = DATABASE() AND table_name = 'users' "
                        "AND column_name = 'role'"
                    )
                ).scalar()
                assert col_type == "enum", f"users.role devrait être redevenu enum, pas {col_type}"
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
