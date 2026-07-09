"""Cas d'usage : journal des erreurs (bugs) — résolution et purge.

Couche : application. Module métier : administration / observabilité.
Portent la transaction. Effets de bord : écritures BD (journal d'erreurs) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import ErrorLogRepository


def resoudre_bug(
    db: Session,
    error_id: int,
    resolved: bool,
    *,
    resolved_by_user_id: int | None = None,
    resolved_by_username: str | None = None,
) -> None:
    """Marque une entrée du journal d'erreurs comme résolue/rouverte, puis commit.

    En résolution, mémorise qui a résolu et quand (``resolved_by_*``,
    ``resolved_at``) ; en réouverture, ces champs sont effacés.
    """
    ErrorLogRepository(db).set_resolved(
        error_id,
        resolved,
        resolved_by_user_id=resolved_by_user_id,
        resolved_by_username=resolved_by_username,
    )
    db.commit()


def purger_bugs(db: Session) -> int:
    """Purge tout le journal d'erreurs, puis commit. Retour : nombre d'entrées supprimées."""
    count = ErrorLogRepository(db).purge_all()
    db.commit()
    return count
