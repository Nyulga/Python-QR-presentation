"""Point d'entree FastAPI.

Assemble middlewares, routes HTML, routes API, fichiers statiques et gestion
d'erreurs. Le serveur expose une application intranet unique.
"""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
import asyncio
import logging
import re
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse

from app import __version__
from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.database import engine, SessionLocal
from app.domain.legacy_db import legacy_engine
from app.core.schema_validation import (
    SchemaValidationError,
    validate_legacy_schema,
    validate_main_schema,
)
from app.core.production_config_validation import (
    ConfigValidationError,
    validate_production_config,
)
from app.core.logging import (
    build_error_record,
    configure_logging,
    get_request_id,
    new_request_id,
    persist_error,
    record_system_event,
    redact_query_string,
    redact_request_body,
)
from app.core.body_limit import BodyLimitMiddleware
from app.core.middleware import PrivateNetworkMiddleware, SecurityHeadersMiddleware
from app.core.security import ApiError
from app.application.settings.portal_auto_grant import apply_auto_grant_after_mirror_sync
from app.domain.mirror_sync import MirrorSyncService
from app.domain.repositories import AppSettingRepository
from app.web.routes import router as web_router

settings = get_settings()
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
# Assets internes (easter egg T-Rex) : montes UNIQUEMENT cote intranet et
# physiquement absents de l'image publique (cf. Dockerfile, etage "public").
# L'application publique ne monte jamais ce repertoire -> 404 garanti.
INTERNAL_STATIC_DIR = APP_DIR / "static_internal"
configure_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Cycle de vie applicatif (remplace ``@app.on_event`` deprecie).

    Durcissement C3 : en production, refuse de demarrer si la CONFIGURATION
    est dangereuse (secrets faibles, HTTPS/cookies incoherents, reseau
    intranet ouvert...) AVANT meme de valider le schema — un secret invalide
    n'a pas besoin d'une connexion BD pour etre detecte. Valide ensuite le
    schema en LECTURE SEULE (jamais de DDL au demarrage : les migrations sont
    une etape d'exploitation explicite, service ``migrate``). Si le schema
    n'est pas a l'etat attendu, l'application refuse de demarrer. Demarre
    ensuite la boucle de synchronisation miroir, puis annule proprement la
    tache de fond a l'arret.
    """

    if settings.is_production:
        try:
            warnings = validate_production_config(settings)
            for warning in warnings:
                logger.warning("Configuration de production : %s", warning)
        except ConfigValidationError as exc:
            logger.error("Demarrage refuse : %s", exc)
            record_system_event("system", f"Configuration de production invalide : {exc}")
            raise
        try:
            validate_main_schema()
            # Base Legacy (mission import/export, Lot 4B) : validee UNIQUEMENT si
            # configuree (APSYS_LEGACY_DB_* presents). Non configuree =
            # fonctionnalite desactivee, demarrage normal (feature flag). Si
            # configuree mais pas a head, le demarrage est refuse comme pour la
            # base principale (schema incoherent = risque de donnees).
            legacy = legacy_engine()
            if legacy is not None:
                validate_legacy_schema(legacy)
        except SchemaValidationError as exc:
            logger.error("Demarrage refuse : %s", exc)
            # Evenement systeme (Lot 7) best-effort : si `error_logs` existe deja
            # (cas frequent, ex. revision en retard) l'incident reste visible dans
            # le journal des bugs ; si la table manque encore, l'ecriture echoue
            # silencieusement (contrat best-effort) sans jamais empecher le refus
            # de demarrage ci-dessous.
            record_system_event("migration", f"Validation du schema en echec : {exc}")
            raise
    else:
        logger.info(
            "Validation du schema au demarrage ignoree (env=%s, hors production).",
            settings.env,
        )
    tasks = [asyncio.create_task(_mirror_sync_loop())]
    if settings.backup_watchdog_max_age_hours > 0:
        tasks.append(asyncio.create_task(_backup_watchdog_loop()))
    # Releve de la boite aux lettres SAV du portail (lot S8). Second declencheur
    # de la MEME releve idempotente que l'ouverture de /sav/demandes : sans lui,
    # le compteur du menu (P-3) resterait muet pour qui n'ouvre jamais l'ecran.
    # Intervalle <= 0 = boucle DESACTIVEE (la releve a l'ecran suffit alors).
    if settings.portal_sav_intake_interval_minutes > 0:
        tasks.append(asyncio.create_task(_portal_sav_intake_loop()))
    yield
    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title=settings.app_name,
    version=__version__,
    lifespan=lifespan,
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
)

app.add_middleware(SecurityHeadersMiddleware, settings=settings, surface="intranet")
app.add_middleware(PrivateNetworkMiddleware, settings=settings)
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="innled_session",
    max_age=settings.session_max_age_seconds,
    same_site="lax",
    https_only=settings.secure_cookies and settings.app_is_https,
)

if settings.allowed_hosts:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

if settings.cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if INTERNAL_STATIC_DIR.is_dir():
    app.mount(
        "/internal-static",
        StaticFiles(directory=INTERNAL_STATIC_DIR),
        name="internal-static",
    )
app.include_router(api_router)
app.include_router(web_router)


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):
    """Affecte un request_id unique a chaque requete et l'expose en en-tete."""

    request_id = new_request_id()
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# Durcissement C2 : plafond global de corps HTTP. Ajouté EN DERNIER pour être le
# middleware le PLUS EXTERNE — il rejette (413) un corps trop gros avant tout
# autre traitement, et son exception interne de dépassement ne traverse jamais le
# ``BaseHTTPMiddleware`` de request_context (qui l'envelopperait).
app.add_middleware(
    BodyLimitMiddleware, max_bytes=settings.max_request_body_bytes, log_events=True
)


# Durcissement P1-2 (observabilite synchro miroir) : redaction minimale d'un
# message d'exception avant persistance/journalisation — jamais de DSN
# (mysql+pymysql://user:pass@host/db) ni de "cle=valeur" sensible.
_DSN_CREDENTIALS_RE = re.compile(r"://[^\s/@]+:[^\s/@]+@")
_MIRROR_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key)\b\s*[:=]\s*[^\s,;&]+"
)


