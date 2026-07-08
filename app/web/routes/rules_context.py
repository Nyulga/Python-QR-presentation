"""Contexte de famille partagé par les 4 pages « Règles » (référentiel, QC…).

Couche : présentation. Sélectionne la famille active et prépare les sous-ensembles
(et, en option, les références) pour le rendu des pages Règles. Extrait de l'ancien
``common.py`` (nom vague, §14).
"""

from __future__ import annotations

from app.domain.constants import is_missing_article_choice
from app.domain.repositories import CategoryRepository, ReferenceRepository
from app.web.routes.routing import filter_int


def resolve_rules_family_context(
    categories_repo: CategoryRepository,
    raw_family_id: object,
    references_repo: ReferenceRepository | None = None,
) -> dict:
    """Contexte de famille partagé par les 4 pages Règles.

    Sélectionne la première famille si l'ID est absent ou invalide. Si
    ``references_repo`` est fourni, ajoute ``references_by_category`` (les
    références de chaque sous-ensemble, archivées comprises) pour le référentiel.
    """
    families = categories_repo.family_rows()
    fid = filter_int(raw_family_id)
    family_ids = {int(f["id"]) for f in families}
    if fid not in family_ids:
        # Défaut : 1re vraie famille, en évitant le placeholder « Article non créé ».
        default = next(
            (f for f in families if not is_missing_article_choice(f["name"])),
            families[0] if families else None,
        )
        fid = int(default["id"]) if default else 0
    selected = next((f for f in families if int(f["id"]) == fid), None)
    subsets_by_family: dict[int, list] = {}
    for cat in categories_repo.category_payload():
        if cat.get("family_id"):
            fam_id = int(cat["family_id"])
            subsets_by_family.setdefault(fam_id, []).append(cat)
    references_by_category = (
        references_repo.by_category_map(include_inactive=True) if references_repo else {}
    )
    return {
        "rules_families": families,
        "rules_selected_family_id": fid,
        "rules_selected_family": selected,
        "rules_subsets_by_family": subsets_by_family,
        "references_by_category": references_by_category,
    }
