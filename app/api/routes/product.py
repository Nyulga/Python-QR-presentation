"""API JSON : produits, scan QR et import CSV."""

from __future__ import annotations


from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import current_user, require_api_user, user_has_permission
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import RateLimiter
from app.core.security import (
    ApiError,
    csrf_token,
    is_valid_serial,
    normalize_serial,
    verify_api_csrf,
)
from app.domain.constants import (
    FINISHED_MANUFACTURING_STATUS,
    MANUFACTURING_SHEET_STATUS,
    NON_CONFORMING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    QUALITY_RESULT_LABELS,
    STOCK_LOCATION,
    UNASSIGNED_PRODUCT,
    UNASSIGNED_STATUS,
    is_missing_article_choice,
)
from app.domain.product_save import (
    ProductSaveCommand,
    ProductSaveService,
    ProductStockTransitionError,
)
from app.domain.repositories import (
    CategoryRepository,
    ProductAlertRepository,
    ProductFieldRepository,
    ProductLogger,
    ProductRepository,
    QualityControlRepository,
    QualityControlRuleRepository,
    ReferenceRepository,
    product_dict,
)
from app.domain.quality_details import quality_overwrite_reason
from app.domain.services import ProductImportService, scan_status_payload
from app.domain.services.mobile_cursor import decode_products_cursor, encode_products_cursor

from app.application.product import (
    enregistrer_produit,
    enregistrer_scans_mobiles,
    importer_produits,
    mettre_produit_corbeille,
    signaler_article_manquant,
)
from app.api.routes.mobile_payloads import (
    _selected_category,
    mobile_base_payload,
    mobile_product_payload,
)
from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

product_limiter = RateLimiter(
    settings.public_api_attempts_per_window,
    settings.public_api_window_seconds,
)


@router.get("/product", name="api_product")
async def api_product(request: Request, sn: str = "", db: Session = Depends(get_db)):
    # Auth (audit A10) : l'acces anonyme n'est possible QUE si le login est desactive
    # (require_authentication=false) ET le QR public active (public_qr_enabled=true).
    # Dans ce mode vitrine, la reponse n'expose que serial/produit/statut/date_fab,
    # derriere le rate limit + la liste blanche reseau. Defaut sur : login requis.
    if (settings.require_authentication or not settings.public_qr_enabled) and not current_user(request, db):
        raise ApiError(401, "Connexion requise.")

    client_ip = request.client.host if request.client else "unknown"
    if not product_limiter.allow(f"api-product:{client_ip}"):
        raise ApiError(429, "Trop de requetes.")

    serial = normalize_serial(sn)
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Aucun numero de serie fourni.")

    product = ProductRepository(db).find_active_by_serial(serial)
    if not product:
        return {"not_found": True, "serial": serial}

    payload = product_dict(product) or {}
    return {
        "serial": payload["serial"],
        "produit": payload["produit"],
        "statut": payload["statut"],
        "date_fab": payload["date_fab"],
    }


