"""Repository des rôles et de leurs permissions (RBAC — tables ``roles`` / ``role_permissions``).

Rôle du fichier :
  Charger les rôles et leurs permissions depuis la base. La méthode centrale
  ``permission_map`` construit en UNE requête la carte ``rôle → permissions``
  consommée par ``PermissionResolver`` (résolution une fois par requête HTTP,
  aucun SQL par vérification d'accès).

Couche architecturale : infrastructure d'accès aux données (SQLAlchemy). Ne
  commite jamais lui-même (transaction pilotée par la couche application / UoW).

Note superadmin : le rôle ``superadmin`` n'a par convention aucune ligne de
  permission (il est « toutes permissions » par code). ``permission_map`` renvoie
  donc pour lui un ensemble vide — le résolveur court-circuite ce cas.

Fichiers liés : ``app/domain/services/permission_resolver.py``,
``app/domain/permissions.py``.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import Role, RolePermission


class RoleRepository:
    """Accès en lecture aux rôles et à leurs permissions."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def permission_map(self) -> dict[str, frozenset[str]]:
        """Carte ``nom de rôle → ensemble de permissions`` (tous rôles, 1 requête).

        Jointure ``roles`` ⟕ ``role_permissions`` : un rôle sans aucune permission
        (ex. un rôle custom vide, ou ``superadmin``) apparaît avec un ensemble
        vide. Destinée à alimenter ``PermissionResolver`` une fois par requête.
        """

        rows = self.db.execute(
            select(Role.name, RolePermission.permission)
            .select_from(Role)
            .join(RolePermission, RolePermission.role_id == Role.id, isouter=True)
        ).all()

        accumulator: dict[str, set[str]] = {}
        for role_name, permission in rows:
            bucket = accumulator.setdefault(role_name, set())
            if permission is not None:
                bucket.add(permission)
        return {role_name: frozenset(perms) for role_name, perms in accumulator.items()}

    def find_by_name(self, name: str) -> Role | None:
        """Rôle par son nom (clé métier), ou ``None`` s'il n'existe pas."""

        return self.db.scalar(select(Role).where(Role.name == name).limit(1))

    def all(self) -> list[Role]:
        """Tous les rôles, triés par nom (rôles système d'abord n'est pas garanti)."""

        return list(self.db.scalars(select(Role).order_by(Role.name)).all())
