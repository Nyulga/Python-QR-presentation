"""Routes HTML : logistique (produits en stock, expedition, bundles)."""

from __future__ import annotations

import io

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import ADMIN_ROLES, SCAN_ROLES
from app.domain.labels import bundle_label_pdf, delivery_note_pdf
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
    TableColumnLayoutRepository,
)

from app.web.routes.common import (
    attach_reference_labels,
    filter_int,
    redirect_to,
    require_web_user,
)

router = APIRouter()
settings = get_settings()

LOGISTIQUE_PER_PAGE = 100

_LOGISTIQUE_SYSTEM_LABELS = frozenset({
    "serial", "numero", "numeroserie", "produit", "soussemble", "sousensemble",
    "ordrefabrication", "client", "statut", "emplacement", "fiche",
})


def _norm_label(s: str) -> str:
    return "".join(c for c in str(s or "").lower() if c.isalnum())


def _bundle_public_url(db: Session, bundle_serial: str) -> str:
    """Lien QR public d'un bundle, à **jeton opaque** (LOT 4b).

    Le numéro BDL n'apparaît plus dans l'URL : on résout le jeton du bundle et on
    construit ``/b/{token}``. Jeton absent (bundle hérité) → lien vide.
    """
    base = AppSettingRepository(db).public_base_url(settings.mirror_base_url) or settings.base_url
    token = BundleRepository(db).public_token_for(bundle_serial)
    if not token:
        return ""
    return f"{str(base or '').rstrip('/')}/b/{token}"


