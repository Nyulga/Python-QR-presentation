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
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from app import __version__
from app.core.config import Settings, get_settings
from app.core.logging import get_request_id
from app.core.templating import route_path, templates
from app.domain.portal.entities import PasswordChangeOutcome, SessionContext
from app.domain.portal.errors import SavRequestRejectedError
from app.domain.portal.rules import ASSET_TYPE_BUNDLE, normalize_username
from app.portal_web.composition import PortalWebServices, get_portal_web_services
from app.portal_web.fiche import (
    bundle_assets_by_family,
    sanitize_public_bundle,
    sanitize_public_product,
)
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

# Messages UNIQUES côté client (anti-énumération, spec §9.2/§9.4/§11).
GENERIC_LOGIN_ERROR = "Identifiant ou mot de passe incorrect."
GENERIC_NOT_FOUND_MESSAGE = "Produit introuvable ou non accessible."
RATE_LIMIT_MESSAGE = "Trop de tentatives. Réessayez dans quelques minutes."
CSRF_ERROR_MESSAGE = "Le formulaire a expiré. Merci de réessayer."
# UN SEUL chemin générique pour « inexistant / révoqué / autre entreprise /
# refus de débit / miroir non synchronisé » : redirection home + message.
GENERIC_NOT_FOUND_REDIRECT = "/client?result=notfound"


def _unavailable() -> PlainTextResponse:
    """Portail désactivé : 404 neutre (la fonctionnalité « n'existe pas »)."""

    return PlainTextResponse("Page introuvable.", status_code=404)


def _base_context(request: Request, title: str) -> dict:
    """Contexte minimal attendu par ``base.html`` (chrome intranet désactivé).

    Porte aussi ``sav_enabled`` (lot S8) : la navigation d'onglets partagée
    n'affiche « Demande SAV » que si le canal est ouvert — sinon la route
    répondrait 404 et le lien serait mort.
    """

    return {
        "sav_enabled": get_settings().portal_sav_enabled,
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
        search_message=(
            GENERIC_NOT_FOUND_MESSAGE
            if request.query_params.get("result") == "notfound"
            else None
        ),
    )
    return templates.TemplateResponse(
        name="portal/home.html", request=request, context=context
    )


# ---------------------------------------------------------------------------
# Recherche par numéro de série + fiche (Lot 4)
# ---------------------------------------------------------------------------


@router.post("/client/search")
async def portal_search_submit(
    request: Request,
    serial: str = Form(""),
    csrf_token: str = Form(""),
) -> Response:
    """Recherche EXACTE d'une série (POST/Redirect/GET — spec §8/§9.4).

    Succès → redirection vers l'identifiant OPAQUE ``/client/assets/{id}`` (la
    série n'apparaît JAMAIS dans une URL). Tout le reste (inexistant, révoqué,
    autre entreprise, refus de débit) → MÊME redirection générique.
    """

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    # Limiteurs AVANT tout accès base (spec §11 : 20/session + 40/IP sur 10 min).
    # Réponse = MÊME générique que « introuvable » : un refus de débit ne doit
    # pas être distinguable d'une absence de droit (anti-énumération).
    session_allowed = services.search_session_limiter.allow(
        context_session.session.token_hash
    )
    ip_allowed = services.search_ip_limiter.allow(client_ip(request))
    if not (session_allowed and ip_allowed):
        logger.info(
            "Recherche portail rate-limitée (compte id=%s).", context_session.account.id
        )
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    token = read_session_token(request, settings)
    if not session_csrf_ok(settings.secret_key, token, csrf_token):
        return PlainTextResponse("Requête invalide.", status_code=403)

    ip_hash, user_agent_hash = client_fingerprints(request, settings)
    access = services.assets.resolve_serial(
        context_session.account.organization_id,
        serial,
        account_id=context_session.account.id,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
        request_id=get_request_id(),
    )
    if access is None:
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)
    return RedirectResponse(
        f"/client/assets/{access.portal_asset_id}", status_code=303
    )


