"""Connexions à la base LEGACY (``apsys_qr_legacy``).

Rôle du fichier : fournir les moteurs SQLAlchemy vers la base dédiée qui héberge
l'HISTORIQUE des anciens numéros de série (fichiers Excel importés — mission
« import/export », Lot 4B). Base SÉPARÉE de la principale, du miroir public ET
du portail client (aucune FK inter-bases, aucun accès croisé).
Couche architecturale : infrastructure (détail technique de connexion).

Utilisé par : la validation de schéma au démarrage intranet (``app.main``), le
runner ``scripts/legacy_migrate.py`` et les repositories Legacy
(``app/domain/legacy_repositories``).

Convention identique au portail (``portal_db.py``) et au miroir : l'absence des
variables APSYS_LEGACY_DB_* signifie « fonctionnalité Legacy désactivée »,
jamais une erreur — l'intranet démarre normalement et les écrans Legacy
affichent un état neutre.

Ce module ne lit ni n'écrit JAMAIS la base principale, le miroir ou le portail.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings


@lru_cache(maxsize=1)
def legacy_engine() -> Engine | None:
    """Moteur applicatif mis en cache ; ``None`` si la base Legacy n'est pas configurée.

    Convention identique au portail (``portal_engine``) : l'absence des
    variables APSYS_LEGACY_DB_* signifie « fonctionnalité désactivée », jamais
    une erreur. Pool volontairement petit (mono-worker, trafic modéré).
    """
    settings = get_settings()
    if not settings.legacy_database_url:
        return None
    return create_engine(
        settings.legacy_database_url,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=2,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
    )


def build_legacy_engine(settings: Settings) -> Engine:
    """Moteur jetable pour les scripts d'exploitation (validation, migrations).

    Contrairement à ``legacy_engine()`` (application : « non configuré » =
    fonctionnalité désactivée), un script qui cible la base Legacy DOIT échouer
    avec un message opérateur clair si elle n'est pas configurée — d'où le
    ``RuntimeError``. L'appelant est responsable du ``dispose()``.
    """
    url = str(settings.legacy_database_url or "").strip()
    if not url:
        raise RuntimeError(
            "Base Legacy non configurée (variables APSYS_LEGACY_DB_* absentes)."
        )
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
    )
