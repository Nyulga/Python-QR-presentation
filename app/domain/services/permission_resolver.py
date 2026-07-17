"""Résolveur de permissions : rôle → ensemble de permissions (RBAC).

Rôle du fichier :
  Traduire un nom de rôle en l'ensemble de ses permissions et répondre à la
  question « ce rôle a-t-il cette permission ? ». C'est le point de décision
  central du contrôle d'accès une fois la mission RBAC câblée (Lot R2 branche les
  guards dessus).

Couche architecturale : domaine (aucune dépendance framework / ORM). Le résolveur
  reçoit une carte déjà chargée ``rôle → permissions`` ; c'est l'appelant (couche
  application / présentation, cf. ``RoleRepository``) qui la charge en UNE requête
  par requête HTTP. Le résolveur lui-même ne fait aucun accès base : il constitue
  donc naturellement le « cache par requête » exigé par la fiche (résolution une
  fois par requête, aucun SQL par vérification).

Invariants de sécurité :
  - ``superadmin`` détient TOUTES les permissions par construction (jamais de
    lignes en base pour lui) ;
  - une permission inconnue du registre (``app.domain.permissions``) est TOUJOURS
    refusée et journalisée (jamais d'accès par défaut sur une faute de frappe) ;
  - un rôle inconnu (absent de la carte) n'a aucune permission.

Fichiers liés : ``app/domain/permissions.py`` (vocabulaire),
``app/domain/repositories/role.py`` (chargement de la carte).
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping

from app.domain.permissions import ALL_PERMISSIONS, is_known_permission

logger = logging.getLogger(__name__)

# Nom du rôle super-administrateur : traité comme « toutes permissions » par code,
# jamais matérialisé en base. Constante partagée pour éviter les chaînes en dur.
SUPERADMIN_ROLE = "superadmin"


class PermissionResolver:
    """Décide des permissions d'un rôle à partir d'une carte préchargée.

    À construire une fois par requête avec la carte ``rôle → permissions`` issue
    de la base (cf. ``RoleRepository.permission_map``). Les vérifications
    suivantes sont purement en mémoire.
    """

    def __init__(self, permissions_by_role: Mapping[str, Iterable[str]]) -> None:
        # On fige chaque ensemble : le résolveur est immuable après construction.
        # Les permissions du superadmin ne sont jamais lues ici (court-circuit),
        # mais on ne filtre pas la carte : elle vient d'une source de confiance.
        self._by_role: dict[str, frozenset[str]] = {
            role: frozenset(permissions)
            for role, permissions in permissions_by_role.items()
        }

    def permissions_for(self, role_name: str) -> frozenset[str]:
        """Ensemble des permissions du rôle.

        ``superadmin`` → toutes les permissions connues. Rôle inconnu → ensemble
        vide (aucun accès). N'inclut jamais de clé hors registre.
        """

        if role_name == SUPERADMIN_ROLE:
            return ALL_PERMISSIONS
        return self._by_role.get(role_name, frozenset())

    def has(self, role_name: str, permission: str) -> bool:
        """Indique si ``role_name`` détient ``permission``.

        Refuse et journalise toute permission inconnue du registre (garde-fou
        anti-faute de frappe). ``superadmin`` obtient toujours vrai pour une
        permission connue.
        """

        if not is_known_permission(permission):
            # Une clé inconnue signale un guard mal écrit : on refuse et on trace,
            # sans jamais accorder l'accès par défaut.
            logger.warning(
                "Permission inconnue demandée au résolveur : %r (rôle %r) — accès refusé.",
                permission,
                role_name,
            )
            return False
        if role_name == SUPERADMIN_ROLE:
            return True
        return permission in self._by_role.get(role_name, frozenset())
