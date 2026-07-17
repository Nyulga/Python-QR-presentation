"""Fixture MariaDB via testcontainers — auto-skip si Docker absent.

Usage : importer mariadb_engine ou mariadb_session dans un test pour déclencher
le démarrage du conteneur. Si Docker est indisponible, tous les tests utilisant
ces fixtures sont automatiquement ignorés (pytest.skip).
"""

from __future__ import annotations

import pytest

# Skip tout le module si testcontainers n'est pas installé.
MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer


@pytest.fixture(scope="session")
def mariadb_engine():
    """Conteneur MariaDB 11.4 pour la session de tests.

    Session-scoped : un seul conteneur partagé entre tous les tests, pour
    limiter le temps de démarrage (~5 s). Chaque test doit gérer son propre
    rollback ou nettoyer ses données.
    """
    try:
        with MySqlContainer("mariadb:11.4.12") as container:
            from sqlalchemy import create_engine, text

            from app.domain.models import Base

            # pymysql driver (déjà dans les dépendances du projet)
            url = container.get_connection_url().replace(
                "mysql+pymysql://", "mysql+pymysql://", 1
            )
            if "mysql://" in url and "pymysql" not in url:
                url = url.replace("mysql://", "mysql+pymysql://", 1)

            engine = create_engine(url, pool_pre_ping=True)

            # Crée les tables via les métadonnées SQLAlchemy (pas le schema SQL complet,
            # mais suffisant pour tester les upserts ORM).
            with engine.connect() as conn:
                conn.execute(text("SET NAMES utf8mb4"))
            # RBAC (migration 0021) : ``users.role`` porte une FK vers ``roles.name``
            # et le résolveur a besoin des permissions. Le seed des 3 rôles système
            # est fait par le listener ``after_create`` de conftest.py (source unique,
            # SQLite comme MariaDB) — donc rien à insérer ici.
            Base.metadata.create_all(engine)

            yield engine
            engine.dispose()
    except Exception as exc:
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")


@pytest.fixture()
def mariadb_session(mariadb_engine):
    """Session SQLAlchemy sur MariaDB, avec rollback après chaque test."""
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.rollback()
    session.close()
