"""Endpoints mobiles de contexte logistique, expedition et bundles stock.

Couche presentation de l'API mobile. L'application des champs logistique, leur
validation et l'expedition (transaction) vivent dans ``app/application/logistique/``
(SKILL §10/§15) ; la route se limite au parsing, a la construction de l'instantane
du bon de livraison et a la reponse. Preserve le piege contractuel volontaire :
les erreurs metier de ``/mobile/ship`` restent des reponses HTTP 200 avec
``status=error``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.application.logistique import (
    ajouter_photo_bon_livraison,
    appliquer_et_valider_champs_logistique_mobile,
    finaliser_bon_livraison,
    logistique_displayed_custom_fields,
    logistique_system_fields,
)
from app.api.routes.mobile_payloads import mobile_base_payload
from app.api.routes.request_parsing import request_data
from app.api.routes.mobile.payload_fields import (
    _mobile_logistique_error,
    _mobile_serials,
    _order_number_from_data,
    _specific_fields_by_serial,
)
from app.core.auth import require_api_user
from app.core.database import get_db
from app.core.security import csrf_token, normalize_serial, verify_api_csrf
from app.domain.repositories import (
    BundleRepository,
    CategoryRepository,
    DeliveryNoteRepository,
    ProductFieldRepository,
    ProductRepository,
    ReferenceRepository,
)
from app.domain.shipping_eligibility import preparer_expedition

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
            # Définitions de champs mutualisées avec le canal web (mêmes clés/libellés,
            # menu « client » alimenté par le registre Fiche Client).
            "logistique_fields": logistique_displayed_custom_fields(db),
            "logistique_system_fields": logistique_system_fields(db),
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
    user = require_api_user(request, db, permission="logistique.expedier")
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
    user = require_api_user(request, db, permission="logistique.expedier")

    products = ProductRepository(db)
    bundle_repo = BundleRepository(db)
    loose = _mobile_serials(data.get("serials"))
    selected_bundles = _mobile_serials(data.get("bundle_serials"))
    # LOT H / D-4 : même dépliage re-contrôlé que le canal web
    # (``/logistique/delivery-note/create``) — un seul critère, un seul verdict, un
    # seul code (``app/domain/shipping_eligibility.py``). Le refus emprunte le
    # format d'erreur métier EXISTANT de cette route (HTTP 200 + ``status=error``,
    # piège contractuel volontaire) : aucun format nouveau, donc aucun impact sur
    # l'APK 1.2.1 en production.
    preparation = preparer_expedition(db, loose, selected_bundles)
    if not preparation.ok:
        return _mobile_logistique_error(request, preparation.message())
    serial_bundle = preparation.serial_bundle
    all_serials = preparation.all_serials
    if not all_serials:
        return _mobile_logistique_error(request, "Aucun produit ou bundle selectionne.")
    order_number = _order_number_from_data(data)
    if not order_number:
        return _mobile_logistique_error(request, "Numero de commande obligatoire.")

    # Application + validation des champs logistique (transaction gérée par le cas
    # d'usage : rollback si un champ obligatoire manque).
    validation = appliquer_et_valider_champs_logistique_mobile(db, data, user, all_serials)
    if not validation.ok:
        return _mobile_logistique_error(
            request,
            (
                "Tous les champs logistique sont obligatoires avant d'expedier. "
                f"Champ(s) manquant(s) : {', '.join(validation.missing_labels[:6])} "
                f"pour {', '.join(validation.missing_serials[:10])}."
            ),
        )

    # Instantané des lignes AVANT expédition (réf + désignation + bundle d'origine).
    field_repo = ProductFieldRepository(db)
    note_fields = logistique_displayed_custom_fields(db)
    field_ids = [int(f["id"]) for f in note_fields]
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(all_serials)}
    ref_map = ReferenceRepository(db).codes_by_ids(
        [row.get("reference_id") for row in rows_by_serial.values()]
    )
    # Durcissement C4 (N+1) : une seule requête pour TOUTES les valeurs de champs
    # du lot (au lieu d'un ``values_for_product`` par numéro dans la boucle).
    values_by_product = field_repo.values_for_products(
        [int(row["id"]) for row in rows_by_serial.values() if row.get("id")]
    )
    entries: list[dict[str, object]] = []
    for serial in all_serials:
        row = rows_by_serial.get(serial)
        if not row:
            continue
        ref_info = ref_map.get(row.get("reference_id")) or {}
        values = values_by_product.get(int(row["id"]), {}) if row.get("id") else {}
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

    shipped_bundles = [b for b in selected_bundles if b in set(serial_bundle.values())]
    bundle_counts: dict[str, int] = {}
    for bundle_serial in serial_bundle.values():
        bundle_counts[bundle_serial] = bundle_counts.get(bundle_serial, 0) + 1
    labels_by_bundle = {b["serial"]: b["label"] for b in bundle_repo.stock_bundles(500)}
    bundles_meta = [
        {"serial": b, "label": labels_by_bundle.get(b, ""), "count": bundle_counts.get(b, 0)}
        for b in shipped_bundles
    ]

    # Expédition + création du bon + journal + commit (rollback si le bon échoue),
    # cas d'usage partagé avec le canal web.
    result = finaliser_bon_livraison(
        db, user, all_serials, order_number, note_fields, entries, bundles_meta, shipped_bundles
    )
    if result is None:
        return _mobile_logistique_error(request, "Aucun produit expedie : bon de livraison non cree.")
    note_serial, count = result
    return {
        "status": "ok",
        "shipped": count,
        "delivery_note_serial": note_serial,
        "bundles": shipped_bundles,
        "order_number": order_number,
        "csrf_token": csrf_token(request),
    }


@router.get("/mobile/bundle/list", name="api_mobile_bundle_list")
async def mobile_bundle_list(request: Request, db: Session = Depends(get_db)):
    require_api_user(request, db, permission="logistique.expedier")
    bundles = BundleRepository(db).list_bundles(50)
    return {
        "bundles": [
            {"serial": b["serial"], "label": b["label"], "count": b["item_count"]}
            for b in bundles
        ]
    }


@router.get("/mobile/delivery-note/{serial}/photos", name="api_mobile_delivery_note_photos")
async def mobile_delivery_note_photos(serial: str, request: Request, db: Session = Depends(get_db)):
    """Liste des photos d'emballage d'un bon de livraison (métadonnées, sans binaire).

    Permet à l'app d'afficher combien de photos existent déjà pour ce BL et de
    construire les URL de vignette (``/logistique/delivery-note/photo/{id}``,
    servies par l'intranet — accès authentifié)."""
    require_api_user(request, db, permission="logistique.expedier")
    repo = DeliveryNoteRepository(db)
    note = repo.find_by_serial(normalize_serial(serial))
    if note is None:
        return {"ok": False, "error": "Bon de livraison introuvable.", "photos": []}
    photos = repo.photos_for_note(int(note["id"]))
    return {
        "ok": True,
        "delivery_note": note["serial"],
        "count": len(photos),
        "photos": [
            {
                "id": p["id"],
                "content_type": p["content_type"],
                "uploaded_by": p["uploaded_by"],
                "url": f"/logistique/delivery-note/photo/{p['id']}",
            }
            for p in photos
        ],
    }


@router.post("/mobile/delivery-note/{serial}/photo", name="api_mobile_delivery_note_photo_add")
async def mobile_delivery_note_photo_add(
    serial: str, request: Request, db: Session = Depends(get_db)
):
    """Ajoute UNE photo d'emballage à un bon de livraison (#9).

    Requête **multipart/form-data** : champ fichier ``photo`` (JPEG/PNG/WEBP/HEIC,
    max 8 Mo) + ``csrf_token``. Auth mobile (rôles SCAN). Le BL est identifié par
    son numéro (``serial``, ex. BL000123) dans l'URL. Traçabilité INTERNE : la
    photo n'est jamais publiée sur la base miroir/publique.

    Réponses (HTTP 200) : ``{ok: true, photo_id, count}`` ou ``{ok: false, error}``.
    """
    form = await request.form()
    verify_api_csrf(request, form)
    user = require_api_user(request, db, permission="logistique.expedier")

    note = DeliveryNoteRepository(db).find_by_serial(normalize_serial(serial))
    if note is None:
        return {"ok": False, "error": "Bon de livraison introuvable."}
    upload = form.get("photo")
    if upload is None or not getattr(upload, "filename", ""):
        return {"ok": False, "error": "Aucune photo fournie (champ « photo »)."}
    # Durcissement C2 : lecture bornée EN AMONT (max+1) ; ``add_photo`` rejette
    # proprement au-delà de MAX_PHOTO_BYTES.
    content = await upload.read(DeliveryNoteRepository.MAX_PHOTO_BYTES + 1)
    ok, message, photo_id = ajouter_photo_bon_livraison(
        db,
        user,
        int(note["id"]),
        content,
        getattr(upload, "content_type", "") or "",
        getattr(upload, "filename", "") or "photo.jpg",
    )
    return {
        "ok": ok,
        "message": message,
        "photo_id": photo_id,
        "count": DeliveryNoteRepository(db).count_photos(int(note["id"])),
    }
