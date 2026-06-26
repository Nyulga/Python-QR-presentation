"""Rendu Jinja2 et helpers communs aux vues."""

from pathlib import Path
from urllib.parse import urlencode

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from markupsafe import Markup, escape
from starlette.requests import Request

from app import __version__
from app.core.config import get_settings
from app.core.dates import format_local_datetime
from app.core.security import csrf_token

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)
templates.env.filters["local_datetime"] = format_local_datetime


@pass_context
def ui_text(context, key: str, default: str = "") -> str:  # type: ignore[no-untyped-def]
    values = context.get("ui_texts", {})
    if isinstance(values, dict):
        return str(values.get(key, default))
    return default


templates.env.globals["ui_text"] = ui_text


@pass_context
def ui_edit(context, key: str, default: str = "") -> Markup:  # type: ignore[no-untyped-def]
    value = ui_text(context, key, default)
    if context.get("inline_ui_edit_enabled"):
        return Markup(
            '<span class="ui-editable-text" data-ui-edit-key="'
            + str(escape(key))
            + '" data-ui-edit-default="'
            + str(escape(default))
            + '">'
            + str(escape(value))
            + "</span>"
        )
    return Markup(str(escape(value)))


templates.env.globals["ui_edit"] = ui_edit


def route_path(path: str, **params: object) -> str:
    cleaned = {
        key: value
        for key, value in params.items()
        if value is not None and str(value) != ""
    }
    if not cleaned:
        return path
    return f"{path}?{urlencode(cleaned, doseq=True)}"


def _load_ui_texts(user: object | None = None) -> dict[str, str]:
    """Charge les libellés d'interface pour le rendu.

    Si un utilisateur est connecté, applique la cascade défaut < global < rôle <
    utilisateur (``resolved_ui_texts``) ; sinon (pages publiques/connexion),
    renvoie les libellés globaux. Toute erreur (DB indisponible) retombe sur les
    valeurs par défaut pour ne jamais casser un rendu.
    """

    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import AppSettingRepository

        db = SessionLocal()
        try:
            repo = AppSettingRepository(db)
            if user is None:
                return repo.ui_texts()
            user_id = getattr(user, "id", None)
            role = getattr(user, "role", None)
            return repo.resolved_ui_texts(user_id, role)
        finally:
            db.close()
    except Exception:
        try:
            from app.domain.repositories import AppSettingRepository

            return AppSettingRepository.default_ui_texts()
        except Exception:
            return {}


def _load_bug_unresolved_count() -> int:
    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import ErrorLogRepository

        db = SessionLocal()
        try:
            return ErrorLogRepository(db).count(only_unresolved=True)
        finally:
            db.close()
    except Exception:
        return 0


def _load_sync_status_label() -> str:
    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import AppSettingRepository

        db = SessionLocal()
        try:
            settings = AppSettingRepository(db).mirror_sync_settings()
        finally:
            db.close()
    except Exception:
        return "Synchro SQL : local"

    status = str(settings.get("last_status") or "").strip()
    last_run_at = str(settings.get("last_run_at") or "").strip()
    if last_run_at:
        prefix = "Derniere synchro"
        suffix = f" ({status})" if status else ""
        return f"{prefix} : {format_local_datetime(last_run_at)}{suffix}"
    if settings.get("enabled"):
        return "Synchro SQL : en attente"
    return "Synchro SQL : local"


def render(request: Request, template_name: str, context: dict | None = None):
    # L'utilisateur (s'il existe) est lu AVANT le chargement des libellés : la
    # cascade défaut < global < rôle < utilisateur en dépend.
    user = (context or {}).get("user")
    base_context = {
        "request": request,
        "csrf_token": csrf_token(request),
        "path": route_path,
        "ui_texts": _load_ui_texts(user),
        "app_version": __version__,
        "sync_status_label": _load_sync_status_label(),
        "directus_admin_url": get_settings().directus_admin_url,
    }
    if context:
        base_context.update(context)
    user_role = getattr(user, "role", None)
    base_context["ui_customizer_enabled"] = bool(user is not None)
    base_context["inline_ui_edit_enabled"] = bool(user_role in {"superadmin", "admin"})
    if user_role == "superadmin":
        base_context.setdefault("bug_unresolved_count", _load_bug_unresolved_count())
    else:
        base_context.setdefault("bug_unresolved_count", 0)
    return templates.TemplateResponse(name=template_name, request=request, context=base_context)
