"""Mini-application publique de consultation QR.

Cette app est prevue pour etre exposee via HTTPS/reverse proxy. Elle ne charge
pas les routes intranet, ne se connecte pas a la base principale et lit
uniquement la table publique de la base miroir. Le portail client (mission
« espace client ») s'appuie en plus sur la base portail dediee apsys_qr_portal
(APSYS_PORTAL_DB_*) — jamais sur la base principale.
"""

from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import (
    JSONResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)

from app import __version__
from app.core.config import get_settings
from app.core.logging import (
    build_error_record,
    configure_logging,
    get_request_id,
    new_request_id,
)
from app.core.body_limit import BodyLimitMiddleware
from app.core.middleware import SecurityHeadersMiddleware
from app.core.rate_limit import RateLimiter
from app.core.schema_validation import (
    SchemaValidationError,
    validate_mirror_schema,
    validate_portal_schema,
)
from app.core.production_config_validation import (
    ConfigValidationError,
    validate_production_config,
)
from app.core.security import normalize_serial
from app.core.templating import route_path, templates
from app.domain.portal_db import portal_engine
from app.portal_web.composition import get_portal_web_services
from app.domain.public_mirror import (
    mirror_public_engine,
    read_public_asset_content,
    read_public_assets,
    read_public_bundle_by_token,
    read_public_product_by_token,
    read_public_rma_by_token,
    read_public_rma_comments,
    read_public_token_by_serial,
)
from app.domain.services.public_token import is_valid_public_token
from app.portal_web.http import double_submit_ok
from app.portal_web.routes import router as portal_router

settings = get_settings()
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
configure_logging()
logger = logging.getLogger(__name__)
product_limiter = RateLimiter(
    settings.public_api_attempts_per_window,
    settings.public_api_window_seconds,
)
# Rate-limit SÉVÈRE dédié à la recherche publique par série (refonte v1.31.0) :
# borne l'énumération du catalogue publié (séries séquentielles), ~10 essais/
# min/IP. Partagé par le POST de recherche ET les redirections GET ?sn= de
# rétrocompatibilité (même surface d'énumération, GET scriptable). En mémoire de
# process (valide en mono-worker, comme les autres limiteurs publics).
serial_lookup_limiter = RateLimiter(
    settings.public_serial_lookup_attempts_per_window,
    settings.public_serial_lookup_window_seconds,
)

# Message UNIQUE renvoyé pour TOUTE issue négative d'une recherche (série
# inconnue OU fiche non publiée) : le corps ne dépend jamais du motif. Depuis la
# refonte v1.31.0, l'existence d'une fiche publiée est une information publique
# assumée (décision PO), donc ce message ne « révèle » plus rien — il reste
# néanmoins unique pour ne pas distinguer les cas.
GENERIC_LOOKUP_ERROR = (
    "Numéro de série non reconnu. Vérifiez l'étiquette de votre matériel."
)
# Corps 404 générique des anciennes URL ?sn= (rétrocompat) quand la série n'est
# pas résolue (inconnue, non publiée) OU quand la recherche est désactivée :
# identique quel que soit le motif (anti-distinction), sans 410 spécifique.
GENERIC_SERIAL_NOT_FOUND = (
    "Fiche introuvable. Scannez le QR à jour présent sur votre matériel."
)
# Erreur de PROTOCOLE (jeton CSRF absent/périmé) — distincte du message
# générique : ce n'est pas une « cause » de recherche (§6), elle ne révèle rien
# sur l'existence d'une série, et un message clair évite de bloquer un client
# légitime dont le formulaire a expiré.
CSRF_EXPIRED_MESSAGE = "Votre formulaire a expiré. Merci de réessayer."

# Corps 404 UNIQUE de la consultation client SAV ``/r/{jeton}`` (lot S5).
#
# Le brief §3.4 distingue littéralement « Lien invalide. » (jeton malformé) et
# « Dossier introuvable. » (jeton absent du miroir), puis exige à la phrase
# suivante que les deux 404 soient INDISTINGUABLES d'un jeton simplement
# inexistant, et le §5 impose « le même corps de réponse » pour les trois cas
# (malformé / inexistant / révoqué). L'invariant l'emporte sur les libellés :
# UN SEUL message, pour les trois. Sans quoi un tiers distinguerait « ce jeton a
# existé » de « ce jeton n'a jamais existé » — soit une fuite d'existence, et le
# cas RÉVOQUÉ deviendrait détectable de l'extérieur. Écart déclaré §9.
RMA_PUBLIC_NOT_FOUND = "Dossier introuvable. Vérifiez le lien fourni par le service SAV."

