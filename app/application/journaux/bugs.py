"""Cas d'usage : journal des erreurs (bugs) — résolution et purge.

Couche : application. Module métier : administration / observabilité.
Portent la transaction. Effets de bord : écritures BD (journal d'erreurs) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import ErrorLogRepository


def resoudre_bug(db: Session, error_id: int, resolved: bool) -> None:
    """Marque une entrée du journal d'erreurs comme résolue/rouverte, puis commit."""
    ErrorLogRepository(db).set_resolved(error_id, resolved)
    db.commit()


def purger_bugs(db: Session) -> int:
    """Purge tout le journal d'erreurs, puis commit. Retour : nombre d'entrées supprimées."""
    count = ErrorLogRepository(db).purge_all()
    db.commit()
    return count
