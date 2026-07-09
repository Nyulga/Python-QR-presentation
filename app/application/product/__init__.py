"""Cas d'usage PRODUITS (affichage colonnes, corbeille, import CSV, alertes).

Chaque cas d'usage porte sa transaction (SKILL §10/§15) ; les routes
``app/web/routes/product.py`` ne font que présentation (parsing du formulaire /
fichier, message, redirection). Vague 2 (hors campagne) : réutilise le pattern
``app/application/`` posé par la mission M2.

Couche architecturale : application.
"""

from app.application.product.produits import (
    enregistrer_scans_mobiles,
    importer_produits,
    mettre_produit_corbeille,
    resoudre_alerte_produit,
    signaler_article_manquant,
)
from app.application.product.sauvegarde import enregistrer_produit
from app.application.product.tableau import (
    enregistrer_colonnes_produits,
    reinitialiser_colonnes_produits,
)

__all__ = [
    "enregistrer_colonnes_produits",
    "enregistrer_produit",
    "enregistrer_scans_mobiles",
    "importer_produits",
    "mettre_produit_corbeille",
    "reinitialiser_colonnes_produits",
    "resoudre_alerte_produit",
    "signaler_article_manquant",
]
