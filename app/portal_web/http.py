"""Aides HTTP du portail client : cookies, CSRF, empreintes.

Couche : présentation (détails du protocole — AUCUNE règle métier).

Cookies (spec §10.2, arbitrage A1) :
- le préfixe ``__Host-`` impose ``Secure`` TOUJOURS (spécification navigateurs),
  incompatible avec la recette Docker locale en HTTP → noms préfixés en
  production uniquement, noms nus hors production ;
- session : porte le token ALÉATOIRE en clair (le serveur n'en stocke que le
  hash) — HttpOnly, SameSite=Lax, Path=/, sans Domain, durée = borne absolue.

CSRF (spec §10.3) :
- formulaires AVANT session (connexion) : double-soumission — un cookie
  aléatoire doit correspondre au champ caché (le HTML est rendu par nous, un
  site tiers ne peut pas lire le cookie) ;
- formulaires SOUS session (déconnexion, mot de passe, recherche) : jeton
  DÉRIVÉ de la session — HMAC(secret, hash du token de session) — donc lié à
  la session et non réutilisable entre comptes, sans stockage supplémentaire.

Empreintes client : HMAC poivré par la clé secrète (jamais l'IP/user-agent en
clair — ``rules.hash_fingerprint``).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets

from fastapi import Request
from starlette.responses import Response

from app.core.config import Settings
from app.domain.portal.rules import hash_fingerprint, hash_session_token

SESSION_COOKIE_PROD = "__Host-apsys-portal"
SESSION_COOKIE_DEV = "apsys-portal"
CSRF_COOKIE_PROD = "__Host-apsys-portal-csrf"
CSRF_COOKIE_DEV = "apsys-portal-csrf"


def session_cookie_name(settings: Settings) -> str:
    """Nom du cookie de session selon l'environnement (arbitrage A1)."""

    return SESSION_COOKIE_PROD if settings.is_production else SESSION_COOKIE_DEV


def csrf_cookie_name(settings: Settings) -> str:
    """Nom du cookie CSRF anonyme (double-soumission du formulaire de connexion)."""

    return CSRF_COOKIE_PROD if settings.is_production else CSRF_COOKIE_DEV


def set_session_cookie(response: Response, settings: Settings, token: str) -> None:
    """Pose le cookie de session (token en clair côté navigateur UNIQUEMENT)."""

    response.set_cookie(
        session_cookie_name(settings),
        token,
        max_age=settings.portal_session_absolute_seconds,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: Settings) -> None:
    """Efface le cookie de session (mêmes attributs, valeur vide, max_age=0)."""

    response.set_cookie(
        session_cookie_name(settings),
        "",
        max_age=0,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def read_session_token(request: Request, settings: Settings) -> str:
    """Token de session porté par le cookie (chaîne vide si absent)."""

    return str(request.cookies.get(session_cookie_name(settings)) or "")


def csrf_cookie_value(request: Request, settings: Settings) -> tuple[str, bool]:
    """Valeur du cookie CSRF anonyme + faut-il (re)poser le cookie.

    La valeur doit être connue AVANT le rendu du gabarit (champ caché) alors
    que le cookie se pose sur la réponse APRÈS : d'où la paire (valeur,
    à_poser). Une valeur existante plausible (longueur d'un
    ``secrets.token_urlsafe(32)``) est réutilisée telle quelle.
    """

    current = str(request.cookies.get(csrf_cookie_name(settings)) or "")
    if len(current) >= 32:
        return current, False
    return secrets.token_urlsafe(32), True


def set_csrf_cookie(response: Response, settings: Settings, value: str) -> None:
    """Pose le cookie CSRF anonyme (cookie de session navigateur, sans max_age)."""

    response.set_cookie(
        csrf_cookie_name(settings),
        value,
        httponly=True,
        secure=settings.is_production,
        samesite="lax",
        path="/",
    )


def double_submit_ok(cookie_value: str, submitted: str) -> bool:
    """Validation CSRF de connexion : champ caché == cookie (comparaison constante)."""

    cookie_clean = str(cookie_value or "")
    submitted_clean = str(submitted or "")
    if len(cookie_clean) < 32 or not submitted_clean:
        return False
    return hmac.compare_digest(cookie_clean, submitted_clean)


def session_csrf_token(secret: str, session_token: str) -> str:
    """Jeton CSRF LIÉ à la session : HMAC(secret, hash du token de session).

    Dérivé — rien à stocker : toute rotation de session change le jeton, et un
    jeton volé sur une session A ne vaut rien sur une session B (spec §10.3).
    """

    material = "portal-csrf:" + hash_session_token(session_token)
    return hmac.new(secret.encode("utf-8"), material.encode("utf-8"), hashlib.sha256).hexdigest()


def session_csrf_ok(secret: str, session_token: str, submitted: str) -> bool:
    """Validation CSRF des formulaires sous session (comparaison constante)."""

    if not session_token or not submitted:
        return False
    return hmac.compare_digest(session_csrf_token(secret, session_token), str(submitted))


def client_ip(request: Request) -> str:
    """IP client vue par l'app (``--proxy-headers`` résout X-Forwarded-For)."""

    return request.client.host if request.client else "unknown"


def client_fingerprints(request: Request, settings: Settings) -> tuple[str | None, str | None]:
    """Empreintes (ip_hash, user_agent_hash) poivrées — jamais les valeurs brutes."""

    return (
        hash_fingerprint(client_ip(request), settings.secret_key),
        hash_fingerprint(request.headers.get("user-agent"), settings.secret_key),
    )
