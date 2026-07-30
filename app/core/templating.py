"""Rendu Jinja2 et helpers communs aux vues."""

from pathlib import Path
from urllib.parse import urlencode

from fastapi.templating import Jinja2Templates
from jinja2 import pass_context
from markupsafe import Markup, escape
from starlette.requests import Request

from app import __version__
from app.core.dates import format_local_datetime
from app.core.logging import get_request_id
from app.core.security import csrf_token
from app.domain.log_diff import readable_log_changes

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


@pass_context
def ui_help(context, key: str, default: str = "") -> Markup:  # type: ignore[no-untyped-def]
    """Texte explicatif éditable ET masquable (admin/superadmin).

    - admin/superadmin : toujours émis dans un span éditable (crayon) marqué
      ``data-ui-help`` (oeil de masquage via l'engrenage) ; classe
      ``is-help-hidden`` si actuellement masqué (révélé en grisé en mode perso).
    - autres utilisateurs : texte masqué -> rien ; sinon texte simple.
    """
    value = ui_text(context, key, default)
    hidden = key in (context.get("ui_hidden_texts") or set())
    if context.get("inline_ui_edit_enabled"):
        classes = "ui-editable-text ui-help-text"
        if hidden:
            classes += " is-help-hidden"
        return Markup(
            '<span class="' + classes + '" data-ui-edit-key="'
            + str(escape(key))
            + '" data-ui-edit-default="'
            + str(escape(default))
            + '" data-ui-help>'
            + str(escape(value))
            + "</span>"
        )
    if hidden:
        return Markup("")
    return Markup(str(escape(value)))


templates.env.globals["ui_edit"] = ui_edit
templates.env.globals["ui_help"] = ui_help
templates.env.globals["readable_log_changes"] = readable_log_changes


def _user_permissions(request: Request, user: object | None) -> frozenset[str]:
    """Permissions du rôle de ``user`` pour ce rendu (RBAC, Lot R4).

    Réutilise le résolveur déjà mis en cache sur ``request.state`` par le garde
    de la route (``require_web_user`` → ``get_permission_resolver``) : aucune
    requête SQL supplémentaire dans le cas courant. Si aucun garde n'a encore
    tourné (page sans utilisateur, ex. connexion), une session dédiée est ouverte
    le temps du calcul, comme les autres chargements de ``render`` ci-dessus
    (``_load_ui_texts`` etc.) — jamais d'exception qui casserait le rendu.
    """

    if user is None:
        return frozenset()
    try:
        from app.core.auth import get_permission_resolver
        from app.core.database import SessionLocal

        db = SessionLocal()
        try:
            return get_permission_resolver(request, db).permissions_for(user.role)
        finally:
            db.close()
    except Exception:
        return frozenset()


@pass_context
def user_can(context, permission: str) -> bool:  # type: ignore[no-untyped-def]
    """Vrai si l'utilisateur courant détient ``permission`` (helper de template).

    Lit l'ensemble déjà calculé par ``render()`` (``user_permissions``) — jamais
    de requête depuis le template. Une clé absente du registre renvoie toujours
    faux (même garde-fou que ``PermissionResolver.has``).
    """

    return permission in (context.get("user_permissions") or frozenset())