# Cookie CSRF anonyme dédié au formulaire de recherche public (double-soumission,
# même primitive que le portail : le HTML est rendu par nous, un site tiers ne
# peut pas lire le cookie). Nom propre pour ne pas se mêler du cookie portail.
LOOKUP_CSRF_COOKIE = "apsys-lookup-csrf"

# Longueur sûre de troncature AVANT tout traitement (le corps est déjà borné à
# 1 Mo par BodyLimitMiddleware ; ceci borne le champ lui-même).
_LOOKUP_SERIAL_MAXLEN = 100

# Compteur best-effort d'abus (rafales/honeypot) visible dans les logs du
# conteneur. L'app publique NE PEUT PAS écrire dans la base principale
# (isolation F3, comme le journal `sav_abuse` de l'intranet) : on se limite donc
# à un log structuré + ce compteur de process. Limite documentée dans la note.
_lookup_abuse_count = 0

@asynccontextmanager
async def lifespan(app: FastAPI):
    """F6 — refuse de demarrer si le schema MIROIR n'est pas pret (revision a head,
    tables miroir presentes). Meme regle pour la base PORTAIL client si elle est
    configuree (portail desactive sinon). Validation en LECTURE SEULE ; ne touche
    JAMAIS la base principale (le service public n'y a aucun acces).

    Durcissement C3 : refuse aussi de demarrer sur une CONFIGURATION dangereuse
    (secrets faibles, HTTPS/cookies incoherents...) — memes controles que
    l'intranet (``app.core.production_config_validation``, source unique).
    Aucun ``record_system_event`` ici (ecrirait dans la base PRINCIPALE via
    ``SessionLocal`` : interdit par l'isolation F3) — log seul.
    """

    if settings.is_production:
        try:
            # surface="public" (hotfix post-C3, constaté au 1er déploiement
            # NAS) : ce conteneur n'a JAMAIS les identifiants de la base
            # principale (`.env.public` les laisse vides, isolation F3) — le
            # contrôle bloquant porte sur le MIROIR, pas sur APSYS_DB_PASS.
            warnings = validate_production_config(settings, surface="public")
            for warning in warnings:
                logger.warning("Configuration de production : %s", warning)
        except ConfigValidationError as exc:
            logger.error("Demarrage refuse : %s", exc)
            raise
        engine = mirror_public_engine()
        if engine is None:
            logger.error("Demarrage refuse : base miroir non configuree (APSYS_MIRROR_DB_*).")
            raise RuntimeError("Base miroir non configuree : APSYS_MIRROR_DB_* requis.")
        try:
            validate_mirror_schema(engine)
        except SchemaValidationError as exc:
            logger.error("Demarrage refuse : %s", exc)
            raise
        # Portail client (Lot 1) : si la base portail est configuree, elle doit
        # etre migree a head AVANT le demarrage (regle F6 etendue). Portail NON
        # configure (APSYS_PORTAL_DB_* absents) = fonctionnalite desactivee,
        # demarrage normal sans validation.
        portal = portal_engine()
        if portal is not None:
            try:
                validate_portal_schema(portal)
            except SchemaValidationError as exc:
                logger.error("Demarrage refuse : %s", exc)
                raise
    else:
        logger.info(
            "Validation du schema miroir au demarrage ignoree (env=%s, hors production).",
            settings.env,
        )
    yield


