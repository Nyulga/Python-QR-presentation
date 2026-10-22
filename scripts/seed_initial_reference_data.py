"""Seed des données de référence — étape EXPLICITE, hors migration (mission prod).

Lancé après la migration du schéma, jamais au démarrage de l'application :

    docker compose run --rm migrate seed-reference-data
    # ou en local : python scripts/seed_initial_reference_data.py

Crée uniquement les données de référence indispensables au fonctionnement :
- familles de produits par défaut ;
- sous-ensembles par défaut + leur rattachement à une famille ;
- une référence (3e niveau catalogue, cf. ``app.domain.models.Reference``) de
  démonstration par sous-ensemble RÉEL, pour qu'une base fraîchement migrée ne
  bloque pas immédiatement la création de produit sur « Aucune référence
  disponible : un administrateur doit d'abord en créer une. » (règle métier
  « référence obligatoire », ``app/web/routes/admin.py`` +
  ``app/api/routes/product.py``).

Garanties :
- **idempotent** par *check-then-insert* (on vérifie l'existence par clé unique
  avant d'insérer) — relancer ne crée pas de doublon ;
- **UTF-8** garanti (source Python UTF-8 + colonnes utf8mb4) → pas de mojibake ;
- **pas d'``INSERT IGNORE``** : une erreur autre qu'un doublon attendu n'est pas
  masquée, elle remonte ;
- ne crée **aucun** produit de test, faux utilisateur, ni donnée SAV de démo ;
- ne modifie jamais une référence déjà existante (pas d'écrasement d'une
  édition faite par un administrateur) — seule une référence absente est créée.
"""

from __future__ import annotations

import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import Category, ProductFamily, Reference

# Données de référence (UTF-8). Famille -> liste de sous-ensembles rattachés.
# Une famille à None pour un sous-ensemble = non rattaché (numéro non affecté).
_FAMILIES: list[str] = ["Muza", "Technopar 4", "Eve", "Article non cree"]
_SOUS_ENSEMBLES: list[tuple[str, str | None]] = [
    ("Numéro de série non affecté", None),
    ("Tête T4", "Technopar 4"),
    ("Rallonge T4", "Technopar 4"),
    ("Embase T4", "Technopar 4"),
    ("Tête Muza", "Muza"),
    ("Caisson Muza", "Muza"),
    ("Muza Touch", "Muza"),
    ("Article non créer", "Article non cree"),
]

# Référence de démonstration par sous-ensemble RÉEL : code (unique dans tout le
# catalogue) + désignation. Volontairement ABSENTS de cette table : « Numéro de
# série non affecté » et « Article non créer », deux sous-ensembles sentinelles
# (cf. app.domain.constants.UNASSIGNED_PRODUCT / is_missing_article_choice) que
# le flux d'affectation exclut explicitement de la règle « référence
# obligatoire » — leur poser une référence n'aurait aucun effet utile et
# polluerait le référentiel affiché aux administrateurs.
_REFERENCES: dict[str, tuple[str, str]] = {
    "Tête T4": ("TPN52", "Tête T4 CCT avec carte HF"),
    "Rallonge T4": ("RAL-T4", "Rallonge Technopar 4"),
    "Embase T4": ("EMB-T4", "Embase Technopar 4"),
    "Tête Muza": ("TET-MUZA", "Tête Muza"),
    "Caisson Muza": ("CAI-MUZA", "Caisson Muza"),
    "Muza Touch": ("TOU-MUZA", "Muza Touch"),
}


def seed_reference_data(session: Session) -> dict[str, int]:
    """Insère les données de référence manquantes. Retourne un résumé chiffré."""
    summary = {
        "families_created": 0,
        "sous_ensembles_created": 0,
        "links_set": 0,
        "references_created": 0,
    }

    family_ids: dict[str, int] = {}
    for name in _FAMILIES:
        family = session.scalar(select(ProductFamily).where(ProductFamily.name == name))
        if family is None:
            family = ProductFamily(name=name)
            session.add(family)
            session.flush()  # obtient l'id sans masquer d'erreur (pas d'INSERT IGNORE)
            summary["families_created"] += 1
        family_ids[name] = family.id

    categories_by_name: dict[str, Category] = {}
    for nom, family_name in _SOUS_ENSEMBLES:
        category = session.scalar(select(Category).where(Category.nom == nom))
        if category is None:
            category = Category(nom=nom)
            session.add(category)
            session.flush()  # obtient l'id : nécessaire aux références liées ci-dessous
            summary["sous_ensembles_created"] += 1
        target_family_id = family_ids.get(family_name) if family_name else None
        if target_family_id is not None and category.family_id != target_family_id:
            category.family_id = target_family_id
            summary["links_set"] += 1
        categories_by_name[nom] = category

    # v1.2.0 : chaque référence article exige sa référence COMMERCIALE — le seed
    # suit le comportement de la migration 0026 (commerciale au même code,
    # réutilisée si déjà présente, politique de publication par défaut incluse).
    from app.domain.repositories.commercial_reference import CommercialReferenceRepository

    commercials = CommercialReferenceRepository(session)
    for nom, (code, designation) in _REFERENCES.items():
        if session.scalar(select(Reference.id).where(Reference.code == code)):
            continue
        category = categories_by_name[nom]
        commercial = commercials.get_or_create(code, designation)
        session.add(
            Reference(
                sous_ensemble_id=category.id,
                family_id=category.family_id,
                code=code,
                designation=designation,
                commercial_reference_id=int(commercial["id"]),
            )
        )
        summary["references_created"] += 1

    session.commit()
    return summary


def main() -> int:
    # Import tardif : permet --help / lint sans config DB chargée.
    from app.core.database import SessionLocal

    session = SessionLocal()
    try:
        summary = seed_reference_data(session)
    except Exception as error:  # noqa: BLE001 — message lisible côté opérateur
        session.rollback()
        print(
            f"Échec du seed de référence : {error.__class__.__name__}: {error}",
            file=sys.stderr,
        )
        return 1
    finally:
        session.close()

    print(
        "Seed de référence OK — "
        f"familles créées: {summary['families_created']}, "
        f"sous-ensembles créés: {summary['sous_ensembles_created']}, "
        f"rattachements posés: {summary['links_set']}, "
        f"références créées: {summary['references_created']}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
