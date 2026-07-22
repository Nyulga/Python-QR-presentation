"""Rattachement de fiches client intranet à une entreprise portail (Lot 2).

Couche : application (SRP spec §14 — ``PortalOrganizationClientService``).
Dépendances : UNIQUEMENT le port ``PortalOrganizationClientRepositoryPort`` +
audit. Le normaliseur de NOM CLIENT est INJECTÉ (jamais importé ici) — même
garde-fou que ``auto_grant.py`` (``tests/test_portal_architecture.py`) : le
registre intranet (``ClientRepository.normalize``) vit hors du périmètre pur
du paquet portail, la composition (``app/web/routes/portal_admin.py``) le
fournit.

Ce lot ne pose AUCUN droit d'accès : il se contente d'enregistrer la relation
« ce nom de client appartient à cette entreprise » — l'auto-grant du Lot 1
(``auto_grant.py``) pose les droits à la synchro miroir suivante.
"""

from __future__ import annotations

from collections.abc import Callable

from app.domain.portal.entities import PortalOrganizationClient
from app.domain.portal.errors import ClientMappingNotFoundError
from app.domain.portal.ports import PortalOrganizationClientRepositoryPort
from app.domain.portal.rules import (
    EVENT_CLIENT_MAPPING_ADDED,
    EVENT_CLIENT_MAPPING_REMOVED,
    OUTCOME_SUCCESS,
)

from .audit import PortalAuditService


class PortalOrganizationClientService:
    """Rattache / retire des noms de fiches client pour une entreprise portail."""

    def __init__(
        self,
        mappings: PortalOrganizationClientRepositoryPort,
        audit: PortalAuditService,
        *,
        normalize_client: Callable[[str], str],
    ) -> None:
        self._mappings = mappings
        self._audit = audit
        self._normalize_client = normalize_client

    def list_for_organization(
        self, organization_id: int, *, active_only: bool = False
    ) -> list[PortalOrganizationClient]:
        return self._mappings.list_for_organization(organization_id, active_only=active_only)

    def attach(
        self,
        organization_id: int,
        raw_client_name: str,
        *,
        acting_user_id: int | None = None,
    ) -> PortalOrganizationClient:
        """Rattache un nom de fiche client — idempotent (réactive si retiré).

        ``raw_client_name`` est la saisie d'origine du registre intranet
        (affichage) ; sa forme normalisée porte la clé d'unicité et sert de
        base à la correspondance de l'auto-grant. Aucune vérification que le
        nom existe réellement dans le registre `clients` : c'est la
        présentation (Lot 2, sélection dans une liste fermée) qui garantit
        cette contrainte, pas ce service.
        """
        client_name = str(raw_client_name or "").strip()
        normalized = self._normalize_client(client_name)
        if not client_name or not normalized:
            raise ValueError("Nom de client vide.")
        mapping = self._mappings.add(
            organization_id=organization_id,
            client_name=client_name,
            client_name_normalized=normalized,
        )
        self._audit.record(
            EVENT_CLIENT_MAPPING_ADDED,
            OUTCOME_SUCCESS,
            organization_id=organization_id,
            metadata={"client_name": mapping.client_name, "acting_user_id": acting_user_id},
        )
        return mapping

    def detach(
        self,
        mapping_id: int,
        organization_id: int,
        *,
        acting_user_id: int | None = None,
    ) -> None:
        """Retire un rattachement (n'affecte PAS les droits déjà posés, §2.3)."""
        if not self._mappings.deactivate(mapping_id, organization_id=organization_id):
            raise ClientMappingNotFoundError(
                f"Rattachement introuvable ou déjà retiré : {mapping_id}"
            )
        self._audit.record(
            EVENT_CLIENT_MAPPING_REMOVED,
            OUTCOME_SUCCESS,
            organization_id=organization_id,
            metadata={"mapping_id": mapping_id, "acting_user_id": acting_user_id},
        )