app = FastAPI(
    title=f"{settings.app_name} - public mirror",
    version=__version__,
    docs_url=None,
    redoc_url=None,
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware, settings=settings, surface="public")
if settings.allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Portail client (mission « espace client ») : routes /client/* — hors schéma
# OpenAPI, actives uniquement si APSYS_PORTAL_DB_* est configuré (404 sinon).
app.include_router(portal_router)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Affecte un request_id unique a chaque requete publique et l'expose en en-tete."""

    request_id = new_request_id()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.middleware("http")
async def portal_cache_headers_middleware(request: Request, call_next):
    """Spec §11 : aucune page /client* mise en cache ni indexée (proxy compris).

    Posé en middleware (et non route par route) pour couvrir AUSSI les
    redirections et les erreurs — aucune réponse du portail n'y échappe.
    """

    response = await call_next(request)
    path = request.url.path
    if path == "/client" or path.startswith("/client/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


# Durcissement C2 : plafond global de corps HTTP, EN DERNIER (middleware le plus
# externe). Le plafond GLOBAL reste bas (QR, recherche publique, connexion
# portail : aucun corps volumineux légitime) et coupe tôt tout corps anormal.
# `log_events` explicitement OMIS (défaut False, durcissement C7 point 10) :
# l'app publique ne doit JAMAIS écrire dans la base principale (isolation F3).
#
# EXCEPTION UNIQUE (mission SAV lot S8) : `POST /client/sav` est le seul endroit
# de l'app publique où un tiers dépose du binaire (jusqu'à 4 photos de 8 Mo,
# décision PO P-1). Il reçoit un plafond DÉDIÉ par `path_overrides` plutôt que
# de relever le plafond global — le reste de la surface publique garde 1 Mo.
app.add_middleware(
    BodyLimitMiddleware,
    max_bytes=settings.public_max_request_body_bytes,
    path_overrides={"/client/sav": settings.portal_sav_max_request_body_bytes},
)


@app.exception_handler(Exception)
async def public_unhandled_exception_handler(request: Request, exc: Exception):
    """Capture toute exception non geree cote public.

    F3 — ISOLATION stricte : le service public ne touche JAMAIS la base PRINCIPALE.
    On journalise l'erreur (deja redactee) vers les logs (stdout/fichier), sans
    ``persist_error`` qui ecrirait dans ``error_logs`` de la base principale via
    ``SessionLocal``. Les erreurs publiques restent locales au conteneur public.
    """

    request_id = get_request_id()
    record = build_error_record(
        exc,
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=500,
        client_ip=(request.client.host if request.client else None),
        source="public",
    )
    logger.error(
        "Exception non geree (public) %s %s [%s]\n%s",
        request.url.path,
        record["exc_type"],
        request_id,
        record["traceback"],
    )
    return PlainTextResponse(
        f"Erreur interne. Reference incident : {request_id}", status_code=500
    )


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _public_context(request: Request, serial: str, product: dict | None) -> dict:
    product_family_id = int((product or {}).get("product_family_id") or 0)
    return {
        "request": request,
        "title": "Innled QR - Fiche publique",
        "body_class": "public-product-page",
        "csrf_token": "",
        "path": route_path,
        "ui_texts": {},
        "inline_ui_edit_enabled": False,
        "app_version": __version__,
        "sync_status_label": "",
        "user": None,
        "role": "",
        "serial": serial,
        "product": product,
        "public_assets": read_public_assets(product_family_id, product),
        "mirror_public": True,
    }


def _home_context(
    request: Request,
    current_settings,
    *,
    serial: str = "",
    csrf_token: str = "",
    lookup_error: str = "",
) -> dict:
    return {
        "request": request,
        "title": f"{current_settings.app_name} - Consultation produit",
        "body_class": "public-product-page",
        "csrf_token": csrf_token,
        "path": route_path,
        "ui_texts": {},
        "inline_ui_edit_enabled": False,
        "app_version": __version__,
        "sync_status_label": "",
        "user": None,
        "role": "",
        "serial": serial,
        "not_found": False,
        # Recherche publique par série (refonte v1.31.0) : le formulaire n'est
        # rendu que si le flag ``APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED`` est ON. Le
        # message générique (échec) et le jeton CSRF double-soumission viennent
        # avec (chaînes vides quand il n'y a rien à afficher).
        "serial_lookup_enabled": current_settings.public_serial_lookup_enabled,
        "lookup_error": lookup_error,
        # Correctif Lot 6 : sans cela, le CTA « Accéder à l'espace client »
        # restait affiché même APSYS_PORTAL_DB_* absent, menant à un 404 brut
        # sur /client/login (portail désactivé = état supporté, cf.
        # docs/database/PORTAL_CLIENT_OPERATIONS.md). Utilise la MÊME source
        # de vérité que les routes /client* elles-mêmes (get_portal_web_services,
        # injectable pour les tests) plutôt que portal_engine() directement.
        "portal_configured": get_portal_web_services() is not None,
    }


def _serial_redirect_or_generic(request: Request, sn: str) -> Response:
    """Rétrocompat des anciennes URL ``?sn=`` (refonte v1.31.0).

    Le LOT 4 avait FERMÉ ces liens en 410 Gone. La refonte les rend de nouveau
    vivants : on normalise la série, on la résout au miroir en jeton opaque et on
    **redirige (303) vers ``/p/{token}``** — le rendu public normal, chemin
    anti-énumération inchangé. Série inconnue OU fiche non publiée OU recherche
    désactivée → **404 générique unique** (même corps quel que soit le motif,
    plus de 410 distinct). C'est la MÊME surface d'énumération que le POST de
    recherche (GET scriptable) : même interrupteur et même rate-limit dédié.
    """
    current = get_settings()
    if not current.public_serial_lookup_enabled:
        return PlainTextResponse(GENERIC_SERIAL_NOT_FOUND, status_code=404)
    if not serial_lookup_limiter.allow(f"lookup:{_client_key(request)}"):
        _log_lookup_abuse(request, "rate_limit")
        return PlainTextResponse("Trop de requetes. Reessaie plus tard.", status_code=429)
    serial = normalize_serial(str(sn or "")[:_LOOKUP_SERIAL_MAXLEN])
    token = read_public_token_by_serial(serial) if serial else None
    if not token:
        return PlainTextResponse(GENERIC_SERIAL_NOT_FOUND, status_code=404)
    return RedirectResponse(url=f"/p/{token}", status_code=303)


def _lookup_csrf_value(request: Request) -> str:
    """Valeur du jeton CSRF anonyme du formulaire de recherche.

    Réutilise un cookie existant plausible (longueur d'un ``token_urlsafe(32)``)
    ou en génère un neuf : la valeur doit être connue AVANT le rendu (champ
    caché), le cookie n'est posé qu'APRÈS sur la réponse.
    """
    current = str(request.cookies.get(LOOKUP_CSRF_COOKIE) or "")
    if len(current) >= 32:
        return current
    return secrets.token_urlsafe(32)


def _set_lookup_csrf_cookie(response: Response, current_settings, value: str) -> None:
    """Pose le cookie CSRF anonyme (cookie de session navigateur, HttpOnly)."""
    response.set_cookie(
        LOOKUP_CSRF_COOKIE,
        value,
        httponly=True,
        secure=current_settings.is_production,
        samesite="lax",
        path="/",
    )


def _log_lookup_abuse(request: Request, reason: str) -> None:
    """Journalise une rafale/honeypot (log structuré + compteur, jamais la base
    principale — isolation F3, cf. `sav_abuse` côté intranet)."""
    global _lookup_abuse_count
    _lookup_abuse_count += 1
    logger.warning(
        "public_serial_lookup abuse reason=%s ip=%s total=%d",
        reason,
        _client_key(request),
        _lookup_abuse_count,
    )


def _render_home(
    request: Request,
    current_settings,
    *,
    serial: str = "",
    lookup_error: str = "",
    status_code: int = 200,
) -> Response:
    """Rend l'accueil public en posant (ou renouvelant) le cookie CSRF anonyme."""
    csrf_value = _lookup_csrf_value(request)
    response = templates.TemplateResponse(
        name="public/home.html",
        request=request,
        context=_home_context(
            request,
            current_settings,
            serial=serial,
            csrf_token=csrf_value,
            lookup_error=lookup_error,
        ),
        status_code=status_code,
    )
    _set_lookup_csrf_cookie(response, current_settings, csrf_value)
    return response


@app.get("/", include_in_schema=False)
async def public_root(request: Request, sn: str = ""):
    current = get_settings()
    if normalize_serial(sn):
        # Rétrocompat : ancienne home ``/?sn=`` → redirection série→jeton.
        return _serial_redirect_or_generic(request, sn)
    return _render_home(request, current)


@app.post("/lookup", include_in_schema=False)
async def public_lookup_submit(request: Request):
    """Recherche publique par n° de série SEUL → fiche ``/p/{token}`` (refonte).

    Succès (série publiée au miroir) → 303 vers la fiche publique normale. Toute
    autre issue (série inconnue OU fiche non publiée) → re-rendu du formulaire
    avec LE message générique unique : par décision PO l'existence d'une fiche
    publiée est publique, aucune distinction n'est faite entre les motifs
    d'échec. Correspondance EXACTE seule (aucune recherche partielle ni
    suggestion). Garde-fous conservés : rate-limit dédié, honeypot, CSRF
    double-soumission, longueur bornée, journal d'abus.
    """
    current = get_settings()
    # Débranché (flag OFF) : la route n'existe pas (404), comme si la
    # fonctionnalité n'était pas déployée. Vérifié AVANT tout traitement.
    if not current.public_serial_lookup_enabled:
        return PlainTextResponse("Fonctionnalite indisponible.", status_code=404)

    client_key = _client_key(request)
    if not serial_lookup_limiter.allow(f"lookup:{client_key}"):
        _log_lookup_abuse(request, "rate_limit")
        return _render_home(request, current, lookup_error=GENERIC_LOOKUP_ERROR, status_code=429)

    form = await request.form()

    # Honeypot (champ caché « website ») : rempli = bot → même re-rendu générique
    # qu'un échec (aucun signal distinct au robot), abus journalisé, miroir non
    # sollicité.
    if str(form.get("website", "")).strip():
        _log_lookup_abuse(request, "honeypot")
        return _render_home(request, current, lookup_error=GENERIC_LOOKUP_ERROR)

    # CSRF double-soumission (le cookie posé par GET / doit correspondre au champ
    # caché). Échec = erreur de protocole, message distinct + cookie rafraîchi.
    cookie_value = str(request.cookies.get(LOOKUP_CSRF_COOKIE) or "")
    if not double_submit_ok(cookie_value, str(form.get("csrf_token", ""))):
        return _render_home(request, current, lookup_error=CSRF_EXPIRED_MESSAGE, status_code=400)

    serial = normalize_serial(str(form.get("serial", ""))[:_LOOKUP_SERIAL_MAXLEN])

    # Correspondance EXACTE : la série normalisée est résolue telle quelle au
    # miroir (jamais de recherche partielle). Absente / non publiée → même
    # message générique (indistinguable).
    token = read_public_token_by_serial(serial) if serial else None
    if not token:
        return _render_home(request, current, lookup_error=GENERIC_LOOKUP_ERROR)

    # Un seul rendu de fiche : redirection vers le chemin public normal.
    return RedirectResponse(url=f"/p/{token}", status_code=303)


@app.get("/lookup", include_in_schema=False)
async def public_lookup(request: Request, sn: str = ""):
    return _serial_redirect_or_generic(request, sn)


@app.get("/health", include_in_schema=False)
async def health():
    engine = mirror_public_engine()
    if engine is None:
        return JSONResponse(
            {"status": "error", "database": "mirror_not_configured"},
            status_code=503,
        )
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            {"status": "error", "database": "mirror_unreachable"},
            status_code=503,
        )
    return {"status": "ok", "database": "mirror_ok"}


@app.get("/p/{public_token}", include_in_schema=False)
async def product_show_by_token(request: Request, public_token: str):
    """Fiche publique résolue par **jeton opaque** (LOT 4) — chemin principal.

    Le QR encode ``/p/{public_token}``. On valide le format du jeton (rejet tôt
    des entrées malformées), on applique le rate-limit public, puis on lit la
    fiche miroir par jeton. Le numéro de série n'est jamais accepté comme clé.
    """
    if not product_limiter.allow(_client_key(request)):
        return PlainTextResponse("Trop de requetes. Reessaie plus tard.", status_code=429)

    token = str(public_token or "").strip()
    if not is_valid_public_token(token):
        return PlainTextResponse("Lien invalide.", status_code=404)

    product = read_public_product_by_token(token)
    if product is None:
        return PlainTextResponse("Fiche introuvable.", status_code=404)

    serial = str(product.get("serial") or "")
    return templates.TemplateResponse(
        name="product/show.html",
        request=request,
        context=_public_context(request, serial, product),
    )


@app.get("/r/{public_token}", include_in_schema=False)
async def rma_show_by_token(request: Request, public_token: str):
    """Consultation client d'un dossier SAV par **jeton opaque** (lot S5).

    Calquée sur ``product_show_by_token`` : rate-limit d'abord (429), format du
    jeton ensuite (rejet tôt, avant toute requête), lecture miroir, rendu.

    Trois issues négatives — jeton malformé, jeton inexistant, jeton RÉVOQUÉ —
    rendent le MÊME 404 avec le MÊME corps (``RMA_PUBLIC_NOT_FOUND``) : aucune
    fuite d'existence, rien qui distingue « révoqué » de « inconnu ». Un dossier
    révoqué n'est plus dans le miroir (la projection ne le réinsère pas), il
    tombe donc naturellement dans le cas « introuvable ».

    Interrupteur ÉTEINT (défaut) = tables miroir vides = 404 pour tout jeton :
    la page n'est pas « masquée », il n'y a simplement rien à lire.

    Lecture seule : aucune écriture, aucun formulaire, aucun lien vers
    l'intranet.
    """
    if not product_limiter.allow(_client_key(request)):
        return PlainTextResponse("Trop de requetes. Reessaie plus tard.", status_code=429)

    token = str(public_token or "").strip()
    if not is_valid_public_token(token):
        return PlainTextResponse(RMA_PUBLIC_NOT_FOUND, status_code=404)

    case = read_public_rma_by_token(token)
    if case is None:
        return PlainTextResponse(RMA_PUBLIC_NOT_FOUND, status_code=404)

    return templates.TemplateResponse(
        name="rma/public_show.html",
        request=request,
        context={
            "request": request,
            "title": f"{settings.app_name} - Dossier SAV {case['rma_number']}",
            "body_class": "public-product-page",
            "csrf_token": "",
            "path": route_path,
            "ui_texts": {},
            "inline_ui_edit_enabled": False,
            "app_version": __version__,
            "sync_status_label": "",
            "user": None,
            "role": "",
            "case": case,
            "comments": read_public_rma_comments(token),
        },
    )


@app.get("/product", include_in_schema=False)
async def product_show_legacy_redirect(request: Request, sn: str = ""):
    """Rétrocompat : ancien lien produit ``/product?sn=`` → redirection
    série→jeton vers ``/p/{token}`` (générique 404 sinon). Cf.
    ``_serial_redirect_or_generic``."""
    return _serial_redirect_or_generic(request, sn)


@app.get("/b/{public_token}", include_in_schema=False)
async def bundle_show_by_token(request: Request, public_token: str):
    """Bundle public résolu par **jeton opaque** (LOT 4b) — chemin principal.

    Le QR du bundle encode ``/b/{public_token}``. Le numéro BDL n'est jamais
    accepté comme clé (anti-énumération).
    """
    if not product_limiter.allow(_client_key(request)):
        return PlainTextResponse("Trop de requetes. Reessaie plus tard.", status_code=429)
    token = str(public_token or "").strip()
    if not is_valid_public_token(token):
        return PlainTextResponse("Lien invalide.", status_code=404)
    bundle = read_public_bundle_by_token(token)
    if bundle is None:
        return PlainTextResponse("Bundle introuvable.", status_code=404)
    serial = str(bundle.get("serial") or "")
    assets_by_family: dict[int, dict] = {}
    for family_id in bundle["family_ids"]:
        assets = read_public_assets(family_id)
        if assets:
            assets_by_family[family_id] = assets
    context = {
        "request": request,
        "title": f"{settings.app_name} - Bundle {serial}",
        "body_class": "public-product-page",
        "csrf_token": "",
        "path": route_path,
        "ui_texts": {},
        "inline_ui_edit_enabled": False,
        "app_version": __version__,
        "sync_status_label": "",
        "user": None,
        "role": "",
        "serial": serial,
        "bundle": bundle,
        "assets_by_family": assets_by_family,
    }
    return templates.TemplateResponse(name="public/bundle.html", request=request, context=context)


@app.get("/bundle", include_in_schema=False)
async def bundle_show_legacy_redirect(request: Request, sn: str = ""):
    """Rétrocompat : ancien lien bundle ``/bundle?sn=`` traité comme les autres
    URL ``?sn=`` (résolution série→jeton PRODUIT → 303 ``/p/{token}``, sinon
    404 générique). Un numéro BDL n'étant pas une série produit, il ne résout
    pas → 404 générique : la refonte porte sur les fiches PRODUIT, le point
    d'entrée bundle reste le QR à jeton ``/b/{token}`` (inchangé)."""
    return _serial_redirect_or_generic(request, sn)


@app.get("/public-assets/{product_family_id}/{asset_key}", include_in_schema=False)
async def public_asset(product_family_id: int, asset_key: str):
    asset = read_public_asset_content(product_family_id, asset_key)
    if asset is None:
        return PlainTextResponse("Fichier introuvable.", status_code=404)
    filename = quote(str(asset.get("filename") or "asset"))
    return Response(
        content=asset["content"],
        media_type=str(asset.get("content_type") or "application/octet-stream"),
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{filename}"},
    )