def _redact_sync_failure_message(message: str) -> str:
    text = _DSN_CREDENTIALS_RE.sub("://***redacted***@", str(message or ""))
    text = _MIRROR_SECRET_KV_RE.sub(lambda m: f"{m.group(1)}=***redacted***", text)
    return text[:500]


def _run_mirror_sync_once() -> None:
    db = SessionLocal()
    started_at = time.monotonic()
    try:
        settings_repo = AppSettingRepository(db)
        result = MirrorSyncService(db, settings).run_configured()
        if result["status"] != "skipped":
            settings_repo.set_mirror_sync_result(
                str(result["status"]),
                str(result["message"]),
                result.get("counts") if isinstance(result.get("counts"), dict) else {},
                None,
            )
            db.commit()
            # Rattachement portail (mission « rattachement ») : pose les droits
            # d'accès portail manquants après une synchro RÉUSSIE. Best-effort
            # (jamais bloquant) ; no-op si le portail n'est pas configuré.
            apply_auto_grant_after_mirror_sync(result)
    except Exception as exc:  # pragma: no cover - le job ne doit pas couper l'app
        db.rollback()
        duration_seconds = round(time.monotonic() - started_at, 3)
        message_redacted = _redact_sync_failure_message(str(exc))
        logger.exception("Synchronisation SQL miroir en echec: %s", exc.__class__.__name__)
        # Categorie "mirror" (pas "system") : "system" sert deja au refus de
        # demarrage sur config invalide (leçon mission rattachement — deux
        # incidents distincts sous la meme empreinte de categorie se
        # regrouperaient a tort, cf. record_system_event).
        record_system_event(
            "mirror",
            f"Synchronisation miroir en echec (boucle de fond) : {exc.__class__.__name__}",
            severity="warning",
            metadata={
                "classe": exc.__class__.__name__,
                "message": message_redacted,
                "duree_s": duration_seconds,
            },
        )
        # Persistance best-effort de l'echec dans app_settings, dans une
        # SESSION NEUVE (la session courante `db` vient d'echouer/rollback) —
        # un echec de CETTE ecriture ne doit jamais faire tomber la boucle.
        try:
            failure_db = SessionLocal()
            try:
                AppSettingRepository(failure_db).set_mirror_sync_result(
                    "error",
                    f"{exc.__class__.__name__}: {message_redacted}",
                    {},
                    None,
                )
                failure_db.commit()
            finally:
                failure_db.close()
        except Exception:  # pragma: no cover - persistance best-effort
            logger.exception("Persistance de l'echec de synchro miroir impossible.")
    finally:
        db.close()


