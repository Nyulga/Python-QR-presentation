"""Cas d'usage : comptes utilisateurs et mot de passe.

Couche : application. Module métier : identité.
Portent la transaction des mutations de comptes (création/màj, réinitialisation
de mot de passe, suppression) et du changement de mot de passe personnel. La
validation des saisies (force du mot de passe, correspondance, garde-fous de rôle)
et la rotation de session restent en présentation (route).

Effets de bord : écritures BD (utilisateurs) + commit/rollback.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.domain.repositories import UserRepository


def enregistrer_utilisateur(db: Session, username: str, password: str, role: str) -> None:
    """Crée ou met à jour un utilisateur (rôle/mot de passe déjà validés), puis commit."""
    UserRepository(db).upsert(username, password, role)
    db.commit()


def changer_role_utilisateur(db: Session, target_user_id: int, role: str) -> bool:
    """Change le rôle d'un compte (gardes déjà tenues par la route), puis commit.

    Retour : ``False`` si le compte a disparu entre-temps.
    """
    changed = UserRepository(db).update_role(target_user_id, role)
    if changed:
        db.commit()
    return changed


def reinitialiser_mot_de_passe_utilisateur(db: Session, target_user_id: int, new_password: str) -> None:
    """Réinitialise le mot de passe d'un autre compte (déjà validé), puis commit."""
    UserRepository(db).update_password(target_user_id, new_password)
    db.commit()


def supprimer_utilisateur(db: Session, target_user_id: int) -> bool:
    """Supprime un compte ; commit si possible, rollback si contrainte d'intégrité.

    Retour : ``True`` si supprimé, ``False`` si le compte est encore référencé
    (``IntegrityError``) — la route affiche alors le message idoine.
    """
    UserRepository(db).delete_by_id(target_user_id)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def changer_mot_de_passe(db: Session, user, current_password: str, new_password: str) -> int | None:  # type: ignore[no-untyped-def]
    """Change le mot de passe de l'utilisateur connecté après vérification de l'actuel.

    Retour : la nouvelle ``session_version`` (pour rotation de session par la route),
    ou ``None`` si le mot de passe actuel est incorrect. Commit uniquement si changé.
    Le nouveau mot de passe est supposé déjà validé (force, correspondance) par la route.
    """
    repo = UserRepository(db)
    stored = repo.find_by_username(user.username)
    if not stored or not verify_password(current_password, stored.password_hash):
        return None
    session_version = repo.update_password(user.id, new_password)
    db.commit()
    return session_version
