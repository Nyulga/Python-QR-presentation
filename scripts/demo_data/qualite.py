"""Contrôle qualité de démonstration : règles par référence, puis résultats.

- ``enregistrer_regles_qc`` (Réglages → Règles QC) pose quelques points de
  contrôle sur chaque référence. **Seule écriture hors préfixe DEMO-** : elle ne
  touche QUE les références qui n'ont encore aucune règle active, pour ne jamais
  modifier un plan de contrôle réglé par un administrateur.
- ``enregistrer_controles_qualite`` (écran Contrôle qualité) enregistre les
  résultats : OK partout, sauf le test électrique des produits « Non conforme ».
  Le cas d'usage pose lui-même le statut (« Fiche de fin de fab » / « Non
  conforme ») et alimente l'historique QC et le journal produit.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.qualite.enregistrer_controles import enregistrer_controles_qualite
from app.application.settings.regles_qc import enregistrer_regles_qc
from app.domain.constants import QUALITY_KO, QUALITY_OK
from app.domain.models import QualityControl, QualityControlRule, Reference, User
from app.domain.repositories import ProductRepository, QualityControlRuleRepository
from scripts.demo_data.contexte import Bilan, formulaire
from scripts.demo_data.plan import CONTROLES, NON_CONFORME, ProduitDemo

RUBRIQUE_REGLES = "Références dotées de règles QC"
RUBRIQUE_CONTROLES = "Contrôles qualité enregistrés"

ETAPE_QC = "Contrôle final"
TEST_ELECTRIQUE = "Test électrique (alimentation et consommation)"
POINTS_COMMUNS = (
    "Inspection visuelle (boîtier, connectique)",
    TEST_ELECTRIQUE,
    "Version du firmware conforme",
)
# Point supplémentaire pour les références à carte radio (code contenant « 52 »).
POINT_HF = "Test de la liaison HF"


def _points_pour(reference: Reference) -> tuple[str, ...]:
    return POINTS_COMMUNS + ((POINT_HF,) if "52" in reference.code else ())


def poser_regles(db: Session, admin: User, references: list[Reference], bilan: Bilan) -> None:
    """Crée les points de contrôle des références qui n'en ont aucun."""
    for reference in references:
        deja = db.scalar(
            select(QualityControlRule.id)
            .where(
                QualityControlRule.reference_id == reference.id,
                QualityControlRule.is_active.is_(True),
            )
            .limit(1)
        )
        if deja:
            bilan.deja_present(RUBRIQUE_REGLES)
            continue
        paires: list[tuple[str, str]] = []
        for rang, libelle in enumerate(_points_pour(reference), start=1):
            uid = f"demo{rang}"
            paires += [
                ("nc_ids[]", uid),
                (f"nc_label_{uid}", libelle),
                (f"nc_step_order_{uid}", "1"),
                (f"nc_step_name_{uid}", ETAPE_QC),
                (f"nc_order_{uid}", str(rang)),
                (f"nc_blocking_{uid}", "1"),
            ]
        cible = QualityControlRuleRepository.reference_target_key(reference.id)
        enregistrer_regles_qc(db, formulaire(paires), admin, cible)
        bilan.cree(RUBRIQUE_REGLES)


def _deja_controle(db: Session, serie: str) -> bool:
    resultat = db.scalar(select(QualityControl.resultat).where(QualityControl.serial == serie))
    return resultat in (QUALITY_OK, QUALITY_KO)


def enregistrer_resultats(
    db: Session, admin: User, plan: list[ProduitDemo], bilan: Bilan
) -> None:
    """Soumet en un seul lot les contrôles des produits qui n'en ont pas encore."""
    products = ProductRepository(db)
    regles_repo = QualityControlRuleRepository(db)
    paires: list[tuple[str, str]] = []
    for produit in (p for p in plan if p.etape in CONTROLES):
        if _deja_controle(db, produit.serie):
            bilan.deja_present(RUBRIQUE_CONTROLES)
            continue
        actuel = products.find_active_by_serial(produit.serie)
        if actuel is None:
            continue
        ko = produit.etape == NON_CONFORME
        regles = regles_repo.active_for_product_ids(
            actuel.sous_ensemble_id, actuel.product_family_id, actuel.produit,
            reference_id=actuel.reference_id,
        )
        commentaire = (
            "Démo : consommation hors tolérance au test électrique." if ko else "Démo : RAS."
        )
        paires += [
            ("serial[]", produit.serie),
            ("commentaire_qualite[]", commentaire),
            ("quality_step[]", "1"),
        ]
        for regle in regles:
            echec = ko and regle.get("label") == TEST_ELECTRIQUE
            valeur = QUALITY_KO if echec else QUALITY_OK
            paires.append((f"quality_check_{produit.serie}_{regle['id']}", valeur))
        if ko and not any(r.get("label") == TEST_ELECTRIQUE for r in regles) and regles:
            paires[-1] = (paires[-1][0], QUALITY_KO)
    if not paires:
        return
    resultat = enregistrer_controles_qualite(db, admin, formulaire(paires))
    bilan.cree(RUBRIQUE_CONTROLES, resultat.saved)
    for erreur in resultat.errors:
        bilan.avertir(f"Contrôle qualité : {erreur}")
