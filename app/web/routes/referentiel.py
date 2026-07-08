"""Routes HTML : referentiel produit (catalogue structurel).

Couche : presentation intranet. Mutations du catalogue (categories/sous-ensembles,
familles, classes d attributs, options/etapes des attributs systeme = bloc
Informations standard). Logique metier dans ProductCatalogService.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from app.core.database import get_db
from app.core.security import verify_csrf
from app.domain.constants import ADMIN_ROLES
from app.domain.repositories import (
    AppSettingRepository,
    CategoryRepository,
    ProductFieldRepository,
    ProductLogger,
    ReferenceRepository,
)
from app.domain.services import ProductCatalogService
from app.web.routes.access_control import require_web_user
from app.web.routes.routing import filter_int, redirect_to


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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.save_product_categories(form, user)
    db.commit()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_product_category(
        ProductCatalogService._to_int(form.get("category_id", "0")),
        user,
    )
    fid = filter_int(form.get("product_family_id", 0))
    def _redir_create(msg: str) -> RedirectResponse:
        p: dict = {"msg": msg}
        if fid:
            p["product_family_id"] = fid
        return redirect_to("/products/create", **p)
    if result["deleted"]:
        db.commit()
        return _redir_create(f"Sous-ensemble {result['label']} supprime.")
    db.rollback()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_product_family(
        ProductCatalogService._to_int(form.get("family_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
        return redirect_to("/products/create", msg=f"Produit {result['label']} supprime.")
    db.rollback()
    if result["label"] and result["usage_count"]:
        return redirect_to(
            "/products/create",
            msg=(
                f"Suppression impossible : le Produit {result['label']} contient "
                f"{result['usage_count']} sous-ensemble(s)."
            ),
        )
    return redirect_to("/products/create", msg="Produit introuvable.")


def _reference_catalog(db: Session) -> ProductCatalogService:
    """Service catalogue équipé du repo références (CRUD du référentiel)."""
    return ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
        ReferenceRepository(db),
    )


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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    result = _reference_catalog(db).save_product_references(form, user)
    db.commit()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    result = _reference_catalog(db).delete_product_reference(
        ProductCatalogService._to_int(form.get("reference_id", "0")),
        user,
    )
    if result["deleted"]:
        db.commit()
        return _redirect_create_family(form, f"Référence {result['label']} supprimée.")
    db.rollback()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    reference_id = ProductCatalogService._to_int(form.get("reference_id", "0"))
    # Bascule : reference_active=1 réactive, 0 archive (input caché du template).
    is_active = ProductCatalogService._is_truthy(form.get("reference_active", "0"))
    changed = _reference_catalog(db).set_reference_active(reference_id, is_active, user)
    db.commit()
    label = "réactivée" if is_active else "archivée"
    return _redirect_create_family(
        form, f"Référence {label}." if changed else "Référence introuvable."
    )


def _apply_system_attributes(form, db: Session, user) -> None:
    """Enregistre les options + étapes des champs natifs (client, emplacement…).

    Partagé par /products/system-attributes et par /products/classes : le bloc
    « Informations standard » de la page de perso est désormais UN SEUL formulaire
    (champs natifs + champs perso globaux), avec un seul bouton « Enregistrer
    l'affichage » (attributes.html v2.23.1). Le marqueur ``save_system_fields``
    indique que ce formulaire porte aussi les champs natifs.
    """
    options: dict[str, list[str]] = {}
    for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS:
        values = [str(value or "").strip() for value in form.getlist(f"system_option_{key}[]")]
        new_value = str(form.get(f"system_new_option_{key}", "")).strip()
        if new_value:
            values.append(new_value)
        options[key] = values
    stages = {
        key: str(form.get(f"system_field_stage_{key}", "")).strip()
        for key in AppSettingRepository.SYSTEM_ATTRIBUTE_KEYS
    }
    settings_repo = AppSettingRepository(db)
    settings_repo.set_product_system_field_options(options, user)
    settings_repo.set_product_system_field_stages(stages, user)
    ProductLogger(db).log(user, "*", "product_system_attributes_updated", None, options)


@router.post("/products/classes", name="product_classes_save")
async def product_classes_save(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    verify_csrf(request, form)
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    changed = catalog.save_attribute_classes(form, user)
    # Le bloc « Informations standard » unifié poste aussi les champs natifs.
    if form.get("save_system_fields"):
        _apply_system_attributes(form, db, user)
    db.commit()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    catalog = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
    )
    result = catalog.delete_attribute_class(
        ProductCatalogService._to_int(form.get("field_id", "0")),
        user,
    )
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
        db.commit()
        return _redir_attr(f"Champ {result['label']} supprime.")
    db.rollback()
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
    user = require_web_user(request, db, ADMIN_ROLES)
    if isinstance(user, RedirectResponse):
        return user

    _apply_system_attributes(form, db, user)
    db.commit()
    fid = filter_int(form.get("product_family_id", 0))
    target = _product_settings_redirect(form)
    rp: dict = {"msg": "Champs de fiche mis a jour."}
    if fid and target != "/products":
        rp["product_family_id"] = fid
    return redirect_to(target, **rp)
