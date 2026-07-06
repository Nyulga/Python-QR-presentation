"""Port « statut fournisseur » (Ports & Adapters).

Rôle du fichier : contrat minimal de consultation du statut d'un fournisseur
externe. Couche : application (le domaine et les cas d'usage dépendent de ce
contrat, jamais d'une implémentation concrète — DIP).

Contrat volontairement limité (ISP) : seule la consultation de statut est
normalisée à ce stade. Les contrats d'échange réels (commandes, factures,
étiquettes, suivi colis…) seront définis par la future mission Hub, quand les
APIs fournisseurs seront connues — ne pas élargir cette interface par
anticipation.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.integrations.domain.enums import ProviderConnectionStatus


@runtime_checkable
class ProviderStatusPort(Protocol):
    """Consultation du statut de connexion d'un fournisseur externe."""

    def get_status(self) -> ProviderConnectionStatus:
        """Retourne le statut courant, sans déclencher d'appel réseau."""
        ...