templates.env.globals["user_can"] = user_can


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

    Libellés **globaux** (défaut < global) pour tout le monde : un admin/superadmin
    renomme un libellé via l'engrenage et le changement s'applique à tous les
    utilisateurs (plus de cascade par rôle / par utilisateur). Toute erreur (DB
    indisponible) retombe sur les valeurs par défaut pour ne jamais casser un rendu.
    """

    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import AppSettingRepository

        db = SessionLocal()
        try:
            return AppSettingRepository(db).ui_texts()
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


def _load_sav_demandes_pending_count() -> int:
    """Nombre de demandes SAV NON TRAITÉES (statut ``nouvelle``) — badge du menu.

    Décision PO P-3 (lot S8) : l'entrée « Demandes SAV » porte un compteur, sur
    le MÊME motif que ``bug_unresolved_count`` ci-dessus. « Non traitée » =
    statut ``nouvelle`` : dès qu'une demande est convertie en dossier (ou
    annulée), elle sort du compteur.

    Compte les demandes DÉJÀ RELEVÉES dans la base principale — pas celles qui
    dorment encore dans la boîte portail : ce badge est rendu sur CHAQUE page, il
    ne doit jamais interroger une seconde base. Sa fraîcheur vient de la relève
    (boucle de fond toutes les ``portal_sav_intake_interval_minutes`` minutes, et
    à l'ouverture de l'écran ``/sav/demandes``). Toute erreur retombe sur 0 : un
    badge ne casse jamais un rendu.
    """
    try:
        from app.core.database import SessionLocal
        from app.domain.repositories.sav import SavRepository

        db = SessionLocal()
        try:
            return SavRepository(db).count(statut="nouvelle")
        finally:
            db.close()
    except Exception:
        return 0


def _load_legacy_pending_reports_count() -> int:
    """Signalements Legacy à traiter, pour le badge de menu (motif ``bug_unresolved_count``).

    Lit la base LEGACY dédiée. Tout échec retombe sur 0 : base Legacy non
    configurée (fonctionnalité éteinte, cas NORMAL), non migrée, ou indisponible —
    un badge de menu ne doit jamais casser le rendu d'une page.
    """
    try:
        from app.application.legacy import pending_reports_count
        from app.domain.legacy_db import legacy_engine
        from app.domain.legacy_repositories.legacy_corrections import (
            SqlLegacyCorrectionRepository,
        )

        engine = legacy_engine()
        if engine is None:
            return 0
        return pending_reports_count(SqlLegacyCorrectionRepository(engine))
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


def _load_hidden_ui_texts() -> set[str]:
    """Clés des textes explicatifs masqués globalement (vide si DB indisponible)."""
    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import AppSettingRepository

        db = SessionLocal()
        try:
            return AppSettingRepository(db).hidden_ui_texts()
        finally:
            db.close()
    except Exception:
        return set()


def render(request: Request, template_name: str, context: dict | None = None):
    # L'utilisateur (s'il existe) est lu AVANT le chargement des libellés : la
    # cascade défaut < global < rôle < utilisateur en dépend.
    user = (context or {}).get("user")
    base_context = {
        "request": request,
        "csrf_token": csrf_token(request),
        "path": route_path,
        "ui_texts": _load_ui_texts(user),
        "ui_hidden_texts": _load_hidden_ui_texts(),
        "app_version": __version__,
        "sync_status_label": _load_sync_status_label(),
        # Lot 6 (signalement utilisateur) : request_id courant capturable dans le
        # formulaire "Signaler un bug", pour relier un signalement a une trace serveur.
        "current_request_id": get_request_id(),
    }
    if context:
        base_context.update(context)
    user_permissions = _user_permissions(request, user)
    base_context["user_permissions"] = user_permissions
    base_context["ui_customizer_enabled"] = bool(user is not None)
    # RBAC (Lot R4) : édition inline des libellés = permission ``libelles.editer``
    # (admin+superadmin au seed) au lieu du nom de rôle en dur — un rôle
    # personnalisé qui la détient l'obtient aussi désormais.
    base_context["inline_ui_edit_enabled"] = "libelles.editer" in user_permissions
    if "journal.consulter" in user_permissions:
        base_context.setdefault("bug_unresolved_count", _load_bug_unresolved_count())
    else:
        base_context.setdefault("bug_unresolved_count", 0)
    # Compteur du menu « Demandes SAV » (P-3, lot S8) : chargé UNIQUEMENT pour
    # qui voit l'entrée (``rma.view``) — même conditionnement que le badge des
    # bugs, donc aucune requête supplémentaire pour un rôle qui n'y a pas droit.
    if "rma.view" in user_permissions:
        base_context.setdefault(
            "sav_demandes_pending_count", _load_sav_demandes_pending_count()
        )
    else:
        base_context.setdefault("sav_demandes_pending_count", 0)

    # Badge « Corrections Legacy » : chargé UNIQUEMENT pour qui détient la
    # permission, comme le badge des bugs — pas de requête Legacy sur chaque page
    # rendue pour un rôle qui n'a rien à en faire.
    if "legacy.corriger" in user_permissions:
        base_context.setdefault(
            "legacy_pending_reports_count", _load_legacy_pending_reports_count()
        )
    else:
        base_context.setdefault("legacy_pending_reports_count", 0)
    return templates.TemplateResponse(name=template_name, request=request, context=base_context)
