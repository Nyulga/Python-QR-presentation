"""Cas d'usage : expédier des produits (action « Expédier » de la Logistique).

Couche : application. Module métier : logistique.
Porte la transaction de l'expédition simple : met les produits au statut
« Expédié » (emplacement « Client »), journalise l'action, puis valide la
transaction. Extrait de la route ``logistique_ship`` (SKILL §10 : une route ne
doit pas gérer ``commit()``).

Dépendances importantes : ``ProductRepository`` (écriture statut/emplacement),
``ProductLogger`` (journal d'audit).

Effets de bord :
    - Écriture BD : mise à jour statut/emplacement des produits (``ProductRepository.ship``).
    - Écriture BD : ligne de journal ``products_shipped`` (``ProductLogger``).
    - Transaction : ``db.commit()`` en fin de cas d'usage.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.models import User
from app.domain.repositories import ProductLogger, ProductRepository


def expedier_produits(
    db: Session,
    user: User,
    serials: list[str],
    order_number: str,
) -> int:
    """Expédie les produits ``serials`` pour la commande ``order_number``.

    Préconditions (assurées par la route appelante) : ``serials`` déjà normalisés
    et non vides, champs logistique obligatoires déjà appliqués et validés
    (``appliquer_et_valider_champs_logistique``), CSRF et permissions vérifiés.

    Paramètres :
        db : session SQLAlchemy injectée par la route ; le cas d'usage porte la transaction.
        user : utilisateur authentifié (auteur de l'action, tracé dans le journal).
        serials : numéros de série des produits à expédier.
        order_number : numéro de commande associé (tracé dans le journal ET recopié
            sur le produit depuis v2.66.0, pour la facturation par commande — #4).

    Retour :
        Nombre de produits réellement expédiés (``ship`` ne compte que les produits actifs).

    Effets de bord : voir l'en-tête du module (écritures BD + commit). Le commit
    valide aussi les écritures de champs logistique appliquées en amont (même session).
    """
    products = ProductRepository(db)
    # v2.66.0 (#4) : le n° de commande est désormais recopié sur les produits
    # expédiés (permet la facturation par commande).
    count = products.ship(serials, user, order_number=order_number)
    # Journal d'audit de l'expédition : cible « * » car l'action porte sur un lot.
    ProductLogger(db).log(
        user,
        "*",
        "products_shipped",
        None,
        {"serials": serials, "count": count, "order_number": order_number},
    )
    # La transaction vit dans la couche application (SKILL §10 / §15) : les
    # écritures logistique appliquées en amont par la route (champs système +
    # personnalisés) sont validées ici, en un seul commit atomique avec l'expédition.
    db.commit()
    return count