@router.get("/admin-scan", name="api_admin_scan")
async def api_admin_scan(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_api_user(request, db, permission="scan.utiliser")
    serial = normalize_serial(sn)
    if not serial:
        raise ApiError(400, "Aucun numero.")
    product = ProductRepository(db).find_any_by_serial(serial)
    return scan_status_payload(product, serial, user)


@router.get("/mobile/scan/check", name="api_mobile_scan_check")
async def mobile_scan_check(request: Request, sn: str = "", db: Session = Depends(get_db)):
    user = require_api_user(request, db, permission="scan.utiliser")
    serial = normalize_serial(sn)
    if not serial:
        raise ApiError(400, "Aucun numero.")
    product = ProductRepository(db).find_any_by_serial(serial)
    payload = scan_status_payload(
        product,
        serial,
        user,
        can_create_rma=user_has_permission(request, db, user, "rma.create"),
        can_edit_rma=user_has_permission(request, db, user, "rma.edit"),
    )
    quality = QualityControlRepository(db).find_by_serial(serial)
    payload["quality_control"] = quality
    payload["quality_labels"] = QUALITY_RESULT_LABELS
    # Référence au niveau racine (contrat mobile C15) : toujours présents, null / ""
    # tant que le n° n'est pas affecté. code/designation résolus depuis la référence.
    reference = (
        ReferenceRepository(db).by_id(product.reference_id)
        if product and product.reference_id
        else None
    )
    payload["reference_id"] = product.reference_id if product else None
    payload["reference_code"] = (reference or {}).get("code", "")
    payload["reference_designation"] = (reference or {}).get("designation", "")
    payload["needs_product_type"] = bool(
        product and product.deleted_at is None and product.produit == UNASSIGNED_PRODUCT
    )
    # v2.30.0 : avertir (sans bloquer) l'opérateur qui rescanne en production un
    # produit dont le contrôle qualité / la fabrication sont déjà renseignés — un
    # nouveau contrôle écraserait alors des données validées. La règle est calculée
    # serveur (source unique) ; l'APK affiche un dialogue de confirmation si le
    # drapeau est vrai. Cf. quality_overwrite_reason().
    active_product = product if product and product.deleted_at is None else None
    warn_reason = quality_overwrite_reason(
        active_product.statut if active_product else "",
        quality,
        active_product.emplacement if active_product else "",
    )
    payload["warn_quality_overwrite"] = bool(warn_reason)
    payload["warn_quality_reason"] = warn_reason
    if product and product.deleted_at is None and product.produit != UNASSIGNED_PRODUCT:
        rules = QualityControlRuleRepository(db).active_for_product_ids(
            product.sous_ensemble_id,
            product.product_family_id,
            product.produit,
            reference_id=product.reference_id,
        )
        plan = QualityControlRuleRepository.quality_plan(rules, quality)
        payload["quality_rules"] = plan["current_rules"]
        payload["quality_steps"] = plan["steps"]
        payload["manufacturing_sheet_status"] = MANUFACTURING_SHEET_STATUS
        payload["quality_step"] = {
            "current": plan["current_step"],
            "name": plan["current_step_name"],
            "completed": plan["completed_steps"],
            "total": plan["total_steps"],
        }
        payload["needs_quality_control"] = bool(not plan["all_ok"] and not plan["has_failed"])
        needs_stock_location = product.emplacement != STOCK_LOCATION
        payload["needs_manufacturing_sheet"] = bool(
            plan["all_ok"]
            and product.statut == MANUFACTURING_SHEET_STATUS
        )
        payload["ready_for_stock"] = bool(
            plan["all_ok"]
            and product.statut == FINISHED_MANUFACTURING_STATUS
            and needs_stock_location
        )
        payload["non_conforming"] = bool(plan["has_failed"] or product.statut == NON_CONFORMING_STATUS)
        if payload["non_conforming"]:
            payload["next_action"] = "non_conforming"
        elif payload["needs_manufacturing_sheet"]:
            payload["next_action"] = "manufacturing_sheet"
        elif payload["ready_for_stock"]:
            payload["next_action"] = "move_to_stock"
        elif payload["needs_quality_control"]:
            payload["next_action"] = "quality_control"
        else:
            payload["next_action"] = "view_product"
    return payload


@router.post("/mobile/scan/save", name="api_mobile_scan_save")
async def mobile_scan_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="scan.utiliser")
    items = data.get("items")
    if not isinstance(items, list):
        items = [data]

    service = ProductImportService(
        ProductRepository(db),
        CategoryRepository(db),
        ProductLogger(db),
        ProductAlertRepository(db),
        can_create_products=user_has_permission(request, db, user, "produits.creer"),
    )
    saved, results = enregistrer_scans_mobiles(db, service, items, user)
    return {"saved": saved, "results": results, "csrf_token": csrf_token(request)}


@router.post("/mobile/csv/import", name="api_mobile_csv_import")
async def mobile_csv_import(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="scan.utiliser")
    csv_text = str(data.get("csv", ""))
    if not csv_text.strip():
        raise ApiError(400, "CSV vide.")

    service = ProductImportService(
        ProductRepository(db),
        CategoryRepository(db),
        ProductLogger(db),
        ProductAlertRepository(db),
        can_create_products=user_has_permission(request, db, user, "produits.creer"),
    )
    items = service.parse_csv(csv_text)
    if not items:
        raise ApiError(400, "Aucune ligne CSV exploitable.")

    summary = importer_produits(db, service, items, user)
    summary["csrf_token"] = csrf_token(request)
    return summary


