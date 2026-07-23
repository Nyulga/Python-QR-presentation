"""Journalisation centralisee et capture des bugs.

Objectifs :
- une configuration logging unique (console + fichier rotatif persistant) ;
- un ``request_id`` unique par requete, injecte dans chaque ligne de log pour
  correler tous les messages d'une meme requete ;
- une **redaction systematique** des secrets (mot de passe, CSRF, cookies,
  tokens) avant toute ecriture en log ou en base ;
- un helper ``build_error_record`` qui prepare une entree de bug exploitable
  (trace complete + contexte) destinee a la table ``error_logs``.

Le niveau est pilote par ``APSYS_LOG_LEVEL`` (defaut INFO ; mettre DEBUG pour le
mode verbeux). ``APSYS_LOG_SQL=true`` active l'echo SQL (tres verbeux, peut
tracer des valeurs : desactive par defaut).
"""

from __future__ import annotations

import hashlib
import json
import logging
import logging.config
import re
import traceback
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import get_settings

# --- Identifiant de requete (contextvar, isole par requete/async task) -------
_request_id: ContextVar[str] = ContextVar("request_id", default="-")


def new_request_id() -> str:
    """Genere et installe un nouvel identifiant pour la requete courante."""

    rid = uuid.uuid4().hex[:12]
    _request_id.set(rid)
    return rid


def get_request_id() -> str:
    return _request_id.get()


# --- Redaction des secrets ---------------------------------------------------
# Cles sensibles : si une cle de dict matche, sa valeur est masquee entierement.
_SECRET_KEY_RE = re.compile(
    r"(?i)(password|passwd|pwd|secret|csrf|token|authorization|cookie|api[_-]?key|"
    r"session|private[_-]?key|access[_-]?token|refresh[_-]?token)"
)
# Dans une chaine libre : masque les motifs "cle=valeur" / "cle: valeur".
_SECRET_KV_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|secret|csrf[_-]?token|csrf|token|authorization|"
    r"api[_-]?key|session|access[_-]?token|refresh[_-]?token)\b\s*[:=]\s*([^\s,;&]+)"
)
REDACTED = "***redacted***"
_MAX_STR = 2000


def _redact_str(text: str) -> str:
    return _SECRET_KV_RE.sub(lambda m: f"{m.group(1)}={REDACTED}", text)


def redact(value: Any, _depth: int = 0) -> Any:
    """Masque recursivement les secrets dans dict/list/str (profondeur bornee)."""

    if _depth > 6:
        return REDACTED
    try:
        if isinstance(value, dict):
            cleaned: dict[str, Any] = {}
            for key, item in value.items():
                if _SECRET_KEY_RE.search(str(key)):
                    cleaned[str(key)] = REDACTED
                else:
                    cleaned[str(key)] = redact(item, _depth + 1)
            return cleaned
        if isinstance(value, (list, tuple)):
            return [redact(item, _depth + 1) for item in value]
        if isinstance(value, str):
            return _redact_str(value)[:_MAX_STR]
    except Exception:  # pragma: no cover - la redaction ne doit jamais lever
        return REDACTED
    return value


# --- Filtre injectant le request_id dans chaque enregistrement ---------------
class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id()
        return True


_LOG_FORMAT = "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"
_configured = False


