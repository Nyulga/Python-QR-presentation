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
            Base.metadata.create_all(engine)

            # RBAC (migration 0021) : ``users.role`` porte désormais une FK vers
            # ``roles.name``. ``create_all`` ne sème pas de données ; on insère donc
            # les 3 rôles système pour que les nombreux tests qui créent des
            # utilisateurs (``User(role="admin")``…) satisfassent la contrainte,
            # exactement comme en production après le seed de la migration.
            with engine.begin() as conn:
                for role_name in ("superadmin", "admin", "operateur"):
                    conn.execute(
                        text(
                            "INSERT INTO roles (name, is_system) VALUES (:name, 1)"
                        ),
                        {"name": role_name},
                    )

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
