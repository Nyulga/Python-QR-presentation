"""Adapter neutre : fournisseur externe désactivé.

Rôle du fichier : implémentation par défaut de ``ProviderStatusPort`` quand un
fournisseur est désactivé. Couche : infrastructure du module intégrations.

Garanties (verrouillées par tests/test_integrations_foundation.py) :
- ne contacte aucun service et ne résout aucun nom DNS ;
- n'importe aucune bibliothèque HTTP ;
- n'exige aucun secret ni URL ;
- ne lève aucune erreur réseau : il répond simplement « désactivé ».

Tout futur adapter réel (TopBoxAdapter, AveryAdapter…) devra pouvoir remplacer
cet adapter derrière le même port (substitution de Liskov).
"""

from __future__ import annotations

from app.integrations.domain.enums import IntegrationProvider, ProviderConnectionStatus


class DisabledProviderAdapter:
    """Représente un fournisseur externe désactivé (responsabilité unique)."""

    def __init__(self, provider: IntegrationProvider) -> None:
        # Seule donnée portée : l'identité du fournisseur représenté.
        # Volontairement AUCUN autre paramètre (pas de secret, pas d'URL,
        # pas de client réseau) : un test verrouille cette signature.
        self._provider = provider

    @property
    def provider(self) -> IntegrationProvider:
        """Fournisseur représenté par cet adapter."""

        return self._provider

    def get_status(self) -> ProviderConnectionStatus:
        """Toujours ``disabled`` : aucun échange n'est possible ni tenté."""

        return ProviderConnectionStatus.DISABLED
