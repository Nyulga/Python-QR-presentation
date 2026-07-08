"""Enrichissement Réf/Désignation des lignes produit (helper de données).

Couche : application. Ajoute aux lignes produit leur code de référence et leur
désignation (colonnes « Réf » / « Désignation » des tableaux et des instantanés
PDF), résolus en un seul appel groupé via ``ReferenceRepository``.

Historiquement défini dans ``app/web/routes/common.py`` (présentation), déplacé
ici car c'est une enrichissement de données du domaine, pas de la présentation —
et pour rompre un cycle d'import application → présentation.
``common.py`` le ré-exporte pour compatibilité des routes existantes.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.domain.repositories import ReferenceRepository


def attach_reference_labels(db: Session, rows: list[dict[str, Any]]) -> None:
    """Ajoute ``reference_code`` + ``reference_designation`` aux lignes produit (in place).

    Les lignes portent déjà ``reference_id`` (via ``product_dict``) ; on résout le code
    + la désignation en un seul appel groupé, pour les colonnes « Réf » /
    « Désignation » des tableaux Produits et Contrôle qualité (v2.34.0).
    """
    ref_map = ReferenceRepository(db).codes_by_ids([row.get("reference_id") for row in rows])
    for row in rows:
        info = ref_map.get(row.get("reference_id")) or {}
        row["reference_code"] = info.get("code", "")
        row["reference_designation"] = info.get("designation", "")