@router.post("/mobile/product/save", name="api_mobile_product_save")
async def mobile_product_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="scan.utiliser")

    products = ProductRepository(db)
    categories = CategoryRepository(db)
    serial = normalize_serial(data.get("serial", ""))
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Numero de serie obligatoire.")
    if products.is_trashed(serial):
        raise ApiError(409, "Ce numero est dans la corbeille. Restaure-le avant modification.")

    old = products.find_active_by_serial(serial)
    old_snapshot = product_dict(old) if old else None
    # RBAC (1.42.0) : mêmes permissions que la route web équivalente
    # (``app/web/routes/admin.py``) — créer un produit inconnu = ``produits.creer``,
    # créer un sous-ensemble à la volée = ``referentiel.gerer``. Avant, ce chemin
    # comparait un NOM DE RÔLE (``RolePolicy.is_admin`` → ``ADMIN_ROLES``) : un
    # rôle sur mesure habilité restait bloqué. Verdict inchangé pour les 3 rôles
    # système (admin détient les deux, l'opérateur aucune).
    can_create_products = user_has_permission(request, db, user, "produits.creer")
    can_manage_referentiel = user_has_permission(request, db, user, "referentiel.gerer")
    if not old and not can_create_products:
        raise ApiError(403, "Numero inconnu. Un administrateur doit d'abord generer ou creer ce numero.")

    product_select = str(
        data.get("sous_ensemble_id")
        or data.get("product_category_id")
        or data.get("category_id")
        or data.get("produit_select")
        or data.get("produit")
        or ""
    ).strip()
    product_new = str(data.get("produit_new") or "").strip()
    try:
        requested_family_id = int(str(data.get("product_family_id") or "0") or "0")
    except ValueError:
        requested_family_id = 0
    product_name, product_category_id = _selected_category(
        categories,
        product_select,
        product_new if can_manage_referentiel else "",
        requested_family_id,
    )
    selected_category = categories.category_by_id(product_category_id)
    if selected_category:
        requested_family_id = requested_family_id or int(selected_category.get("family_id") or 0)
    if not product_name:
        raise ApiError(400, "Sous-ensemble obligatoire.")
    if is_missing_article_choice(product_name):
        signaler_article_manquant(
            db,
            user,
            serial,
            str(data.get("commentaire") or "").strip(),
            old_snapshot,
        )
        return mobile_product_payload(
            request,
            user,
            db,
            serial,
            "Alerte envoyee aux administrateurs. Aucun controle qualite demande.",
        )
    if product_name == UNASSIGNED_PRODUCT:
        raise ApiError(403, "Action refusee pour ce role.")

    status_value = str(data.get("statut") or "").strip() or (old.statut if old else UNASSIGNED_STATUS)
    if (old and old.produit == UNASSIGNED_PRODUCT) or not old:
        status_value = QUALITY_IN_PROGRESS_STATUS
    # Emplacement automatise : on distingue la saisie brute (emplacement_input)
    # de la valeur persistee (emplacement_value). Quand le client mobile ne poste
    # pas l'emplacement, on conserve la valeur existante sans jamais l'ecraser ;
    # mais le portail de mise en stock ne se declenche que sur une intention
    # explicite (emplacement Stock reellement envoye), pas sur la valeur conservee
    # — sinon toute re-ecriture d'un produit deja en stock relancerait a tort la
    # validation stock. Aligne sur la fiche web (/admin/save).
    emplacement_input = str(data.get("emplacement") or "").strip()
    emplacement_value = emplacement_input
    if not emplacement_value and old:
        emplacement_value = old.emplacement or ""
    client_value = str(data.get("client") or "").strip()
    date_fab_value = str(data.get("date_fab") or "").strip()
    ordre_fabrication_value = str(data.get("ordre_fabrication") or "").strip()

    # Référence du produit : fournie par le client si présente (cascade APK M20),
    # sinon on conserve celle déjà affectée — sans quoi le save mobile effacerait la
    # référence. Deux niveaux (v2.33.0). Résolue AVANT la validation stock : le
    # verrou de mise en stock doit compter les contrôles propres à la référence.
    raw_reference_id = data.get("reference_id")
    reference_id = (
        int(raw_reference_id)
        if isinstance(raw_reference_id, int)
        or (isinstance(raw_reference_id, str) and raw_reference_id.isdigit())
        else None
    ) or (old.reference_id if old else None)

    # A09 : validation stock partagée web/mobile (cf. app/domain/product_save.py).
    try:
        status_value = ProductSaveService(db).resolve_stock_transition(
            serial=serial,
            product_name=product_name,
            status_value=status_value,
            emplacement_input=emplacement_input,
            product_category_id=product_category_id,
            product_family_id=requested_family_id,
            date_fab_value=date_fab_value,
            ordre_fabrication_value=ordre_fabrication_value,
            old=old,
            reference_id=reference_id,
        )
    except ProductStockTransitionError as exc:
        raise ApiError(409, exc.message) from None

    field_repo = ProductFieldRepository(db)
    custom_payload = data.get("custom_fields")
    custom_form_values: dict[int, str] = {}
    # Point c (référence OBLIGATOIRE à l'affectation — activé PO 2026-07-03) : un
    # produit affecté à un sous-ensemble qui a au moins une référence ACTIVE doit
    # porter une référence de ce sous-ensemble. Backward-safe : on n'exige rien si
    # l'affectation (sous-ensemble + référence) est INCHANGÉE par rapport à l'existant
    # — même si cette référence a depuis été archivée (ré-édition légitime).
    unchanged_assignment = (
        old is not None
        and old.reference_id is not None
        and reference_id == old.reference_id
        and product_category_id == old.sous_ensemble_id
    )
    if product_name != UNASSIGNED_PRODUCT and product_category_id and not unchanged_assignment:
        available_references = ReferenceRepository(db).list_for_sous_ensemble(product_category_id)
        if not available_references:
            raise ApiError(
                409,
                "Aucune référence disponible : un administrateur doit d'abord en créer une.",
            )
        if reference_id is None:
            raise ApiError(400, "Référence obligatoire.")
        if all(int(ref["id"]) != reference_id for ref in available_references):
            raise ApiError(400, "Référence invalide pour ce sous-ensemble.")
    # v2.23.4 : inclut les champs *general* spécifiques au sous-ensemble (pas
    # seulement les globaux) → l'écran édition mobile les affiche (via custom_fields)
    # et leurs valeurs sont enregistrées. v2.33.0 : + champs propres à la référence.
    for field in field_repo.active_fields("general", product_category_id, reference_id):
        field_id = int(field["id"])
        value = ""
        if isinstance(custom_payload, dict):
            value = str(custom_payload.get(str(field_id), custom_payload.get(field_id, ""))).strip()
        if not value:
            value = str(data.get(f"custom_field_{field_id}", "")).strip()
        custom_form_values[field_id] = value

    # ANO-4 : la sauvegarde elle-même peut refuser (changement de type produit sur
    # une série sortie de l'entreprise). Mêmes exception et code HTTP que le refus
    # de mise en stock ci-dessus : l'APK 1.2.1 n'a aucun format nouveau à connaître.
    try:
        result = enregistrer_produit(
            db,
            ProductSaveCommand(
                serial=serial,
                product_name=product_name,
                product_category_id=product_category_id,
                product_family_id=requested_family_id or None,
                reference_id=reference_id,
                status_value=status_value,
                emplacement_value=emplacement_value,
                client_value=client_value,
                date_fab_value=date_fab_value,
                ordre_fabrication_value=ordre_fabrication_value,
                commentaire=str(data.get("commentaire") or "").strip(),
                is_admin=can_create_products,
                user=user,
                custom_form_values=custom_form_values,
            ),
        )
    except ProductStockTransitionError as exc:
        raise ApiError(409, exc.message) from None
    return mobile_product_payload(request, user, db, serial, result.message)


