"""Cas d'usage : gestion des fiches de fin de fabrication persistées (suppression).

Couche : application. Module métier : fin de fabrication.
La consultation / le rendu PDF des fiches restent en présentation (lecture seule).
Ici, seule la suppression porte une transaction.

Effets de bord : suppression BD de la fiche + journal + commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.security import normalize_serial
from app.domain.models import User
from app.domain.repositories import ManufacturingSheetRepository, ProductLogger


def supprimer_fiche_fabrication(db: Session, user: User, serial: str) -> dict[str, Any] | None:
    """Supprime une fiche de fin de fabrication persistée et journalise l'action.

    Retour : infos de la fiche supprimée (dont ``serial``), ou ``None`` si introuvable.
    Réservé aux rôles admin (contrôlé en route). Effets : suppression BD + journal + commit.
    """
    info = ManufacturingSheetRepository(db).delete(normalize_serial(serial))
    if info is None:
        return None
    ProductLogger(db).log(user, info["serial"], "manufacturing_sheet_deleted", info, None)
    db.commit()
    return info
