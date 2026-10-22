"""Cas d'usage : import catalogue — création de références depuis un fichier (Lot 4A).

Couche : application. Un fichier CSV/XLSX (déjà transformé en lignes génériques
par ``GenericCsvParser``/``ExcelParser``, couche domaine) crée les références
manquantes dans les sous-ensembles concernés du référentiel. Réutilise
``ReferenceRepository`` (mêmes règles d'unicité que le référentiel — aucune
duplication) : ne crée JAMAIS de famille ni de sous-ensemble, n'écrase jamais
une désignation existante.

Porte la transaction (SKILL §10/§15) : un ``commit`` unique si au moins une
référence a été créée, sinon ``rollback`` (aucune écriture à valider).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.models import User
from app.domain.repositories import (
    CategoryRepository,
    CommercialReferenceRepository,
    ProductLogger,
    ReferenceRepository,
)

# Alias d'entêtes reconnues (déjà normalisées par le parseur : minuscules,
# espaces/tirets/points -> "_"). Compléments FR/EN raisonnables ; l'import ne
# doit pas être trop permissif au point de mal interpréter une colonne.
_ALIASES: dict[str, tuple[str, ...]] = {
    "sous_ensemble": ("sous_ensemble", "sous_ensembles", "categorie", "category", "subassembly"),
    "reference": ("reference", "référence", "ref", "code"),
    "designation": ("designation", "désignation", "libelle", "libellé", "description"),
    # v1.2.0 : colonnes OPTIONNELLES du lien commercial. Absentes ou vides →
    # auto-création d'une commerciale au même code (comportement migration).
    "reference_commerciale": (
        "reference_commerciale",
        "référence_commerciale",
        "ref_commerciale",
        "commercial_reference",
    ),
    "designation_commerciale": (
        "designation_commerciale",
        "désignation_commerciale",
        "commercial_designation",
    ),
}


def _first(row: dict[str, str], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = str(row.get(key, "") or "").strip()
        if value:
            return value
    return ""


def importer_references_catalogue(
    db: Session, user: User, rows: list[dict[str, str]]
) -> dict[str, Any]:
    """Traite les lignes d'un import catalogue : créées / déjà présentes / rejetées.

    Chaque ligne doit porter une colonne « sous_ensemble » (le sous-ensemble DOIT
    déjà exister au référentiel — jamais créé ici) et une colonne « reference »
    (le code). La « designation » est facultative. Une référence déjà présente au
    catalogue n'est PAS modifiée (sa désignation existante est conservée) ; un
    code en double dans le fichier lui-même est rejeté après sa première
    occurrence.

    v1.2.0 : colonnes OPTIONNELLES « reference_commerciale » /
    « designation_commerciale ». Présentes → la commerciale est retrouvée (par
    code, jamais modifiée) ou créée, puis liée à l'article. Absentes ou vides →
    auto-création d'une commerciale au même code que l'article (comportement du
    seed de la migration 0026, porté par ``ReferenceRepository.add``).
    """
    categories = CategoryRepository(db)
    references = ReferenceRepository(db)
    commercials = CommercialReferenceRepository(db)
    logger = ProductLogger(db)

    # Résolution nom -> sous-ensemble (le nom de sous-ensemble est unique au
    # catalogue, cf. contrainte UNIQUE de la table) : une seule requête groupée.
    by_name = {str(row["nom"]).strip().casefold(): row for row in categories.all_rows()}

    created: list[dict[str, Any]] = []
    already_present: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    seen_codes: set[str] = set()

    for line_no, row in enumerate(rows, start=2):  # ligne 1 = entête du fichier
        sous_ensemble = _first(row, _ALIASES["sous_ensemble"])
        code = _first(row, _ALIASES["reference"])
        designation = _first(row, _ALIASES["designation"])

        if not code:
            rejected.append({"line": line_no, "code": "", "reason": "Code de référence manquant."})
            continue
        if not sous_ensemble:
            rejected.append({"line": line_no, "code": code, "reason": "Sous-ensemble manquant."})
            continue
        category = by_name.get(sous_ensemble.casefold())
        if category is None:
            rejected.append(
                {
                    "line": line_no,
                    "code": code,
                    "reason": f"Sous-ensemble « {sous_ensemble} » introuvable au référentiel.",
                }
            )
            continue

        code_key = code.casefold()
        if code_key in seen_codes:
            rejected.append({"line": line_no, "code": code, "reason": "Doublon dans le fichier."})
            continue
        seen_codes.add(code_key)

        if references.by_code(code) is not None:
            already_present.append({"line": line_no, "code": code, "sous_ensemble": category["nom"]})
            continue

        # Lien commercial : colonne présente → retrouver/créer la commerciale au
        # code demandé ; absente/vide → None, ``references.add`` auto-crée au
        # même code que l'article.
        commercial_code = _first(row, _ALIASES["reference_commerciale"])
        commercial_id: int | None = None
        if commercial_code:
            commercial = commercials.get_or_create(
                commercial_code, _first(row, _ALIASES["designation_commerciale"])
            )
            if commercial is None:
                rejected.append(
                    {
                        "line": line_no,
                        "code": code,
                        "reason": f"Référence commerciale « {commercial_code} » invalide.",
                    }
                )
                continue
            commercial_id = int(commercial["id"])

        created_ref = references.add(
            int(category["id"]),
            code,
            designation,
            category.get("family_id"),
            commercial_reference_id=commercial_id,
        )
        if created_ref is None:
            # Filet de sécurité (entrée invalide détectée tardivement par le repo).
            rejected.append({"line": line_no, "code": code, "reason": "Création refusée."})
            continue
        created.append(
            {
                "line": line_no,
                "code": code,
                "designation": designation,
                "sous_ensemble": category["nom"],
            }
        )

    summary = {"created": created, "already_present": already_present, "rejected": rejected}
    if created:
        logger.log(
            user,
            "*",
            "catalog_import_references",
            None,
            {
                "created": len(created),
                "already_present": len(already_present),
                "rejected": len(rejected),
            },
        )
        db.commit()
    else:
        db.rollback()
    return summary
