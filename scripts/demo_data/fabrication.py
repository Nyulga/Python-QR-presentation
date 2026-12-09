"""Fin de fabrication de démonstration : fiches validées puis entrée en stock.

- ``valider_fiches_fabrication`` (écran Fin de fabrication, « Valider ») : un appel
  par ordre de fabrication, qui crée la fiche persistée ``FAB…`` du lot et passe
  les produits en « Produit fabriqué » ;
- ``mettre_en_stock`` : emplacement « Stock » pour les produits fabriqués.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.application.manufacturing import mettre_en_stock, valider_fiches_fabrication
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    UNASSIGNED_STATUS,
)
from app.domain.models import User
from app.domain.repositories import ProductRepository
from scripts.demo_data.contexte import Bilan, formulaire
from scripts.demo_data.plan import FABRIQUES, ProduitDemo

RUBRIQUE_FICHES = "Produits passés « Produit fabriqué »"
RUBRIQUE_STOCK = "Produits entrés en stock"


def _pas_pret(statut: str) -> bool:
    """Vrai si le produit n'a pas encore franchi le contrôle qualité."""
    return statut in (UNASSIGNED_STATUS, NON_CONFORMING_STATUS) or statut.startswith(
        QUALITY_IN_PROGRESS_STATUS
    )


def valider_fiches(db: Session, admin: User, plan: list[ProduitDemo], bilan: Bilan) -> None:
    """Valide, lot par lot, les fiches des produits encore au statut « Fiche de fin de fab »."""
    products = ProductRepository(db)
    lots: dict[tuple[str, str], list[str]] = {}
    for produit in (p for p in plan if p.etape in FABRIQUES):
        actuel = products.find_active_by_serial(produit.serie)
        if actuel is None or _pas_pret(actuel.statut):
            bilan.avertir(f"{produit.serie} : contrôle qualité non OK, fiche non validée.")
            continue
        if actuel.statut != MANUFACTURING_SHEET_STATUS:
            bilan.deja_present(RUBRIQUE_FICHES)
            continue
        # Date et OF posés à l'affectation font foi (un second passage un autre
        # jour ne les décale pas).
        cle = (
            actuel.ordre_fabrication or produit.ordre_fabrication,
            actuel.date_fab or produit.date_fab,
        )
        lots.setdefault(cle, []).append(produit.serie)
    for (ordre, date_fab), series in lots.items():
        form = formulaire({"batch_date_fab": date_fab, "batch_ordre_fabrication": ordre})
        resultat = valider_fiches_fabrication(db, form, admin, series)
        bilan.cree(RUBRIQUE_FICHES, resultat.saved)
        for erreur in resultat.errors:
            bilan.avertir(f"Fin de fabrication : {erreur}")


def entrer_en_stock(db: Session, admin: User, plan: list[ProduitDemo], bilan: Bilan) -> None:
    """Met en stock les produits fabriqués qui n'ont encore aucun emplacement."""
    products = ProductRepository(db)
    a_stocker: list[str] = []
    for produit in (p for p in plan if p.etape in FABRIQUES):
        actuel = products.find_active_by_serial(produit.serie)
        if (
            actuel is not None
            and actuel.statut == FINISHED_MANUFACTURING_STATUS
            and not (actuel.emplacement or "").strip()
        ):
            a_stocker.append(produit.serie)
        else:
            bilan.deja_present(RUBRIQUE_STOCK)
    if not a_stocker:
        return
    nombre, erreurs = mettre_en_stock(db, formulaire({}), admin, a_stocker)
    bilan.cree(RUBRIQUE_STOCK, nombre)
    for erreur in erreurs:
        bilan.avertir(f"Entrée en stock : {erreur}")
