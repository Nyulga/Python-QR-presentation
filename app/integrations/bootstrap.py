"""Amorçage du hub d'intégrations : sélection des adapters fournisseurs.

Rôle du fichier : choisir l'implémentation du port fournisseur selon la
configuration ``APSYS_*`` (app/core/config.py). Couche : racine de composition
du module ``app.integrations`` — seul endroit qui relie configuration, domaine
et infrastructure.

Release actuelle (socle dormant) : AUCUN connecteur réel n'existe. Quel que
soit l'état des drapeaux, ce bootstrap retourne l'adapter neutre
``DisabledProviderAdapter`` — aucune activité réseau, aucun secret, aucun
worker, aucun webhook. Les futurs adapters réels seront branchés ICI, sans
toucher au domaine métier APSYS.

Effets de bord : aucun (pas de connexion, pas de lecture de secret, pas de
tâche lancée). Personne n'appelle ce module au démarrage de l'application :
il ne s'exécute que si un cas d'usage futur le sollicite.
"""

from __future__ import annotations

from app.core.config import Settings, get_settings
from app.integrations.application.ports.provider_status_port import ProviderStatusPort
from app.integrations.domain.enums import IntegrationMode, IntegrationProvider
from app.integrations.domain.exceptions import IntegrationConfigurationError
from app.integrations.infrastructure.disabled_provider_adapter import DisabledProviderAdapter


def _provider_enabled(settings: Settings, provider: IntegrationProvider) -> bool:
    """Drapeau d'activation propre au fournisseur (``False`` par défaut).

    Un fournisseur inconnu de la configuration est considéré désactivé :
    sécurité par défaut.
    """

    if provider is IntegrationProvider.TOPBOX:
        return settings.topbox_enabled
    if provider is IntegrationProvider.AVERY:
        return settings.avery_enabled
    return False


def integration_mode(
    provider: IntegrationProvider, settings: Settings | None = None
) -> IntegrationMode:
    """Mode configuré du fournisseur, validé contre ``IntegrationMode``.

    La configuration (app/core/config.py) stocke le mode en chaîne brute pour
    que le cœur technique ne dépende pas de ce module ; la validation stricte
    se fait donc ici, au point d'usage.

    Lève ``IntegrationConfigurationError`` si la valeur n'est pas un mode
    autorisé (disabled / dry_run / sandbox / production).
    """

    cfg = settings if settings is not None else get_settings()
    raw = cfg.topbox_mode if provider is IntegrationProvider.TOPBOX else cfg.avery_mode
    try:
        return IntegrationMode(raw.strip().lower())
    except ValueError as exc:
        raise IntegrationConfigurationError(
            f"Mode d'intégration invalide pour {provider.value!r} : {raw!r}. "
            f"Modes autorisés : {', '.join(mode.value for mode in IntegrationMode)}."
        ) from exc


def provider_status_adapter(
    provider: IntegrationProvider, settings: Settings | None = None
) -> ProviderStatusPort:
    """Retourne l'adapter de statut pour un fournisseur externe.

    Règles de sélection :
    - interrupteur global coupé (``integrations_enabled=False``, défaut) ou
      fournisseur coupé (``topbox_enabled`` / ``avery_enabled`` à ``False``,
      défaut) → adapter désactivé ;
    - fournisseur activé par configuration : cette release ne contient AUCUN
      connecteur réel, l'adapter désactivé est donc retourné dans TOUS les cas
      (sécurité par défaut, aucune activité réseau possible).
    """

    cfg = settings if settings is not None else get_settings()
    if cfg.integrations_enabled and _provider_enabled(cfg, provider):
        # Point d'extension de la future mission Hub : brancher ici le
        # connecteur réel (TopBoxAdapter, AveryAdapter…) selon ``provider``
        # et ``integration_mode(provider, cfg)``. Tant qu'aucun connecteur
        # n'est livré, on reste volontairement neutre.
        return DisabledProviderAdapter(provider)
    return DisabledProviderAdapter(provider)
