"""Endpoints mobiles de contexte logistique, expedition et bundles stock.

Couche presentation de l'API mobile. Preserve le piege contractuel volontaire :
les erreurs metier de ``/mobile/ship`` restent des reponses HTTP 200 avec
``status=error``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.routes.mobile_payloads import mobile_base_payload, require_mobile_role
from app.api.routes.request_parsing import request_data
from app.api.routes.mobile.payload_fields import (
    _apply_mobile_logistique_fields,
    _logistique_displayed_custom_fields,
    _logistique_system_fields,
    _missing_all_logistique_fields,
    _mobile_logistique_error,
    _mobile_serials,
    _order_number_from_data,
    _specific_fields_by_serial,
)
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import csrf_token, verify_api_csrf
from app.domain.constants import SCAN_ROLES
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    ClientRepository,
    DeliveryNoteRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    ReferenceRepository,
)

router = APIRouter()

def _logistique_context_payload(
    request: Request,
    user,
    db: Session,
    serials: list[str],
) -> dict[str, object]:
    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    rows = products.active_by_serials(serials) if serials else []
    values_by_product = fields.values_for_products([int(row["id"]) for row in rows])
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "products": rows,
            # Bundles expédiables (v2.53.0) : sélecteur du bon de livraison mobile.
            "stock_bundles": BundleRepository(db).stock_bundles(),
            "logistique_fields": _logistique_displayed_custom_fields(db),
            "logistique_system_fields": _logistique_system_fields(
                AppSettingRepository(db), ClientRepository(db).names()
            ),
            # LOT champs spécifiques par lot : expose aussi les spécifiques d'étape
            # logistique pour que l'APK les affiche (le save les enregistre déjà).
            "specific_logistique_fields_by_serial": _specific_fields_by_serial(
                fields, rows, "logistique"
            ),
            "custom_values": {
                row["serial"]: {
                    str(field_id): value
                    for field_id, value in values_by_product.get(int(row["id"]), {}).items()
                }
                for row in rows
            },
        }
    )
    return payload


@router.get("/mobile/logistique/context", name="api_mobile_logistique_context")
async def mobile_logistique_context(request: Request, sns: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return _logistique_context_payload(request, user, db, _mobile_serials(sns))


@router.post("/mobile/ship", name="api_mobile_ship")
async def mobile_ship(request: Request, db: Session = Depends(get_db)):
    """Expédie des produits et/ou des bundles via un **bon de livraison** (v2.53.0).

    Parité mobile de ``/logistique/delivery-note/create``. Corps JSON :
    ``serials`` (produits libres), ``bundle_serials`` (bundles entiers → dépliés
    en leurs produits expédiables), ``order_number`` (obligatoire) + champs
    logistique (``system_fields`` / ``custom_fields`` par lot ou ``items``).
    Tous les produits sont expédiés et un bon de livraison (BL…) est créé.
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)

    products = ProductRepository(db)
    bundle_repo = BundleRepository(db)
    loose = _mobile_serials(data.get("serials"))
    selected_bundles = _mobile_serials(data.get("bundle_serials"))
    serial_bundle: dict[str, str] = {}
    for bundle_serial in selected_bundles:
        for serial in bundle_repo.product_serials(bundle_serial):
            serial_bundle.setdefault(serial, bundle_serial)
    all_serials = list(dict.fromkeys(loose + list(serial_bundle.keys())))
    if not all_serials:
        return _mobile_logistique_error(request, "Aucun produit ou bundle selectionne.")
    order_number = _order_number_from_data(data)
    if not order_number:
        return _mobile_logistique_error(request, "Numero de commande obligatoire.")

    _apply_mobile_logistique_fields(data, all_serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, all_serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for values in missing.values() for label in values})
        return _mobile_logistique_error(
            request,
            (
                "Tous les champs logistique sont obligatoires avant d'expedier. "
                f"Champ(s) manquant(s) : {', '.join(labels[:6])} "
                f"pour {', '.join(list(missing.keys())[:10])}."
            ),
        )

    # Instantané des lignes AVANT expédition (réf + désignation + bundle d'origine).
    field_repo = ProductFieldRepository(db)
    note_fields = _logistique_displayed_custom_fields(db)
    field_ids = [int(f["id"]) for f in note_fields]
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(all_serials)}
    ref_map = ReferenceRepository(db).codes_by_ids(
        [row.get("reference_id") for row in rows_by_serial.values()]
    )
    entries: list[dict[str, object]] = []
    for serial in all_serials:
        row = rows_by_serial.get(serial)
        if not row:
            continue
        ref_info = ref_map.get(row.get("reference_id")) or {}
        values = field_repo.values_for_product(int(row["id"])) if row.get("id") else {}
        entries.append(
            {
                "serial": serial,
                "product_family": row.get("product_family") or "",
                "sous_ensemble": row.get("produit") or "",
                "reference_code": ref_info.get("code", ""),
                "reference_designation": ref_info.get("designation", ""),
                "bundle_serial": serial_bundle.get(serial, ""),
                "values": {str(fid): str(values.get(fid, "") or "") for fid in field_ids},
            }
        )

    count = products.ship(all_serials, user)

    shipped_bundles = [b for b in selected_bundles if b in set(serial_bundle.values())]
    bundle_counts: dict[str, int] = {}
    for bundle_serial in serial_bundle.values():
        bundle_counts[bundle_serial] = bundle_counts.get(bundle_serial, 0) + 1
    labels_by_bundle = {b["serial"]: b["label"] for b in bundle_repo.stock_bundles(500)}
    bundles_meta = [
        {"serial": b, "label": labels_by_bundle.get(b, ""), "count": bundle_counts.get(b, 0)}
        for b in shipped_bundles
    ]

    note = DeliveryNoteRepository(db).create_from_entries(
        fields=[{"id": int(f["id"]), "label": str(f.get("label") or "")} for f in note_fields],
        entries=entries,
        bundles=bundles_meta,
        user=user,
        order_number=order_number,
    )
    if note is None:
        db.rollback()
        return _mobile_logistique_error(request, "Aucun produit expedie : bon de livraison non cree.")
    ProductLogger(db).log(
        user,
        note.serial,
        "delivery_note_created",
        None,
        {
            "products": all_serials,
            "count": count,
            "bundles": shipped_bundles,
            "order_number": order_number,
        },
    )
    db.commit()
    return {
        "status": "ok",
        "shipped": count,
        "delivery_note_serial": note.serial,
        "bundles": shipped_bundles,
        "order_number": order_number,
        "csrf_token": csrf_token(request),
    }


@router.get("/mobile/bundle/list", name="api_mobile_bundle_list")
async def mobile_bundle_list(request: Request, db: Session = Depends(get_db)):
    require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    bundles = BundleRepository(db).list_bundles(50)
    return {
        "bundles": [
            {"serial": b["serial"], "label": b["label"], "count": b["item_count"]}
            for b in bundles
        ]
    }