def configure_logging() -> None:
    """Installe la configuration logging du processus (idempotent)."""

    global _configured
    if _configured:
        return
    settings = get_settings()
    level = str(settings.log_level or "INFO").upper()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        level = "INFO"

    handlers: dict[str, dict[str, Any]] = {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "innled",
            "filters": ["request_id"],
        }
    }

    file_log_error: str | None = None
    if settings.log_to_file:
        log_dir = Path(settings.log_dir or "/app/logs")
        log_file = log_dir / "innled-app.log"
        try:
            log_dir.mkdir(parents=True, exist_ok=True)
            with log_file.open("a", encoding="utf-8"):
                pass
            handlers["file"] = {
                "class": "logging.handlers.RotatingFileHandler",
                "filename": str(log_file),
                "maxBytes": 5 * 1024 * 1024,
                "backupCount": 5,
                "encoding": "utf-8",
                "formatter": "innled",
                "filters": ["request_id"],
            }
        except OSError as exc:
            # Dossier non inscriptible : on reste en console uniquement.
            file_log_error = f"{log_file}: {exc}"

    def _config(active_handlers: dict[str, dict[str, Any]]) -> dict[str, Any]:
        handler_names = list(active_handlers)
        return {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {"request_id": {"()": _RequestIdFilter}},
            "formatters": {"innled": {"format": _LOG_FORMAT}},
            "handlers": active_handlers,
            "root": {"level": level, "handlers": handler_names},
            "loggers": {
                # Logs uvicorn alignes sur le meme format/handlers.
                "uvicorn": {"level": "INFO", "handlers": handler_names, "propagate": False},
                "uvicorn.error": {"level": "INFO", "handlers": handler_names, "propagate": False},
                "uvicorn.access": {
                    "level": "INFO" if settings.log_request_access else "WARNING",
                    "handlers": handler_names,
                    "propagate": False,
                },
                # Echo SQL opt-in (verbeux + peut tracer des valeurs).
                "sqlalchemy.engine": {
                    "level": "INFO" if settings.log_sql else "WARNING",
                    "handlers": handler_names,
                    "propagate": False,
                },
            },
        }

    try:
        logging.config.dictConfig(_config(handlers))
    except (OSError, ValueError) as exc:
        failed_handler = handlers.pop("file", None)
        if failed_handler is None:
            raise
        file_log_error = f"{failed_handler.get('filename', settings.log_dir)}: {exc}"
        logging.config.dictConfig(_config(handlers))
    _configured = True
    if file_log_error:
        logging.getLogger(__name__).warning(
            "Journalisation fichier desactivee, logs console uniquement: %s",
            file_log_error,
        )


# --- Regroupement des bugs identiques (empreinte / fingerprint, Lot 2) -------
# Racine du paquet applicatif et racine du depot, pour reconnaitre les cadres de
# trace « maison » (par opposition au framework / site-packages) et produire un
# chemin relatif stable du type ``app/domain/repositories/product.py:214``.
_APP_ROOT = Path(__file__).resolve().parents[1]  # .../app
_PROJECT_ROOT = _APP_ROOT.parent  # racine du depot

# Segments de chemin variables a neutraliser dans la normalisation (repli utilise
# quand le gabarit de route FastAPI n'est pas disponible).
_NUMERIC_SEG_RE = re.compile(r"^\d+$")
_HEXISH_SEG_RE = re.compile(r"^[0-9a-fA-F]{12,}$")  # jetons opaques / hash
_UUID_SEG_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)


def normalize_path(path: str) -> str:
    """Normalise un chemin en gabarit stable pour le regroupement.

    Remplace les segments variables (identifiants numeriques, UUID, jetons
    opaques hexadecimaux) par ``{id}`` afin que ``/product/1`` et ``/product/2``
    produisent la meme empreinte. Repli utilise quand le gabarit de route FastAPI
    (``/product/{id}``) n'est pas disponible ; sinon on prefere ce gabarit.
    """

    if not path:
        return ""
    out: list[str] = []
    for seg in path.split("/"):
        if _UUID_SEG_RE.match(seg) or _NUMERIC_SEG_RE.match(seg) or _HEXISH_SEG_RE.match(seg):
            out.append("{id}")
        else:
            out.append(seg)
    return "/".join(out)


def _app_frame_signature(exc: BaseException) -> str:
    """Renvoie « fichier_app:ligne » du cadre applicatif le plus profond.

    Parcourt la trace et retient le dernier cadre (le plus proche de l'origine de
    l'erreur) appartenant au paquet ``app`` : c'est le point le plus significatif
    pour distinguer deux causes racines sous une meme route (cf. exemple de la
    spec, ``app/domain/repositories/product.py:214``, qui pointe une frame
    profonde et non le routeur). Replis : dernier cadre de la trace si aucun
    cadre applicatif, chaine vide si la trace est absente. Ne leve jamais.
    """

    try:
        frames = traceback.extract_tb(exc.__traceback__)
    except Exception:  # pragma: no cover - extraction defensive
        return ""
    if not frames:
        return ""
    chosen = None
    for frame in frames:
        try:
            if _APP_ROOT in Path(frame.filename).resolve().parents:
                chosen = frame
        except Exception:  # pragma: no cover - chemin non resolvable
            continue
    frame = chosen or frames[-1]
    try:
        rel = Path(frame.filename).resolve().relative_to(_PROJECT_ROOT).as_posix()
    except Exception:  # pragma: no cover - hors du depot (framework)
        rel = Path(frame.filename).name
    return f"{rel}:{frame.lineno}"


