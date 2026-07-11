"""Routes publiques du portail client (``/client/*``) — présentation pure.

Couche : présentation. Traduit HTTP ↔ cas d'usage (``app/application/portal``)
sans AUCUNE logique métier ni SQL : validation de formulaire, limiteurs,
cookies, CSRF, rendu Jinja. Toutes les routes sont hors schéma OpenAPI
(``include_in_schema=False`` au niveau du routeur — spec §8).

Sécurité portée ici (spec §9/§10/§11) :
- message de connexion UNIQUE quel que soit l'échec (« Identifiant ou mot de
  passe incorrect. ») — l'issue détaillée n'existe que dans l'audit ;
- limiteurs AVANT tout accès base (IP puis identifiant pour la connexion,
  session pour le mot de passe) ; les refus rate-limit ne s'écrivent PAS en
  base (pas d'amplification sous attaque) — journal applicatif seulement ;
- CSRF : double-soumission (avant session) / jeton dérivé de la session ;
- ``force_password_change`` : tout ``/client*`` redirige vers le changement de
  mot de passe tant que le temporaire n'a pas été remplacé ;
- rotation de session à la connexion (session neuve) et après changement de
  mot de passe.

Portail non configuré (``APSYS_PORTAL_DB_*`` absent) : 404 uniforme.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Form, Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from app import __version__
from app.core.config import Settings, get_settings
from app.core.logging import get_request_id
from app.core.templating import route_path, templates
from app.domain.portal.entities import PasswordChangeOutcome, SessionContext
from app.domain.portal.rules import normalize_username
from app.portal_web.composition import PortalWebServices, get_portal_web_services
from app.portal_web.http import (
    clear_session_cookie,
    client_fingerprints,
    client_ip,
    csrf_cookie_name,
    csrf_cookie_value,
    double_submit_ok,
    read_session_token,
    session_csrf_ok,
    session_csrf_token,
    set_csrf_cookie,
    set_session_cookie,
)

logger = logging.getLogger(__name__)

router = APIRouter(include_in_schema=False)

# Messages UNIQUES côté client (anti-énumération, spec §9.2/§11).
GENERIC_LOGIN_ERROR = "Identifiant ou mot de passe incorrect."
RATE_LIMIT_MESSAGE = "Trop de tentatives. Réessayez dans quelques minutes."
CSRF_ERROR_MESSAGE = "Le formulaire a expiré. Merci de réessayer."


def _unavailable() -> PlainTextResponse:
    """Portail désactivé : 404 neutre (la fonctionnalité « n'existe pas »)."""

    return PlainTextResponse("Page introuvable.", status_code=404)


def _base_context(request: Request, title: str) -> dict:
    """Contexte minimal attendu par ``base.html`` (chrome intranet désactivé)."""

    return {
        "request": request,
        "title": title,
        "body_class": "public-product-page portal-page",
        "csrf_token": "",  # jamais le jeton portail dans l'attribut DOM global
        "path": route_path,
        "ui_texts": {},
        "inline_ui_edit_enabled": False,
        "app_version": __version__,
        "sync_status_label": "",
        "user": None,
        "role": "",
    }


def _render_login(
    request: Request,
    settings: Settings,
    *,
    error: str | None = None,
    status_code: int = 200,
) -> Response:
    """Rend la page de connexion en garantissant le cookie CSRF anonyme.

    ⚠️ ``TemplateResponse`` rend le gabarit À LA CONSTRUCTION : la valeur CSRF
    doit être dans le contexte AVANT, et le cookie se pose sur la réponse APRÈS
    (d'où ``csrf_cookie_value`` / ``set_csrf_cookie`` en deux temps).
    """

    csrf_value, must_set_cookie = csrf_cookie_value(request, settings)
    context = _base_context(request, "Espace client - Connexion")
    context["csrf_form_token"] = csrf_value
    context["error"] = error
    response = templates.TemplateResponse(
        name="portal/login.html", request=request, context=context, status_code=status_code
    )
    if must_set_cookie:
        set_csrf_cookie(response, settings, csrf_value)
    return response


def _current_context(request: Request, services: PortalWebServices) -> SessionContext | None:
    """Session validée du cookie courant, ou ``None`` (cause muette)."""

    token = read_session_token(request, get_settings())
    return services.sessions.validate(token)


def _redirect_login() -> RedirectResponse:
    return RedirectResponse("/client/login", status_code=303)


# ---------------------------------------------------------------------------
# Connexion / déconnexion
# ---------------------------------------------------------------------------


@router.get("/client/login")
async def portal_login_form(request: Request) -> Response:
    """Formulaire de connexion (redirige vers l'espace si déjà connecté)."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    if _current_context(request, services) is not None:
        return RedirectResponse("/client", status_code=303)
    return _render_login(request, get_settings())


@router.post("/client/login")
async def portal_login_submit(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    csrf_token: str = Form(""),
) -> Response:
    """Tentative de connexion : limiteurs → CSRF → authentification → session."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    settings = get_settings()

    # 1) Limiteurs AVANT tout accès base (spec §11). Refus SANS écriture en
    # base : le journal applicatif suffit (pas d'amplification sous attaque).
    ip = client_ip(request)
    normalized = normalize_username(username)
    ip_allowed = services.login_ip_limiter.allow(ip)
    user_allowed = services.login_user_limiter.allow(normalized) if normalized else True
    if not (ip_allowed and user_allowed):
        logger.info("Connexion portail rate-limitée (ip=%s, identifiant=%s).", ip, bool(normalized))
        return _render_login(request, settings, error=RATE_LIMIT_MESSAGE, status_code=429)

    # 2) CSRF de pré-session (double-soumission).
    if not double_submit_ok(request.cookies.get(csrf_cookie_name(settings), ""), csrf_token):
        return _render_login(request, settings, error=CSRF_ERROR_MESSAGE, status_code=403)

    # 3) Authentification (message UNIQUE quel que soit l'échec).
    ip_hash, user_agent_hash = client_fingerprints(request, settings)
    result = services.authentication.authenticate(
        username,
        password,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
        request_id=get_request_id(),
    )
    if not result.is_success or result.account is None:
        return _render_login(request, settings, error=GENERIC_LOGIN_ERROR, status_code=200)

    # 4) Session NEUVE (rotation à la connexion, spec §10.2).
    token = services.sessions.open_session(
        result.account.id, ip_hash=ip_hash, user_agent_hash=user_agent_hash
    )
    if token is None:  # défense en profondeur (compte désactivé entre-temps)
        return _render_login(request, settings, error=GENERIC_LOGIN_ERROR, status_code=200)

    target = "/client/password" if result.must_change_password else "/client"
    response = RedirectResponse(target, status_code=303)
    set_session_cookie(response, settings, token)
    return response


@router.post("/client/logout")
async def portal_logout(request: Request, csrf_token: str = Form("")) -> Response:
    """Déconnexion : révoque la session et efface le cookie (idempotent)."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    token = read_session_token(request, settings)

    if services.sessions.validate(token) is not None:
        # Une session VIVANTE ne se révoque que via son propre jeton CSRF.
        if not session_csrf_ok(settings.secret_key, token, csrf_token):
            return PlainTextResponse("Requête invalide.", status_code=403)
        ip_hash, user_agent_hash = client_fingerprints(request, settings)
        services.sessions.close(
            token,
            request_id=get_request_id(),
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
        )

    response = _redirect_login()
    clear_session_cookie(response, settings)
    return response


# ---------------------------------------------------------------------------
# Espace client (tableau de bord minimal — la recherche arrive au Lot 4)
# ---------------------------------------------------------------------------


@router.get("/client")
async def portal_home(request: Request) -> Response:
    """Tableau de bord client (session obligatoire, temporaire à remplacer d'abord)."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    settings = get_settings()
    organization = services.organizations.get_by_id(context_session.account.organization_id)
    context = _base_context(request, "Espace client")
    context.update(
        account_username=context_session.account.username_normalized,
        organization_name=organization.display_name if organization else "",
        csrf_form_token=session_csrf_token(
            settings.secret_key, read_session_token(request, settings)
        ),
        password_changed=request.query_params.get("changed") == "1",
    )
    return templates.TemplateResponse(
        name="portal/home.html", request=request, context=context
    )


# ---------------------------------------------------------------------------
# Changement de mot de passe
# ---------------------------------------------------------------------------


def _render_password(
    request: Request,
    settings: Settings,
    context_session: SessionContext,
    *,
    errors: list[str] | None = None,
    status_code: int = 200,
) -> Response:
    context = _base_context(request, "Espace client - Mot de passe")
    context.update(
        account_username=context_session.account.username_normalized,
        must_change=context_session.account.force_password_change,
        errors=errors or [],
        csrf_form_token=session_csrf_token(
            settings.secret_key, read_session_token(request, settings)
        ),
    )
    return templates.TemplateResponse(
        name="portal/password.html", request=request, context=context, status_code=status_code
    )


@router.get("/client/password")
async def portal_password_form(request: Request) -> Response:
    """Formulaire de changement de mot de passe (aussi la cible du temporaire)."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    return _render_password(request, get_settings(), context_session)


@router.post("/client/password")
async def portal_password_submit(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    new_password_confirm: str = Form(""),
    csrf_token: str = Form(""),
) -> Response:
    """Changement de mot de passe : limiteur session → CSRF → cas d'usage → rotation."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()

    # Limiteur par SESSION (spec §11 : 5 tentatives / heure).
    if not services.password_limiter.allow(context_session.session.token_hash):
        return _render_password(
            request, settings, context_session, errors=[RATE_LIMIT_MESSAGE], status_code=429
        )

    token = read_session_token(request, settings)
    if not session_csrf_ok(settings.secret_key, token, csrf_token):
        return _render_password(
            request, settings, context_session, errors=[CSRF_ERROR_MESSAGE], status_code=403
        )

    # Confirmation : règle d'ERGONOMIE locale au formulaire (le cas d'usage n'a
    # pas à connaître le champ « confirmation »).
    if new_password != new_password_confirm:
        return _render_password(
            request,
            settings,
            context_session,
            errors=["La confirmation ne correspond pas au nouveau mot de passe."],
        )

    ip_hash, user_agent_hash = client_fingerprints(request, settings)
    result = services.authentication.change_password(
        context_session.account.id,
        current_password,
        new_password,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
        request_id=get_request_id(),
    )
    if result.outcome is PasswordChangeOutcome.INVALID_CURRENT:
        return _render_password(
            request, settings, context_session, errors=["Mot de passe actuel incorrect."]
        )
    if result.outcome is PasswordChangeOutcome.WEAK_PASSWORD:
        return _render_password(
            request,
            settings,
            context_session,
            errors=["Nouveau mot de passe refusé : " + ", ".join(result.policy_errors) + "."],
        )

    # Succès : les anciennes sessions sont déjà invalides (bump atomique de
    # session_version) — on ouvre la session NEUVE de l'utilisateur courant.
    new_token = services.sessions.rotate(
        token,
        context_session.account.id,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
    )
    if new_token is None:  # compte devenu inutilisable entre-temps
        response = _redirect_login()
        clear_session_cookie(response, settings)
        return response
    response = RedirectResponse("/client?changed=1", status_code=303)
    set_session_cookie(response, settings, new_token)
    return response
