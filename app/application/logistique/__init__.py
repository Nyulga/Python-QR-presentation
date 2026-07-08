"""Cas d'usage de la LOGISTIQUE web (expédition, bons de livraison, bundles stock).

Chaque module de ce paquet porte un cas d'usage logistique et **sa transaction**.
Les routes ``app/web/routes/logistique.py`` s'y ramènent alors à de la présentation
pure (parsing du formulaire, CSRF, permissions, appel du cas d'usage, redirection).

Couche architecturale : application.
"""

from app.application.logistique.bons_livraison import (
    finaliser_bon_livraison,
    supprimer_bon_livraison,
)
from app.application.logistique.bundles import (
    supprimer_bundle,
    tracer_export_etiquette_bundle,
)
from app.application.logistique.champs_logistique import (
    appliquer_et_valider_champs_logistique,
    enregistrer_champs_logistique,
    logistique_displayed_custom_fields,
    logistique_system_fields,
    order_number_from_form,
)
from app.application.logistique.expedier_produits import expedier_produits

__all__ = [
    "appliquer_et_valider_champs_logistique",
    "enregistrer_champs_logistique",
    "expedier_produits",
    "finaliser_bon_livraison",
    "logistique_displayed_custom_fields",
    "logistique_system_fields",
    "order_number_from_form",
    "supprimer_bon_livraison",
    "supprimer_bundle",
    "tracer_export_etiquette_bundle",
]