def compute_fingerprint(
    *, source: str, method: str, path_normalized: str, exc_type: str, app_frame: str
) -> str:
    """Empreinte SHA-256 (64 hex) regroupant les erreurs identiques.

    Composition (spec §5.2) : ``source|method|path_normalise|exc_type|cadre
    applicatif``. Deux exceptions du meme type, sur la meme route normalisee et
    la meme ligne de code produisent la meme empreinte, donc le meme bug groupe.
    Une modification du code qui deplace la ligne change l'empreinte (nouveau
    groupe) : comportement voulu (permet de distinguer les regressions).
    """

    raw = f"{source}|{method}|{path_normalized}|{exc_type}|{app_frame}"
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()


# --- Contexte enrichi de la requete (Lot 3), toujours redige --------------------
_MAX_QUERY = 4096
_MAX_BODY = 8192
# Taille maximale de corps brut *traitee* : garde-fou contre les corps
# pathologiques (plusieurs Mo deja en memoire) — le resultat final est de toute
# facon borne a 8 Ko apres redaction.
_MAX_RAW_BODY = 64 * 1024

# Types de contenu jamais decodes en texte (captures comme placeholder). On evite
# volontairement ``application/json`` et ``application/x-www-form-urlencoded`` :
# ils sont traites comme du texte / du formulaire.
_BINARY_CT_RE = re.compile(r"(?i)^(image/|audio/|video/|application/(octet-stream|pdf|zip|gzip))")


def _dump_json(obj: Any) -> str:
    """Serialise en JSON compact et tolerant (jamais d'exception de typage)."""

    try:
        return json.dumps(obj, ensure_ascii=False, default=str)
    except Exception:  # pragma: no cover - serialisation defensive
        return REDACTED


def redact_query_string(query: str | None) -> str | None:
    """Masque les secrets d'une query string (``?token=...``) et borne la taille."""

    if not query:
        return None
    return _redact_str(query)[:_MAX_QUERY] or None


def _redacted_form_dict(form: Any) -> dict[str, str]:
    """Rend un formulaire deja parse en dict redige (fichiers -> placeholder).

    ``FormData`` ne contient que des chaines (champs) ou des ``UploadFile``
    (fichiers) : on ne lit JAMAIS le contenu d'un upload, remplace par un
    placeholder, et on masque les valeurs de champs sensibles.
    """

    result: dict[str, str] = {}
    for key, value in form.multi_items():
        skey = str(key)
        if not isinstance(value, str):
            result[skey] = "***fichier***"  # UploadFile : contenu jamais lu
        elif _SECRET_KEY_RE.search(skey):
            result[skey] = REDACTED
        else:
            result[skey] = _redact_str(value)
    return result


def redact_request_body(request: Any) -> str | None:
    """Capture un corps de requete deja redige, borne a 8 Ko. Ne lit JAMAIS le flux.

    N'utilise que ce que Starlette a deja mis en cache (le corps consomme par
    l'endpoint), pour ne pas casser un handler en aval ni bloquer sur un flux
    epuise. Renvoie ``None`` si rien n'est disponible en cache.

    - formulaire deja parse (urlencoded/multipart) : dict redige par cles, les
      fichiers uploades remplaces par ``***fichier***`` (contenu jamais lu) ;
    - corps brut JSON : ``redact()`` recursif ; sinon texte via ``_redact_str`` ;
    - contenu binaire : placeholder ``***binaire***``.

    Les cookies ne sont JAMAIS captures (aucun en-tete n'est lu ici).
    """

    try:
        form = getattr(request, "_form", None)
        if form is not None and hasattr(form, "multi_items"):
            return _dump_json(_redacted_form_dict(form))[:_MAX_BODY] or None
        raw = getattr(request, "_body", None)
        if raw:
            try:
                content_type = request.headers.get("content-type", "") or ""
            except Exception:
                content_type = ""
            if _BINARY_CT_RE.match(content_type.strip()):
                return "***binaire***"
            if isinstance(raw, (bytes, bytearray)):
                text = bytes(raw[:_MAX_RAW_BODY]).decode("utf-8", "replace")
            else:
                text = str(raw)[:_MAX_RAW_BODY]
            if "json" in content_type.lower():
                try:
                    return _dump_json(redact(json.loads(text)))[:_MAX_BODY] or None
                except Exception:
                    pass  # JSON invalide/tronque -> repli texte redige
            return _redact_str(text)[:_MAX_BODY] or None
    except Exception:  # pragma: no cover - capture best-effort, ne casse jamais
        return None
    return None


