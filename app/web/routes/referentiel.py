"""Routes HTML : referentiel produit (catalogue structurel).

Couche : presentation intranet. Mutations du catalogue (categories/sous-ensembles,
familles, references, classes d attributs, options/etapes des attributs systeme =
bloc Informations standard). La logique metier vit dans ``ProductCatalogService``
et les transactions dans ``app/application/catalogue`` (les routes ne font que
parsing / message / redirection).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.application.catalogue import (
    archiver_reference,
    enregistrer_attributs_systeme,
    enregistrer_categories,
    enregistrer_classes_attributs,
    enregistrer_publication_reference,
    enregistrer_references,
    importer_references_catalogue,
    supprimer_categorie,
    supprimer_classe_attribut,
    supprimer_famille,
    supprimer_reference,
)
from app.application.settings import enregistrer_specs_plaque_reference
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_csrf
from app.core.templating import render
from app.domain.repositories import CategoryRepository
from app.domain.services import ExcelParser, GenericCsvParser
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to

settings = get_settings()


router = APIRouter()


def _product_settings_redirect(form: Any) -> str:
    target = str(form.get("redirect_to", "")).strip()
    if target in {"/products", "/products/attributes"}:
        return target
    return "/products/create"


@router.post("/products/categories", name="product_categories_save")
async def product_categories_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = enregistrer_categories(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    blocked = result["blocked"]
    suffix = f" Suppression bloquee pour : {', '.join(blocked)}." if blocked else ""
    msg_text = (
        "Referentiel mis a jour. "
        f"{result['renamed_families']} Produit(s) renomme(s). "
        f"{result['renamed_products']} sous-ensemble(s) rattache(s) renomme(s). "
        f"{result['deleted']} sous-ensemble(s) supprime(s).{suffix}"
        if result["renamed_families"]
        or result["new_family"]
        or result["renamed_products"]
        or result["new_category"]
        or result["deleted"]
        or blocked
        else "Aucune modification detectee."
    )
    redirect_params: dict = {"msg": msg_text}
    if fid:
        redirect_params["product_family_id"] = fid
    return redirect_to("/products/create", **redirect_params)


@router.post("/products/categories/delete", name="product_category_delete")
async def product_category_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = supprimer_categorie(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    def _redir_create(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid:
            p["product_family_id"] = fid
        return redirect_to("/products/create", **p)
    if result["deleted"]:
        return _redir_create(f"Sous-ensemble {result['label']} supprime.")
    if result["label"] and result["usage_count"]:
        return _redir_create(
            f"Suppression impossible : {result['label']} "
            f"est utilisee par {result['usage_count']} produit(s)."
        )
    return _redir_create("Sous-ensemble introuvable.")


@router.post("/products/families/delete", name="product_family_delete")
async def product_family_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = supprimer_famille(db, form, user)
    if result["deleted"]:
        return redirect_to("/products/create", msg=f"Produit {result['label']} supprime.")
    if result["label"] and result["usage_count"]:
        return redirect_to(
            "/products/create",
            msg=(
                f"Suppression impossible : le Produit {result['label']} contient "
                f"{result['usage_count']} sous-ensemble(s)."
            ),
        )
    return redirect_to("/products/create", msg="Produit introuvable.")


def _redirect_create_family(form: Any, msg: str) -> RedirectResponse:
    """Retour à l'écran d'origine (référentiel OU personnalisation) en conservant le
    contexte : Produit courant + sous-ensemble sélectionné (page personnalisation)."""
    target = str(form.get("redirect_to", "")).strip()
    if target not in {"/products/attributes", "/products/create"}:
        target = "/products/create"
    params: dict = {"msg": msg}
    fid = filter_int(form.get("product_family_id", 0))
    if fid:
        params["product_family_id"] = fid
    cid = filter_int(form.get("category_id", 0))
    if cid and target == "/products/attributes":
        params["category_id"] = cid
    return redirect_to(target, **params)


@router.post("/products/references", name="product_references_save")
async def product_references_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = enregistrer_references(db, form, user)
    parts: list[str] = []
    if result["new_reference"]:
        parts.append("1 référence ajoutée.")
    if result["renamed"]:
        parts.append(f"{result['renamed']} référence(s) mise(s) à jour.")
    return _redirect_create_family(form, " ".join(parts) or "Aucune modification detectee.")


@router.post("/products/references/delete", name="product_reference_delete")
async def product_reference_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = supprimer_reference(db, form, user)
    if result["deleted"]:
        return _redirect_create_family(form, f"Référence {result['label']} supprimée.")
    if result["label"] and result["usage_count"]:
        return _redirect_create_family(
            form,
            f"Suppression impossible : la référence {result['label']} est utilisée par "
            f"{result['usage_count']} élément(s) (produits / champs / règles). "
            "Archivez-la ou réaffectez d'abord.",
        )
    return _redirect_create_family(form, "Référence introuvable.")


@router.post("/products/references/archive", name="product_reference_archive")
async def product_reference_archive(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    changed, is_active = archiver_reference(db, form, user)
    label = "réactivée" if is_active else "archivée"
    return _redirect_create_family(
        form, f"Référence {label}." if changed else "Référence introuvable."
    )


@router.post("/products/references/nameplate", name="product_reference_nameplate_save")
async def product_reference_nameplate_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre les lignes « Conformité » de plaque signalétique d'une référence (#6)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    reference_id = filter_int(form.get("reference_id", 0))
    if not reference_id:
        return _redirect_create_family(form, "Référence introuvable.")
    count = enregistrer_specs_plaque_reference(db, form, user, reference_id)
    return _redirect_create_family(
        form,
        f"Plaque signalétique : {count} ligne(s) enregistrée(s)."
        if count
        else "Plaque signalétique : aucune ligne (section masquée).",
    )


@router.post("/products/references/publication", name="product_reference_publication_save")
async def product_reference_publication_save(request: Request, db: Session = Depends(get_db)):
    """Enregistre la « Publication publique » d'une référence (lot P4, §21).

    Un POST par carte référence, les DEUX surfaces dans le même formulaire
    (matrice Fiche publique/QR · Bundle). Permission ``produits.modifier`` —
    celle de l'écran /products/attributes qui porte la matrice (brief P4 ; les
    autres POST des cartes restent sur ``referentiel.gerer``, périmètre
    structure du catalogue). Une clé refusée par la liste blanche serveur
    (SEC-1) → message d'erreur propre, politique inchangée, jamais de 500.
    """
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.modifier")
    if isinstance(user, RedirectResponse):
        return user

    reference_id = filter_int(form.get("reference_id", 0))
    if not reference_id:
        return _redirect_create_family(form, "Référence introuvable.")
    _ok, message = enregistrer_publication_reference(db, form, user, reference_id)
    return _redirect_create_family(form, message)


@router.get("/products/references/import", name="product_references_import")
async def product_references_import(request: Request, db: Session = Depends(get_db)):
    """Formulaire d'import catalogue (créer des références par fichier, D5 : superadmin)."""
    user = require_web_user(request, db, permission="produits.importer")
    if isinstance(user, RedirectResponse):
        return user
    return render(
        request,
        "product/references_import.html",
        {
            "title": "Import du catalogue de références",
            "user": user,
            "categories": CategoryRepository(db).all_rows(),
            "summary": None,
            "error": "",
        },
    )


