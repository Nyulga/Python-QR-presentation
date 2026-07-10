"""Cas d'usage : signalements utilisateurs (Lot 6) — création, statut, liaison.

Couche : application. Module métier : administration / observabilité.
Portent la transaction. Effets de bord : écritures BD (signalements) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.logging import redact
from app.domain.repositories import ErrorLogRepository, UserBugReportRepository


class LinkedBugNotFoundError(ValueError):
    """Le bug cible d'une liaison de signalement est introuvable."""


def signaler_bug(
    db: Session,
    *,
    user_id: int | None,
    username: str | None,
    page: str | None,
    request_id: str | None,
    what_was_doing: str,
    what_was_expected: str,
    what_was_obtained: str,
) -> int:
    """Enregistre un signalement utilisateur, puis commit. Retour : id créé.

    Les champs libres sont rédigés avant écriture (un utilisateur peut coller
    un mot de passe par erreur) via la redaction centralisée.
    """
    repo = UserBugReportRepository(db)
    report_id = repo.record(
        {
            "user_id": user_id,
            "username": (username or "")[:150] or None,
            "page": (page or "")[:255] or None,
            "request_id": (request_id or "")[:20] or None,
            "what_was_doing": redact(what_was_doing)[:2000] or None,
            "what_was_expected": redact(what_was_expected)[:2000] or None,
            "what_was_obtained": redact(what_was_obtained)[:2000] or None,
        }
    )
    db.commit()
    return report_id


def marquer_signalement(db: Session, report_id: int, status: str) -> None:
    """Fait transiter un signalement (``open``/``reviewed``), puis commit."""
    UserBugReportRepository(db).set_status(report_id, status)
    db.commit()


def lier_signalement(db: Session, report_id: int, error_log_id: int | None) -> None:
    """Lie un signalement à une entrée ``error_logs`` (ou délie si ``None``), puis commit.

    Refuse une cible inexistante (lève ``LinkedBugNotFoundError`` avant toute
    écriture) ; délier (``error_log_id=None``) ne nécessite pas de validation.
    """
    if error_log_id is not None and ErrorLogRepository(db).find(error_log_id) is None:
        raise LinkedBugNotFoundError("Bug cible introuvable.")
    UserBugReportRepository(db).link_to_error_log(report_id, error_log_id)
    db.commit()


def purger_signalements(db: Session) -> int:
    """Purge tous les signalements utilisateurs, puis commit. Retour : nombre supprimé."""
    count = UserBugReportRepository(db).purge_all()
    db.commit()
    return count
