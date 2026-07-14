"""Journalisation d'audit du portail — service best-effort.

Rôle : point d'entrée UNIQUE des écritures d'audit portail. Même contrat que
``record_security_event`` côté intranet : l'audit ne doit JAMAIS faire échouer
le flux appelant (une panne du journal ne bloque ni une connexion ni une
recherche) — toute exception du repository est avalée et tracée en log.

Couche : application (SRP spec §14 — ``PortalAuditService``).
Dépendances : ``PortalAuditRepositoryPort`` uniquement.

INTERDITS dans les événements (spec §6.1) : mot de passe, hash, token de
session, cookie, token QR, série complète non nécessaire (utiliser
``rules.mask_serial`` pour les échecs de recherche).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from app.domain.portal.entities import PortalAuditEvent
from app.domain.portal.ports import PortalAuditRepositoryPort
from app.domain.portal.rules import utc_now

logger = logging.getLogger(__name__)


class PortalAuditService:
    """Écrit les événements d'audit portail sans jamais lever."""

    def __init__(
        self,
        repository: PortalAuditRepositoryPort,
        *,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._clock = clock

    def record(
        self,
        event_type: str,
        outcome: str,
        *,
        account_id: int | None = None,
        organization_id: int | None = None,
        asset_type: str | None = None,
        portal_asset_id: str | None = None,
        request_id: str | None = None,
        ip_hash: str | None = None,
        user_agent_hash: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Enregistre un événement ; en cas d'échec, log applicatif et on continue."""
        event = PortalAuditEvent(
            event_type=event_type,
            outcome=outcome,
            account_id=account_id,
            organization_id=organization_id,
            asset_type=asset_type,
            portal_asset_id=portal_asset_id,
            request_id=request_id,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
            metadata=metadata,
        )
        try:
            self._repository.record(event, created_at=self._clock())
        except Exception:  # noqa: BLE001 — contrat best-effort assumé (jamais bloquant)
            logger.warning(
                "Audit portail indisponible : événement %s/%s perdu.",
                event_type,
                outcome,
                exc_info=True,
            )