@router.get("/logistique", name="logistique")
async def logistique(
    request: Request,
    q: str = "",
    product_family: str = "",
    product_type: str = "",
    reference: str = "",
    page: int = 1,
    msg: str = "",
    db: Session = Depends(get_db),
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    products = ProductRepository(db)
    categories_repo = CategoryRepository(db)
    search_query = str(q or "").strip()[:100]
    product_family_filter = filter_int(product_family)
    product_type_filter = filter_int(product_type)
    reference_filter = filter_int(reference)

    total = products.count_stock(search_query, product_type_filter, product_family_filter, reference_filter)
    total_pages = max(1, (total + LOGISTIQUE_PER_PAGE - 1) // LOGISTIQUE_PER_PAGE)
    current_page = min(max(int(page or 1), 1), total_pages)
    offset = (current_page - 1) * LOGISTIQUE_PER_PAGE
    rows = products.stock_list(
        search_query, LOGISTIQUE_PER_PAGE, offset, product_type_filter, product_family_filter, reference_filter
    )
    # Colonnes Référence + Désignation du tableau stock (v2.54.0).
    attach_reference_labels(db, rows)
    field_repo = ProductFieldRepository(db)
    logistique_fields = [
        f for f in field_repo.active_fields("logistique")
        if _norm_label(f.get("label", "")) not in _LOGISTIQUE_SYSTEM_LABELS
    ]
    logistique_system_fields = _logistique_system_fields(
        AppSettingRepository(db), ClientRepository(db).names()
    )

    # Champs spécifiques (logistique) affichés EN LIVE dans le rail selon la
    # sélection (v2.56.0) : chaque produit et chaque bundle est tagué avec les ids
    # de ses champs spécifiques (``spec_field_ids``) ; l'ensemble est pré-rendu
    # (masqué) dans le rail et un JS montre ceux de la sélection.
    bundle_repo = BundleRepository(db)
    stock_bundles = bundle_repo.stock_bundles()
    _spec_cache: dict[tuple[int, int], list] = {}

    def _specific_logistique(cat_id: object, ref_id: object) -> list:
        cat = int(cat_id or 0)
        if not cat:
            return []
        ref = int(ref_id or 0)
        key = (cat, ref)
        if key not in _spec_cache:
            _spec_cache[key] = field_repo.active_specific_fields(
                cat, "logistique", reference_id=ref or None
            )
        return _spec_cache[key]

    fields_by_id: dict[int, dict] = {}
    for row in rows:
        flds = _specific_logistique(row.get("sous_ensemble_id"), row.get("reference_id"))
        row["spec_field_ids"] = [int(f["id"]) for f in flds]
        for f in flds:
            fields_by_id[int(f["id"])] = f

    # Bundles : union des champs spécifiques de leurs produits (une requête groupée).
    bundle_serial_map: dict[str, list[str]] = {
        b["serial"]: bundle_repo.product_serials(b["serial"]) for b in stock_bundles
    }
    all_bundle_serials = [s for serials in bundle_serial_map.values() for s in serials]
    bundle_rows = (
        {r["serial"]: r for r in products.active_by_serials(all_bundle_serials)}
        if all_bundle_serials else {}
    )
    for bundle in stock_bundles:
        ids: set[int] = set()
        for s in bundle_serial_map.get(bundle["serial"], []):
            pr = bundle_rows.get(s)
            if not pr:
                continue
            for f in _specific_logistique(pr.get("sous_ensemble_id"), pr.get("reference_id")):
                ids.add(int(f["id"]))
                fields_by_id[int(f["id"])] = f
        bundle["spec_field_ids"] = sorted(ids)

    selectable_specific_fields = [fields_by_id[i] for i in sorted(fields_by_id)]
    return render(
        request,
        "logistique/index.html",
        {
            "title": "Logistique",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "products": rows,
            "query": search_query,
            "product_family_filter": product_family_filter,
            "product_type_filter": product_type_filter,
            "reference_filter": reference_filter,
            "reference_tree": ReferenceRepository(db).by_category_map(include_inactive=False),
            "stock_bundles": stock_bundles,
            "product_family_options": categories_repo.family_rows(),
            "product_categories": categories_repo.category_payload(),
            "logistique_fields": logistique_fields,
            "logistique_system_fields": logistique_system_fields,
            "selectable_specific_fields": selectable_specific_fields,
            "custom_values": field_repo.values_for_products([int(row["id"]) for row in rows]),
            "page": current_page,
            "per_page": LOGISTIQUE_PER_PAGE,
            "total_pages": total_pages,
            "total_stock": total,
            "has_previous_page": current_page > 1,
            "has_next_page": current_page < total_pages,
            "previous_page": max(1, current_page - 1),
            "next_page": min(total_pages, current_page + 1),
        },
    )


@router.post("/logistique/ship", name="logistique_ship")
async def logistique_ship(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials, order_number, products, error = _prepare_logistique_action(form, db, user, "expedier")
    if error is not None:
        return error
    count = products.ship(serials, user)
    ProductLogger(db).log(
        user,
        "*",
        "products_shipped",
        None,
        {"serials": serials, "count": count, "order_number": order_number},
    )
    db.commit()
    return redirect_to(
        "/logistique",
        msg=f"{count} produit(s) expedie(s) pour la commande {order_number}.",
    )


def _field_value(form, field: dict[str, object], base_name: str) -> str:  # type: ignore[no-untyped-def]
    if field.get("field_type") == "select" and field.get("options"):
        selected = str(form.get(f"{base_name}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base_name}_manual", "")).strip()
        return selected
    return str(form.get(base_name, "")).strip()


def _logistique_system_fields(settings_repo, client_names=None):  # type: ignore[no-untyped-def]
    """Champs fixes (client, emplacement...) regles sur l'etape "logistique".

    Le champ « client » est un menu deroulant STRICT alimente par le registre
    Fiche Client (``client_names``) ; les autres champs proposent leurs options
    reglees + saisie libre.
    """
    options = settings_repo.product_system_field_options()
    stages = settings_repo.product_system_field_stages()
    labels = settings_repo.product_field_labels()
    fields = []
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        if key != "client" and stages.get(key) != "logistique":
            continue
        field_options = list(client_names) if (key == "client" and client_names is not None) else options.get(key, [])
        fields.append({"key": key, "label": labels.get(key, key), "options": field_options})
    return fields


def _resolve_system_value(form, field, base):  # type: ignore[no-untyped-def]
    """Valeur d'un champ fixe logistique : menu deroulant ou saisie libre.

    Le champ « client » est TOUJOURS un menu deroulant strict (registre Fiche
    Client), meme sans option — on lit donc son ``_select`` sans saisie libre.
    """
    if field.get("options") or field.get("key") == "client":
        selected = str(form.get(f"{base}_select", "")).strip()
        if selected == "__manual__":
            selected = str(form.get(f"{base}_manual", "")).strip()
        return selected
    return str(form.get(base, "")).strip()


def _apply_logistique_system_fields(form, serials, products, fields, user):  # type: ignore[no-untyped-def]
    """Affecte les champs fixes logistique : saisie par lot prioritaire, sinon
    valeur de la ligne. Les valeurs vides ne touchent pas l'existant."""
    for field in fields:
        key = field["key"]
        batch = _resolve_system_value(form, field, f"logistique_sysfield_{key}_batch")
        for serial in serials:
            row = _resolve_system_value(form, field, f"logistique_sysfield_{key}_{serial}")
            value = batch or row
            if value:
                products.set_system_field(serial, key, value, user)


def _order_number_from_form(form) -> str:  # type: ignore[no-untyped-def]
    """Numero de commande saisi dans l'action logistique.

    `bundle_label` reste lu en compatibilite avec les anciens formulaires/API.
    """
    return str(form.get("order_number") or form.get("bundle_label") or "").strip()[:150]


def _logistique_displayed_custom_fields(db):  # type: ignore[no-untyped-def]
    """Champs personnalises de l'etape "logistique" reellement affiches dans le
    volet (on exclut les libelles qui doublent un champ systeme)."""
    return [
        f for f in ProductFieldRepository(db).active_fields("logistique")
        if _norm_label(f.get("label", "")) not in _LOGISTIQUE_SYSTEM_LABELS
    ]


def _save_logistique_custom_fields(form, serials, db, products, user) -> int:  # type: ignore[no-untyped-def]
    """Enregistre les valeurs des champs personnalises logistique (lot ou ligne).

    Extrait de l'ancien bouton "Enregistrer champs" : la sauvegarde est desormais
    fusionnee dans les actions Expedier / Creer un bundle (v2.4.0).
    """
    field_repo = ProductFieldRepository(db)
    global_fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    logger = ProductLogger(db)
    saved = 0
    for serial in serials:
        product = rows_by_serial.get(serial)
        if not product:
            continue
        # Champs à enregistrer pour CE produit : globaux + SPÉCIFIQUES (sous-ensemble
        # + référence du produit). Les spécifiques saisis PAR LOT dans le rail (quand
        # la liste est filtrée par réf) sont ainsi persistés, pas seulement les
        # globaux (v2.55.0) — sinon un champ spécifique obligatoire resterait bloquant.
        fields = list(global_fields)
        sous_id = product.get("sous_ensemble_id")
        if sous_id:
            ref_id = int(product.get("reference_id") or 0) or None
            fields += field_repo.active_specific_fields(int(sous_id), "logistique", reference_id=ref_id)
        if not fields:
            continue
        values: dict[int, str] = {}
        for field in fields:
            field_id = int(field["id"])
            batch_value = _field_value(form, field, f"logistique_batch_custom_field_{field_id}")
            row_value = _field_value(form, field, f"logistique_custom_field_{field_id}_{serial}")
            values[field_id] = batch_value or row_value
        if values:
            old, new, changed = field_repo.save_values(int(product["id"]), values, user)
            if changed:
                logger.log(user, serial, "custom_fields_updated", old, new)
                saved += 1
    return saved


def _missing_all_logistique_fields(db, serials, products) -> dict[str, list[str]]:  # type: ignore[no-untyped-def]
    """Pour chaque serial : libelles des champs AFFICHES (systeme + personnalises)
    encore vides apres application. v2.4.0 : *tous* les champs du volet sont
    obligatoires (et plus seulement ceux marques "requis")."""
    settings_repo = AppSettingRepository(db)
    sys_fields = _logistique_system_fields(settings_repo)
    custom_fields = _logistique_displayed_custom_fields(db)
    field_repo = ProductFieldRepository(db)
    rows = {row["serial"]: row for row in products.active_by_serials(serials)}
    result: dict[str, list[str]] = {}
    for serial in serials:
        row = rows.get(serial, {})
        missing: list[str] = []
        for field in sys_fields:
            if not str(row.get(field["key"]) or "").strip():
                missing.append(field["label"])
        existing: dict[int, str] | None = None
        if custom_fields and row.get("id"):
            existing = field_repo.values_for_product(int(row["id"]))
            for field in custom_fields:
                if not str(existing.get(int(field["id"])) or "").strip():
                    missing.append(field["label"])
        # v2.19.0 : champs spécifiques (logistique) du sous-ensemble du produit,
        # saisis sur la fiche → obligatoires avant expédition/bundle.
        # v2.33.0 : deux niveaux → communs du sous-ensemble + propres à la référence
        # du produit uniquement (jamais ceux des AUTRES références).
        sous_id = row.get("sous_ensemble_id")
        if sous_id and row.get("id"):
            if existing is None:
                existing = field_repo.values_for_product(int(row["id"]))
            ref_id = int(row.get("reference_id") or 0) or None
            for field in field_repo.active_specific_fields(
                int(sous_id), "logistique", reference_id=ref_id
            ):
                if not str(existing.get(int(field["id"])) or "").strip():
                    missing.append(field["label"])
        if missing:
            result[serial] = missing
    return result


def _prepare_logistique_action(form, db, user, action_word):  # type: ignore[no-untyped-def]
    """Tronc commun Expedier / Creer un bundle : applique les champs (systeme +
    personnalises), puis valide que TOUT est rempli (selection, numero de
    commande, tous les champs affiches). Renvoie (serials, order_number,
    products, erreur_redirect|None)."""
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    serials = list(dict.fromkeys(s for s in serials if s))
    products = ProductRepository(db)
    if not serials:
        return None, "", products, redirect_to(
            "/logistique", msg=f"Selectionne au moins un produit avant de {action_word}."
        )
    order_number = _order_number_from_form(form)
    if not order_number:
        return serials, "", products, redirect_to(
            "/logistique", msg=f"Numero de commande obligatoire avant de {action_word}."
        )
    _apply_logistique_system_fields(
        form, serials, products, _logistique_system_fields(AppSettingRepository(db)), user
    )
    _save_logistique_custom_fields(form, serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for labels in missing.values() for label in labels})
        return serials, order_number, products, redirect_to(
            "/logistique",
            msg=(
                f"Tous les champs sont obligatoires avant de {action_word}. "
                f"Champ(s) manquant(s) : {', '.join(labels[:6])} — "
                f"pour {', '.join(list(missing.keys())[:10])}."
            ),
        )
    return serials, order_number, products, None


@router.post("/logistique/fields/save", name="logistique_fields_save")
async def logistique_fields_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    serials = [normalize_serial(value) for value in form.getlist("serial[]")]
    serials = list(dict.fromkeys(s for s in serials if s))
    if not serials:
        return redirect_to("/logistique", msg="Selectionne au moins un produit pour enregistrer les champs logistiques.")

    products = ProductRepository(db)
    _apply_logistique_system_fields(
        form, serials, products, _logistique_system_fields(AppSettingRepository(db)), user
    )
    field_repo = ProductFieldRepository(db)
    fields = field_repo.active_fields("logistique")
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(serials)}
    saved = 0
    logger = ProductLogger(db)
    for serial in serials:
        product = rows_by_serial.get(serial)
        if not product:
            continue
        values: dict[int, str] = {}
        for field in fields:
            field_id = int(field["id"])
            batch_value = _field_value(form, field, f"logistique_batch_custom_field_{field_id}")
            row_value = _field_value(form, field, f"logistique_custom_field_{field_id}_{serial}")
            values[field_id] = batch_value or row_value
        old, new, changed = field_repo.save_values(int(product["id"]), values, user) if values else ({}, {}, False)
        if changed:
            logger.log(user, serial, "custom_fields_updated", old, new)
            saved += 1
    db.commit()
    return redirect_to("/logistique", msg=f"{saved} fiche(s) logistique mise(s) a jour.")


@router.post("/logistique/delivery-note/create", name="logistique_delivery_note_create")
async def logistique_delivery_note_create(request: Request, db: Session = Depends(get_db)):
    """Expédie des produits et/ou des bundles entiers via un **bon de livraison** (v2.52.0).

    Remplace l'ancienne création de bundle en logistique. On sélectionne des
    produits libres (``serial[]``) et/ou des bundles (``bundle_serial[]``) ; les
    bundles sont dépliés en leurs produits expédiables (statut ≠ « Expédié »).
    Après application + contrôle des champs logistique obligatoires (mêmes règles
    que l'expédition), tous les produits sont expédiés et un bon de livraison
    (snapshot PDF, numéro BL…) est créé.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    products = ProductRepository(db)
    bundle_repo = BundleRepository(db)
    # Produits libres cochés.
    loose = [normalize_serial(v) for v in form.getlist("serial[]")]
    loose = list(dict.fromkeys(s for s in loose if s))
    # Bundles cochés → produits expédiables (on note le bundle d'origine par produit).
    selected_bundles = list(
        dict.fromkeys(normalize_serial(v) for v in form.getlist("bundle_serial[]") if normalize_serial(v))
    )
    serial_bundle: dict[str, str] = {}
    for bundle_serial in selected_bundles:
        for serial in bundle_repo.product_serials(bundle_serial):
            serial_bundle.setdefault(serial, bundle_serial)
    all_serials = list(dict.fromkeys(loose + list(serial_bundle.keys())))
    if not all_serials:
        return redirect_to(
            "/logistique", msg="Selectionne au moins un produit ou un bundle avant d'expedier."
        )
    order_number = _order_number_from_form(form)
    if not order_number:
        return redirect_to("/logistique", msg="Numero de commande obligatoire avant d'expedier.")

    # Application + contrôle des champs logistique (parité avec l'expédition simple).
    _apply_logistique_system_fields(
        form, all_serials, products, _logistique_system_fields(AppSettingRepository(db)), user
    )
    _save_logistique_custom_fields(form, all_serials, db, products, user)
    db.flush()
    missing = _missing_all_logistique_fields(db, all_serials, products)
    if missing:
        db.rollback()
        labels = sorted({label for labels in missing.values() for label in labels})
        return redirect_to(
            "/logistique",
            msg=(
                "Tous les champs sont obligatoires avant d'expedier. "
                f"Champ(s) manquant(s) : {', '.join(labels[:6])} — "
                f"pour {', '.join(list(missing.keys())[:10])}."
            ),
        )

    # Instantané des lignes (valeurs finales) AVANT expédition.
    field_repo = ProductFieldRepository(db)
    note_fields = _logistique_displayed_custom_fields(db)
    field_ids = [int(f["id"]) for f in note_fields]
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(all_serials)}
    attach_reference_labels(db, list(rows_by_serial.values()))
    entries: list[dict[str, object]] = []
    for serial in all_serials:
        row = rows_by_serial.get(serial)
        if not row:
            continue
        values = field_repo.values_for_product(int(row["id"])) if row.get("id") else {}
        entries.append(
            {
                "serial": serial,
                "product_family": row.get("product_family") or "",
                "sous_ensemble": row.get("produit") or "",
                "reference_code": row.get("reference_code") or "",
                "reference_designation": row.get("reference_designation") or "",
                "bundle_serial": serial_bundle.get(serial, ""),
                "values": {str(fid): str(values.get(fid, "") or "") for fid in field_ids},
            }
        )

    count = products.ship(all_serials, user)

    # Bundles réellement expédiés (au moins un produit) → métadonnées du snapshot.
    shipped_bundles = [b for b in selected_bundles if b in set(serial_bundle.values())]
    bundle_counts: dict[str, int] = {}
    for bundle_serial in serial_bundle.values():
        bundle_counts[bundle_serial] = bundle_counts.get(bundle_serial, 0) + 1
    labels_by_bundle = {
        b["serial"]: b["label"] for b in bundle_repo.stock_bundles(500)
    }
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
        return redirect_to("/logistique", msg="Aucun produit expedie : bon de livraison non cree.")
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
    return redirect_to(
        f"/logistique/delivery-note/{note.serial}",
        msg=f"Bon de livraison {note.serial} cree — {count} produit(s) expedie(s).",
    )


@router.get("/logistique/bons-livraison", name="logistique_delivery_notes")
async def logistique_delivery_notes(
    request: Request, q: str = "", msg: str = "", db: Session = Depends(get_db)
):
    """Consultation / recherche des bons de livraison."""
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    search_query = str(q or "").strip()[:100]
    notes = DeliveryNoteRepository(db).search(search_query, 200)
    return render(
        request,
        "logistique/delivery_notes.html",
        {
            "title": "Bons de livraison",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "query": search_query,
            "notes": notes,
        },
    )


@router.get("/logistique/delivery-note/{serial}", name="logistique_delivery_note")
async def logistique_delivery_note(
    request: Request, serial: str, msg: str = "", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    note = DeliveryNoteRepository(db).find_by_serial(normalize_serial(serial))
    if note is None:
        return redirect_to("/logistique/bons-livraison", msg="Bon de livraison introuvable.")
    return render(
        request,
        "logistique/delivery_note.html",
        {
            "title": f"Bon de livraison {note['serial']}",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "note": note,
        },
    )


@router.get("/logistique/delivery-note/{serial}.pdf", name="logistique_delivery_note_pdf")
async def logistique_delivery_note_pdf(request: Request, serial: str, db: Session = Depends(get_db)):
    """Régénère le PDF d'un bon de livraison à partir de son instantané figé."""
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    note = DeliveryNoteRepository(db).find_by_serial(clean)
    if note is None:
        return redirect_to("/logistique/bons-livraison", msg="Bon de livraison introuvable.")
    created_at = note.get("created_at")
    generated_at = created_at.strftime("%d/%m/%Y %H:%M") if hasattr(created_at, "strftime") else ""
    pdf_bytes = delivery_note_pdf(
        note["rows"],
        fields=note["fields"],
        note_serial=note["serial"],
        order_number=note.get("order_number") or "",
        bundle_serials=[b["serial"] for b in note.get("bundles", [])],
        generated_by=note.get("created_by") or "",
        generated_at=generated_at,
    )
    filename = f"bon-livraison-{note['serial']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.post("/logistique/delivery-note/{serial}/delete", name="logistique_delivery_note_delete")
async def logistique_delivery_note_delete(request: Request, serial: str, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    info = DeliveryNoteRepository(db).delete(normalize_serial(serial))
    if info is None:
        return redirect_to("/logistique/bons-livraison", msg="Bon de livraison introuvable.")
    ProductLogger(db).log(user, info["serial"], "delivery_note_deleted", info, None)
    db.commit()
    return redirect_to("/logistique/bons-livraison", msg=f"Bon de livraison {info['serial']} supprime.")


@router.get("/logistique/bundle/{serial}", name="logistique_bundle")
async def logistique_bundle(request: Request, serial: str, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    bundle = BundleRepository(db).find_by_serial(normalize_serial(serial))
    if bundle is None:
        return redirect_to("/logistique", msg="Bundle introuvable.")
    settings_repo = AppSettingRepository(db)
    column_repo = TableColumnLayoutRepository(db)
    default_bundle_columns = TableColumnLayoutRepository.bundle_product_columns(settings_repo.ui_texts())
    bundle_columns = column_repo.get_columns(
        user.id,
        TableColumnLayoutRepository.TABLE_BUNDLE_PRODUCTS,
        default_bundle_columns,
    )
    return render(
        request,
        "logistique/bundle.html",
        {
            "title": f"Bundle {bundle['serial']}",
            "user": user,
            "role": user.role,
            "is_admin": user.role in ADMIN_ROLES,
            "message": msg,
            "bundle": bundle,
            "bundle_public_url": _bundle_public_url(db, bundle["serial"]),
            "available_bundle_columns": column_repo.get_column_preferences(
                user.id,
                TableColumnLayoutRepository.TABLE_BUNDLE_PRODUCTS,
                default_bundle_columns,
            ),
            "bundle_columns": bundle_columns,
        },
    )


@router.post("/logistique/bundle/{serial}/delete", name="logistique_bundle_delete")
async def logistique_bundle_delete(request: Request, serial: str, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    info = BundleRepository(db).delete_bundle(clean)
    if info is None:
        return redirect_to("/products", view="bundles", msg="Bundle introuvable.")
    # Les produits restent a leur statut/emplacement courant : on ne defait que le
    # regroupement. La fiche publique du bundle disparaitra a la prochaine sync miroir.
    ProductLogger(db).log(
        user,
        info["serial"],
        "bundle_deleted",
        {"label": info["label"], "item_count": info["item_count"]},
        None,
    )
    db.commit()
    return redirect_to("/products", view="bundles", msg=f"Bundle {info['serial']} supprime.")


@router.get("/logistique/bundle/{serial}/qr.svg", name="logistique_bundle_qr")
async def logistique_bundle_qr(request: Request, serial: str, db: Session = Depends(get_db)):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    bundle = BundleRepository(db).find_by_serial(clean)
    if bundle is None:
        return Response("Bundle introuvable.", status_code=404, media_type="text/plain")
    img = qrcode.make(_bundle_public_url(db, clean), image_factory=qrcode.image.svg.SvgImage)
    buffer = io.BytesIO()
    img.save(buffer)
    return Response(buffer.getvalue(), media_type="image/svg+xml")


@router.get("/logistique/bundle/{serial}/label.pdf", name="logistique_bundle_label")
async def logistique_bundle_label(
    request: Request, serial: str, copies: str = "1", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, SCAN_ROLES)
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    bundle = BundleRepository(db).find_by_serial(clean)
    if bundle is None:
        return Response("Bundle introuvable.", status_code=404, media_type="text/plain")
    copies_n = max(1, min(filter_int(copies) or 1, 8))
    bundle_serial = bundle["serial"]
    pdf_bytes = bundle_label_pdf(
        bundle_serial,
        bundle.get("label") or "",
        bundle.get("item_count") or 0,
        _bundle_public_url(db, clean),
        copies=copies_n,
    )
    ProductLogger(db).log(
        user,
        bundle_serial,
        "bundle_label_exported",
        None,
        {"format": "Avery J8165", "copies": copies_n},
    )
    db.commit()
    filename = f"bundle-{bundle_serial}-J8165.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
