"""Cas d'usage du CATALOGUE / référentiel produit (familles, sous-ensembles, références, attributs).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) : il appelle
``ProductCatalogService`` (logique métier) puis valide (``commit``) ou annule
(``rollback``) selon le résultat, et renvoie ce résultat brut à la route, qui ne
fait plus que présentation (parsing, message, redirection).

Couche architecturale : application. Vague 2 (hors campagne) : réutilise le pattern
``app/application/`` posé par la mission M2.
"""

from app.application.catalogue.attributs import (
    enregistrer_attributs_systeme,
    enregistrer_classes_attributs,
    supprimer_classe_attribut,
)
from app.application.catalogue.categories import (
    enregistrer_categories,
    supprimer_categorie,
    supprimer_famille,
)
from app.application.catalogue.commercial_references import (
    archiver_reference_commerciale,
    enregistrer_references_commerciales,
    supprimer_reference_commerciale,
)
from app.application.catalogue.publication import (
    enregistrer_publication_commerciale,
    publication_par_commerciale,
)
from app.application.catalogue.references import (
    archiver_reference,
    enregistrer_references,
    supprimer_reference,
)
from app.application.catalogue.references_import import importer_references_catalogue
from app.application.catalogue.selection_categorie import _selected_category

__all__ = [
    "_selected_category",
    "archiver_reference",
    "archiver_reference_commerciale",
    "enregistrer_attributs_systeme",
    "enregistrer_categories",
    "enregistrer_classes_attributs",
    "enregistrer_publication_commerciale",
    "enregistrer_references",
    "enregistrer_references_commerciales",
    "importer_references_catalogue",
    "publication_par_commerciale",
    "supprimer_categorie",
    "supprimer_classe_attribut",
    "supprimer_famille",
    "supprimer_reference",
    "supprimer_reference_commerciale",
]
