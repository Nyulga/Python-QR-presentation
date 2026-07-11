"""Repository SQL du journal d'audit portail (table ``portal_audit_logs``).

Couche : infrastructure (implémente ``PortalAuditRepositoryPort``).
Base : ``apsys_qr_portal`` — SQL explicite, pas d'ORM.

Append-only côté public : le compte SQL ``apsys_portal_public`` n'a que INSERT
sur cette table (pas de SELECT) — ``list_recent`` n'est utilisable que depuis
l'intranet (``apsys_portal_admin``, page « Accès clients », Lot 5).

Le contrat best-effort (« l'audit ne casse jamais le flux ») est porté par
``PortalAuditService`` (application), pas ici : ce repository lève normalement
en cas d'erreur SQL.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.domain.portal.entities import PortalAuditEvent


class SqlPortalAuditRepository:
    """Accès SQL au journal d'audit portail."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def record(self, event: PortalAuditEvent, *, created_at: datetime) -> None:
        """Insère un événement (métadonnées sérialisées en JSON compact)."""
        metadata_json = (
            json.dumps(event.metadata, ensure_ascii=False, separators=(",", ":"))
            if event.metadata
            else None
        )
        with self._engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO portal_audit_logs
                      (account_id, organization_id, event_type, outcome, asset_type,
                       portal_asset_id, request_id, ip_hash, user_agent_hash,
                       metadata_json, created_at)
                    VALUES (:acc, :org, :type, :outcome, :asset_type,
                            :pid, :rid, :ip, :ua, :meta, :at)
                    """
                ),
                {
                    "acc": event.account_id,
                    "org": event.organization_id,
                    "type": event.event_type,
                    "outcome": event.outcome,
                    "asset_type": event.asset_type,
                    "pid": event.portal_asset_id,
                    "rid": event.request_id,
                    "ip": event.ip_hash,
                    "ua": event.user_agent_hash,
                    "meta": metadata_json,
                    "at": created_at,
                },
            )

    def list_recent(
        self,
        *,
        organization_id: int | None,
        account_id: int | None,
        limit: int,
    ) -> list[dict[str, Any]]:
        """Derniers événements (lecture ADMIN intranet uniquement).

        Requête entièrement STATIQUE (pas de WHERE construit — bandit B608) :
        les filtres optionnels passent par des prédicats NULL-tolérants.
        """
        with self._engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT id, account_id, organization_id, event_type, outcome,
                           asset_type, portal_asset_id, request_id, ip_hash,
                           user_agent_hash, metadata_json, created_at
                    FROM portal_audit_logs
                    WHERE (:org IS NULL OR organization_id = :org)
                      AND (:acc IS NULL OR account_id = :acc)
                    ORDER BY id DESC
                    LIMIT :limit
                    """
                ),
                {
                    "org": organization_id,
                    "acc": account_id,
                    "limit": max(1, min(int(limit), 500)),
                },
            ).mappings().all()
        return [dict(row) for row in rows]
