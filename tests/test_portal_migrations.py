"""Chaîne Alembic PORTAIL (``alembic/portal``) — socle du Lot 1 « espace client ».

Trois niveaux, du plus léger au plus intégré :
- garde-fous SANS base : head de la chaîne lisible, chaque table requise par le
  validateur est bien créée par la révision initiale (anti-désynchronisation
  entre ``REQUIRED_PORTAL_TABLES`` et le DDL réel) ;
- configuration : ``Settings.portal_database_url`` (vide = portail désactivé,
  complète et correctement encodée sinon) ;
- intégration MariaDB réelle (testcontainers, auto-skip sans Docker — même
  convention que ``test_alembic_no_drift``) : cycle complet refus-avant-migration
  → ``upgrade head`` → validation OK + 5 tables + indépendance de la chaîne →
  ``downgrade base`` → tables supprimées (réversibilité, arbitrage A11).
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core import schema_validation as sv
from app.core.config import Settings, get_settings

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_PORTAL_SCRIPTS = _ROOT / "alembic" / "portal"

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402


def test_portal_chain_head_is_readable():
    """La chaîne portail est lisible et son head est la révision initiale."""
    assert sv._script_head(_PORTAL_SCRIPTS) == "0001_portal_initial_schema"


def test_required_portal_tables_covered_by_initial_revision():
    """Chaque table exigée par le validateur est créée par la révision 0001.

    Garde-fou statique : si une table est ajoutée à ``REQUIRED_PORTAL_TABLES``
    sans migration (ou renommée d'un seul côté), ce test casse sans Docker.
    """
    source = (_PORTAL_SCRIPTS / "versions" / "0001_portal_initial_schema.py").read_text(
        encoding="utf-8"
    )
    for table in sv.REQUIRED_PORTAL_TABLES:
        assert f"CREATE TABLE {table}" in source, f"table absente du DDL : {table}"


def test_portal_database_url_empty_when_not_configured():
    """Convention « désactivé » : sans APSYS_PORTAL_DB_*, l'URL est vide."""
    settings = Settings(secret_key="x" * 32, _env_file=None)
    assert settings.portal_database_url == ""


def test_portal_database_url_built_and_quoted_when_configured():
    """URL complète et identifiants encodés (mot de passe avec caractères spéciaux)."""
    settings = Settings(
        secret_key="x" * 32,
        portal_db_host="db",
        portal_db_name="apsys_qr_portal",
        portal_db_user="apsys_portal_public",
        portal_db_pass="p@ss word",
        _env_file=None,
    )
    assert settings.portal_database_url == (
        "mysql+pymysql://apsys_portal_public:p%40ss+word@db:3306/"
        "apsys_qr_portal?charset=utf8mb4"
    )


@pytest.mark.integration
def test_portal_migrations_full_lifecycle(monkeypatch):
    """Cycle réel sur MariaDB : refus → upgrade → validation → downgrade.

    Prouve, sur une base réelle jetable :
    1. le validateur REFUSE une base portail non migrée (démarrage public bloqué) ;
    2. ``upgrade head`` crée exactement le socle attendu (5 tables portail,
       AUCUNE table intranet/miroir : chaîne indépendante) ;
    3. ``validate_portal_schema`` passe sur la base migrée ;
    4. ``downgrade base`` supprime les 5 tables (réversibilité A11).
    """
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (dev local / CI sans Docker)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        # alembic/portal/env.py résout l'URL depuis get_settings().portal_database_url.
        monkeypatch.setenv("APSYS_PORTAL_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_PORTAL_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_PORTAL_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_PORTAL_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_PORTAL_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "portal-migrations-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_PORTAL_SCRIPTS))

        engine = create_engine(get_settings().portal_database_url, pool_pre_ping=True)
        try:
            # 1) Base vierge : refus explicite (pas d'alembic_version).
            with pytest.raises(sv.SchemaValidationError):
                sv.validate_portal_schema(engine)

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
            assert sv.REQUIRED_PORTAL_TABLES <= tables
            assert "users" not in tables, "la chaîne portail ne doit rien créer d'intranet"
            assert "mirror_public_product_sheets" not in tables, (
                "la chaîne portail ne doit rien créer du miroir"
            )

            # 3) Validation read-only OK sur base migrée (celle du boot public).
            sv.validate_portal_schema(engine)

            # 4) downgrade base : réversibilité (arbitrage A11).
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
            assert not (sv.REQUIRED_PORTAL_TABLES & remaining)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()  # ne pas polluer la config des autres tests
        container.stop()
