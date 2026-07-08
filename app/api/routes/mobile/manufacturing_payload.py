"""Payload de contexte fabrication pour l'API mobile.

Couche presentation de l'API mobile. Ce module isole la construction du payload
``/mobile/manufacturing`` afin que les routes d'ecriture restent lisibles tout en
preservant les cles consommees par l'APK.
"""

from __future__ import annotations

from fastapi import Request
from sqlalchemy.orm import Session

from app.api.routes.mobile_payloads import mobile_base_payload
from app.api.routes.mobile.payload_fields import _specific_fields_by_serial
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    QUALITY_OK,
    STOCK_LOCATION,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductFieldRepository,
    ProductRepository,
    QualityControlRepository,
)

def _manufacturing_payload(
    request: Request,
    user,
    db: Session,
    *,
    serials: list[str] | None = None,
    message: str = "",
    errors: list[str] | None = None,
) -> dict[str, object]:
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    quality = QualityControlRepository(db)
    clean_serials = serials or []

    if clean_serials:
        rows = products.active_by_serials(clean_serials)
        quality_by_serial = quality.find_by_serials([row["serial"] for row in rows])
        pending_rows = [
            row for row in rows
            if (quality_by_serial.get(row["serial"]) or {}).get("resultat") == QUALITY_OK
            and row.get("statut") == MANUFACTURING_SHEET_STATUS
        ]
        ready_stock_rows = [
            row for row in rows
            if (quality_by_serial.get(row["serial"]) or {}).get("resultat") == QUALITY_OK
            and row.get("statut") == FINISHED_MANUFACTURING_STATUS
            and row.get("emplacement") != STOCK_LOCATION
        ]
    else:
        pending_rows = products.manufacturing_sheet_candidates_filtered(limit=80)
        ready_stock_rows = products.ready_for_stock_filtered(limit=80)

    all_rows = pending_rows + ready_stock_rows
    values_by_product = fields.values_for_products([int(row["id"]) for row in all_rows])
    values_by_serial = {
        row["serial"]: {
            str(field_id): value
            for field_id, value in values_by_product.get(int(row["id"]), {}).items()
        }
        for row in all_rows
    }

    # Champs perso SPECIFIQUES au sous-ensemble, par numero de serie (v2.23.4).
    # Additif : l'ancienne APK ignore ces cles ; la nouvelle (cf CANAL Codex) les
    # rend par produit. Les champs globaux restent dans production/logistique_fields.
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "message": message,
            "errors": errors or [],
            "pending_products": pending_rows,
            "ready_stock_products": ready_stock_rows,
            "production_fields": fields.active_fields("production"),
            "logistique_fields": fields.active_fields("logistique"),
            "specific_production_fields_by_serial": _specific_fields_by_serial(
                fields, pending_rows, "production"
            ),
            "specific_logistique_fields_by_serial": _specific_fields_by_serial(
                fields, ready_stock_rows, "logistique"
            ),
            "custom_values": values_by_serial,
            "finished_manufacturing_status": FINISHED_MANUFACTURING_STATUS,
            "stock_status": STOCK_LOCATION,
        }
    )
    return payload