async def _mirror_sync_loop() -> None:
    # A24 : intervalle configurable (APSYS_MIRROR_SYNC_INTERVAL_HOURS, défaut 24h).
    # Plancher à 60 s pour éviter une boucle serrée si la valeur est nulle/négative.
    interval_seconds = max(60, int(settings.mirror_sync_interval_hours * 3600))
    await asyncio.sleep(60)
    while True:
        await asyncio.to_thread(_run_mirror_sync_once)
        await asyncio.sleep(interval_seconds)


async def _portal_sav_intake_loop() -> None:
    """Releve periodiquement la boite aux lettres SAV du portail (lot S8).

    ⛔ D9 : relever une boite n'est PAS creer un dossier. Cette boucle recopie
    des demandes client dans ``demandes_sav`` au statut ``nouvelle`` ; aucun
    ``RmaCase`` n'est jamais cree ici (verrouille par un test explicite).

    Meme cas d'usage IDEMPOTENT que l'ouverture de l'ecran ``/sav/demandes`` :
    les deux declencheurs peuvent tomber en meme temps sans rien dupliquer (le
    verrou de ligne cote portail les serialise). Portail non configure = passage
    a vide silencieux. Plancher a 60 s pour ne jamais boucler serre.
    """
    from app.application.rma.portal_intake import run_portal_sav_intake_once

    interval_seconds = max(60, int(settings.portal_sav_intake_interval_minutes * 60))
    # Premier passage apres 60 s : laisse le demarrage se terminer (validation de
    # schema, pool de connexions) avant de solliciter deux bases.
    await asyncio.sleep(60)
    while True:
        await asyncio.to_thread(run_portal_sav_intake_once)
        await asyncio.sleep(interval_seconds)


def _check_backup_freshness() -> bool:
    """Verifie la fraicheur du dernier dump principal du service apsys-backup.

    Incident NAS 2026-07-22 : les dumps quotidiens echouaient en « Permission
    denied » sans qu'aucun signal ne remonte (le backup n'etait pas
    instrumente). L'intranet monte le meme volume `app-backups` sur
    /app/backups : ce watchdog verifie que le dump principal le plus recent
    (main-*.sql.gz, present quelle que soit la configuration des bases
    optionnelles) a moins de ``backup_watchdog_max_age_hours`` heures, et
    journalise sinon un evenement systeme categorie ``backup`` (Journal des
    bugs). Retourne True si un evenement a ete journalise (facilite les tests).
    """

    max_age_hours = settings.backup_watchdog_max_age_hours
    if max_age_hours <= 0:
        return False
    backup_dir = Path(settings.backup_dir)
    if not backup_dir.is_dir():
        # Hors conteneur (dev, tests, CI) le volume n'est pas monte : silence.
        return False
    newest: float | None = None
    for dump in backup_dir.glob("main-*.sql.gz"):
        try:
            mtime = dump.stat().st_mtime
        except OSError:  # pragma: no cover - fichier supprime entre glob et stat
            continue
        newest = mtime if newest is None else max(newest, mtime)
    if newest is None:
        record_system_event(
            "backup",
            "Aucun dump principal (main-*.sql.gz) dans le volume app-backups : "
            "le service apsys-backup n'a jamais reussi a ecrire "
            "(docker compose ps + docker compose logs apsys-backup).",
            metadata={
                "backup_dir": str(backup_dir),
                "max_age_hours": max_age_hours,
            },
        )
        return True
    age_hours = (time.time() - newest) / 3600
    if age_hours <= max_age_hours:
        return False
    record_system_event(
        "backup",
        f"Dernier dump principal vieux de {age_hours:.1f} h "
        f"(seuil {max_age_hours:g} h) : le service apsys-backup est "
        "probablement en echec (docker compose logs apsys-backup).",
        metadata={
            "backup_dir": str(backup_dir),
            "age_hours": round(age_hours, 1),
            "max_age_hours": max_age_hours,
        },
    )
    return True


async def _backup_watchdog_loop() -> None:
    # Premier controle 15 min apres le demarrage (laisse au premier dump d'une
    # installation neuve le temps de s'ecrire), puis toutes les heures. Pas de
    # spam : record_system_event groupe par empreinte (categorie seule), les
    # controles suivants incrementent le compteur du meme bug groupe.
    await asyncio.sleep(900)
    while True:
        await asyncio.to_thread(_check_backup_freshness)
        await asyncio.sleep(3600)


@app.get("/health", include_in_schema=False)
async def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            {
                "status": "error",
                "database": "unreachable",
            },
            status_code=503,
        )
    return {"status": "ok", "database": "ok"}