@router.post("/products/references/import", name="product_references_import_store")
async def product_references_import_store(request: Request, db: Session = Depends(get_db)):
    """Traite le fichier CSV/XLSX : crée les références manquantes (Lot 4A / D4-cat)."""
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="produits.importer")
    if isinstance(user, RedirectResponse):
        return user

    categories = CategoryRepository(db).all_rows()

    def _error(message: str):
        return render(
            request,
            "product/references_import.html",
            {
                "title": "Import du catalogue de références",
                "user": user,
                "categories": categories,
                "summary": None,
                "error": message,
            },
        )

    upload = form.get("catalog_file")
    if upload is None or not hasattr(upload, "read"):
        return _error("Aucun fichier reçu.")

    filename = str(getattr(upload, "filename", "") or "").strip().lower()
    is_xlsx = filename.endswith(".xlsx")
    is_csv = filename.endswith(".csv")
    if not is_xlsx and not is_csv:
        return _error("Format non reconnu : seuls .csv et .xlsx sont acceptés.")

    raw = await upload.read(settings.csv_max_bytes + 1)  # type: ignore[attr-defined]
    if len(raw) > settings.csv_max_bytes:
        return _error("Fichier trop volumineux.")
    if not raw:
        return _error("Le fichier est vide.")

    if is_xlsx:
        try:
            rows = ExcelParser().parse(raw)
        except Exception:
            return _error("Fichier .xlsx illisible ou corrompu.")
    else:
        rows = GenericCsvParser().parse(raw.decode("utf-8-sig", errors="replace"))

    if not rows:
        return _error("Le fichier ne contient aucune ligne de données.")

    summary = importer_references_catalogue(db, user, rows)
    return render(
        request,
        "product/references_import.html",
        {
            "title": "Import du catalogue de références",
            "user": user,
            "categories": categories,
            "summary": summary,
            "error": "",
        },
    )


@router.post("/products/classes", name="product_classes_save")
async def product_classes_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    changed = enregistrer_classes_attributs(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    cid = filter_int(form.get("category_id", 0))
    target = _product_settings_redirect(form)
    rp: dict = {"msg": f"Champs du tableau mis a jour : {changed} modification(s)."}
    if fid and target != "/products":
        rp["product_family_id"] = fid
    if cid and target == "/products/attributes":
        rp["category_id"] = cid
    return redirect_to(target, **rp)


@router.post("/products/classes/delete", name="product_class_delete")
async def product_class_delete(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    result = supprimer_classe_attribut(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    cid = filter_int(form.get("category_id", 0))
    target = _product_settings_redirect(form)
    def _redir_attr(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid and target != "/products":
            p["product_family_id"] = fid
        if cid and target == "/products/attributes":
            p["category_id"] = cid
        return redirect_to(target, **p)
    if result["deleted"]:
        return _redir_attr(f"Champ {result['label']} supprime.")
    if result["label"] and result["usage_count"]:
        return _redir_attr(
            f"Suppression impossible : le champ {result['label']} "
            f"est utilise par {result['usage_count']} produit(s)."
        )
    return _redir_attr("Champ introuvable.")


@router.post("/products/system-attributes", name="product_system_attributes_save")
async def product_system_attributes_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, permission="referentiel.gerer")
    if isinstance(user, RedirectResponse):
        return user

    enregistrer_attributs_systeme(db, form, user)
    fid = filter_int(form.get("product_family_id", 0))
    target = _product_settings_redirect(form)
    rp: dict = {"msg": "Champs de fiche mis a jour."}
    if fid and target != "/products":
        rp["product_family_id"] = fid
    return redirect_to(target, **rp)
