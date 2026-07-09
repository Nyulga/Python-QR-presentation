"""Cas d'usage : marquer (ou démarquer) des produits « Facturé » en masse (#4).

Couche : application. Module métier : facturation.
Porte la transaction : applique le statut de facturation aux produits (statut
INDÉPENDANT de l'emplacement / du parcours physique), journalise, puis commit.

Effets de bord : écriture BD (statut facturation), ligne de journal, commit.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.domain.models import User
from app.domain.repositories import ProductLogger, ProductRepository


def marquer_facture(db: Session, user: User, serials: list[str], facture: bool) -> int:
    """Marque ``serials`` comme facturés (``facture=True``) ou annule (``False``).

    Préconditions (route appelante) : ``serials`` normalisés, CSRF + permissions
    vérifiés. La date de facturation (aujourd'hui, UTC) est posée quand on marque,
    effacée quand on annule. Retour : nombre de produits mis à jour.
    """
    clean = [str(s or "").strip() for s in serials if str(s or "").strip()]
    if not clean:
        return 0
    invoice_date = datetime.now(UTC).strftime("%Y-%m-%d") if facture else None
    count = ProductRepository(db).set_invoiced(clean, user, facture, invoice_date)
    ProductLogger(db).log(
        user,
        "*",
        "products_invoiced" if facture else "products_uninvoiced",
        None,
        {"serials": clean, "count": count},
    )
    db.commit()
    return count
