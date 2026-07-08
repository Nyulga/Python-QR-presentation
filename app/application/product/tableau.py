"""Cas d'usage : affichage du tableau produits (colonnes personnalisées).

Couche : application. Module métier : produits — présentation du tableau.
Portent la transaction de la réinitialisation et de l'enregistrement de la
disposition des colonnes. Le parsing du formulaire (ordre/visibilité) et le calcul
des colonnes par défaut restent en présentation ; ici on reçoit ``raw_columns`` +
``defaults`` déjà construits.

Effets de bord : écritures BD (disposition, journal) + commit/rollback.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import ProductLogger, TableColumnLayoutRepository


def reinitialiser_colonnes_produits(db: Session, user) -> None:  # type: ignore[no-untyped-def]
    """Réinitialise la disposition des colonnes du tableau produits, puis commit."""
    TableColumnLayoutRepository(db).reset_columns(user.id, TableColumnLayoutRepository.TABLE_PRODUCTS)
    db.commit()


def enregistrer_colonnes_produits(
    db: Session, user, raw_columns: list[dict[str, Any]], defaults: list[dict[str, Any]]
) -> tuple[Any, list[str]]:
    """Enregistre la disposition des colonnes ; commit si valide, rollback si erreurs.

    Retour : ``(layout, errors)``. En cas d'erreurs de validation, la transaction
    est annulée et ``errors`` est renvoyé pour le message de la route.
    """
    layout, errors = TableColumnLayoutRepository(db).save_columns(
        user.id,
        TableColumnLayoutRepository.TABLE_PRODUCTS,
        raw_columns,
        defaults,
    )
    if errors:
        db.rollback()
        return layout, errors
    ProductLogger(db).log(user, "*", "table_columns_visibility_updated", None, {"columns": layout})
    db.commit()
    return layout, errors