@router.get("/mobile/products", name="api_mobile_products")
async def mobile_products(
    request: Request,
    db: Session = Depends(get_db),
    cursor: str = "",
    limit: int = 0,
    paginated: int = 0,
    search: str = "",
    product_type: str = "",
    product_family_id: int = 0,
    reference_id: int = 0,
):
    """Liste des produits pour l'APK (capacité ``products.cursor_pagination``, C4).

    **Compat APK 1.1.2** : réponse LEGACY par défaut — sans paramètre de
    pagination, la charge est identique à avant (``products`` = liste complète
    bornée, ``stats``). La pagination par curseur est OPT-IN : dès que le client
    passe ``?cursor=…``, ``?paginated=1`` ou ``?limit=…``, la réponse renvoie une
    page de ``mobile_products_page_size`` (=50) éléments + ``next_cursor`` (opaque,
    ``null`` sur la dernière page) + ``has_more``. Un changement de filtre invalide
    le curseur → 400 ``cursor_invalid``. Cf. docs/api/MOBILE_API_1_2.md.
    """
    user = require_api_user(request, db, permission="produits.consulter")
    products = ProductRepository(db)
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload["stats"] = products.stats()

    wants_pagination = bool(cursor) or bool(paginated) or bool(limit)
    if not wants_pagination:
        # Chemin historique inchangé (l'APK 1.1.2 ne lit que ``products``).
        payload["products"] = products.active_list()
        return payload

    # Empreinte des filtres actifs : un curseur émis sous d'autres filtres devient
    # invalide (le serveur le détecte et renvoie 400 cursor_invalid).
    filters = {
        "search": str(search or "").strip(),
        "product_type": str(product_type or "").strip(),
        "product_family_id": int(product_family_id or 0),
        "reference_id": int(reference_id or 0),
    }
    after_id = decode_products_cursor(cursor, filters) if cursor else 0
    # Page bornée SERVEUR : défaut = mobile_products_page_size (50). Un `limit`
    # client plus petit est honoré ; jamais au-dessus du plafond (décision figée).
    page_size = settings.mobile_products_page_size
    if int(limit or 0) > 0:
        page_size = min(int(limit), settings.mobile_products_page_size)
    rows, has_more = products.active_page(
        after_id=after_id,
        limit=page_size,
        search=filters["search"],
        product_type=filters["product_type"],
        product_family_id=filters["product_family_id"],
        reference_id=filters["reference_id"],
    )
    payload["products"] = rows
    payload["has_more"] = has_more
    payload["page_size"] = page_size
    payload["next_cursor"] = (
        encode_products_cursor(int(rows[-1]["id"]), filters) if has_more and rows else None
    )
    return payload


