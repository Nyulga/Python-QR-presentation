"""Cas d'usage : préférences d'affichage de l'utilisateur connecté.

Couche : application. Module métier : personnalisation (raccourcis + vue rapide).
Portent la transaction. Effets de bord : écritures BD (préférences) + commit.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm import Session

from app.core.uow import transaction
from app.domain.repositories import UserQuickViewRepository, UserShortcutRepository

# Ensemble des boutons de la « Vue rapide » du tableau de bord (source de vérité
# côté serveur). On stocke le COMPLÉMENT (boutons masqués) : cases cochées = visibles.
QUICK_VIEW_KEYS = frozenset(
    {"non_affecte", "stock", "sav", "corbeille", "qc_ok", "qc_a_traiter", "non_conforme"}
)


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


def enregistrer_vue_rapide(db: Session, user_id: int, visible_keys: Iterable[str]) -> None:
    """Enregistre la Vue rapide du tableau de bord, puis commit.

    ``visible_keys`` = boutons cochés (VISIBLES) ; on persiste le complément (les
    boutons MASQUÉS parmi ``QUICK_VIEW_KEYS``), comportement historique de la route.
    Effet de bord : écriture BD (préférence vue rapide) + commit.
    """
    hidden = sorted(QUICK_VIEW_KEYS - {str(key) for key in visible_keys})
    UserQuickViewRepository(db).save_hidden(user_id, hidden)
    db.commit()
