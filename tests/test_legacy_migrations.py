"""Chaîne Alembic LEGACY (``alembic/legacy``) — socle du Lot 4B « import/export ».

Trois niveaux, du plus léger au plus intégré :
- garde-fous SANS base : head de la chaîne lisible, chaque table requise par le
  validateur est bien créée par la révision initiale ;
- configuration : ``Settings.legacy_database_url`` (vide = Legacy désactivée,
  complète et encodée sinon) ;
- intégration MariaDB réelle (testcontainers, auto-skip sans Docker) : cycle
  refus-avant-migration → ``upgrade head`` → validation OK + 2 tables +
  indépendance de la chaîne → ``downgrade base`` → tables supprimées.
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core import schema_validation as sv
from app.core.config import Settings, get_settings

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_LEGACY_SCRIPTS = _ROOT / "alembic" / "legacy"

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402


def test_legacy_chain_head_is_readable():
    assert sv._script_head(_LEGACY_SCRIPTS) == "0002_legacy_corrections"


def test_required_legacy_tables_covered_by_the_chain():
    """Chaque table exigée par le validateur est créée par UNE révision de la chaîne.

    Balaye toute la chaîne, plus seulement la révision initiale (le lot
    « corriger une ligne Legacy » en ajoute deux en 0002) : sinon ce garde-fou
    échouerait à chaque nouvelle table, ou serait figé sur un fichier et cesserait
    de couvrir les suivantes.
    """
    sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((_LEGACY_SCRIPTS / "versions").glob("*.py"))
    )
    for table in sv.REQUIRED_LEGACY_TABLES:
        assert f"CREATE TABLE {table}" in sources, f"table absente du DDL : {table}"


def test_legacy_chain_revisions_form_a_single_line():
    """La chaîne Legacy reste LINÉAIRE et fermée sur elle-même.

    Deux défauts silencieux couverts ici : une révision qui déclarerait un
    ``down_revision`` inconnu (chaîne cassée), et une révision dont le
    ``down_revision`` serait ``None`` en plus de 0001 (deux racines = deux têtes,
    et ``_script_head`` lèverait ou renverrait n'importe laquelle).
    """
    import re

    revisions: dict[str, str | None] = {}
    for path in sorted((_LEGACY_SCRIPTS / "versions").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        revision = re.search(r'^revision: str = "([^"]+)"', source, re.MULTILINE).group(1)
        down = re.search(
            r"^down_revision: str \| None = (None|\"[^\"]+\")", source, re.MULTILINE
        ).group(1)
        revisions[revision] = None if down == "None" else down.strip('"')

    roots = [rev for rev, down in revisions.items() if down is None]
    assert roots == ["0001_legacy_initial_schema"], f"racines inattendues : {roots}"
    for revision, down in revisions.items():
        assert down is None or down in revisions, (
            f"{revision} référence un down_revision inconnu : {down!r}"
        )
    parents = [down for down in revisions.values() if down is not None]
    assert len(parents) == len(set(parents)), "deux révisions partagent le même parent (branche)"


def test_legacy_database_url_empty_when_not_configured():
    settings = Settings(secret_key="x" * 32, _env_file=None)
    assert settings.legacy_database_url == ""


def test_legacy_database_url_built_and_quoted_when_configured():
    settings = Settings(
        secret_key="x" * 32,
        legacy_db_host="db",
        legacy_db_name="apsys_qr_legacy",
        legacy_db_user="apsys_legacy_app",
        legacy_db_pass="p@ss word",
        _env_file=None,
    )
    assert settings.legacy_database_url == (
        "mysql+pymysql://apsys_legacy_app:p%40ss+word@db:3306/"
        "apsys_qr_legacy?charset=utf8mb4"
    )


@pytest.mark.integration
def test_legacy_migrations_full_lifecycle(monkeypatch):
    """Cycle réel sur MariaDB : refus → upgrade → validation → downgrade."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        monkeypatch.setenv("APSYS_LEGACY_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_LEGACY_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_LEGACY_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_LEGACY_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_LEGACY_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "legacy-migrations-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_LEGACY_SCRIPTS))

        engine = create_engine(get_settings().legacy_database_url, pool_pre_ping=True)
        try:
            # 1) Base vierge : refus explicite (pas d'alembic_version).
            with pytest.raises(sv.SchemaValidationError):
                sv.validate_legacy_schema(engine)

            # 2) upgrade head : socle exact + chaîne indépendante.
            command.upgrade(cfg, "head")
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            """
                            SELECT table_name FROM information_schema.tables
                            WHERE table_schema = DATABASE()
                            """
                        )
                    ).scalars()
                )
            assert sv.REQUIRED_LEGACY_TABLES <= tables
            assert "users" not in tables, "la chaîne Legacy ne doit rien créer d'intranet"
            assert "portal_accounts" not in tables, "la chaîne Legacy ne doit rien créer du portail"

            # 3) Validation read-only OK sur base migrée (celle du boot intranet).
            sv.validate_legacy_schema(engine)

            # 4) downgrade base : réversibilité.
            command.downgrade(cfg, "base")
            with engine.connect() as conn:
                remaining = set(
                    conn.execute(
                        text(
                            """
                            SELECT table_name FROM information_schema.tables
                            WHERE table_schema = DATABASE()
                            """
                        )
                    ).scalars()
                )
            assert not (sv.REQUIRED_LEGACY_TABLES & remaining)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
