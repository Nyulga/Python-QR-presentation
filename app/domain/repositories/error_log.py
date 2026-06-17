"""Repository du journal des bugs (table ``error_logs``).

Cote ecriture : consomme par le handler d'exception (best-effort, ne doit jamais
relever d'erreur). Cote lecture : consomme par la page superadmin "Journal des
bugs".
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, or_, select, update

from app.domain.models import ErrorLog

_RECORD_FIELDS = (
    "request_id",
    "level",
    "source",
    "method",
    "path",
    "status_code",
    "exc_type",
    "message",
    "traceback",
    "username",
    "client_ip",
)


class ErrorLogRepository:
    """Acces a la table error_logs."""

    def __init__(self, db: Any) -> None:
        self.db = db

    # --- ecriture (handler d'exception) ---
    def record(self, payload: dict[str, Any]) -> None:
        """Insere une entree de bug deja redactee. N'appelle pas commit."""

        self.db.add(ErrorLog(**{key: payload.get(key) for key in _RECORD_FIELDS}))

    # --- lecture (page superadmin) ---
    def _to_dict(self, row: ErrorLog) -> dict[str, Any]:
        return {
            "id": row.id,
            "request_id": row.request_id,
            "level": row.level,
            "source": row.source,
            "method": row.method,
            "path": row.path,
            "status_code": row.status_code,
            "exc_type": row.exc_type,
            "message": row.message,
            "traceback": row.traceback,
            "username": row.username,
            "client_ip": row.client_ip,
            "resolved": bool(row.resolved),
            "created_at": row.created_at,
        }

    def _filtered(self, only_unresolved: bool, source: str, query: str):
        stmt = select(ErrorLog)
        if only_unresolved:
            stmt = stmt.where(ErrorLog.resolved.is_(False))
        if source:
            stmt = stmt.where(ErrorLog.source == source)
        if query:
            like = f"%{query.strip()[:100]}%"
            stmt = stmt.where(
                or_(
                    ErrorLog.path.like(like),
                    ErrorLog.exc_type.like(like),
                    ErrorLog.message.like(like),
                    ErrorLog.request_id.like(like),
                )
            )
        return stmt

    def list_recent(
        self,
        limit: int = 100,
        offset: int = 0,
        *,
        only_unresolved: bool = False,
        source: str = "",
        query: str = "",
    ) -> list[dict[str, Any]]:
        stmt = (
            self._filtered(only_unresolved, source, query)
            .order_by(ErrorLog.id.desc())
            .limit(max(1, min(int(limit or 100), 500)))
            .offset(max(0, int(offset or 0)))
        )
        return [self._to_dict(row) for row in self.db.scalars(stmt).all()]

    def count(self, *, only_unresolved: bool = False, source: str = "", query: str = "") -> int:
        stmt = self._filtered(only_unresolved, source, query).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def find(self, error_id: int) -> dict[str, Any] | None:
        row = self.db.get(ErrorLog, int(error_id))
        return self._to_dict(row) if row else None

    def set_resolved(self, error_id: int, resolved: bool = True) -> int:
        result = self.db.execute(
            update(ErrorLog).where(ErrorLog.id == int(error_id)).values(resolved=resolved)
        )
        return int(result.rowcount or 0)

    def purge_all(self) -> int:
        result = self.db.execute(delete(ErrorLog))
        return int(result.rowcount or 0)

    def trim_to(self, max_rows: int) -> int:
        """Ne conserve que les ``max_rows`` entrees les plus recentes."""

        max_rows = max(0, int(max_rows or 0))
        if not max_rows:
            return 0
        threshold = self.db.scalar(
            select(ErrorLog.id).order_by(ErrorLog.id.desc()).limit(1).offset(max_rows)
        )
        if not threshold:
            return 0
        result = self.db.execute(delete(ErrorLog).where(ErrorLog.id <= threshold))
        return int(result.rowcount or 0)
