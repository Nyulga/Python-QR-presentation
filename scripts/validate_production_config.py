"""Validation de la configuration de PRODUCTION (mission prod).

Refuse (exit 1) ou signale une configuration dangereuse avant la mise en
production. À lancer une fois le ``.env`` de prod préparé :

    python scripts/validate_production_config.py
    # ou : docker compose run --rm migrate validate-config   (si câblé)

Contrôles (durs = bloquants, doux = avertissements) :
- secret key faible / valeur d'exemple ;
- mot de passe SQL d'exemple (CHANGE-ME / test) ;
- authentification désactivée en production ;
- partie publique en HTTP (pas HTTPS) ;
- cookies non sécurisés en production ;
- ``ALLOWED_NETWORKS`` ouvert à 0.0.0.0/0 pour l'intranet ;
- base miroir partageant les identifiants de la base principale ;
- configuration miroir incomplète alors qu'une surface publique est activée.

Aucun secret n'est affiché ; seuls des constats sont rapportés.
"""

from __future__ import annotations

import sys

_EXAMPLE_MARKERS = ("change-me", "change-me-", "example", "test-local", "votre", "your-")


def _looks_like_example(value: str) -> bool:
    low = value.strip().lower()
    return any(marker in low for marker in _EXAMPLE_MARKERS)


def check(settings) -> tuple[list[str], list[str]]:
    """Retourne (erreurs bloquantes, avertissements)."""
    errors: list[str] = []
    warnings: list[str] = []
    is_prod = settings.is_production

    # Secret key
    if len(settings.secret_key) < 32:
        errors.append("APSYS_SECRET_KEY trop courte (< 32 caractères).")
    if _looks_like_example(settings.secret_key):
        errors.append("APSYS_SECRET_KEY ressemble à une valeur d'exemple — générer une clé aléatoire.")

    # Mots de passe SQL
    if not settings.db_pass or _looks_like_example(settings.db_pass):
        errors.append("APSYS_DB_PASS vide ou valeur d'exemple (CHANGE-ME/test).")

    # Auth / surfaces publiques en prod
    if is_prod and not settings.require_authentication:
        errors.append("APSYS_REQUIRE_AUTHENTICATION=false en production (login désactivé).")

    # HTTPS / cookies en prod
    if is_prod and not settings.is_https:
        errors.append("URL de base non HTTPS en production (APSYS_APP_BASE_URL / PUBLIC_BASE_URL).")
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


def main() -> int:
    from app.core.config import get_settings

    settings = get_settings()
    errors, warnings = check(settings)

    for w in warnings:
        print(f"[AVERTISSEMENT] {w}")
    for e in errors:
        print(f"[ERREUR] {e}", file=sys.stderr)

    if errors:
        print(f"\nConfiguration de production REFUSÉE : {len(errors)} erreur(s).", file=sys.stderr)
        return 1
    if warnings:
        print(f"\nConfiguration acceptable avec {len(warnings)} avertissement(s).")
    else:
        print("Configuration de production VALIDE.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
