"""Chaîne Alembic MIROIR (``alembic/mirror``) — publication des bons de livraison
(mission « rattachement », Lot 3, migration 0004) puis des dossiers SAV
consultables par jeton (mission SAV/RMA, lot S5, migration 0005).

Trois niveaux, du plus léger au plus intégré :
- garde-fous SANS base : head = 0005, chaque révision crée bien ses tables et
  s'enchaîne sur la précédente, et chaque table de ``REQUIRED_MIRROR_TABLES``
  est couverte par un DDL de la chaîne (anti-désynchronisation validateur ↔ DDL) ;
- intégration MariaDB réelle (testcontainers, auto-skip sans Docker) : refus
  avant migration → ``upgrade head`` → validation OK + 7 tables → ``downgrade``
  de la seule 0005 → les deux tables SAV disparaissent, les BL subsistent →
  ``downgrade`` de la seule 0004 → les tables BL disparaissent à leur tour, les
  autres subsistent (la baseline 0001 reste, elle, non réversible : on ne descend
  jamais sous 0004).
"""

from __future__ import annotations

import pathlib

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core import schema_validation as sv
from app.core.config import get_settings

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_MIRROR_SCRIPTS = _ROOT / "alembic" / "mirror"
_VERSIONS = _MIRROR_SCRIPTS / "versions"

pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
)
from conftest_mariadb import start_mariadb_container  # noqa: E402

_DELIVERY_NOTE_TABLES = ("mirror_public_delivery_notes", "mirror_public_delivery_note_lines")
_RMA_TABLES = ("mirror_public_rma_cases", "mirror_public_rma_comments")


def test_mirror_chain_head_is_rma_cases():
    """La chaîne miroir est lisible et son head est la révision 0005 (lot S5)."""
    assert sv._script_head(_MIRROR_SCRIPTS) == "0005_mirror_rma_cases"


def test_migration_0004_creates_delivery_note_tables():
    """La révision 0004 crée les deux tables BL et s'enchaîne sur 0003 (statique)."""
    source = (_VERSIONS / "0004_mirror_delivery_notes.py").read_text(encoding="utf-8")
    for table in _DELIVERY_NOTE_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in source, f"table absente du DDL : {table}"
    assert 'down_revision: str | None = "0003_mirror_bundle_public_token"' in source


def test_migration_0005_creates_rma_tables():
    """La révision 0005 crée les deux tables SAV et s'enchaîne sur 0004 (statique)."""
    source = (_VERSIONS / "0005_mirror_rma_cases.py").read_text(encoding="utf-8")
    for table in _RMA_TABLES:
        assert f"CREATE TABLE IF NOT EXISTS {table}" in source, f"table absente du DDL : {table}"
    assert 'down_revision: str | None = "0004_mirror_delivery_notes"' in source


def test_migration_0005_revision_id_fits_alembic_version_column():
    """``alembic_version.version_num`` est un VARCHAR(32) : un id plus long
    échouerait à l'UPDATE, en silence côté chaîne mais fatalement en prod."""
    assert len("0005_mirror_rma_cases") <= 32


def test_migration_0005_publishes_no_serial_column():
    """Le miroir SAV ne doit pas devenir un annuaire de séries interrogeable :
    aucune colonne (donc aucun index) de numéro de série dans le DDL — les
    séries éventuellement publiées vivent DANS le ``payload_json``."""
    source = (_VERSIONS / "0005_mirror_rma_cases.py").read_text(encoding="utf-8")
    ddl = source[source.index("def upgrade") : source.index("def downgrade")]
    for forbidden in ("serial VARCHAR", "normalized_serial", "serial_normalized"):
        assert forbidden not in ddl, f"colonne de série interdite dans le DDL : {forbidden}"


def test_delivery_note_tables_are_required_mirror_tables():
    """Les tables BL SONT exigées côté public (GRANT SELECT au niveau base miroir)."""
    for table in _DELIVERY_NOTE_TABLES:
        assert table in sv.REQUIRED_MIRROR_TABLES