def build_error_record(
    exc: BaseException,
    *,
    request_id: str,
    method: str = "",
    path: str = "",
    status_code: int = 500,
    username: str | None = None,
    client_ip: str | None = None,
    source: str = "intranet",
    route_pattern: str | None = None,
    route_name: str | None = None,
    user_id: int | None = None,
    user_role: str | None = None,
    user_agent: str | None = None,
    referer: str | None = None,
    query_string_redacted: str | None = None,
    request_body_redacted: str | None = None,
    environment: str | None = None,
    app_version: str | None = None,
    commit_sha: str | None = None,
) -> dict[str, Any]:
    """Prepare une entree de bug (deja redactee) prete a etre persistee.

    ``route_pattern`` : gabarit de route FastAPI (``/product/{id}``) si connu ;
    prefere a la normalisation heuristique du chemin pour calculer l'empreinte.

    Contexte enrichi (Lot 3) : ``query_string_redacted`` / ``request_body_redacted``
    doivent deja etre rediges par l'appelant (via ``redact_query_string`` /
    ``redact_request_body``). ``environment`` / ``app_version`` / ``commit_sha``
    prennent par defaut les valeurs du deploiement courant. ``user_role`` /
    ``username`` peuvent etre completes plus tard depuis la base (cf.
    ``persist_error``) quand seul ``user_id`` est connu a la capture.
    """

    settings = get_settings()
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    now = datetime.now(timezone.utc)
    method_short = (method or "")[:10]
    exc_type = type(exc).__name__
    # Chemin normalise : gabarit de route si dispo, sinon heuristique (repli).
    path_normalized = (route_pattern or normalize_path(path or ""))[:255]
    fingerprint = compute_fingerprint(
        source=source,
        method=method_short,
        path_normalized=path_normalized,
        exc_type=exc_type,
        app_frame=_app_frame_signature(exc),
    )
    env_value = environment if environment is not None else settings.env
    version_value = app_version if app_version is not None else _app_version()
    commit_value = commit_sha if commit_sha is not None else settings.commit_sha
    return {
        "request_id": request_id or "-",
        "level": "ERROR",
        "source": source,
        "method": method_short,
        "path": (path or "")[:255],
        "status_code": int(status_code or 500),
        "exc_type": exc_type[:150],
        "message": _redact_str(str(exc))[:1000],
        "traceback": _redact_str(tb)[:20000],
        "username": (username or "")[:150] or None,
        "client_ip": (client_ip or "")[:64] or None,
        # Classement par defaut (Lot 1) : une exception non geree est toujours
        # une "error" de categorie inconnue tant que le Lot 3 ne mappe pas les
        # types d'exception vers une categorie metier plus precise.
        "severity": "error",
        "category": "unknown",
        "status": "open",
        # Regroupement (Lot 2) : empreinte + horodatage premiere/derniere vue.
        "fingerprint": fingerprint,
        "occurrence_count": 1,
        "first_seen_at": now,
        "last_seen_at": now,
        # Contexte enrichi (Lot 3), deja redige, borne aux tailles de colonnes.
        "environment": (env_value or "")[:30] or None,
        "app_version": (version_value or "")[:30] or None,
        "commit_sha": (commit_value or "")[:64] or None,
        "route_name": (route_name or "")[:150] or None,
        "user_id": user_id if isinstance(user_id, int) else None,
        "user_role": (user_role or "")[:20] or None,
        "user_agent": (user_agent or "")[:255] or None,
        "referer": (referer or "")[:255] or None,
        "query_string_redacted": query_string_redacted,
        "request_body_redacted": request_body_redacted,
    }


def _app_version() -> str:
    """Version applicative courante (``app/__init__.py``). Import tardif defensif."""

    try:
        from app import __version__

        return str(__version__)
    except Exception:  # pragma: no cover - ne doit jamais casser la capture
        return ""


