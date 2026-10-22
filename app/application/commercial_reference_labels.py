"""Enrichissement Réf/Désignation COMMERCIALES des lignes produit (v1.2.0).

Couche : application. Pendant « surfaces publiques » de
``app/application/reference_labels.py`` (qui reste ARTICLE : il nourrit les
tableaux internes Produits/QC et la liste logistique). Ici, les colonnes
``reference_code``/``reference_designation`` reçoivent l'identité de la
référence COMMERCIALE liée à l'article de chaque ligne (produit → article →
commerciale) — consommé par les DOCUMENTS logistique (packing list + bon de
livraison, instantanés pris à ``app/web/routes/logistique.py``), qui sont des
surfaces publiques (décision PO 2026-10-21).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import CommercialReferenceRepository


def attach_commercial_reference_labels(db: Session, rows: list[dict[str, Any]]) -> None:
    """Pose ``reference_code`` + ``reference_designation`` COMMERCIAUX (in place).

    Les lignes portent ``reference_id`` (article) ; la commerciale liée est
    résolue en UN appel groupé. Ligne sans référence (ou lien non résolu) →
    colonnes vides, comme le helper article.
    """
    ref_map = CommercialReferenceRepository(db).codes_by_article_reference_ids(
        [row.get("reference_id") for row in rows]
    )
    for row in rows:
        info = ref_map.get(row.get("reference_id")) or {}
        row["reference_code"] = info.get("code", "")
        row["reference_designation"] = info.get("designation", "")