@router.get("/client/assets/{portal_asset_id}")
async def portal_asset_view(request: Request, portal_asset_id: str) -> Response:
    """Fiche d'un asset autorisé — REVÉRIFIE le droit à chaque affichage (spec §8).

    Le droit doit exister, être actif et appartenir à l'entreprise du compte ;
    sinon (y compris identifiant opaque d'une autre entreprise) : redirection
    générique, indistinguable d'une recherche infructueuse. La fiche est rendue
    depuis les lecteurs MIROIR (mêmes données que la fiche QR publique),
    expurgée des clés sensibles (A9) AVANT tout rendu.
    """

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    # Limiteur PAR SESSION (durcissement C7 point 2, arbitrage coordinateur
    # post-C5) : borne la croissance du journal d'audit sous martèlement d'un
    # compte authentifié. Refus = MÊME redirection générique que « introuvable »
    # (anti-énumération, pas un statut distinctif côté client) — AVANT tout
    # accès aux droits/miroir, même patron que la recherche.
    if not services.asset_view_session_limiter.allow(context_session.session.token_hash):
        logger.info(
            "Affichage de fiche portail rate-limité (compte id=%s).",
            context_session.account.id,
        )
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    ip_hash, user_agent_hash = client_fingerprints(request, settings)
    access = services.assets.authorize_view(
        context_session.account.organization_id,
        portal_asset_id,
        account_id=context_session.account.id,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
        request_id=get_request_id(),
    )
    if access is None:
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    if access.asset_type == ASSET_TYPE_BUNDLE:
        fiche = services.read_bundle(access.normalized_serial)
        if fiche is None:  # droit posé mais miroir pas encore synchronisé
            return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)
        bundle = sanitize_public_bundle(fiche)
        context = _base_context(request, f"Espace client - Bundle {bundle['serial']}")
        context.update(
            serial=str(bundle.get("serial") or ""),
            bundle=bundle,
            assets_by_family=bundle_assets_by_family(services.read_assets, bundle),
            portal_view=True,  # coupe les liens /product?sn= du gabarit partagé
        )
        return templates.TemplateResponse(
            name="public/bundle.html", request=request, context=context
        )

    fiche = services.read_product(access.normalized_serial)
    if fiche is None:
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)
    product = sanitize_public_product(fiche)
    context = _base_context(request, "Espace client - Fiche produit")
    context.update(
        serial=str(product.get("serial") or ""),
        product=product,
        public_assets=services.read_assets(
            int(product.get("product_family_id") or 0), product
        ),
        mirror_public=True,  # même vue publique que la fiche QR (spec §9.5)
        portal_view=True,
    )
    return templates.TemplateResponse(
        name="product/show.html", request=request, context=context
    )


# ---------------------------------------------------------------------------
# Catalogue client : listes Produits / Bons de livraison (Lot 4)
# ---------------------------------------------------------------------------


def _parse_page(request: Request) -> int:
    """Numéro de page depuis la query string : défensif (jamais < 1, jamais d'exception)."""

    try:
        return max(1, int(request.query_params.get("page", "1")))
    except (TypeError, ValueError):
        return 1


def _query_builder(request: Request):
    """Fabrique une fonction Jinja ``query_builder(sort=..., dir=..., page=...)``.

    Reconstruit la query string COURANTE avec les overrides fournis (valeur
    vide/``None`` = suppression du paramètre) — sert les liens de tri/pagination
    sans jamais perdre la recherche/le tri en cours.
    """

    base = dict(request.query_params)

    def build(**overrides: object) -> str:
        params = dict(base)
        for key, value in overrides.items():
            if value in (None, ""):
                params.pop(key, None)
            else:
                params[key] = str(value)
        return "?" + urlencode(params) if params else ""

    return build


