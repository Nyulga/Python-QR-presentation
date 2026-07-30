"""Composition du portail client : repositories SQL → services applicatifs.

Couche : présentation (racine de composition — le SEUL endroit du portail où
les implémentations concrètes rencontrent les ports, DIP spec §14).

Cycle de vie : singleton paresseux. Portail « activé » ⇔ ``APSYS_PORTAL_DB_*``
configuré (même convention que le miroir) ; sinon ``get_portal_web_services()``
renvoie ``None`` et toutes les routes ``/client*`` répondent 404.

Les limiteurs anti-abus vivent ICI (en mémoire, mono-worker — spec §11) : ils
partagent le cycle de vie des services, et les tests obtiennent des limiteurs
NEUFS en injectant leur propre ``PortalWebServices`` via
``set_portal_web_services_for_tests``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.engine import Engine

from app.application.portal.asset_access import PortalAssetAccessService
from app.application.portal.audit import PortalAuditService
from app.application.portal.authentication import PortalAuthenticationService
from app.application.portal.catalog import PortalCatalogService
from app.application.portal.sav_requests import PortalSavRequestService
from app.application.portal.sessions import PortalSessionService
from app.core.config import Settings, get_settings
from app.core.rate_limit import RateLimiter
from app.domain.portal.ports import PortalOrganizationRepositoryPort
from app.domain.portal_db import portal_engine
from app.domain.public_mirror import (
    read_public_assets,
    read_public_bundle,
    read_public_delivery_note_detail,
    read_public_delivery_notes_for_serials,
    read_public_product,
    read_public_products_for_serials,
)
from app.domain.portal_repositories.portal_accounts import SqlPortalAccountRepository
from app.domain.portal_repositories.portal_asset_access import SqlPortalAssetAccessRepository
from app.domain.portal_repositories.portal_audit import SqlPortalAuditRepository
from app.domain.portal_repositories.portal_organizations import SqlPortalOrganizationRepository
from app.domain.portal_repositories.portal_sav_requests import SqlPortalSavRequestRepository
from app.domain.portal_repositories.portal_sessions import SqlPortalSessionRepository


@dataclass
class PortalWebServices:
    """Faisceau des services + limiteurs consommés par les routes ``/client*``."""

    authentication: PortalAuthenticationService
    sessions: PortalSessionService
    assets: PortalAssetAccessService
    audit: PortalAuditService
    organizations: PortalOrganizationRepositoryPort
    login_ip_limiter: RateLimiter
    login_user_limiter: RateLimiter
    password_limiter: RateLimiter
    search_session_limiter: RateLimiter
    search_ip_limiter: RateLimiter
    asset_view_session_limiter: RateLimiter
    # Listes catalogue (Lot 4) : limiteurs DÉDIÉS par route (budgets
    # indépendants), même patron défensif que les limiteurs ci-dessus —
    # refus AVANT tout accès base, réponses génériques.
    products_list_session_limiter: RateLimiter
    products_list_ip_limiter: RateLimiter
    delivery_notes_list_session_limiter: RateLimiter
    delivery_notes_list_ip_limiter: RateLimiter
    delivery_note_detail_session_limiter: RateLimiter
    delivery_note_detail_ip_limiter: RateLimiter
    # Catalogue Produits / BL (Lot 4) : agrège les droits d'accès + les
    # lecteurs miroir ci-dessous (tri/filtre/pagination serveur).
    catalog: PortalCatalogService
    # Canal SAV client (lot S8) : dépôt d'une demande dans la boîte aux lettres
    # portail. ⛔ D9 — ce service ne crée aucun dossier ni numéro RMA.
    sav_requests: PortalSavRequestService
    sav_session_limiter: RateLimiter
    sav_ip_limiter: RateLimiter
    # Lecteurs de fiches MIROIR (Lot 4) : la fiche portail réutilise les données
    # de la fiche QR publique. Injectables (tests / évolutions) ; par défaut,
    # les lecteurs réels de app/domain/public_mirror.py. La résolution se fait
    # par série INTERNE, après contrôle d'accès — jamais depuis une URL.
    read_product: Callable[[str], dict[str, Any] | None] = read_public_product
    read_bundle: Callable[[str], dict[str, Any] | None] = read_public_bundle
    read_assets: Callable[..., dict[str, Any]] = read_public_assets


def build_portal_web_services(engine: Engine, settings: Settings) -> PortalWebServices:
    """Assemble services et limiteurs sur le moteur portail fourni."""

    accounts = SqlPortalAccountRepository(engine)
    sessions_repo = SqlPortalSessionRepository(engine)
    access_repo = SqlPortalAssetAccessRepository(engine)
    organizations = SqlPortalOrganizationRepository(engine)
    audit = PortalAuditService(SqlPortalAuditRepository(engine))
    catalog = PortalCatalogService(
        access_repo,
        read_products=read_public_products_for_serials,
        read_delivery_notes=read_public_delivery_notes_for_serials,
        read_delivery_note_detail=read_public_delivery_note_detail,
    )
    return PortalWebServices(
        authentication=PortalAuthenticationService(
            accounts,
            audit,
            max_failed_attempts=settings.portal_login_user_attempts,
            lockout_seconds=settings.portal_lockout_seconds,
        ),
        sessions=PortalSessionService(
            sessions_repo,
            accounts,
            audit,
            inactivity_seconds=settings.portal_session_inactivity_seconds,
            absolute_seconds=settings.portal_session_absolute_seconds,
        ),
        assets=PortalAssetAccessService(access_repo, audit),
        audit=audit,
        organizations=organizations,
        login_ip_limiter=RateLimiter(
            settings.portal_login_ip_attempts, settings.portal_login_ip_window_seconds
        ),
        login_user_limiter=RateLimiter(
            settings.portal_login_user_attempts, settings.portal_login_user_window_seconds
        ),
        password_limiter=RateLimiter(
            settings.portal_password_change_attempts,
            settings.portal_password_change_window_seconds,
        ),
        search_session_limiter=RateLimiter(
            settings.portal_search_session_attempts,
            settings.portal_search_session_window_seconds,
        ),
        search_ip_limiter=RateLimiter(
            settings.portal_search_ip_attempts, settings.portal_search_ip_window_seconds
        ),
        asset_view_session_limiter=RateLimiter(
            settings.portal_asset_view_session_attempts,
            settings.portal_asset_view_session_window_seconds,
        ),
        products_list_session_limiter=RateLimiter(
            settings.portal_catalog_list_session_attempts,
            settings.portal_catalog_list_session_window_seconds,
        ),
        products_list_ip_limiter=RateLimiter(
            settings.portal_catalog_list_ip_attempts,
            settings.portal_catalog_list_ip_window_seconds,
        ),
        delivery_notes_list_session_limiter=RateLimiter(
            settings.portal_catalog_list_session_attempts,
            settings.portal_catalog_list_session_window_seconds,
        ),
        delivery_notes_list_ip_limiter=RateLimiter(
            settings.portal_catalog_list_ip_attempts,
            settings.portal_catalog_list_ip_window_seconds,
        ),
        delivery_note_detail_session_limiter=RateLimiter(
            settings.portal_delivery_note_detail_session_attempts,
            settings.portal_delivery_note_detail_session_window_seconds,
        ),
        delivery_note_detail_ip_limiter=RateLimiter(
            settings.portal_delivery_note_detail_ip_attempts,
            settings.portal_delivery_note_detail_ip_window_seconds,
        ),
        catalog=catalog,
        sav_requests=PortalSavRequestService(
            SqlPortalSavRequestRepository(engine),
            audit,
            max_photos=settings.portal_sav_max_photos,
            photo_max_bytes=settings.portal_sav_photo_max_bytes,
            daily_quota=settings.portal_sav_daily_quota_per_account,
        ),
        sav_session_limiter=RateLimiter(
            settings.portal_sav_session_attempts, settings.portal_sav_session_window_seconds
        ),
        sav_ip_limiter=RateLimiter(
            settings.portal_sav_ip_attempts, settings.portal_sav_ip_window_seconds
        ),
    )


# Singleton paresseux + point d'injection des tests (jamais les deux à la fois).
_cached: PortalWebServices | None = None
_override: PortalWebServices | None = None


def get_portal_web_services() -> PortalWebServices | None:
    """Services du portail, ou ``None`` si le portail n'est pas configuré."""

    if _override is not None:
        return _override
    global _cached
    if _cached is None:
        engine = portal_engine()
        if engine is None:
            return None
        _cached = build_portal_web_services(engine, get_settings())
    return _cached


def set_portal_web_services_for_tests(services: PortalWebServices | None) -> None:
    """Injecte un faisceau de services factices (tests) ; ``None`` = retour au réel."""

    global _override, _cached
    _override = services
    _cached = None
