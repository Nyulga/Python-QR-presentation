"""Façade de compatibilité — lecture / recherche / listes des fiches produit.

Fichier conservé pour la **rétrocompatibilité d'import** : ``ProductQueryMixin``
reste importable à ce chemin (``app.domain.repositories.product_query``) et
expose EXACTEMENT les mêmes méthodes qu'avant. Le code est désormais réparti par
thème (SKILL §14, découpage god file) :
- ``product_query_base.py`` : primitives SQL partagées (critères, jointure, comptage) ;
- ``product_query_search.py`` : lectures générales (recherche, listes, fiches, stock, corbeille) ;
- ``product_query_quality_lists.py`` : listes filtrées par état qualité / fabrication.

``ProductQueryMixin`` compose les deux mixins thématiques : ses utilisateurs
(``ProductRepository``) héritent de l'ensemble des méthodes, inchangées.
"""

from __future__ import annotations

from app.domain.repositories.product_query_quality_lists import ProductQualityListsMixin
from app.domain.repositories.product_query_search import ProductSearchQueryMixin

__all__ = ["ProductQueryMixin"]


class ProductQueryMixin(ProductSearchQueryMixin, ProductQualityListsMixin):
    """Lecture, recherche et listes des fiches produit (acces MySQL).

    Assemble les lectures générales et les listes qualité ; l'implémentation vit
    dans les modules thématiques (voir docstring du module).
    """
