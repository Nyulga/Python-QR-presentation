"""Produits de démonstration : génération des numéros ``DEMO-`` puis affectation.

Deux cas d'usage de l'app, dans l'ordre des écrans :
- ``generer_numeros_serie`` (écran « Générer des numéros ») — crée les produits
  « Non affecte », la génération et son journal ;
- ``enregistrer_produit`` (fiche produit, affectation) — pose sous-ensemble,
  référence, date et ordre de fabrication ; le statut passe à « Contrôle qualité
  en cours » comme sur la fiche web.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.product import enregistrer_produit
from app.application.serials.generation import generer_numeros_serie
from app.domain.constants import (
    QUALITY_IN_PROGRESS_STATUS,
    UNASSIGNED_PRODUCT,
    is_missing_article_choice,
)
from app.domain.models import Category, Reference, User
from app.domain.product_save import ProductSaveCommand
from app.domain.repositories import ProductRepository
from scripts.demo_data.contexte import Bilan, SeedDemoError
from scripts.demo_data.plan import AFFECTES, LARGEUR_NUMERO, PREFIXE, ProduitDemo

RUBRIQUE_SERIES = "Numéros DEMO- générés"
RUBRIQUE_AFFECTATION = "Produits affectés à une référence"


def _plages_manquantes(numeros: list[int]) -> list[tuple[int, int]]:
    """Regroupe des numéros triés en plages contiguës ``(départ, quantité)``."""
    plages: list[tuple[int, int]] = []
    for numero in numeros:
        if plages and plages[-1][0] + plages[-1][1] == numero:
            plages[-1] = (plages[-1][0], plages[-1][1] + 1)
        else:
            plages.append((numero, 1))
    return plages


def generer_series(db: Session, admin: User, plan: list[ProduitDemo], bilan: Bilan) -> None:
    """Génère les numéros du plan encore absents (corbeille comprise), par plages."""
    existants = set(ProductRepository(db).existing_serials([p.serie for p in plan]))
    manquants = [p.numero for p in plan if p.serie not in existants]
    bilan.deja_present(RUBRIQUE_SERIES, len(plan) - len(manquants))
    for depart, quantite in _plages_manquantes(manquants):
        series, erreurs, _ = generer_numeros_serie(
            db,
            admin,
            {
                "prefixe": PREFIXE,
                "numero_depart": f"{depart:0{LARGEUR_NUMERO}d}",
                "quantite": str(quantite),
            },
        )
        if erreurs:
            raise SeedDemoError("Génération refusée : " + " ; ".join(erreurs))
        bilan.cree(RUBRIQUE_SERIES, len(series))


def references_disponibles(db: Session) -> list[Reference]:
    """Références actives des sous-ensembles réels (sentinelles exclues), par id."""
    rows = db.execute(
        select(Reference, Category.nom)
        .join(Category, Category.id == Reference.sous_ensemble_id)
        .where(Reference.is_active.is_(True))
        .order_by(Reference.id)
    ).all()
    references = [
        ref for ref, nom in rows
        if nom != UNASSIGNED_PRODUCT and not is_missing_article_choice(nom)
    ]
    if not references:
        raise SeedDemoError(
            "Aucune référence active : lancer d'abord « db_migrate.py seed-reference-data »."
        )
    return references


def affecter_produits(
    db: Session, admin: User, plan: list[ProduitDemo], references: list[Reference], bilan: Bilan
) -> None:
    """Affecte à une référence (répartition tournante) chaque produit encore non affecté."""
    products = ProductRepository(db)
    for index, produit in enumerate(p for p in plan if p.etape in AFFECTES):
        actuel = products.find_active_by_serial(produit.serie)
        if actuel is None:
            bilan.avertir(f"{produit.serie} absent ou en corbeille : affectation ignorée.")
            continue
        if actuel.produit != UNASSIGNED_PRODUCT:
            bilan.deja_present(RUBRIQUE_AFFECTATION)
            continue
        reference = references[index % len(references)]
        categorie = db.get(Category, reference.sous_ensemble_id)
        enregistrer_produit(
            db,
            ProductSaveCommand(
                serial=produit.serie,
                product_name=categorie.nom,
                product_category_id=categorie.id,
                product_family_id=reference.family_id or categorie.family_id,
                reference_id=reference.id,
                status_value=QUALITY_IN_PROGRESS_STATUS,
                emplacement_value="",
                client_value="",
                date_fab_value=produit.date_fab,
                ordre_fabrication_value=produit.ordre_fabrication,
                commentaire="Produit de démonstration",
                is_admin=True,
                user=admin,
            ),
        )
        bilan.cree(RUBRIQUE_AFFECTATION)
