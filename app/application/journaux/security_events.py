"""Cas d'usage : événements de sécurité (Lot 5) — résolution et purge.

Couche : application. Module métier : administration / observabilité.
Portent la transaction. Effets de bord : écritures BD (événements de sécurité) + commit.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import SecurityEventRepository


def resoudre_evenement_securite(db: Session, event_id: int, resolved: bool) -> None:
    """Marque un événement de sécurité traité/rouvert, puis commit."""
    SecurityEventRepository(db).set_resolved(event_id, resolved)
    db.commit()


def purger_evenements_securite(db: Session) -> int:
    """Purge tous les événements de sécurité, puis commit. Retour : nombre supprimé."""
    count = SecurityEventRepository(db).purge_all()
    db.commit()
    return count
