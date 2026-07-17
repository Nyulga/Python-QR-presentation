"""Repository des événements de sécurité (table ``security_events``, Lot 5).

Distinct du journal des bugs (`error_log.py`) : trace les tentatives refusées
(CSRF invalide, rôle insuffisant, rate-limit, réseau non autorisé) plutôt que
les vraies exceptions applicatives. Écriture consommée par
``app.core.logging.record_security_event`` (best-effort, ne commite jamais
elle-même) ; lecture consommée par la page superadmin ``/admin/security-events``.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from sqlalchemy import delete, func, select, update

from app.domain.models import SecurityEvent, utc_now

EVENT_TYPE_CHOICES: tuple[str, ...] = (
    "csrf_invalid",
    "access_denied_role",
    "access_denied_permission",
    "role_mutation",
    "login_rate_limited",
    "sav_rate_limited",
    "sav_abuse_honeypot",
    "sav_public_disabled",
    "private_network_denied",
)
SEVERITY_CHOICES: tuple[str, ...] = ("info", "warning", "error", "critical")

_RECORD_FIELDS = (
    "event_type",
    "severity",
    "source",
    "method",
    "path",
    "username",
    "user_id",
    "client_ip",
    "user_agent",
    "message",
    "metadata_json_redacted",
)


class SecurityEventRepository:
    """Accès à la table ``security_events``."""

    def __init__(self, db: Any) -> None:
        self.db = db

    def record(self, payload: dict[str, Any]) -> None:
        """Insère un événement de sécurité déjà rédigé. N'appelle pas commit."""

        self.db.add(SecurityEvent(**{key: payload.get(key) for key in _RECORD_FIELDS}))

    def _to_dict(self, row: SecurityEvent) -> dict[str, Any]:
        return {
            "id": row.id,
            "event_type": row.event_type,
            "severity": row.severity,
            "source": row.source,
            "method": row.method,
            "path": row.path,
            "username": row.username,
            "user_id": row.user_id,
            "client_ip": row.client_ip,
            "user_agent": row.user_agent,
            "message": row.message,
            "metadata_json_redacted": row.metadata_json_redacted,
            "resolved": bool(row.resolved),
            "created_at": row.created_at,
        }

    def _filtered(
        self, *, event_type: str = "", severity: str = "", only_unresolved: bool = False
    ):
        stmt = select(SecurityEvent)
        if event_type:
            stmt = stmt.where(SecurityEvent.event_type == event_type)
        if severity:
            stmt = stmt.where(SecurityEvent.severity == severity)
        if only_unresolved:
            stmt = stmt.where(SecurityEvent.resolved.is_(False))
        return stmt

    def list_recent(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        event_type: str = "",
        severity: str = "",
        only_unresolved: bool = False,
    ) -> list[dict[str, Any]]:
        stmt = (
            self._filtered(event_type=event_type, severity=severity, only_unresolved=only_unresolved)
            .order_by(SecurityEvent.id.desc())
            .limit(max(1, min(int(limit or 100), 500)))
            .offset(max(0, int(offset or 0)))
        )
        return [self._to_dict(row) for row in self.db.scalars(stmt).all()]

    def count(
        self, *, event_type: str = "", severity: str = "", only_unresolved: bool = False
    ) -> int:
        stmt = self._filtered(
            event_type=event_type, severity=severity, only_unresolved=only_unresolved
        ).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def find(self, event_id: int) -> dict[str, Any] | None:
        row = self.db.get(SecurityEvent, int(event_id))
        return self._to_dict(row) if row else None

    def set_resolved(self, event_id: int, resolved: bool = True) -> int:
        """Marque un événement traité/rouvert (simple bascule, sans workflow riche)."""

        result = self.db.execute(
            update(SecurityEvent).where(SecurityEvent.id == int(event_id)).values(resolved=resolved)
        )
        return int(result.rowcount or 0)

    def purge_all(self) -> int:
        result = self.db.execute(delete(SecurityEvent))
        return int(result.rowcount or 0)

    def trim_older_than_days(self, days: int) -> int:
        """Supprime les événements de plus de ``days`` jours. 0 = désactivé."""

        days = max(0, int(days or 0))
        if not days:
            return 0
        cutoff = utc_now() - timedelta(days=days)
        result = self.db.execute(delete(SecurityEvent).where(SecurityEvent.created_at < cutoff))
        return int(result.rowcount or 0)