def persist_error(payload: dict[str, Any]) -> None:
    """Persiste un bug groupe + son occurrence dans une session dediee.

    Best-effort : ne releve jamais (un echec de journalisation ne doit pas
    masquer le bug d'origine ni casser la reponse d'erreur). Une session neuve
    est utilisee car celle de la requete est probablement invalide apres l'erreur.

    Depuis le Lot 2, ``record_occurrence`` regroupe les erreurs identiques par
    empreinte (1 bug groupe + N occurrences) et applique la retention par
    anciennete (jours) en plus du plafond par nombre de lignes.
    """

    try:
        # Imports tardifs pour eviter toute dependance circulaire au chargement.
        from app.core.database import SessionLocal
        from app.domain.repositories import ErrorLogRepository

        settings = get_settings()
        db = SessionLocal()
        try:
            # Enrichissement dependant de la BD (Lot 3) : resoudre username/role
            # depuis user_id via la session neuve (celle de la requete est HS).
            _resolve_user_context(db, payload)
            repo = ErrorLogRepository(db)
            repo.record_occurrence(payload)
            # Retention : plafond de lignes (historique) + purge par anciennete.
            repo.trim_to(settings.log_retention_max_rows)
            repo.trim_groups_older_than_days(settings.error_log_retention_days)
            repo.trim_occurrences_older_than_days(settings.error_occurrence_retention_days)
            db.commit()
        finally:
            db.close()
    except Exception:  # pragma: no cover - la persistance est best-effort
        logging.getLogger(__name__).exception("Echec de persistance d'un error_log")


def record_security_event(
    event_type: str,
    *,
    request: Any = None,
    severity: str = "warning",
    message: str | None = None,
    metadata: dict[str, Any] | None = None,
    username: str | None = None,
    user_id: int | None = None,
    source: str = "intranet",
) -> None:
    """Enregistre un evenement de securite (Lot 5), best-effort.

    Meme contrat que ``persist_error`` : session dediee, ne leve JAMAIS —
    un echec de journalisation ne doit jamais bloquer ni retarder le refus de
    securite lui-meme (CSRF/role/rate-limit/reseau restent inchanges). Toute
    donnee libre (``message``, ``metadata``) passe par la redaction centralisee.

    A appeler uniquement depuis l'intranet : le service public (F3) ne
    persiste jamais dans la base principale. ``request`` est optionnel (permet
    d'appeler la fonction hors contexte HTTP, ex. tests) ; si fourni, methode/
    chemin/IP/user-agent/utilisateur de session sont extraits automatiquement.
    """

    try:
        method = path = client_ip = user_agent = None
        if request is not None:
            method = (getattr(request, "method", "") or "")[:10]
            url = getattr(request, "url", None)
            path = str(getattr(url, "path", "") or "")[:255]
            client = getattr(request, "client", None)
            client_ip = getattr(client, "host", None) if client else None
            headers = getattr(request, "headers", None)
            user_agent = headers.get("user-agent") if headers is not None else None
            if user_id is None:
                try:
                    sess_uid = request.session.get("user_id")
                    user_id = sess_uid if isinstance(sess_uid, int) else None
                except Exception:
                    user_id = None
        metadata_redacted = _dump_json(redact(metadata))[:2000] if metadata else None

        # Imports tardifs pour eviter toute dependance circulaire au chargement.
        from app.core.database import SessionLocal
        from app.domain.repositories import SecurityEventRepository

        settings = get_settings()
        payload: dict[str, Any] = {
            "event_type": (event_type or "")[:50],
            "severity": severity,
            "source": source,
            "method": method,
            "path": path,
            "username": (username or "")[:150] or None,
            "user_id": user_id,
            "client_ip": (client_ip or "")[:64] or None,
            "user_agent": (user_agent or "")[:255] or None,
            "message": _redact_str(message or "")[:1000] or None,
            "metadata_json_redacted": metadata_redacted,
        }
        db = SessionLocal()
        try:
            _resolve_user_context(db, payload)  # complete username depuis user_id si absent
            repo = SecurityEventRepository(db)
            repo.record(payload)
            repo.trim_older_than_days(settings.security_event_retention_days)
            db.commit()
        finally:
            db.close()
    except Exception:  # pragma: no cover - la persistance est best-effort
        logging.getLogger(__name__).exception("Echec de persistance d'un security_event")


