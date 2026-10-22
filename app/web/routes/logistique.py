"""Routes HTML : logistique (produits en stock, expedition, bundles)."""

from __future__ import annotations

import io

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse, Response

from app.application.logistique import (
    ajouter_photo_bon_livraison,
    appliquer_et_valider_champs_logistique,
    enregistrer_champs_logistique,
    enregistrer_format_code_packing_list,
    expedier_produits,
    finaliser_bon_livraison,
    logistique_displayed_custom_fields,
    logistique_system_fields,
    order_number_from_form,
    supprimer_bon_livraison,
    supprimer_bundle,
    supprimer_photo_bon_livraison,
    tracer_export_etiquette_bundle,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import normalize_serial, verify_csrf
from app.core.templating import render
from app.domain.constants import PACKING_LIST_CODE_FORMATS
from app.domain.labels import bundle_label_pdf, delivery_note_pdf
from app.domain.repositories import (
    AppSettingRepository,
    BundleRepository,
    CategoryRepository,
    DeliveryNoteRepository,
    ProductFieldRepository,
    ProductRepository,
    ReferenceRepository,
    TableColumnLayoutRepository,
)
from app.domain.shipping_eligibility import preparer_expedition

from app.application.commercial_reference_labels import attach_commercial_reference_labels
from app.application.reference_labels import attach_reference_labels
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

router = APIRouter()
settings = get_settings()

LOGISTIQUE_PER_PAGE = 100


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
    user = require_web_user(request, db, permission="logistique.expedier")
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
    logistique_fields = logistique_displayed_custom_fields(db)
    system_fields = logistique_system_fields(db)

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
            "logistique_system_fields": system_fields,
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
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    serials = list(dict.fromkeys(s for s in (normalize_serial(v) for v in form.getlist("serial[]")) if s))
    if not serials:
        return redirect_to("/logistique", msg="Selectionne au moins un produit avant de expedier.")
    order_number = order_number_from_form(form)
    if not order_number:
        return redirect_to("/logistique", msg="Numero de commande obligatoire avant de expedier.")
    # LOT H / D-4 : même garde d'éligibilité que les deux routes de bon de livraison.
    # Cette route n'a plus de formulaire dans les gabarits depuis v2.52.0 (remplacée
    # par la packing list) mais elle reste MONTÉE, donc atteignable par POST : c'est
    # exactement le « chemin qu'on n'a pas vu » que la garde doit rattraper. Placée
    # AVANT l'application des champs logistique, pour ne rien écrire d'un lot refusé.
    preparation = preparer_expedition(db, serials, [])
    if not preparation.ok:
        return redirect_to("/logistique", msg=preparation.message())
    # Application + contrôle des champs logistique obligatoires (couche application ;
    # rollback interne si un champ manque).
    validation = appliquer_et_valider_champs_logistique(db, form, user, serials)
    if not validation.ok:
        return redirect_to(
            "/logistique",
            msg=(
                "Tous les champs sont obligatoires avant de expedier. "
                f"Champ(s) manquant(s) : {', '.join(validation.missing_labels[:6])} — "
                f"pour {', '.join(validation.missing_serials[:10])}."
            ),
        )
    # La transaction (ship + journal + commit) vit dans la couche application.
    count = expedier_produits(db, user, serials, order_number)
    return redirect_to(
        "/logistique",
        msg=f"{count} produit(s) expedie(s) pour la commande {order_number}.",
    )


@router.post("/logistique/fields/save", name="logistique_fields_save")
async def logistique_fields_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    serials = list(dict.fromkeys(s for s in (normalize_serial(v) for v in form.getlist("serial[]")) if s))
    if not serials:
        return redirect_to("/logistique", msg="Selectionne au moins un produit pour enregistrer les champs logistiques.")
    # Application des champs + enregistrement + commit : couche application.
    saved = enregistrer_champs_logistique(db, form, user, serials)
    return redirect_to("/logistique", msg=f"{saved} fiche(s) logistique mise(s) a jour.")


@router.post("/logistique/delivery-note/create", name="logistique_delivery_note_create")
async def logistique_delivery_note_create(request: Request, db: Session = Depends(get_db)):
    """Expédie des produits et/ou des bundles entiers via une **packing list** (v2.52.0).

    Remplace l'ancienne création de bundle en logistique. On sélectionne des
    produits libres (``serial[]``) et/ou des bundles (``bundle_serial[]``) ; les
    bundles sont dépliés en leurs produits expédiables (statut ≠ « Expédié »).
    Après application + contrôle des champs logistique obligatoires (mêmes règles
    que l'expédition), tous les produits sont expédiés et une packing list
    (snapshot PDF, numéro PL…) est créée.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="logistique.expedier")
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
    # LOT H / D-4 : le dépliage RE-CONTRÔLE chaque produit — ceux des bundles comme
    # les produits libres cochés — au lieu de faire confiance à la sélection reçue.
    # Chemin commun avec ``/mobile/ship`` : même critère, même verdict, une seule
    # implémentation (``app/domain/shipping_eligibility.py``).
    preparation = preparer_expedition(db, loose, selected_bundles)
    if not preparation.ok:
        return redirect_to("/logistique", msg=preparation.message())
    serial_bundle = preparation.serial_bundle
    all_serials = preparation.all_serials
    if not all_serials:
        return redirect_to(
            "/logistique", msg="Selectionne au moins un produit ou un bundle avant d'expedier."
        )
    order_number = order_number_from_form(form)
    if not order_number:
        return redirect_to("/logistique", msg="Numero de commande obligatoire avant d'expedier.")

    # Application + contrôle des champs logistique (parité avec l'expédition simple ;
    # couche application, rollback interne si un champ manque).
    validation = appliquer_et_valider_champs_logistique(db, form, user, all_serials)
    if not validation.ok:
        return redirect_to(
            "/logistique",
            msg=(
                "Tous les champs sont obligatoires avant d'expedier. "
                f"Champ(s) manquant(s) : {', '.join(validation.missing_labels[:6])} — "
                f"pour {', '.join(validation.missing_serials[:10])}."
            ),
        )

    # Instantané des lignes (valeurs finales) AVANT expédition.
    field_repo = ProductFieldRepository(db)
    note_fields = logistique_displayed_custom_fields(db)
    field_ids = [int(f["id"]) for f in note_fields]
    rows_by_serial = {row["serial"]: row for row in products.active_by_serials(all_serials)}
    # v1.2.0 : la packing list / le bon de livraison sont des surfaces PUBLIQUES —
    # les colonnes Réf/Désignation de l'instantané portent l'identité de la
    # référence COMMERCIALE (produit → article → commerciale). Les tableaux
    # internes de la page (liste logistique) restent ARTICLE.
    attach_commercial_reference_labels(db, list(rows_by_serial.values()))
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

    # Expédition + création du bon persisté + journal + commit : couche application.
    result = finaliser_bon_livraison(
        db, user, all_serials, order_number, note_fields, entries, bundles_meta, shipped_bundles
    )
    if result is None:
        return redirect_to("/logistique", msg="Aucun produit expedie : packing list non creee.")
    note_serial, count = result
    return redirect_to(
        f"/logistique/delivery-note/{note_serial}",
        msg=f"Packing list {note_serial} creee — {count} produit(s) expedie(s).",
    )


@router.get("/logistique/bons-livraison", name="logistique_delivery_notes")
async def logistique_delivery_notes(
    request: Request, q: str = "", msg: str = "", db: Session = Depends(get_db)
):
    """Consultation / recherche des packing lists.

    Porte aussi le bloc « Réglage du document » (format du code machine) : le
    réglage vit là où vivent les documents qu'il gouverne. La PAGE reste gardée
    par ``logistique.expedier`` ; le bloc ne s'affiche que pour
    ``reglages.modifier`` (gabarit) et son enregistrement a sa propre route.
    """
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    search_query = str(q or "").strip()[:100]
    notes = DeliveryNoteRepository(db).search(search_query, 200)
    return render(
        request,
        "logistique/delivery_notes.html",
        {
            "title": "Packing lists",
            "user": user,
            "role": user.role,
            "message": msg,
            "query": search_query,
            "notes": notes,
            "packing_list_code_format": AppSettingRepository(db).packing_list_code_format(),
            "packing_list_code_formats": PACKING_LIST_CODE_FORMATS,
        },
    )


@router.post("/logistique/bons-livraison/code-format", name="logistique_packing_list_code_format")
async def logistique_packing_list_code_format(request: Request, db: Session = Depends(get_db)):
    """Enregistre le format du code machine imprimé sur les packing lists.

    Garde ``reglages.modifier`` (et non ``logistique.expedier``) : c'est un
    réglage, pas une opération d'expédition. Le refus vaut aussi en soumission
    directe, le masquage du bloc n'étant qu'un confort d'affichage.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="reglages.modifier")
    if isinstance(user, RedirectResponse):
        return user
    value = enregistrer_format_code_packing_list(db, form, user)
    return redirect_to(
        "/logistique/bons-livraison", msg=f"Reglage du document enregistre ({value})."
    )


@router.get("/logistique/delivery-note/{serial}.pdf", name="logistique_delivery_note_pdf")
async def logistique_delivery_note_pdf(request: Request, serial: str, db: Session = Depends(get_db)):
    """Régénère le PDF d'une packing list à partir de son instantané figé.

    ⚠️ Déclarée AVANT la route de détail ``{serial}`` : sinon cette dernière
    capture « PL000001.pdf » (extension comprise, ``{serial}`` matche tout sauf
    « / ») et le téléchargement PDF répond « Packing list introuvable »
    (recette prod BUG-8). Starlette matche les routes dans l'ordre de déclaration.
    """
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    note = DeliveryNoteRepository(db).find_by_serial(clean)
    if note is None:
        return redirect_to("/logistique/bons-livraison", msg="Packing list introuvable.")
    created_at = note.get("created_at")
    generated_at = created_at.strftime("%d/%m/%Y %H:%M") if hasattr(created_at, "strftime") else ""
    # Le format du code machine est LU AU RENDU, jamais gelé dans l'instantané :
    # le CONTENU métier (produits, champs, auteur, date) reste figé et opposable,
    # sa MISE EN FORME ne l'est pas. Le PO peut donc changer de format en un clic
    # sans réémettre de document ni migrer de données ; la contrepartie assumée
    # est que rouvrir une ancienne packing list la rend au format courant.
    pdf_bytes = delivery_note_pdf(
        note["rows"],
        fields=note["fields"],
        note_serial=note["serial"],
        order_number=note.get("order_number") or "",
        bundle_serials=[b["serial"] for b in note.get("bundles", [])],
        generated_by=note.get("created_by") or "",
        generated_at=generated_at,
        code_format=AppSettingRepository(db).packing_list_code_format(),
    )
    filename = f"packing-list-{note['serial']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@router.get("/logistique/delivery-note/{serial}", name="logistique_delivery_note")
async def logistique_delivery_note(
    request: Request, serial: str, msg: str = "", db: Session = Depends(get_db)
):
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    repo = DeliveryNoteRepository(db)
    note = repo.find_by_serial(normalize_serial(serial))
    if note is None:
        return redirect_to("/logistique/bons-livraison", msg="Packing list introuvable.")
    return render(
        request,
        "logistique/delivery_note.html",
        {
            "title": f"Packing list {note['serial']}",
            "user": user,
            "role": user.role,
            "message": msg,
            "note": note,
            # #9 photos d'emballage (traçabilité interne).
            "photos": repo.photos_for_note(int(note["id"])),
        },
    )


@router.get("/logistique/delivery-note/photo/{photo_id}", name="logistique_delivery_note_photo")
async def logistique_delivery_note_photo(
    request: Request, photo_id: int, db: Session = Depends(get_db)
):
    """Sert le binaire d'une photo d'emballage (interne, authentifié)."""
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    result = DeliveryNoteRepository(db).get_photo(photo_id)
    if result is None:
        return Response(status_code=404)
    image, content_type = result
    return Response(content=image, media_type=content_type)


@router.post("/logistique/delivery-note/{serial}/photos", name="logistique_delivery_note_photo_add")
async def logistique_delivery_note_photo_add(
    request: Request, serial: str, db: Session = Depends(get_db)
):
    """Ajoute une (ou plusieurs) photo(s) d'emballage à une packing list (web)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    clean = normalize_serial(serial)
    note = DeliveryNoteRepository(db).find_by_serial(clean)
    if note is None:
        return redirect_to("/logistique/bons-livraison", msg="Packing list introuvable.")
    uploads = [u for u in form.getlist("photo") if getattr(u, "filename", "")]
    if not uploads:
        return redirect_to(f"/logistique/delivery-note/{clean}", msg="Aucune photo fournie.")
    added, last_message = 0, ""
    for upload in uploads:
        # Durcissement C2 : lecture bornée EN AMONT (max+1) — le contrôle de taille
        # en aval (``add_photo``) rejette proprement au-delà de MAX_PHOTO_BYTES sans
        # qu'on ait chargé un fichier géant en mémoire.
        content = await upload.read(DeliveryNoteRepository.MAX_PHOTO_BYTES + 1)
        ok, last_message, _ = ajouter_photo_bon_livraison(
            db,
            user,
            int(note["id"]),
            content,
            getattr(upload, "content_type", "") or "",
            getattr(upload, "filename", "") or "photo.jpg",
        )
        if ok:
            added += 1
    message = f"{added} photo(s) ajoutée(s)." if added else last_message
    return redirect_to(f"/logistique/delivery-note/{clean}", msg=message)


@router.post(
    "/logistique/delivery-note/photo/{photo_id}/delete", name="logistique_delivery_note_photo_delete"
)
async def logistique_delivery_note_photo_delete(
    request: Request, photo_id: int, db: Session = Depends(get_db)
):
    """Supprime une photo d'emballage (retour vers la packing list)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="logistique.expedier")
    if isinstance(user, RedirectResponse):
        return user
    supprimer_photo_bon_livraison(db, user, photo_id)
    back = normalize_serial(str(form.get("serial", "")))
    if back:
        return redirect_to(f"/logistique/delivery-note/{back}", msg="Photo supprimée.")
    return redirect_to("/logistique/bons-livraison", msg="Photo supprimée.")


@router.post("/logistique/delivery-note/{serial}/delete", name="logistique_delivery_note_delete")
async def logistique_delivery_note_delete(request: Request, serial: str, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="logistique.administrer")
    if isinstance(user, RedirectResponse):
        return user
    info = supprimer_bon_livraison(db, user, serial)
    if info is None:
        return redirect_to("/logistique/bons-livraison", msg="Packing list introuvable.")
    return redirect_to("/logistique/bons-livraison", msg=f"Packing list {info['serial']} supprimee.")


@router.get("/logistique/bundle/{serial}", name="logistique_bundle")
async def logistique_bundle(request: Request, serial: str, msg: str = "", db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="logistique.expedier")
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
    user = require_web_user(request, db, permission="logistique.administrer")
    if isinstance(user, RedirectResponse):
        return user
    info = supprimer_bundle(db, user, serial)
    if info is None:
        return redirect_to("/products", view="bundles", msg="Bundle introuvable.")
    return redirect_to("/products", view="bundles", msg=f"Bundle {info['serial']} supprime.")


@router.get("/logistique/bundle/{serial}/qr.svg", name="logistique_bundle_qr")
async def logistique_bundle_qr(request: Request, serial: str, db: Session = Depends(get_db)):
    user = require_web_user(request, db, permission="logistique.expedier")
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
    user = require_web_user(request, db, permission="logistique.expedier")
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
    tracer_export_etiquette_bundle(db, user, bundle_serial, copies_n)
    filename = f"bundle-{bundle_serial}-J8165.pdf"
    return Response(
        pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
