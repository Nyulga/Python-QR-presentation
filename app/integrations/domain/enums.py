"""Énumérations du domaine « intégrations externes ».

Rôle du fichier : vocabulaire partagé (fournisseurs, modes, statuts de
connexion) pour le futur hub d'intégrations.
Couche architecturale : domaine — aucune dépendance technique (stdlib
uniquement), afin que le cœur métier APSYS ne dépende jamais d'un fournisseur
ni d'une bibliothèque HTTP.
"""

from enum import Enum


class IntegrationProvider(str, Enum):
    """Fournisseurs externes préparés.

    Liste volontairement courte : seuls TopBox et Avery sont identifiés à ce
    stade. Les transporteurs, ERP ou CRM futurs seront ajoutés quand un besoin
    réel existera — ne pas pré-déclarer de fournisseurs fictifs.
    """

    TOPBOX = "topbox"
    AVERY = "avery"


class IntegrationMode(str, Enum):
    """Mode de fonctionnement d'un fournisseur.

    - ``disabled`` : aucun échange, adapter neutre (seul mode de cette release) ;
    - ``dry_run`` : simulation locale sans écriture côté fournisseur (futur) ;
    - ``sandbox`` : environnement de test du fournisseur (futur) ;
    - ``production`` : échanges réels (futur — uniquement après recette
      ``dry_run`` puis ``sandbox``, cf. docs/integrations/security-principles.md).
    """

    DISABLED = "disabled"
    DRY_RUN = "dry_run"
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class ProviderConnectionStatus(str, Enum):
    """Statut de connexion d'un fournisseur, exposé par ``ProviderStatusPort``.

    - ``disabled`` : fournisseur désactivé par configuration ;
    - ``not_configured`` : activé mais paramétrage incomplet (futur) ;
    - ``ready`` : prêt à échanger (futur — aucun adapter ne le retourne encore).
    """

    DISABLED = "disabled"
    NOT_CONFIGURED = "not_configured"
    READY = "ready"
