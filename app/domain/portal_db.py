"""Connexions à la base PORTAIL client (``apsys_qr_portal``).

Rôle du fichier : fournir les moteurs SQLAlchemy vers la base dédiée du portail
client (organisations, comptes, sessions, droits d'accès, audit) — base SÉPARÉE
de la principale ET du miroir public (mission « espace client », arbitrages
A5/A7 de la fiche ``docs/ai/missions/MISSION_ESPACE_CLIENT_PORTAIL.md``).
Couche architecturale : infrastructure (détail technique de connexion).
Utilisé par : la validation de schéma au démarrage public (``app.public_main``),
le runner ``scripts/portal_migrate.py`` puis, à partir du Lot 2, les
repositories portail.

Le compte SQL effectif dépend du conteneur (les variables APSYS_PORTAL_DB_*
diffèrent par fichier d'environnement) : ``apsys_portal_public`` côté
application publique (moindre privilège), ``apsys_portal_admin`` côté intranet,
``apsys_portal_migrator`` pour le seul service de migration.

Ce module ne lit ni n'écrit JAMAIS la base principale ni le miroir.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings


@lru_cache(maxsize=1)
def portal_engine() -> Engine | None:
    """Moteur applicatif mis en cache ; ``None`` si le portail n'est pas configuré.

    Convention identique au miroir (``mirror_public_engine``) : l'absence des
    variables APSYS_PORTAL_DB_* signifie « fonctionnalité portail désactivée »,
    jamais une erreur. Pool volontairement petit (mono-worker, trafic modéré).
    """
    settings = get_settings()
    if not settings.portal_database_url:
        return None
    return create_engine(
        settings.portal_database_url,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=2,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
    )


def build_portal_engine(settings: Settings) -> Engine:
    """Moteur jetable pour les scripts d'exploitation (validation, migrations).

    Contrairement à ``portal_engine()`` (application : « non configuré » =
    portail désactivé), un script qui cible la base portail DOIT échouer avec
    un message opérateur clair si elle n'est pas configurée — d'où le
    ``RuntimeError``. L'appelant est responsable du ``dispose()``.
    """
    url = str(settings.portal_database_url or "").strip()
    if not url:
        raise RuntimeError(
            "Base portail non configurée (variables APSYS_PORTAL_DB_* absentes)."
        )
    return create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
    )