@app.get("/health/ready", include_in_schema=False)
async def health_ready():
    """Readiness (P1-2) : base principale joignable ET, si la synchro miroir
    est activee, dernier succes plus recent que 2x l'intervalle configure.
    ``/health`` (sonde Docker/compose) reste INCHANGE — cette route est
    additive, jamais consommee par le healthcheck existant.
    """
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            {"status": "degraded", "database": "unreachable"},
            status_code=503,
        )

    db = SessionLocal()
    try:
        sync_settings = AppSettingRepository(db).mirror_sync_settings()
    finally:
        db.close()

    if not sync_settings.get("enabled"):
        return {"status": "ok", "database": "ok", "mirror": "not_configured"}

    threshold_seconds = max(60, int(settings.mirror_sync_interval_hours * 3600)) * 2
    last_success_at = str(sync_settings.get("last_success_at") or "")
    age_seconds: float | None = None
    if last_success_at:
        try:
            last_success = datetime.fromisoformat(last_success_at)
            if last_success.tzinfo is None:
                last_success = last_success.replace(tzinfo=timezone.utc)
            age_seconds = (datetime.now(timezone.utc) - last_success).total_seconds()
        except ValueError:
            age_seconds = None

    if age_seconds is None or age_seconds > threshold_seconds:
        return JSONResponse(
            {
                "status": "degraded",
                "database": "ok",
                "mirror": "stale",
                "mirror_age_seconds": (round(age_seconds) if age_seconds is not None else None),
            },
            status_code=503,
        )
    return {
        "status": "ok",
        "database": "ok",
        "mirror": "ok",
        "mirror_age_seconds": round(age_seconds),
    }


@app.get("/manifest.json", include_in_schema=False)
async def manifest():
    return FileResponse(STATIC_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
async def service_worker():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript")


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    if request.url.path.startswith("/api/"):
        body: dict[str, str] = {"error": exc.message}
        # Durcissement C4 : code machine stable additif (cursor_invalid, 409
        # idempotence…) exposé UNIQUEMENT quand la route en fournit un. Les erreurs
        # historiques (error_code None) gardent leur payload {"error": ...} exact.
        if exc.error_code:
            body["error_code"] = exc.error_code
        return JSONResponse(body, status_code=exc.status_code)
    return PlainTextResponse(exc.message, status_code=exc.status_code)


@app.exception_handler(HTTPException)
async def http_error_handler(request: Request, exc: HTTPException):
    if request.url.path.startswith("/api/"):
        detail = exc.detail if isinstance(exc.detail, str) else "Erreur."
        return JSONResponse({"error": detail}, status_code=exc.status_code)
    return PlainTextResponse(str(exc.detail), status_code=exc.status_code)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Capture toute exception non geree : log + persistance redactee + reponse propre."""

    request_id = get_request_id()
    try:
        user_id = request.session.get("user_id")
    except Exception:
        user_id = None
    # Gabarit de route FastAPI (``/product/{id}``) si le routage a abouti : sert a
    # normaliser le chemin pour l'empreinte de regroupement (Lot 2), plus fiable
    # que l'heuristique sur le chemin brut. ``route.name`` = nom de la route.
    route = request.scope.get("route")
    route_pattern = getattr(route, "path_format", None) or getattr(route, "path", None)
    route_name = getattr(route, "name", None)
    # Contexte enrichi (Lot 3), toujours redige. Le corps/query sont rediges par
    # les helpers dedies (ne lisent que ce que Starlette a deja mis en cache) ;
    # les cookies ne sont jamais captures.
    record = build_error_record(
        exc,
        request_id=request_id,
        method=request.method,
        path=request.url.path,
        status_code=500,
        client_ip=(request.client.host if request.client else None),
        source="intranet",
        route_pattern=route_pattern,
        route_name=route_name,
        user_id=user_id if isinstance(user_id, int) else None,
        user_agent=request.headers.get("user-agent"),
        referer=request.headers.get("referer"),
        query_string_redacted=redact_query_string(request.url.query),
        request_body_redacted=redact_request_body(request),
    )
    logger.error(
        "Exception non geree %s %s -> %s",
        request.method,
        request.url.path,
        record["exc_type"],
    )
    persist_error(record)
    if request.url.path.startswith("/api/"):
        return JSONResponse({"error": "Erreur interne.", "request_id": request_id}, status_code=500)
    return PlainTextResponse(
        f"Erreur interne du serveur. Reference incident : {request_id}", status_code=500
    )
