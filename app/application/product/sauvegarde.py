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

from app.domain.product_save import (
    ProductChangeRefusedError,
    ProductSaveCommand,
    ProductSaveResult,
    ProductSaveService,
)
from app.domain.repositories import ProductLogger, ProductRepository, product_dict


def enregistrer_produit(db: Session, command: ProductSaveCommand) -> ProductSaveResult:
    """Applique la sauvegarde produit puis valide la transaction (``commit``).

    Retour : le ``ProductSaveResult`` du service (action, message, snapshot, flag
    champs) — la route en formate sa réponse (redirection HTML ou JSON). En cas
    d'exception, aucune validation n'a lieu (la session est rollbackée par la
    couche de session FastAPI en fin de requête).

    Exception : le refus de changer le type produit d'une série sortie de
    l'entreprise (ANO-4) est lui-même journalisé — une tentative de réécrire
    l'identité d'une machine livrée est une information, pas un non-événement.
    C'est ici qu'elle se valide, parce que la transaction appartient à cette
    couche (SKILL §7.1) : le domaine, lui, se contente de refuser.
    """
    try:
        result = ProductSaveService(db).persist(command)
    except ProductChangeRefusedError as exc:
        _journaliser_refus_changement_produit(db, command, exc)
        raise
    db.commit()
    return result


def _journaliser_refus_changement_produit(
    db: Session, command: ProductSaveCommand, exc: ProductChangeRefusedError
) -> None:
    """Trace le refus, et LUI SEUL : rollback d'abord, puis journal + commit.

    Le ``rollback`` annule tout ce que la requête avait pu préparer avant le refus
    (``persist`` n'a rien écrit — il refuse avant l'upsert — mais la route a pu
    créer un sous-ensemble à la volée : la tentative étant refusée en bloc, il ne
    doit pas subsister). Le produit est relu APRÈS le rollback pour journaliser
    son état réel, celui qui n'a pas changé.
    """
    db.rollback()
    produit = ProductRepository(db).find_active_by_serial(command.serial)
    ProductLogger(db).log(
        command.user,
        command.serial,
        "produit_change_refuse",
        product_dict(produit),
        {
            "produit_demande": command.product_name,
            "motif": exc.message,
        },
    )
    db.commit()
