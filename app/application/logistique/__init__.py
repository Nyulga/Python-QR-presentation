"""Cas d'usage de la LOGISTIQUE web (expédition, bons de livraison, bundles stock).

Chaque module de ce paquet porte un cas d'usage logistique et **sa transaction**.
Les routes ``app/web/routes/logistique.py`` s'y ramènent alors à de la présentation
pure (parsing du formulaire, CSRF, permissions, appel du cas d'usage, redirection).

Couche architecturale : application.
"""

from app.application.logistique.bons_livraison import supprimer_bon_livraison
from app.application.logistique.bundles import (
    supprimer_bundle,
    tracer_export_etiquette_bundle,
)
from app.application.logistique.expedier_produits import expedier_produits

__all__ = [
    "expedier_produits",
    "supprimer_bon_livraison",
    "supprimer_bundle",
    "tracer_export_etiquette_bundle",
]
