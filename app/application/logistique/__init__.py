"""Cas d'usage de la LOGISTIQUE (expédition, bons de livraison, bundles stock).

Chaque module de ce paquet porte un cas d'usage logistique et **sa transaction**.
Les routes ``app/web/routes/logistique.py`` (web) et ``app/api/routes/mobile/
logistique.py`` (mobile) s'y ramènent alors à de la présentation pure (parsing,
CSRF, permissions, appel du cas d'usage, réponse).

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
from app.application.logistique.champs_logistique_mobile import (
    appliquer_et_valider_champs_logistique_mobile,
)
from app.application.logistique.expedier_produits import expedier_produits
from app.application.logistique.photos_bon_livraison import (
    ajouter_photo_bon_livraison,
    supprimer_photo_bon_livraison,
)
from app.application.logistique.reglage_document import (
    enregistrer_format_code_packing_list,
)

__all__ = [
    "ajouter_photo_bon_livraison",
    "appliquer_et_valider_champs_logistique",
    "appliquer_et_valider_champs_logistique_mobile",
    "enregistrer_champs_logistique",
    "enregistrer_format_code_packing_list",
    "expedier_produits",
    "finaliser_bon_livraison",
    "supprimer_photo_bon_livraison",
    "logistique_displayed_custom_fields",
    "logistique_system_fields",
    "order_number_from_form",
    "supprimer_bon_livraison",
    "supprimer_bundle",
    "tracer_export_etiquette_bundle",
]
