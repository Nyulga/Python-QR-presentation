"""Cas d'usage de la FIN DE FABRICATION web (validation fiche, entrée en stock, bundle).

Chaque module de ce paquet porte un cas d'usage et **sa transaction** (SKILL §10/§15) ;
les routes ``app/web/routes/manufacturing.py`` s'y ramènent à de la présentation
(parsing, messages, redirections, rendu PDF).

Couche architecturale : application.
"""

from app.application.manufacturing.entree_stock import (
    ResultatBundleFinFab,
    creer_bundle_fin_fab,
    mettre_en_stock,
)
from app.application.manufacturing.fiches import supprimer_fiche_fabrication
from app.application.manufacturing.valider_fiches import (
    ResultatValidationFiches,
    valider_fiches_fabrication,
)

__all__ = [
    "ResultatBundleFinFab",
    "ResultatValidationFiches",
    "creer_bundle_fin_fab",
    "mettre_en_stock",
    "supprimer_fiche_fabrication",
    "valider_fiches_fabrication",
]
