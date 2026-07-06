"""Exceptions métier du module intégrations.

Rôle du fichier : erreurs propres au hub d'intégrations, sans dépendance
technique. Elles permettent aux futurs appelants de réagir précisément
(configuration invalide, fournisseur coupé) sans attraper un ``Exception``
générique.
"""


class IntegrationError(Exception):
    """Base commune des erreurs du hub d'intégrations."""


class IntegrationConfigurationError(IntegrationError):
    """Configuration d'intégration invalide.

    Exemple : ``APSYS_TOPBOX_MODE`` contient une valeur hors de
    ``IntegrationMode`` (disabled / dry_run / sandbox / production).
    """


class IntegrationDisabledError(IntegrationError):
    """Opération réelle demandée alors que le fournisseur est désactivé.

    Réservée aux futures missions : le socle actuel ne la lève jamais
    (l'adapter désactivé répond un statut neutre, il n'échoue pas).
    """