@router.post("/mobile/product/trash", name="api_mobile_product_trash")
async def mobile_product_trash(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="produits.corbeille")
    products = ProductRepository(db)
    serial = normalize_serial(data.get("serial", ""))
    if not serial:
        raise ApiError(400, "Numero de serie manquant.")
    # Corbeille + journal d'audit portés par le cas d'usage (transaction incluse) ;
    # ``source`` conserve l'origine « mobile_products » du journal historique.
    count, _existed = mettre_produit_corbeille(db, user, serial, source="mobile_products")
    payload = mobile_base_payload(request, user, CategoryRepository(db))
    payload.update(
        {
            "message": f"{count} produit deplace dans la corbeille.",
            "products": products.active_list(),
            "stats": products.stats(),
        }
    )
    return payload


@router.get("/mobile/product/history", name="api_mobile_product_history")
async def mobile_product_history(request: Request, sn: str = "", db: Session = Depends(get_db)):
    require_api_user(request, db, permission="produits.consulter")
    serial = normalize_serial(sn)
    if not serial or not is_valid_serial(serial):
        raise ApiError(400, "Numero de serie invalide.")
    return {
        "csrf_token": csrf_token(request),
        "serial": serial,
        "product": ProductRepository(db).detail_by_serial(serial),
        "logs": ProductLogger(db).recent_for_serial(serial, 100),
    }
