"""Aperçu de la fiche publique (configuration des champs exposés au miroir public).

Couche : présentation. Construit un aperçu des lignes de la fiche publique à partir
d'un produit échantillon, sans injecter de HTML ni de champ libre utilisateur.
Utilisé par la page de réglages du miroir public. Extrait de l'ancien ``common.py``
(nom vague, §14).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.dates import format_local_datetime
from app.domain.constants import QUALITY_RESULT_LABELS
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import (
    ProductFieldRepository,
    ProductRepository,
    QualityControlRepository,
)


def _public_preview_value(value: Any, fallback: str = "") -> str:
    if value is None or value == "":
        return fallback
    return format_local_datetime(value)


def _public_sheet_preview_rows(
    db: Session,
    selected_fields: list[str],
    selected_custom_field_ids: list[int],
    product_family_id: int = 0,
) -> list[dict[str, Any]]:
    """Construit un apercu sans injecter de HTML ni de champs libres utilisateur."""

    products = ProductRepository(db)
    field_repo = ProductFieldRepository(db)
    sample_product = None
    first_row = products.active_list(limit=1, product_family_id=product_family_id)
    if first_row:
        sample_product = products.detail_by_serial(str(first_row[0]["serial"]))
    quality = (
        QualityControlRepository(db).find_by_serial(str(sample_product["serial"]))
        if sample_product
        else None
    )
    custom_values = field_repo.values_for_product(int(sample_product["id"])) if sample_product else {}
    quality_progress = ""
    if quality:
        quality_progress = (
            f"{int(quality.get('completed_steps') or 0)} / "
            f"{int(quality.get('total_steps') or 0)} etape(s)"
        )
    fixed_values = {
        "serial": sample_product.get("serial") if sample_product else "",
        "product_family": sample_product.get("product_family") if sample_product else "",
        "sous_ensemble": sample_product.get("produit") if sample_product else "",
        "statut": sample_product.get("statut") if sample_product else "",
        "client": sample_product.get("client") if sample_product else "",
        "date_fab": sample_product.get("date_fab") if sample_product else "",
        "commentaire": sample_product.get("commentaire") if sample_product else "",
        "created_at": sample_product.get("created_at") if sample_product else "",
        "updated_at": sample_product.get("updated_at") if sample_product else "",
        "quality_resultat": QUALITY_RESULT_LABELS.get(str(quality.get("resultat") or ""), "") if quality else "",
        "quality_progress": quality_progress,
        "quality_updated_at": quality.get("updated_at") if quality else "",
    }

    rows: list[dict[str, Any]] = []
    selected_set = set(selected_fields)
    for key, meta in MirrorSyncService.PUBLIC_FIELDS.items():
        rows.append(
            {
                "key": key,
                "label": meta["label"],
                "value": _public_preview_value(fixed_values.get(key), str(meta.get("sample") or "")),
                "source": meta["source"],
                "selected": key in selected_set,
                "sensitive": bool(meta.get("sensitive")),
                "required": bool(meta.get("required")),
            }
        )

    selected_custom_set = {int(value) for value in selected_custom_field_ids}
    for field in field_repo.active_fields():
        field_id = int(field["id"])
        rows.append(
            {
                "key": f"custom_{field_id}",
                "label": field["label"],
                "value": _public_preview_value(
                    custom_values.get(field_id),
                    (field["options"][0] if field.get("options") else "Valeur exemple"),
                ),
                "source": f"product_custom_field_values.field_id={field_id}",
                "selected": field_id in selected_custom_set,
                "sensitive": False,
                "required": False,
            }
        )
    return rows