@router.get("/client/products")
async def portal_products(request: Request) -> Response:
    """Onglet Produits : produits accessibles, tri/filtre/pagination en GET.

    Colonnes = UNIQUEMENT la liste blanche publiée au miroir (spec §9.5) ;
    tri/recherche portent exclusivement sur ces colonnes (``PortalCatalogService``).
    """

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    # Limiteurs AVANT tout accès base (spec §11), même refus générique que la
    # recherche/fiche — pas de statut distinctif côté client.
    if not (
        services.products_list_session_limiter.allow(context_session.session.token_hash)
        and services.products_list_ip_limiter.allow(client_ip(request))
    ):
        logger.info(
            "Liste produits portail rate-limitée (compte id=%s).",
            context_session.account.id,
        )
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    result = services.catalog.list_products(
        context_session.account.organization_id,
        search=request.query_params.get("q", ""),
        sort=request.query_params.get("sort", ""),
        direction=request.query_params.get("dir", "asc"),
        page=_parse_page(request),
    )
    context = _base_context(request, "Espace client - Produits")
    context.update(
        active_tab="products",
        result=result,
        query_builder=_query_builder(request),
    )
    return templates.TemplateResponse(
        name="portal/products.html", request=request, context=context
    )


@router.get("/client/delivery-notes")
async def portal_delivery_notes(request: Request) -> Response:
    """Onglet Bons de livraison : BL visibles (≥1 ligne accessible), même patron que Produits."""

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    if not (
        services.delivery_notes_list_session_limiter.allow(context_session.session.token_hash)
        and services.delivery_notes_list_ip_limiter.allow(client_ip(request))
    ):
        logger.info(
            "Liste BL portail rate-limitée (compte id=%s).", context_session.account.id
        )
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    result = services.catalog.list_delivery_notes(
        context_session.account.organization_id,
        search=request.query_params.get("q", ""),
        sort=request.query_params.get("sort", ""),
        direction=request.query_params.get("dir", "asc"),
        page=_parse_page(request),
    )
    context = _base_context(request, "Espace client - Packing lists")
    context.update(
        active_tab="delivery_notes",
        result=result,
        query_builder=_query_builder(request),
    )
    return templates.TemplateResponse(
        name="portal/delivery_notes.html", request=request, context=context
    )


@router.get("/client/delivery-notes/{serial}")
async def portal_delivery_note_detail_view(request: Request, serial: str) -> Response:
    """Détail d'un BL — REVÉRIFIE les lignes accessibles à chaque affichage.

    Le n° de BL est PUBLIABLE en URL (il figure sur le papier remis au client,
    contrairement à une série produit) : la protection vient de la
    revérification systématique côté service (``read_public_delivery_note_detail``,
    Lot 3), pas de l'opacité de l'identifiant. ``None`` → MÊME redirection
    générique que « introuvable » (bon inexistant, révoqué, ou d'une autre
    entreprise : indistinguables).
    """

    services = get_portal_web_services()
    if services is None:
        return _unavailable()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    if not (
        services.delivery_note_detail_session_limiter.allow(context_session.session.token_hash)
        and services.delivery_note_detail_ip_limiter.allow(client_ip(request))
    ):
        logger.info(
            "Détail BL portail rate-limité (compte id=%s).", context_session.account.id
        )
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    note = services.catalog.delivery_note_detail(
        context_session.account.organization_id, serial
    )
    if note is None:
        return RedirectResponse(GENERIC_NOT_FOUND_REDIRECT, status_code=303)

    context = _base_context(request, f"Espace client - Packing list {note.get('serial', '')}")
    context.update(active_tab="delivery_notes", note=note)
    return templates.TemplateResponse(
        name="portal/delivery_note_detail.html", request=request, context=context
    )


# ---------------------------------------------------------------------------
# Canal d'entrée SAV (lot S8) — dépôt d'une demande par un client AUTHENTIFIÉ
#
# ⛔ Décision PO D9, la promesse centrale du lot : ce formulaire dépose une
# demande dans une BOÎTE AUX LETTRES (base portail). Il ne crée aucun dossier
# SAV, aucun numéro ``RMA-AAAA-XXXXXX``, et n'appelle AUCUNE route ni API de
# l'intranet. C'est l'intranet qui viendra relever la boîte, puis un humain qui
# décidera de convertir.
#
# Après dépôt (décision PO P-2), la page dit « Demande reçue » et RIEN de plus :
# ni statut, ni numéro, ni historique. Le client ne doit rien apprendre de
# l'organisation interne du SAV.
#
# ⚠️ C'est la SEULE surface de l'application publique qui accepte un fichier :
# plafond de corps DÉDIÉ (``BodyLimitMiddleware(path_overrides=…)`` posé dans
# ``app/public_main.py``), lecture BORNÉE fichier par fichier ici, et toutes les
# validations de contenu dans le cas d'usage.
# ---------------------------------------------------------------------------

