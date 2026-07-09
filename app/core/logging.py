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


def set_request_id(rid: str) -> None:
    _request_id.set(rid or "-")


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
) -> dict[str, Any]:
    """Prepare une entree de bug (deja redactee) prete a etre persistee."""

    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    now = datetime.now(timezone.utc)
    return {
        "request_id": request_id or "-",
        "level": "ERROR",
        "source": source,
        "method": (method or "")[:10],
        "path": (path or "")[:255],
        "status_code": int(status_code or 500),
        "exc_type": type(exc).__name__[:150],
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
        "occurrence_count": 1,
        "first_seen_at": now,
        "last_seen_at": now,
    }


def persist_error(payload: dict[str, Any]) -> None:
    """Persiste une entree de bug dans ``error_logs`` via une session dediee.

    Best-effort : ne releve jamais (un echec de journalisation ne doit pas
    masquer le bug d'origine ni casser la reponse d'erreur). Une session neuve
    est utilisee car celle de la requete est probablement invalide apres l'erreur.
    """

    try:
        # Imports tardifs pour eviter toute dependance circulaire au chargement.
        from app.core.database import SessionLocal
        from app.domain.repositories import ErrorLogRepository

        db = SessionLocal()
        try:
            repo = ErrorLogRepository(db)
            repo.record(payload)
            repo.trim_to(get_settings().log_retention_max_rows)
            db.commit()
        finally:
            db.close()
    except Exception:  # pragma: no cover - la persistance est best-effort
        logging.getLogger(__name__).exception("Echec de persistance d'un error_log")
