"""Primitives de securite applicative.

Ce module regroupe normalisation des entrees, mots de passe, CSRF, redirections
relatives et reponses d'erreur API afin de garder ces decisions coherentes.
"""

import re
import secrets
from typing import Any
from urllib.parse import urlparse

from passlib.context import CryptContext
from starlette.datastructures import FormData
from starlette.requests import Request

from app.core.logging import record_security_event

SERIAL_PREFIX_RE = re.compile(r"^[A-Z0-9_-]+$")
SERIAL_RE = re.compile(r"^[A-Z0-9][A-Z0-9 _/\-]{0,99}$")
CSV_DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")

password_context = CryptContext(
    schemes=["argon2", "bcrypt"],
    deprecated="auto",
    argon2__memory_cost=65536,
    argon2__time_cost=3,
    argon2__parallelism=2,
)


class ApiError(Exception):
    """Erreur controlee retournee en JSON par les routes API.

    ``error_code`` (durcissement C4) : code machine STABLE, additif au message
    lisible (``cursor_invalid``, ``idempotency_payload_mismatch``…). Reste ``None``
    pour toutes les erreurs historiques → la reponse JSON ne gagne le champ
    ``error_code`` que lorsqu'un code est explicitement fourni (retro-compatible :
    l'APK 1.1.2 ne lit que ``error``).
    """

    def __init__(self, status_code: int, message: str, error_code: str | None = None) -> None:
        self.status_code = status_code
        self.message = message
        self.error_code = error_code
        super().__init__(message)


def normalize_serial(serial: Any) -> str:
    return str(serial or "").strip().upper()


def is_valid_serial_prefix(prefix: str) -> bool:
    return bool(SERIAL_PREFIX_RE.fullmatch(prefix))


def is_valid_serial(serial: str) -> bool:
    return bool(SERIAL_RE.fullmatch(serial))


def safe_csv_cell(value: Any) -> str:
    cell = "" if value is None else str(value)
    if cell.startswith(CSV_DANGEROUS_PREFIXES):
        return "'" + cell
    return cell


def validate_password_strength(password: str) -> list[str]:
    errors: list[str] = []
    if len(password) < 12:
        errors.append("12 caracteres minimum")
    if not re.search(r"[A-Z]", password):
        errors.append("au moins une majuscule")
    if not re.search(r"[a-z]", password):
        errors.append("au moins une minuscule")
    if not re.search(r"\d", password):
        errors.append("au moins un chiffre")
    if not re.search(r"[^A-Za-z0-9]", password):
        errors.append("au moins un symbole")
    return errors


def hash_password(password: str) -> str:
    """Hache les nouveaux mots de passe avec Argon2id."""

    return password_context.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifie Argon2 et les anciens hash bcrypt `$2y$` (comptes historiques)."""

    candidate = stored_hash
    if candidate.startswith("$2y$"):
        candidate = "$2b$" + candidate[4:]
    return password_context.verify(password, candidate)


# Hash Argon2 factice (audit A21) : permet d'exécuter une vérification même
# quand le compte n'existe pas, afin que le temps de réponse du login ne révèle
# pas l'existence d'un identifiant (énumération d'utilisateurs). Calculé une fois
# au chargement du module, sur un secret aléatoire jamais utilisable.
_DUMMY_PASSWORD_HASH = password_context.hash(secrets.token_urlsafe(16))


def verify_password_or_dummy(password: str, stored_hash: str | None) -> bool:
    """Vérifie le mot de passe en temps quasi constant vis-à-vis de l'existence du compte.

    Si ``stored_hash`` est absent (utilisateur inconnu), on exécute tout de même
    une vérification Argon2 contre un hash factice puis on renvoie ``False`` : le
    coût de calcul est comparable à celui d'un vrai compte, ce qui neutralise le
    canal temporel d'énumération (audit A21).
    """

    if not stored_hash:
        verify_password(password, _DUMMY_PASSWORD_HASH)
        return False
    return verify_password(password, stored_hash)


def csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def rotate_session(request: Request, user_id: int, session_version: int = 0) -> None:
    """Regeneration logique de session apres authentification."""

    request.session.clear()
    request.session["user_id"] = user_id
    request.session["session_version"] = session_version
    request.session["csrf_token"] = secrets.token_urlsafe(32)


def verify_csrf(request: Request, form: FormData | dict[str, Any]) -> None:
    expected = request.session.get("csrf_token", "")
    provided = str(form.get("csrf_token", ""))
    if not isinstance(expected, str) or not expected or not provided:
        record_security_event("csrf_invalid", request=request, message="Formulaire ou session sans jeton CSRF.")
        raise ApiError(419, "Session expiree ou formulaire invalide.")
    if not secrets.compare_digest(expected, provided):
        record_security_event("csrf_invalid", request=request, message="Jeton CSRF ne correspond pas a la session.")
        raise ApiError(419, "Session expiree ou formulaire invalide.")


def csrf_from_json_or_header(request: Request, data: dict[str, Any]) -> str:
    if "csrf_token" in data:
        return str(data["csrf_token"])
    return str(request.headers.get("x-csrf-token", ""))


def verify_api_csrf(request: Request, data: dict[str, Any]) -> None:
    expected = request.session.get("csrf_token", "")
    provided = csrf_from_json_or_header(request, data)
    if not isinstance(expected, str) or not expected or not provided:
        record_security_event("csrf_invalid", request=request, message="Requete API ou session sans jeton CSRF.")
        raise ApiError(419, "Session expiree ou jeton invalide.")
    if not secrets.compare_digest(expected, provided):
        record_security_event("csrf_invalid", request=request, message="Jeton CSRF API ne correspond pas a la session.")
        raise ApiError(419, "Session expiree ou jeton invalide.")


def safe_redirect_target(target: Any, fallback: str = "/admin") -> str:
    value = str(target or "").strip()
    if not value or "\r" in value or "\n" in value:
        return fallback
    parsed = urlparse(value)
    if parsed.scheme or parsed.netloc:
        return fallback
    if not value.startswith("/"):
        return fallback
    return value
