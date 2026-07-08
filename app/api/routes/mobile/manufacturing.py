"""Endpoints mobiles de fin de fabrication, stock et bundle atelier.

Couche presentation de l'API mobile. Le module conserve les validations, effets
de bord base de donnees, messages et succes partiels historiques des routes
``/mobile/manufacturing*``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.routes.mobile_payloads import require_mobile_role
from app.api.routes.request_parsing import request_data
from app.api.routes.mobile.manufacturing_payload import _manufacturing_payload
from app.api.routes.mobile.payload_fields import _custom_values_from_item, _mobile_serials
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import ApiError, normalize_serial, verify_api_csrf
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    SCAN_ROLES,
    STOCK_LOCATION,
)
from app.domain.repositories import (
    BundleRepository,
    ManufacturingSheetRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    ReferenceRepository,
    product_dict,
)

router = APIRouter()

@router.get("/mobile/manufacturing", name="api_mobile_manufacturing")
async def mobile_manufacturing(request: Request, sns: str = "", db: Session = Depends(get_db)):
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=_mobile_serials(sns),
    )


@router.post("/mobile/manufacturing/save", name="api_mobile_manufacturing_save")
async def mobile_manufacturing_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de fiches fin fabrication manquante.")

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    production_fields = fields.active_fields("production")
    saved = 0
    errors: list[str] = []
    serials: list[str] = []
    validated: list[tuple[str, str, str]] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        date_fab = str(item.get("date_fab") or "").strip()[:50]
        ordre_fabrication = str(item.get("ordre_fabrication") or "").strip()[:150]
        if not date_fab or not ordre_fabrication:
            errors.append(f"{serial} : date fabrication et ordre fabrication obligatoires.")
            continue

        old_product = products.find_active_by_serial(serial)
        if old_product is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        old_snapshot = product_dict(old_product)
        # v2.2.0 : meme blocage que la web app — un champ obligatoire (etape
        # "fin de fabrication") vide empeche la validation de la fiche.
        # v2.23.4 : on collecte AUSSI les champs spécifiques au sous-ensemble (en
        # plus des globaux) pour qu'ils soient enregistrés ET satisfassent le
        # blocage ci-dessous (sinon un champ spécifique obligatoire = deadlock).
        # v2.33.0 : deux niveaux → + champs propres à la référence du produit.
        product_production_fields = production_fields + fields.active_specific_fields(
            old_product.sous_ensemble_id, "production", reference_id=old_product.reference_id
        )
        custom_values = _custom_values_from_item(item, product_production_fields)
        # v2.19.0 : champs spécifiques (production) du sous-ensemble aussi exigés.
        missing = fields.missing_required_labels(
            "production",
            custom_values,
            fields.values_for_product(old_product.id),
            category_id=old_product.sous_ensemble_id,
            reference_id=old_product.reference_id,
        )
        if missing:
            errors.append(f"{serial} : champ(s) obligatoire(s) a remplir : {', '.join(missing)}.")
            continue
        changed = products.finalize_manufacturing_sheet(serial, date_fab, ordre_fabrication, user)
        if not changed:
            errors.append(f"{serial} : fiche refusee, controle qualite OK obligatoire.")
            continue

        db.flush()
        product = products.find_active_by_serial(serial)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user)
            if product and custom_values
            else ({}, {}, False)
        )
        logger.log(
            user,
            serial,
            "manufacturing_sheet_completed",
            old_snapshot,
            products.find_active_by_serial(serial),
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        validated.append((serial, date_fab, ordre_fabrication))
        saved += 1

    # v2.6.0 : parite avec la web app — la validation cree aussi la fiche de fin
    # de fabrication persistee (snapshot du lot reellement valide).
    sheet_serial = ""
    if validated:
        enriched = {
            row["serial"]: row
            for row in products.active_by_serials([serial for serial, _, _ in validated])
        }
        # Réf + Désignation (colonnes obligatoires du PDF, parité web) : résolution
        # groupée code + désignation à partir du reference_id des lignes.
        ref_map = ReferenceRepository(db).codes_by_ids(
            [row.get("reference_id") for row in enriched.values()]
        )
        field_ids = [int(field["id"]) for field in production_fields]
        entries: list[dict] = []
        for serial, item_date_fab, item_ordre in validated:
            row = enriched.get(serial)
            if not row:
                continue
            final_values = fields.values_for_product(int(row["id"]))
            ref_info = ref_map.get(row.get("reference_id")) or {}
            entries.append(
                {
                    "serial": serial,
                    "product_family": row.get("product_family") or "",
                    "sous_ensemble": row.get("produit") or "",
                    "reference_code": ref_info.get("code", ""),
                    "reference_designation": ref_info.get("designation", ""),
                    "date_fab": item_date_fab,
                    "ordre_fabrication": item_ordre,
                    "values": {str(fid): str(final_values.get(fid, "") or "") for fid in field_ids},
                }
            )
        if entries:
            sheet = ManufacturingSheetRepository(db).create_from_entries(
                fields=production_fields, entries=entries, user=user
            )
            if sheet is not None:
                sheet_serial = sheet.serial
                logger.log(
                    user, sheet_serial, "manufacturing_sheet_created", None, {"count": len(entries)}
                )

    db.commit()
    message = f"{saved} fiche(s) fin de fabrication validee(s)."
    if sheet_serial:
        message += f" Fiche {sheet_serial} creee."
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=list(dict.fromkeys(serials)),
        message=message,
        errors=errors,
    )


@router.post("/mobile/manufacturing/stock", name="api_mobile_manufacturing_stock")
async def mobile_manufacturing_stock(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de produits a mettre en stock manquante.")

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue

        custom_values = _custom_values_from_item(item, logistique_fields)
        # NB v2.2.0 : voir web manufacturing_stock_save — les champs obligatoires
        # "logistique" sont exiges a l'expedition/au bundle, pas a l'entree en stock.
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    count = products.set_emplacement(accepted, STOCK_LOCATION, user) if accepted else 0
    if count:
        logger.log(user, "*", "stock_entry", None, {"serials": accepted, "count": count})
    db.commit()
    message = f"{count} produit(s) mis en stock."
    return _manufacturing_payload(
        request,
        user,
        db,
        serials=list(dict.fromkeys(serials)),
        message=message,
        errors=errors,
    )


@router.post("/mobile/manufacturing/bundle", name="api_mobile_manufacturing_bundle")
async def mobile_manufacturing_bundle(request: Request, db: Session = Depends(get_db)):
    """Regroupe des produits validés en bundle **et** les met en stock (v2.53.0).

    Parité mobile de la Fin de fabrication web (``/fin-fabrication/bundle``) :
    mêmes pré-requis que l'entrée en stock (statut « Produit fabriqué » + date/ordre
    fab), plus un ``label`` libre. **N'expédie pas** : les produits partent en stock,
    groupés. L'expédition se fait ensuite via un bon de livraison (``/mobile/ship``).
    """
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_mobile_role(require_api_user(request, db), SCAN_ROLES)
    items = data.get("items")
    if not isinstance(items, list):
        raise ApiError(400, "Liste de produits a regrouper manquante.")
    label = str(data.get("label") or "").strip()[:150]

    products = ProductRepository(db)
    fields = ProductFieldRepository(db)
    logger = ProductLogger(db)
    logistique_fields = fields.active_fields("logistique")
    serials: list[str] = []
    accepted: list[str] = []
    errors: list[str] = []

    for item in items:
        if not isinstance(item, dict):
            continue
        serial = normalize_serial(item.get("serial", ""))
        if not serial:
            continue
        serials.append(serial)
        product = products.find_active_by_serial(serial)
        row = product_dict(product) if product else None
        if product is None or row is None:
            errors.append(f"{serial} : produit introuvable.")
            continue
        if row.get("statut") != FINISHED_MANUFACTURING_STATUS:
            errors.append(f"{serial} : statut fin de fabrication requis.")
            continue
        if not row.get("date_fab") or not row.get("ordre_fabrication"):
            errors.append(f"{serial} : fiche fin fabrication incomplete.")
            continue
        custom_values = _custom_values_from_item(item, logistique_fields)
        custom_old, custom_new, custom_changed = (
            fields.save_values(product.id, custom_values, user) if custom_values else ({}, {}, False)
        )
        if custom_changed:
            logger.log(user, serial, "custom_fields_updated", custom_old, custom_new)
        accepted.append(serial)

    if not accepted:
        return _manufacturing_payload(
            request, user, db,
            serials=list(dict.fromkeys(serials)),
            message="Aucun produit valide pour le bundle.",
            errors=errors,
        )

    bundle = BundleRepository(db).create_bundle(accepted, label, user)
    if bundle is None:
        db.rollback()
        raise ApiError(400, "Creation du bundle impossible.")
    # Bundle en fin de fab : GROUPE + met en STOCK, sans expédier.
    count = products.set_emplacement(accepted, STOCK_LOCATION, user)
    logger.log(
        user, bundle.serial, "bundle_created", None,
        {"products": accepted, "count": len(accepted), "label": label, "stocked": count},
    )
    db.commit()
    payload = _manufacturing_payload(
        request, user, db,
        serials=list(dict.fromkeys(serials)),
        message=f"Bundle {bundle.serial} cree — {count} produit(s) en stock.",
        errors=errors,
    )
    payload["bundle_serial"] = bundle.serial
    return payload
