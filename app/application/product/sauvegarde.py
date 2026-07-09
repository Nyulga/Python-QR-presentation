"""Cas d'usage : sauvegarde d'un produit (fiche web + API mobile).

Couche : application. Module métier : produits.
Enveloppe la commande de sauvegarde ``ProductSaveService.persist`` (cœur métier
partagé web/mobile, audit A09) et porte **LA transaction** : c'est ici, en couche
application, que vit la décision transactionnelle — plus dans le domaine
(``product_save.py`` ne fait plus que la logique pure) ni dans la présentation
(SKILL §10/§15).

Le parsing des entrées (formulaire web vs JSON mobile), la construction de la
``ProductSaveCommand`` et le formatage de la réponse restent propres à chaque route.

Effets de bord : écritures BD (upsert produit, valeurs de champs, journaux, reset
QC éventuel) + ``commit``.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.product_save import ProductSaveCommand, ProductSaveResult, ProductSaveService


def enregistrer_produit(db: Session, command: ProductSaveCommand) -> ProductSaveResult:
    """Applique la sauvegarde produit puis valide la transaction (``commit``).

    Retour : le ``ProductSaveResult`` du service (action, message, snapshot, flag
    champs) — la route en formate sa réponse (redirection HTML ou JSON). En cas
    d'exception, aucune validation n'a lieu (la session est rollbackée par la
    couche de session FastAPI en fin de requête).
    """
    result = ProductSaveService(db).persist(command)
    db.commit()
    return result
