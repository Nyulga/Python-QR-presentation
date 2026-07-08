"""Résolution du sous-ensemble (catégorie) sélectionné dans un formulaire.

Couche : présentation. Traduit la valeur brute d'un select « sous-ensemble » (id
existant, création d'un nouvel article, ou libellé) en (libellé, id). Extrait de
l'ancien ``common.py`` (nom vague, §14).
"""

from __future__ import annotations

from app.domain.repositories import CategoryRepository
from app.domain.services import ProductCatalogService


def _selected_category(
    categories_repo: CategoryRepository,
    raw_value: object,
    new_value: str = "",
    family_id: int | None = None,
) -> tuple[str, int | None]:
    """Retourne le libelle affiche et l'id du sous-ensemble selectionne."""

    clean_value = str(raw_value or "").strip()
    clean_new = str(new_value or "").strip()
    if clean_value == "Creer un nouvel article" and not clean_new:
        return "", None
    if clean_value == "Creer un nouvel article" and clean_new:
        categories_repo.add(clean_new, family_id)
        category = categories_repo.category_by_name(clean_new)
        return clean_new, int(category["id"]) if category else None
    category_id = ProductCatalogService._to_int(clean_value)
    category = categories_repo.resolve_category(category_id, clean_value)
    if category:
        return str(category["nom"]), int(category["id"])
    return clean_value, None