SAV_NO_PRODUCT_MESSAGE = (
    "Aucun produit n'est rattaché à votre espace client pour le moment."
)


def _text_field(form, name: str) -> str:
    """Valeur TEXTE d'un champ de formulaire multipart, ``""`` sinon.

    Un client peut envoyer n'importe quel champ comme FICHIER : ``form.get()``
    renverrait alors un ``UploadFile``, dont un ``str()`` naïf donnerait une
    représentation Python (« <starlette.datastructures.UploadFile … > ») assez
    courte pour passer les contrôles de longueur et finir stockée en base. On
    n'accepte donc que les valeurs réellement textuelles.
    """

    value = form.get(name)
    return value if isinstance(value, str) else ""


def _sav_services() -> PortalWebServices | None:
    """Services du portail si le canal SAV est OUVERT, ``None`` sinon.

    Deux conditions, un seul résultat : portail configuré (comme toute route
    ``/client*``) ET interrupteur ``APSYS_PORTAL_SAV_ENABLED`` à ON (brief §8 —
    le PO décide QUAND ouvrir le canal). Canal fermé = 404 neutre, comme si la
    fonctionnalité n'était pas déployée.
    """

    services = get_portal_web_services()
    if services is None or not get_settings().portal_sav_enabled:
        return None
    return services


def _render_sav(
    request: Request,
    settings: Settings,
    services: PortalWebServices,
    context_session: SessionContext,
    *,
    error: str | None = None,
    received: bool = False,
    status_code: int = 200,
) -> Response:
    """Rend le formulaire de dépôt (ou l'accusé « Demande reçue » seul).

    Le sélecteur ne propose QUE les produits de l'entreprise du compte connecté,
    désignés par leur identifiant OPAQUE — la série n'est jamais une clé
    acceptée en entrée. Le rattachement est de toute façon REVÉRIFIÉ au POST à
    partir de la session : ce sélecteur est une commodité, pas un contrôle.

    ⚠️ La liste est COMPLÈTE, jamais tronquée : un client ne doit pas se voir
    refuser une demande sur un produit qui lui appartient parce qu'il sort d'un
    top-N silencieux. Le revers est déclaré dans la note de livraison : au-delà de
    quelques centaines de produits, ce `<select>` devient lourd et un sélecteur
    avec recherche serait nécessaire.
    """

    products = sorted(
        services.assets.list_products(context_session.account.organization_id),
        key=lambda row: row.normalized_serial,
    )
    context = _base_context(request, "Espace client - Demande SAV")
    context.update(
        active_tab="sav",
        account_username=context_session.account.username_normalized,
        csrf_form_token=session_csrf_token(
            settings.secret_key, read_session_token(request, settings)
        ),
        products=[
            {"portal_asset_id": row.portal_asset_id, "serial": row.normalized_serial}
            for row in products
        ],
        max_photos=settings.portal_sav_max_photos,
        max_photo_mb=settings.portal_sav_photo_max_bytes // (1024 * 1024),
        error=error,
        received=received,
        no_product_message=SAV_NO_PRODUCT_MESSAGE if not products else None,
    )
    return templates.TemplateResponse(
        name="portal/sav.html", request=request, context=context, status_code=status_code
    )


@router.get("/client/sav")
async def portal_sav_form(request: Request) -> Response:
    """Formulaire de demande SAV (session obligatoire ; 404 si canal fermé)."""

    services = _sav_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)
    return _render_sav(
        request,
        settings,
        services,
        context_session,
        received=request.query_params.get("recu") == "1",
    )