def test_rma_tables_are_required_mirror_tables():
    """Les tables SAV SONT exigées côté public : même GRANT au niveau BASE. Leur
    PRÉSENCE est requise, jamais leur contenu (elles restent vides tant que
    l'interrupteur ``rma_public_enabled`` est éteint)."""
    for table in _RMA_TABLES:
        assert table in sv.REQUIRED_MIRROR_TABLES


def test_required_mirror_tables_covered_by_chain():
    """Chaque table exigée par le validateur est créée par une révision miroir.

    Garde-fou statique : ajouter une table à ``REQUIRED_MIRROR_TABLES`` sans DDL
    (ou la renommer d'un seul côté) casse ce test sans Docker.
    """
    sources = [path.read_text(encoding="utf-8") for path in _VERSIONS.glob("*.py")]
    for table in sv.REQUIRED_MIRROR_TABLES:
        assert any(
            f"CREATE TABLE IF NOT EXISTS {table}" in src or f"CREATE TABLE {table}" in src
            for src in sources
        ), f"table exigée sans DDL dans la chaîne miroir : {table}"


@pytest.mark.integration
def test_mirror_migration_0004_lifecycle(monkeypatch):
    """Cycle réel sur MariaDB : refus → upgrade head → validation → downgrades.

    Prouve, sur une base réelle jetable :
    1. le validateur REFUSE une base miroir non migrée ;
    2. ``upgrade head`` crée les 7 tables miroir requises (dont les 2 tables BL
       et les 2 tables SAV du lot S5) ;
    3. ``validate_mirror_schema`` passe ;
    4. ``downgrade 0004`` supprime UNIQUEMENT les 2 tables SAV (0005), les BL
       subsistent ;
    5. ``downgrade 0003`` supprime alors les 2 tables BL (0004), les 3 autres
       subsistent (la baseline 0001 n'est jamais descendue — non réversible).
    """
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (dev local / CI sans Docker)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        monkeypatch.setenv("APSYS_MIRROR_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_MIRROR_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_MIRROR_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_MIRROR_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_MIRROR_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "mirror-migrations-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_MIRROR_SCRIPTS))

        engine = create_engine(get_settings().mirror_database_url, pool_pre_ping=True)
        try:
            def _tables() -> set[str]:
                with engine.connect() as conn:
                    return set(
                        conn.execute(
                            text(
                                """
                                SELECT table_name FROM information_schema.tables
                                WHERE table_schema = DATABASE()
                                """
                            )
                        ).scalars()
                    )

            # 1) Base vierge : refus explicite.
            with pytest.raises(sv.SchemaValidationError):
                sv.validate_mirror_schema(engine)

            # 2) upgrade head : les 7 tables requises, dont les 2 BL et les 2 SAV.
            command.upgrade(cfg, "head")
            tables = _tables()
            assert sv.REQUIRED_MIRROR_TABLES <= tables
            for table in (*_DELIVERY_NOTE_TABLES, *_RMA_TABLES):
                assert table in tables

            # 2 bis) Lot S5 : les tables SAV sont créées VIDES — le lot part en
            # production inactif (interrupteur éteint), rien n'est projeté tant
            # que le PO n'a pas tranché.
            with engine.connect() as conn:
                for table in _RMA_TABLES:
                    assert conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() == 0  # nosec B608 — constante interne

            # 3) Validation read-only OK.
            sv.validate_mirror_schema(engine)

            # 4) downgrade de la seule 0005 : les 2 tables SAV partent, les BL restent.
            command.downgrade(cfg, "0004_mirror_delivery_notes")
            after_0005 = _tables()
            for table in _RMA_TABLES:
                assert table not in after_0005
            for table in _DELIVERY_NOTE_TABLES:
                assert table in after_0005

            # 5) downgrade de la seule 0004 : les 2 tables BL partent, les autres restent.
            command.downgrade(cfg, "0003_mirror_bundle_public_token")
            remaining = _tables()
            for table in _DELIVERY_NOTE_TABLES:
                assert table not in remaining
            assert "mirror_public_product_sheets" in remaining
            assert "mirror_public_bundles" in remaining
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