def record_system_event(
    category: str,
    message: str,
    *,
    severity: str = "error",
    metadata: dict[str, Any] | None = None,
    dedup_key: str | None = None,
) -> None:
    """Enregistre un evenement systeme (Lot 7), best-effort, meme pipeline groupe.

    A la difference de ``persist_error`` (une exception non geree HTTP), un
    evenement systeme n'a ni requete ni traceback : il vient d'une tache de fond
    (synchronisation miroir, backup, validation de schema...). Il est ecrit dans
    la MEME table ``error_logs`` via ``record_occurrence`` (regroupement par
    empreinte), pour qu'un incident recurrent (ex. miroir en echec chaque nuit)
    apparaisse comme un seul bug groupe avec un compteur d'occurrences, au lieu
    de spammer une ligne par tentative.

    ``category`` doit venir de ``CATEGORY_CHOICES`` (mirror/backup/migration/
    archive/portal/system). L'empreinte se base par defaut sur ``category``
    seule (pas de message, volontairement variable d'une occurrence a l'autre)
    pour que les tentatives successives du meme incident se regroupent.

    ``dedup_key`` (optionnel, retro-compatible) affine ce regroupement A
    L'INTERIEUR d'une categorie : injecte dans l'empreinte, il ouvre un groupe
    de bug DISTINCT par cle (ex. un groupe par client ambigu pour l'alerte
    d'auto-grant portail), tout en incrementant les occurrences si la MEME cle
    reapparait. ``None`` (defaut) = empreinte STRICTEMENT identique a avant
    (regroupement par categorie seule — mirror/backup/etc. inchanges).

    Ne leve JAMAIS : un echec de journalisation ne doit jamais faire echouer la
    tache de fond appelante.
    """

    try:
        from app.core.database import SessionLocal
        from app.domain.repositories import ErrorLogRepository

        settings = get_settings()
        message_redacted = _redact_str(message or "")[:1000]
        metadata_redacted = _dump_json(redact(metadata))[:2000] if metadata else None
        path_normalized = f"/system/{category}"[:255]
        # ``dedup_key=None`` → ``app_frame`` reste ``category`` : empreinte
        # inchangee (non-regression). Sinon on distingue par cle dans le cadre
        # applicatif (un groupe de bug par cle, meme categorie).
        app_frame = category if dedup_key is None else f"{category}|{dedup_key}"
        fingerprint = compute_fingerprint(
            source="system",
            method="SYS",
            path_normalized=path_normalized,
            exc_type=category,
            app_frame=app_frame,
        )
        now = datetime.now(timezone.utc)
        payload: dict[str, Any] = {
            "request_id": get_request_id(),
            "level": (severity or "error").upper(),
            "source": "system",
            "method": "SYS",
            "path": path_normalized,
            "status_code": 0,
            "exc_type": category[:150],
            "message": message_redacted,
            "traceback": metadata_redacted,
            "username": None,
            "client_ip": None,
            "severity": severity,
            "category": category,
            "status": "open",
            "fingerprint": fingerprint,
            "occurrence_count": 1,
            "first_seen_at": now,
            "last_seen_at": now,
            "environment": (settings.env or "")[:30] or None,
            "app_version": _app_version()[:30] or None,
            "commit_sha": (settings.commit_sha or "")[:64] or None,
            "route_name": None,
            "user_id": None,
            "user_role": None,
            "user_agent": None,
            "referer": None,
            "query_string_redacted": None,
            "request_body_redacted": metadata_redacted,
        }
        db = SessionLocal()
        try:
            repo = ErrorLogRepository(db)
            repo.record_occurrence(payload)
            repo.trim_to(settings.log_retention_max_rows)
            repo.trim_groups_older_than_days(settings.error_log_retention_days)
            repo.trim_occurrences_older_than_days(settings.error_occurrence_retention_days)
            db.commit()
        finally:
            db.close()
    except Exception:  # pragma: no cover - la persistance est best-effort
        logging.getLogger(__name__).exception("Echec de persistance d'un evenement systeme")


def _resolve_user_context(db: Any, payload: dict[str, Any]) -> None:
    """Complete ``username`` / ``user_role`` du payload depuis ``user_id`` (best-effort).

    A la capture, seul ``user_id`` est connu (la session ne stocke pas le role) :
    on resout le reste ici, dans la session neuve de ``persist_error``. Ne leve
    jamais ; laisse les champs vides si l'utilisateur est introuvable.
    """

    user_id = payload.get("user_id")
    if not isinstance(user_id, int):
        return
    if payload.get("username") and payload.get("user_role"):
        return
    try:
        from app.domain.repositories import UserRepository

        user = UserRepository(db).find_by_id(user_id)
        if user is not None:
            payload["username"] = payload.get("username") or (user.username or "")[:150] or None
            payload["user_role"] = payload.get("user_role") or (user.role or "")[:20] or None
    except Exception:  # pragma: no cover - enrichissement best-effort
        pass