@router.post("/client/sav")
async def portal_sav_submit(request: Request) -> Response:
    """Dépose la demande : limiteurs → CSRF → lecture bornée → cas d'usage → PRG.

    Aucune validation de contenu ici (SRP) : le cas d'usage
    ``PortalSavRequestService.submit`` porte le rattachement, les bornes de
    saisie, le quota et le contrôle des photos SUR LEUR CONTENU RÉEL. La seule
    précaution prise ici est la LECTURE BORNÉE de chaque fichier — ne jamais
    charger en mémoire un flux entrant sans plafond.
    """

    services = _sav_services()
    if services is None:
        return _unavailable()
    settings = get_settings()
    context_session = _current_context(request, services)
    if context_session is None:
        return _redirect_login()
    if context_session.account.force_password_change:
        return RedirectResponse("/client/password", status_code=303)

    # Limiteurs AVANT toute lecture du corps (spec §11) : un martèlement ne doit
    # pas même faire parser 37 Mo de multipart. Le refus ne dit ni le seuil ni
    # le compteur, et ne contient aucune donnée saisie par le client.
    if not (
        services.sav_session_limiter.allow(context_session.session.token_hash)
        and services.sav_ip_limiter.allow(client_ip(request))
    ):
        logger.info(
            "Dépôt SAV portail rate-limité (compte id=%s).", context_session.account.id
        )
        return _render_sav(
            request,
            settings,
            services,
            context_session,
            error=RATE_LIMIT_MESSAGE,
            status_code=429,
        )

    form = await request.form()
    token = read_session_token(request, settings)
    if not session_csrf_ok(settings.secret_key, token, _text_field(form, "csrf_token")):
        return _render_sav(
            request,
            settings,
            services,
            context_session,
            error=CSRF_ERROR_MESSAGE,
            status_code=403,
        )

    # LECTURE BORNÉE : au plus « plafond + 1 » octets par fichier. Le « + 1 »
    # garde une photo pile au plafond distinguable d'une photo trop grosse, que
    # le cas d'usage refusera. Les emplacements laissés vides par le navigateur
    # sont ignorés (contenu nul), pas comptés comme des photos.
    read_cap = settings.portal_sav_photo_max_bytes + 1
    photos: list[tuple[bytes, str | None]] = []
    for upload in form.getlist("photos"):
        if not hasattr(upload, "read"):
            continue
        content = await upload.read(read_cap)
        if content:
            photos.append((content, getattr(upload, "filename", "") or None))

    # ÉTANCHÉITÉ : le droit est résolu À PARTIR DE LA SESSION (organisation du
    # compte connecté) — jamais à partir d'un identifiant seul. Un identifiant
    # forcé, révoqué ou d'une AUTRE entreprise renvoie ``None``, indistinguable
    # d'un identifiant inconnu.
    ip_hash, user_agent_hash = client_fingerprints(request, settings)
    access = services.assets.authorize_view(
        context_session.account.organization_id,
        _text_field(form, "portal_asset_id"),
        account_id=context_session.account.id,
        ip_hash=ip_hash,
        user_agent_hash=user_agent_hash,
        request_id=get_request_id(),
    )

    try:
        services.sav_requests.submit(
            context_session.account,
            access,
            contact_name=_text_field(form, "contact_name"),
            contact_email=_text_field(form, "contact_email"),
            contact_phone=_text_field(form, "contact_phone"),
            problem=_text_field(form, "probleme"),
            photos=photos,
            ip_hash=ip_hash,
            user_agent_hash=user_agent_hash,
            request_id=get_request_id(),
        )
    except SavRequestRejectedError as exc:
        return _render_sav(
            request, settings, services, context_session, error=str(exc), status_code=200
        )

    # POST/Redirect/GET : « Demande reçue » et rien d'autre (P-2). Aucun
    # identifiant de demande, aucun statut, aucun numéro dans l'URL ni la page.
    return RedirectResponse("/client/sav?recu=1", status_code=303)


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
