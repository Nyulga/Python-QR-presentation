"""Cas d'usage : préférences de raccourcis de l'utilisateur connecté.

Couche : application. Module métier : raccourcis.
Portent la transaction. Effets de bord : écritures BD (préférence raccourcis) + commit.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.uow import transaction
from app.domain.repositories import UserShortcutRepository


def enregistrer_raccourcis(db: Session, user_id: int, role: str, raw: Any) -> list[str]:
    """Enregistre la préférence de raccourcis ; commit si aucune erreur.

    Retour : la liste d'erreurs (raccourcis ignorés). Si non vide, rien n'est
    persisté (pas de commit) — la route le signale sans bloquer l'utilisateur.
    """
    _resolved, errors = UserShortcutRepository(db).save(user_id, role, raw)
    if errors:
        return errors
    db.commit()
    return []


def reinitialiser_raccourcis(db: Session, user_id: int) -> None:
    """Restaure le jeu de raccourcis par défaut (supprime la préférence), en transaction."""
    with transaction(db):
        UserShortcutRepository(db).reset(user_id)
