"""Validation de la configuration de PRODUCTION — fail-closed au démarrage.

Rôle du fichier : source unique de vérité des contrôles de configuration
« dangereuse » (secrets faibles, HTTPS/cookies incohérents, réseau intranet
ouvert, bases partageant des identifiants…). Deux consommateurs :
- **`app.main`/`app.public_main`** (lifespan) : en mode production, le
  démarrage est REFUSÉ si un contrôle bloquant échoue — même motif que
  `app.core.schema_validation` (refus fail-closed, message actionnable,
  aucune écriture, mode dev totalement inchangé) ;
- **`scripts/validate_production_config.py`** (CLI pré-déploiement, mission
  prod historique) : vérification manuelle AVANT de préparer un `.env` de
  prod, en dehors du cycle de vie de l'application.

Aucun secret n'est jamais affiché ni journalisé ; seuls des constats
(nom de variable, nature du problème) sont rapportés.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.core.config import Settings

_EXAMPLE_MARKERS = ("change-me", "change-me-", "example", "test-local", "votre", "your-")


def _looks_like_example(value: str) -> bool:
    low = value.strip().lower()
    return any(marker in low for marker in _EXAMPLE_MARKERS)


class ConfigValidationError(RuntimeError):
    """Configuration de production invalide : démarrage refusé (fail-closed)."""


def check(settings: "Settings", *, surface: str = "intranet") -> tuple[list[str], list[str]]:
    """Retourne (erreurs bloquantes, avertissements) pour ``settings``.

    Contrôles (durs = bloquants, doux = avertissements) : secret key
    faible/exemple, mot de passe SQL d'exemple, authentification désactivée en
    production, partie publique en HTTP, cookies non sécurisés, réseau
    intranet ouvert à tout, bases miroir/portail partageant des identifiants
    avec la principale, surface publique activée sans miroir configuré.

    ``surface`` distingue l'application appelante (hotfix post-C3, constaté au
    premier déploiement NAS) :
    - ``"intranet"`` (défaut, aussi utilisé par le CLI pré-déploiement) : la
      base PRINCIPALE est obligatoire → ``APSYS_DB_PASS`` vide = erreur ;
    - ``"public"`` : l'app publique n'a JAMAIS les identifiants de la base
      principale (`.env.public` : « laisser vide », isolation F3) → exiger
      ``APSYS_DB_PASS`` la rendait indémarrable en production. C'est le
      MIROIR qui lui est vital : identifiants miroir absents = erreur.
    """
    errors: list[str] = []
    warnings: list[str] = []
    is_prod = settings.is_production
    is_public_surface = surface == "public"

    # Secret key
    if len(settings.secret_key) < 32:
        errors.append("APSYS_SECRET_KEY trop courte (< 32 caractères).")
    if _looks_like_example(settings.secret_key):
        errors.append("APSYS_SECRET_KEY ressemble à une valeur d'exemple — générer une clé aléatoire.")

    # Mots de passe SQL — selon la surface : la base principale n'existe pas
    # côté public (isolation F3), le miroir n'est pas optionnel côté public.
    if is_public_surface:
        if not settings.mirror_database_url or not settings.mirror_db_pass:
            errors.append(
                "Identifiants de la base miroir absents (APSYS_MIRROR_DB_*) — "
                "l'application publique ne peut pas fonctionner sans le miroir."
            )
        elif _looks_like_example(settings.mirror_db_pass):
            errors.append("APSYS_MIRROR_DB_PASS ressemble à une valeur d'exemple.")
        if settings.db_pass:
            warnings.append(
                "APSYS_DB_PASS renseigné côté application publique : à laisser vide "
                "(l'app publique ne se connecte jamais à la base principale, F3)."
            )
    elif not settings.db_pass or _looks_like_example(settings.db_pass):
        errors.append("APSYS_DB_PASS vide ou valeur d'exemple (CHANGE-ME/test).")

    # Auth / surfaces publiques en prod
    if is_prod and not settings.require_authentication:
        errors.append("APSYS_REQUIRE_AUTHENTICATION=false en production (login désactivé).")

    # HTTPS / cookies en prod — contrôle PAR SURFACE (durcissement P1-1) : une
    # surface publique HTTPS ne doit pas masquer un intranet HTTP, et
    # inversement (cf. app.core.config.app_is_https / public_is_https).
    if is_prod:
        if is_public_surface:
            if not settings.public_base_url:
                errors.append(
                    "APSYS_PUBLIC_BASE_URL absente en production sur la surface publique."
                )
            elif not settings.public_is_https:
                errors.append("APSYS_PUBLIC_BASE_URL non HTTPS en production (surface publique).")
        elif not settings.app_is_https:
            errors.append("APSYS_APP_BASE_URL non HTTPS en production (surface intranet).")
    if is_prod and not settings.secure_cookies:
        errors.append("APSYS_SECURE_COOKIES=false en production.")
    if is_prod and not settings.enable_hsts:
        warnings.append("APSYS_ENABLE_HSTS=false : à activer après validation du certificat TLS.")

    # Réseau intranet ouvert
    if "0.0.0.0/0" in settings.allowed_networks or "::/0" in settings.allowed_networks:
        errors.append("APSYS_ALLOWED_NETWORKS ouvert à tout l'Internet (0.0.0.0/0) — restreindre au LAN.")
    if not settings.allowed_networks:
        warnings.append("APSYS_ALLOWED_NETWORKS vide : l'intranet n'est pas restreint par IP.")

    # Base miroir vs principale
    mirror_url = settings.mirror_database_url
    if mirror_url:
        if settings.mirror_db_user and settings.mirror_db_user == settings.db_user:
            errors.append("La base miroir utilise le même compte SQL que la base principale.")
        if settings.mirror_db_pass and _looks_like_example(settings.mirror_db_pass):
            warnings.append("APSYS_MIRROR_DB_PASS ressemble à une valeur d'exemple.")

    # Surfaces publiques activées sans miroir configuré
    if (settings.public_qr_enabled or settings.public_sav_enabled) and not mirror_url:
        warnings.append(
            "Surface publique activée (QR/SAV) mais base miroir non configurée "
            "(APSYS_MIRROR_DB_*)."
        )

    # Base portail client (mission « espace client ») : moindre privilège —
    # chaque base a son compte SQL dédié, jamais partagé avec une autre base.
    portal_url = settings.portal_database_url
    if portal_url:
        if settings.portal_db_user and settings.portal_db_user == settings.db_user:
            errors.append("La base portail utilise le même compte SQL que la base principale.")
        if settings.portal_db_user and settings.portal_db_user == settings.mirror_db_user:
            errors.append("La base portail utilise le même compte SQL que la base miroir.")
        if settings.portal_db_pass and _looks_like_example(settings.portal_db_pass):
            warnings.append("APSYS_PORTAL_DB_PASS ressemble à une valeur d'exemple.")

    return errors, warnings


def validate_production_config(settings: "Settings", *, surface: str = "intranet") -> list[str]:
    """Lève ``ConfigValidationError`` si la config de prod est invalide.

    À appeler au lifespan, UNIQUEMENT si ``settings.is_production`` (mode dev
    strictement inchangé — cet appel n'existe pas hors production). Message
    actionnable : une ligne par erreur, jamais de valeur de secret. Renvoie la
    liste des avertissements (non bloquants) pour journalisation par l'appelant.
    ``surface`` : cf. ``check`` (``app.public_main`` passe ``"public"``).
    """
    errors, warnings = check(settings, surface=surface)
    if errors:
        detail = "\n".join(f"  - {e}" for e in errors)
        raise ConfigValidationError(
            f"Configuration de production invalide ({len(errors)} erreur(s)) :\n{detail}"
        )
    return warnings
