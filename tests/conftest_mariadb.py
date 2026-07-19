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
from testcontainers.core.wait_strategies import LogMessageWaitStrategy  # noqa: E402

# Démarrage MariaDB sous charge (suite complète ~50 min) : le conteneur peut
# être « running » côté Docker alors que le SERVEUR MariaDB n'accepte pas
# encore de connexions (constaté C2 : > 120 s dans ce cas précis). Timeout
# EXPLICITE et documenté PAR CONTENEUR (durcissement C7 point 3), qui attend
# le message de log réel du serveur final (« mariadbd: ready for
# connections. ») plutôt que de compter sur le seul statut Docker du
# conteneur.
#
# ⚠️ ``MySqlContainer.wait_strategy_check_string`` (motif intégré à la
# bibliothèque, exigeant DEUX occurrences de « : ready for connections » —
# une pour le serveur temporaire d'initialisation, une pour le définitif)
# S'EST AVÉRÉ NE PAS MATCHER sur l'image ``mariadb:11.4.12-ubu2404`` (vérifié
# empiriquement : timeout à 200 s malgré un log confirmant bien le serveur
# prêt) — le paramètre ``times`` de ``LogMessageWaitStrategy`` n'est en outre
# PAS implémenté dans la version installée de testcontainers (4.14.2) : une
# seule recherche de motif est faite, jamais « N fois ». D'où le choix d'un
# motif simple à UNE occurrence, qui correspond exactement à la ligne réelle
# émise par le serveur définitif.
#
# Remplace la dépendance implicite au filet global historique (``TC_MAX_TRIES``,
# resté dans ``tests/conftest.py`` comme filet de sécurité réduit pour les
# mécanismes internes non couverts ici — pull d'image, reaper Ryuk).
MARIADB_STARTUP_TIMEOUT_SECONDS = 200
MARIADB_READY_LOG_PATTERN = "ready for connections"


def start_mariadb_container(image: str = "mariadb:11.4.12"):
    """Démarre un conteneur MariaDB avec un timeout de démarrage EXPLICITE.

    L'appelant garde la responsabilité du ``try/except Exception -> pytest.skip``
    (Docker indisponible) — cette fonction ne fait que centraliser la
    stratégie d'attente, dupliquée jusqu'ici à l'identique dans une dizaine de
    fichiers de test.
    """
    container = MySqlContainer(image)
    container.waiting_for(
        LogMessageWaitStrategy(MARIADB_READY_LOG_PATTERN).with_startup_timeout(
            MARIADB_STARTUP_TIMEOUT_SECONDS
        )
    )
    container.start()
    return container


@pytest.fixture(scope="session")
def mariadb_engine():
    """Conteneur MariaDB 11.4 pour la session de tests.

    Session-scoped : un seul conteneur partagé entre tous les tests, pour
    limiter le temps de démarrage (~5 s). Chaque test doit gérer son propre
    rollback ou nettoyer ses données.
    """
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")
        return
    try:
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
    finally:
        container.stop()


@pytest.fixture()
def mariadb_session(mariadb_engine):
    """Session SQLAlchemy sur MariaDB, avec rollback après chaque test."""
    from sqlalchemy.orm import sessionmaker

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    yield session
    session.rollback()
    session.close()
