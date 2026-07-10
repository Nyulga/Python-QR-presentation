"""Repository des signalements utilisateurs (table ``user_bug_reports``, Lot 6).

Distinct du journal des bugs (`error_log.py`) : capture un signalement libre
rédigé par un utilisateur connecté (n'importe quel rôle), pas une exception ni
une tentative refusée. Écriture consommée par les cas d'usage
``app.application.journaux.user_bug_reports`` (qui portent le commit) ;
lecture consommée par la page superadmin ``/admin/user-bug-reports``.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import delete, func, select, update

from app.domain.models import UserBugReport

STATUS_CHOICES: tuple[str, ...] = ("open", "reviewed")

_RECORD_FIELDS = (
    "user_id",
    "username",
    "page",
    "request_id",
    "what_was_doing",
    "what_was_expected",
    "what_was_obtained",
)


class UserBugReportRepository:
    """Accès à la table ``user_bug_reports``."""

    def __init__(self, db: Any) -> None:
        self.db = db

    def record(self, payload: dict[str, Any]) -> int:
        """Insère un signalement déjà rédigé. N'appelle pas commit. Retour : id créé."""

        row = UserBugReport(**{key: payload.get(key) for key in _RECORD_FIELDS})
        self.db.add(row)
        self.db.flush()  # obtenir row.id sans committer
        return int(row.id)

    def _to_dict(self, row: UserBugReport) -> dict[str, Any]:
        return {
            "id": row.id,
            "user_id": row.user_id,
            "username": row.username,
            "page": row.page,
            "request_id": row.request_id,
            "what_was_doing": row.what_was_doing,
            "what_was_expected": row.what_was_expected,
            "what_was_obtained": row.what_was_obtained,
            "status": row.status,
            "linked_error_log_id": row.linked_error_log_id,
            "created_at": row.created_at,
        }

    def _filtered(self, *, status: str = ""):
        stmt = select(UserBugReport)
        if status:
            stmt = stmt.where(UserBugReport.status == status)
        return stmt

    def list_recent(
        self, limit: int = 100, offset: int = 0, *, status: str = ""
    ) -> list[dict[str, Any]]:
        stmt = (
            self._filtered(status=status)
            .order_by(UserBugReport.id.desc())
            .limit(max(1, min(int(limit or 100), 500)))
            .offset(max(0, int(offset or 0)))
        )
        return [self._to_dict(row) for row in self.db.scalars(stmt).all()]

    def count(self, *, status: str = "") -> int:
        stmt = self._filtered(status=status).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def find(self, report_id: int) -> dict[str, Any] | None:
        row = self.db.get(UserBugReport, int(report_id))
        return self._to_dict(row) if row else None

    def set_status(self, report_id: int, status: str) -> int:
        """Fait transiter un signalement (``open``/``reviewed``)."""

        result = self.db.execute(
            update(UserBugReport).where(UserBugReport.id == int(report_id)).values(status=status)
        )
        return int(result.rowcount or 0)

    def link_to_error_log(self, report_id: int, error_log_id: int | None) -> int:
        """Lie (ou délie si ``None``) un signalement à une entrée ``error_logs``.

        La validation (le bug cible existe) est portée par le cas d'usage
        applicatif (`lier_signalement`) ; le repository applique tel quel.
        """

        result = self.db.execute(
            update(UserBugReport)
            .where(UserBugReport.id == int(report_id))
            .values(linked_error_log_id=error_log_id)
        )
        return int(result.rowcount or 0)

    def purge_all(self) -> int:
        result = self.db.execute(delete(UserBugReport))
        return int(result.rowcount or 0)
