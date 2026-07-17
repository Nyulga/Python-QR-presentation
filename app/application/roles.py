"""Cas d'usage : gestion des rôles et de leurs permissions (RBAC, Lot R3).

Couche : application. Module métier : rôles (superadmin uniquement, cf.
décision R-Q1 de la mission).

Portent la transaction des mutations de rôles (création, modification,
suppression). Les garde-fous de sécurité qui protègent l'invariant
« superadmin toujours accessible » (rôle superadmin totalement intouchable,
rôle système ni renommable ni supprimable, rôle personnalisé encore attribué
non supprimable) sont vérifiés ICI plutôt qu'en présentation seule : ce module
est le point d'entrée unique des écritures sur ``roles``/``role_permissions``,
c'est donc le bon endroit pour l'invariant plutôt qu'une simple validation de
formulaire.

Effets de bord : écritures BD (roles, role_permissions) + commit/rollback.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.domain.models import Role, User, utc_now
from app.domain.permissions import ALL_PERMISSIONS
from app.domain.repositories import RoleRepository, UserRepository
from app.domain.services.permission_resolver import SUPERADMIN_ROLE


def _clean_permissions(permission_keys: Iterable[str]) -> frozenset[str]:
    """Ne garde que les clés connues du registre (défense en profondeur : un
    guard mal formé ou un formulaire trafiqué ne doit jamais injecter une
    permission hors registre en base)."""

    return frozenset(key for key in permission_keys if key in ALL_PERMISSIONS)


def creer_role(
    db: Session, name: str, description: str, permission_keys: Iterable[str]
) -> Role | None:
    """Crée un rôle personnalisé (jamais système), puis commit.

    Retourne ``None`` si le nom est déjà pris par un rôle existant (aucune
    écriture n'a lieu dans ce cas).
    """

    repo = RoleRepository(db)
    if repo.find_by_name(name) is not None:
        return None
    role = repo.create(name=name, description=description or None, is_system=False)
    db.flush()
    repo.set_permissions(role.id, _clean_permissions(permission_keys))
    db.commit()
    return role


def modifier_role(
    db: Session,
    role: Role,
    *,
    new_name: str,
    description: str,
    permission_keys: Iterable[str],
) -> bool:
    """Modifie la description, le nom et les permissions d'un rôle existant.

    ``superadmin`` est totalement intouchable (toujours ``False``, aucune
    écriture). Le nom n'est modifié que pour un rôle personnalisé : les 3
    rôles historiques (``is_system``) gardent leur nom figé, car de nombreuses
    comparaisons de chaîne ailleurs dans l'application reposent encore sur
    leur nom exact (cf. ``app/domain/constants.py``, migration progressive aux
    lots R4/R5). Retourne ``False`` si le nouveau nom est déjà pris par un
    autre rôle (aucune écriture n'a lieu dans ce cas).

    Un renommage répercute explicitement ``users.role`` des comptes portant
    l'ancien nom (plutôt que de compter sur le seul ``ON UPDATE CASCADE`` de la
    FK, qui ne se déclenche pas partout — SQLite ne l'applique par exemple pas
    sans activation explicite des clés étrangères, dont les tests ne dépendent
    pas) : la transaction reste cohérente quel que soit le moteur.
    """

    if role.name == SUPERADMIN_ROLE:
        return False

    repo = RoleRepository(db)
    old_name = role.name
    if not role.is_system and new_name and new_name != role.name:
        existing = repo.find_by_name(new_name)
        if existing is not None and existing.id != role.id:
            return False
        role.name = new_name
        db.execute(update(User).where(User.role == old_name).values(role=new_name))

    role.description = description or None
    role.updated_at = utc_now()
    repo.set_permissions(role.id, _clean_permissions(permission_keys))
    db.commit()
    return True


def supprimer_role(db: Session, role: Role) -> bool:
    """Supprime un rôle personnalisé non attribué, puis commit.

    Retourne ``False`` (aucune écriture) si le rôle est système (``is_system``,
    y compris ``superadmin``) ou si au moins un utilisateur le porte encore —
    ce sont les deux garde-fous de la fiche mission (protection des rôles
    système, protection contre la suppression d'un rôle encore utilisé).
    """

    if role.is_system:
        return False
    if UserRepository(db).count_by_role(role.name) > 0:
        return False
    RoleRepository(db).delete(role)
    db.commit()
    return True
