"""Autorisation d'accès aux assets du portail (recherche, fiche, attribution).

Couche : application (SRP spec §14 — ``PortalAssetAccessService``).
Dépendances : port des droits d'accès + audit + normalisation de série
(primitive pure du projet, injectée).

Règle centrale (spec §4.3, refus par défaut) : côté CLIENT, ce service ne
renvoie JAMAIS autre chose que « le droit actif de TON entreprise » ou
``None`` — sans distinguer « inexistant », « révoqué » et « à une autre
entreprise » (anti-énumération). Les méthodes d'ATTRIBUTION (intranet, Lot 5)
lèvent en revanche des erreurs métier explicites, qui ne transitent jamais
vers le portail public.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from app.core.security import normalize_serial
from app.domain.portal.entities import PortalAssetAccess
from app.domain.portal.errors import AccessNotFoundError
from app.domain.portal.ports import PortalAssetAccessRepositoryPort
from app.domain.portal.rules import (
    ASSET_TYPE_PRODUCT,
    ASSET_TYPES,
    EVENT_ASSET_GRANTED,
    EVENT_ASSET_REVOKED,
    EVENT_ASSET_VIEW,
    EVENT_SEARCH,
    OUTCOME_DENIED,
    OUTCOME_SUCCESS,
    generate_opaque_id,
    mask_serial,
    utc_now,
)

from .audit import PortalAuditService


class PortalAssetAccessService:
    """Décide si une entreprise peut voir un asset ; gère les attributions."""

    def __init__(
        self,
        access: PortalAssetAccessRepositoryPort,
        audit: PortalAuditService,
        *,
        normalize: Callable[[object], str] = normalize_serial,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._access = access
        self._audit = audit
        self._normalize = normalize
        self._clock = clock

    # ------------------------------------------------------------ côté CLIENT

    def resolve_serial(
        self,
        organization_id: int,
        raw_serial: str,
        *,
        account_id: int | None = None,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        request_id: str | None = None,
    ) -> PortalAssetAccess | None:
        """Recherche EXACTE d'une série pour l'entreprise du compte connecté.

        ``None`` couvre indistinctement : série vide/invalide, inexistante,
        révoquée, ou appartenant à une autre entreprise. L'audit trace la
        tentative avec la série MASQUÉE en cas d'échec (spec §6.1) — complète
        uniquement en cas de succès (elle désigne alors un droit légitime).
        """
        serial = self._normalize(raw_serial)
        found = (
            self._access.find_active_for_org_by_serial(organization_id, serial)
            if serial
            else None
        )
        self._audit.record(
            EVENT_SEARCH,
            OUTCOME_SUCCESS if found else OUTCOME_DENIED,
            account_id=account_id,
            organization_id=organization_id,
            asset_type=found.asset_type if found else None,
            portal_asset_id=found.portal_asset_id if found else None,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
            metadata=None if found else {"serial_masked": mask_serial(serial)},
        )
        return found

    def authorize_view(
        self,
        organization_id: int,
        portal_asset_id: str,
        *,
        account_id: int | None = None,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        request_id: str | None = None,
    ) -> PortalAssetAccess | None:
        """Revérifie le droit AVANT tout rendu de fiche (spec §8).

        Appelée à CHAQUE ``GET /client/assets/{portal_asset_id}`` : le droit
        doit exister, être ACTIF et appartenir à l'entreprise du compte.
        ``None`` sinon — y compris pour l'identifiant opaque d'une autre
        entreprise (aucune fuite d'existence).
        """
        row = self._access.get_by_portal_asset_id(str(portal_asset_id or "").strip())
        authorized = (
            row is not None and row.is_active and row.organization_id == organization_id
        )
        self._audit.record(
            EVENT_ASSET_VIEW,
            OUTCOME_SUCCESS if authorized else OUTCOME_DENIED,
            account_id=account_id,
            organization_id=organization_id,
            asset_type=row.asset_type if authorized and row else None,
            portal_asset_id=str(portal_asset_id or "")[:36] or None,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
        )
        return row if authorized else None

    def list_products(self, organization_id: int) -> list[PortalAssetAccess]:
        """Droits PRODUIT actifs de l'entreprise — sélecteur du dépôt SAV (S8).

        Pas d'audit : lister ses PROPRES produits n'est pas une tentative
        d'accès (même choix que ``PortalCatalogService.list_products``, qui lit
        la même source). La série y figure en clair, comme sur la fiche : c'est
        le matériel du client, affiché à son propriétaire.
        """
        return [
            row
            for row in self._access.list_for_organization(organization_id, active_only=True)
            if row.asset_type == ASSET_TYPE_PRODUCT
        ]

    # ------------------------------------------------------------- côté ADMIN

    def grant(
        self,
        organization_id: int,
        asset_type: str,
        raw_serial: str,
        *,
        source_asset_reference: str | None = None,
        acting_user_id: int | None = None,
        request_id: str | None = None,
    ) -> PortalAssetAccess:
        """Attribue un asset à une entreprise (intranet superadmin, Lot 5).

        Unicité GLOBALE d'un actif (arbitrage A8) : le repository vérifie et
        écrit de façon ATOMIQUE (verrou, même transaction — correctif Lot 6 :
        un contrôle préalable ici, séparé de l'écriture, laissait une fenêtre
        de concurrence entre deux attributions quasi simultanées). Si une
        AUTRE entreprise détient un droit actif sur cette série, le repository
        lève ``AssetAlreadyGrantedError`` (message interne, jamais exposé au
        portail). Ré-attribution à la même entreprise : idempotente (renvoie
        le droit actif existant, ou réactive la ligne révoquée en conservant
        son ``portal_asset_id``) — auditée dans tous les cas, y compris le
        court-circuit idempotent (une reconfirmation explicite reste une
        action d'administration à tracer).
        """
        if asset_type not in ASSET_TYPES:
            raise ValueError(f"Type d'asset inconnu : {asset_type!r}")
        serial = self._normalize(raw_serial)
        if not serial:
            raise ValueError("Numéro de série vide.")

        row = self._access.grant(
            organization_id=organization_id,
            asset_type=asset_type,
            normalized_serial=serial,
            portal_asset_id=generate_opaque_id(),
            source_asset_reference=source_asset_reference,
            granted_at=self._clock(),
        )
        self._audit.record(
            EVENT_ASSET_GRANTED,
            OUTCOME_SUCCESS,
            organization_id=organization_id,
            asset_type=asset_type,
            portal_asset_id=row.portal_asset_id,
            request_id=request_id,
            # Série COMPLÈTE assumée ici : c'est l'objet même de l'attribution
            # (traçabilité admin) — pas un échec de recherche à masquer.
            metadata={"serial": serial, "acting_user_id": acting_user_id},
        )
        return row

    def revoke(
        self,
        access_id: int,
        organization_id: int,
        *,
        acting_user_id: int | None = None,
        request_id: str | None = None,
    ) -> None:
        """Révoque un droit (immédiatement inaccessible côté portail).

        ``organization_id`` est OBLIGATOIRE et vérifié par le repository lui-
        même (WHERE, pas seulement journalisé — correctif Lot 6 : l'ancienne
        version révoquait ``access_id`` sans confirmer qu'il appartenait bien
        à cette organisation, ce paramètre ne servant qu'à l'audit).
        Lève ``AccessNotFoundError`` si le droit est inconnu, déjà inactif, OU
        appartient à une AUTRE organisation — l'UI intranet affiche alors un
        message propre au lieu d'un succès menteur.
        """
        if not self._access.revoke(access_id, organization_id=organization_id, at=self._clock()):
            raise AccessNotFoundError(f"Droit d'accès introuvable ou déjà révoqué : {access_id}")
        self._audit.record(
            EVENT_ASSET_REVOKED,
            OUTCOME_SUCCESS,
            organization_id=organization_id,
            request_id=request_id,
            metadata={"access_id": access_id, "acting_user_id": acting_user_id},
        )
