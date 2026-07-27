"""API JSON : layouts de pages, colonnes de tableaux et textes UI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.auth import get_permission_resolver, require_api_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.uow import transaction
from app.core.security import (
    ApiError,
    csrf_token,
    verify_api_csrf,
)
from app.domain.models import User
from app.domain.repositories import (
    AppSettingRepository,
    ProductFieldRepository,
    ProductLogger,
    PageModuleLayoutRepository,
    TableColumnLayoutRepository,
)

from app.api.routes.request_parsing import request_data

router = APIRouter()
settings = get_settings()

def _user_permissions(request: Request, db: Session, user: User) -> frozenset[str]:
    """Permissions effectives de ``user`` pour cette requête (RBAC, 1.42.0).

    La visibilité des widgets personnalisables se décidait sur le NOM du rôle
    (``MODULE_REQUIRED_ROLES``) : un rôle sur mesure ne voyait aucun bloc, même
    correctement habilité. Elle se décide désormais sur les permissions, lues
    depuis le résolveur déjà mis en cache sur ``request.state``.
    """

    return get_permission_resolver(request, db).permissions_for(user.role)


def _table_column_defaults(db: Session, table_name: str) -> list[dict[str, Any]]:
    settings_repo = AppSettingRepository(db)
    if table_name == TableColumnLayoutRepository.TABLE_PRODUCTS:
        return TableColumnLayoutRepository.product_columns(
            settings_repo.product_field_labels(),
            ProductFieldRepository(db).table_fields(),
            settings_repo.ui_texts(),
        )
    if table_name == TableColumnLayoutRepository.TABLE_BUNDLE_PRODUCTS:
        return TableColumnLayoutRepository.bundle_product_columns(settings_repo.ui_texts())
    raise ApiError(400, "Tableau non personnalisable.")


@router.post("/ui-text", name="api_ui_text_save")
async def ui_text_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="libelles.editer")
    key = str(data.get("key", "")).strip()
    value = str(data.get("value", "")).strip()
    with transaction(db):
        saved, clean_value = AppSettingRepository(db).set_ui_text(key, value, user)
        if not saved:
            raise ApiError(400, "Libelle non personnalisable.")
        ProductLogger(db).log(user, "*", "ui_text_inline_updated", None, {"key": key})
    return {"saved": True, "key": key, "value": clean_value, "csrf_token": csrf_token(request)}


@router.post("/ui-text/visibility", name="api_ui_text_visibility")
async def ui_text_visibility(request: Request, db: Session = Depends(get_db)):
    """Bascule la visibilité globale d'un texte explicatif (masquer/afficher)."""
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db, permission="libelles.editer")
    key = str(data.get("key", "")).strip()
    if not key:
        raise ApiError(400, "Cle manquante.")
    with transaction(db):
        hidden = AppSettingRepository(db).toggle_ui_text_hidden(key, user)
        ProductLogger(db).log(
            user, "*", "ui_text_visibility_toggled", None, {"key": key, "hidden": hidden}
        )
    return {"key": key, "hidden": hidden, "csrf_token": csrf_token(request)}


@router.get("/table-column-layout", name="api_table_column_layout_get")
async def table_column_layout_get(
    request: Request,
    table: str = TableColumnLayoutRepository.TABLE_PRODUCTS,
    db: Session = Depends(get_db),
):
    user = require_api_user(request, db)
    table_name = str(table or TableColumnLayoutRepository.TABLE_PRODUCTS).strip()[:60]
    defaults = _table_column_defaults(db, table_name)
    return {
        "table": table_name,
        "columns": TableColumnLayoutRepository(db).get_columns(user.id, table_name, defaults),
        "csrf_token": csrf_token(request),
    }


@router.post("/table-column-layout", name="api_table_column_layout_save")
async def table_column_layout_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    table_name = str(data.get("table") or TableColumnLayoutRepository.TABLE_PRODUCTS).strip()[:60]
    defaults = _table_column_defaults(db, table_name)
    with transaction(db):
        layout, errors = TableColumnLayoutRepository(db).save_columns(
            user.id,
            table_name,
            data.get("columns"),
            defaults,
        )
        if errors:
            raise ApiError(400, "Colonnes invalides : " + " ".join(errors))
        ProductLogger(db).log(user, "*", "table_columns_updated", None, {"table": table_name})
    return {"saved": True, "table": table_name, "columns": layout, "csrf_token": csrf_token(request)}


@router.post("/table-column-layout/reset", name="api_table_column_layout_reset")
async def table_column_layout_reset(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    table_name = str(data.get("table") or TableColumnLayoutRepository.TABLE_PRODUCTS).strip()[:60]
    with transaction(db):
        TableColumnLayoutRepository(db).reset_columns(user.id, table_name)
    defaults = _table_column_defaults(db, table_name)
    return {
        "reset": True,
        "table": table_name,
        "columns": defaults,
        "csrf_token": csrf_token(request),
    }


@router.get("/page-layout", name="api_page_layout_get")
async def page_layout_get(
    request: Request,
    page: str = "admin",
    db: Session = Depends(get_db),
):
    user = require_api_user(request, db)
    page_name = str(page or "admin").strip()[:60]
    repository = PageModuleLayoutRepository(db)
    return {
        "page": page_name,
        "layout": repository.get_layout(user.id, page_name, _user_permissions(request, db, user)),
        "csrf_token": csrf_token(request),
    }


@router.post("/page-layout", name="api_page_layout_save")
async def page_layout_save(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    page_name = str(data.get("page") or "admin").strip()[:60]
    with transaction(db):
        layout, errors = PageModuleLayoutRepository(db).save_layout(
            user.id,
            page_name,
            data.get("layout"),
            _user_permissions(request, db, user),
        )
        if errors:
            raise ApiError(400, "Disposition de page invalide : " + " ".join(errors))
    return {"saved": True, "page": page_name, "layout": layout, "csrf_token": csrf_token(request)}


@router.post("/page-layout/reset", name="api_page_layout_reset")
async def page_layout_reset(request: Request, db: Session = Depends(get_db)):
    data = await request_data(request)
    verify_api_csrf(request, data)
    user = require_api_user(request, db)
    page_name = str(data.get("page") or "admin").strip()[:60]
    repository = PageModuleLayoutRepository(db)
    with transaction(db):
        repository.reset_layout(user.id, page_name)
    return {
        "reset": True,
        "page": page_name,
        "layout": repository.default_layout(page_name, _user_permissions(request, db, user)),
        "csrf_token": csrf_token(request),
    }
