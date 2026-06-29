"""Tests du validateur de schéma read-only (app/core/schema_validation).

- garde-fou pur : le DDL au démarrage a bien disparu de ``app.core.database`` ;
- intégration MariaDB (testcontainers, auto-skip sans Docker) : refus si base non
  migrée, succès si estampillée à head, refus si une table interdite subsiste.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from app.core import schema_validation as sv

pytest_plugins = ["conftest_mariadb"]


def test_database_module_has_no_runtime_ddl():
    """Garde-fou : plus aucune fonction de DDL au démarrage applicatif."""
    import app.core.database as db

    assert not hasattr(db, "ensure_quality_control_schema")
    assert not hasattr(db, "_add_column_if_missing")


def _head() -> str:
    head = sv._script_head(sv._PROJECT_ROOT / "alembic")
    assert head, "head Alembic introuvable"
    return head


def test_validate_main_schema_raises_when_not_migrated(mariadb_engine):
    # L'engine de test a les tables (create_all) mais aucune alembic_version.
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
    with pytest.raises(sv.SchemaValidationError) as exc:
        sv.validate_main_schema(mariadb_engine)
    assert "migr" in str(exc.value).lower()


def test_validate_main_schema_passes_when_stamped_to_head(mariadb_engine):
    head = _head()
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:v)"), {"v": head})
    try:
        sv.validate_main_schema(mariadb_engine)  # ne doit pas lever
    finally:
        with mariadb_engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))


def test_validate_main_schema_rejects_forbidden_cms_table(mariadb_engine):
    head = _head()
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(64) NOT NULL)"))
        conn.execute(text("INSERT INTO alembic_version (version_num) VALUES (:v)"), {"v": head})
        conn.execute(text("CREATE TABLE IF NOT EXISTS cms_contents (id INT PRIMARY KEY)"))
    try:
        with pytest.raises(sv.SchemaValidationError) as exc:
            sv.validate_main_schema(mariadb_engine)
        assert "interdites" in str(exc.value).lower()
    finally:
        with mariadb_engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS cms_contents"))
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
