"""Tests du validateur de configuration de production (app.core.production_config_validation).

Purs (aucune base) : ``check(settings)`` reçoit un stub de configuration et
retourne (erreurs bloquantes, avertissements). Logique partagée entre le CLI
manuel (``scripts/validate_production_config.py``) et le lifespan applicatif
(durcissement C3, ``tests/test_production_config_lifespan.py``).
"""

from __future__ import annotations

from types import SimpleNamespace

from app.core.production_config_validation import check


def _prod_settings(**overrides):
    """Configuration de production SAINE par défaut ; surchargée par test."""
    base = dict(
        is_production=True,
        secret_key="x" * 48,  # longue, non-exemple
        db_pass="un-mot-de-passe-solide-123",
        require_authentication=True,
        app_is_https=True,
        public_is_https=True,
        public_base_url="https://exemple.tld",
        secure_cookies=True,
        enable_hsts=True,
        allowed_networks=["127.0.0.1/32", "192.168.1.0/24"],
        mirror_database_url="",
        mirror_db_user="",
        mirror_db_pass="",
        db_user="apsys_qr_app",
        public_qr_enabled=False,
        public_sav_enabled=False,
        # Portail client (mission « espace client ») : absent par défaut =
        # fonctionnalité désactivée, aucune garde déclenchée.
        portal_database_url="",
        portal_db_user="",
        portal_db_pass="",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def test_clean_production_config_passes():
    errors, warnings = check(_prod_settings())
    assert errors == []
    assert warnings == []


def test_short_secret_key_is_error():
    errors, _ = check(_prod_settings(secret_key="trop-court"))
    assert any("SECRET_KEY" in e for e in errors)


def test_example_secret_key_is_error():
    errors, _ = check(_prod_settings(secret_key="change-me-" + "x" * 40))
    assert any("SECRET_KEY" in e for e in errors)


def test_example_db_password_is_error():
    errors, _ = check(_prod_settings(db_pass="change-me-main-database-password"))
    assert any("DB_PASS" in e for e in errors)


def test_auth_disabled_in_production_is_error():
    errors, _ = check(_prod_settings(require_authentication=False))
    assert any("REQUIRE_AUTHENTICATION" in e for e in errors)


def test_http_in_production_is_error():
    # Surface intranet (défaut) : APSYS_APP_BASE_URL non HTTPS.
    errors, _ = check(_prod_settings(app_is_https=False))
    assert any("HTTPS" in e for e in errors)


def test_insecure_cookies_in_production_is_error():
    errors, _ = check(_prod_settings(secure_cookies=False))
    assert any("SECURE_COOKIES" in e for e in errors)


def test_open_network_is_error():
    errors, _ = check(_prod_settings(allowed_networks=["0.0.0.0/0"]))
    assert any("ALLOWED_NETWORKS" in e for e in errors)


def test_mirror_sharing_main_account_is_error():
    errors, _ = check(
        _prod_settings(
            mirror_database_url="mysql+pymysql://apsys_qr_app:p@h/m",
            mirror_db_user="apsys_qr_app",
            db_user="apsys_qr_app",
        )
    )
    assert any("miroir" in e.lower() and "compte" in e.lower() for e in errors)


def test_hsts_disabled_is_warning_not_error():
    errors, warnings = check(_prod_settings(enable_hsts=False))
    assert errors == []
    assert any("HSTS" in w for w in warnings)


def test_public_surface_without_mirror_is_warning():
    errors, warnings = check(_prod_settings(public_qr_enabled=True, mirror_database_url=""))
    assert errors == []
    assert any("miroir" in w.lower() for w in warnings)


def test_portal_sharing_main_account_is_error():
    errors, _ = check(
        _prod_settings(
            portal_database_url="mysql+pymysql://apsys_qr_app:p@h/portal",
            portal_db_user="apsys_qr_app",
            db_user="apsys_qr_app",
        )
    )
    assert any("portail" in e.lower() and "principale" in e.lower() for e in errors)


def test_portal_sharing_mirror_account_is_error():
    errors, _ = check(
        _prod_settings(
            mirror_database_url="mysql+pymysql://apsys_qr_mirror:p@h/m",
            mirror_db_user="apsys_qr_mirror",
            portal_database_url="mysql+pymysql://apsys_qr_mirror:p@h/portal",
            portal_db_user="apsys_qr_mirror",
        )
    )
    assert any("portail" in e.lower() and "miroir" in e.lower() for e in errors)


def test_portal_example_password_is_warning():
    errors, warnings = check(
        _prod_settings(
            portal_database_url="mysql+pymysql://apsys_portal_public:p@h/portal",
            portal_db_user="apsys_portal_public",
            portal_db_pass="change-me-portal-public-password",
        )
    )
    assert errors == []
    assert any("PORTAL_DB_PASS" in w for w in warnings)


def test_non_production_relaxes_https_and_cookies():
    # Hors production, HTTPS/cookies sécurisés ne sont pas imposés.
    errors, _ = check(
        _prod_settings(is_production=False, app_is_https=False, secure_cookies=False)
    )
    assert errors == []


# ---------------------------------------------------------------------------
# P1-1 (durcissement post-audit externe 2026-07-22) : HTTPS PAR SURFACE.
# Constat confirmé : `Settings.base_url`/`is_https` combinaient intranet et
# public, si bien qu'un intranet HTTP passait le validateur dès que le public
# était HTTPS (et inversement). `check()` doit désormais consulter
# `app_is_https` en surface intranet et `public_is_https` en surface publique,
# indépendamment l'un de l'autre.
# ---------------------------------------------------------------------------


def test_matrix_intranet_https_public_https_passes():
    errors, _ = check(_prod_settings(app_is_https=True, public_is_https=True))
    assert errors == []
    errors, _ = check(
        _public_settings(app_is_https=True, public_is_https=True), surface="public"
    )
    assert errors == []


def test_matrix_intranet_http_public_https_intranet_validator_refuses():
    # Le cas du constat : APSYS_APP_BASE_URL=http://… + APSYS_PUBLIC_BASE_URL=
    # https://… ne doit plus tromper le validateur INTRANET.
    errors, _ = check(_prod_settings(app_is_https=False, public_is_https=True))
    assert any("APP_BASE_URL" in e and "HTTPS" in e for e in errors)


def test_matrix_intranet_https_public_http_public_validator_refuses():
    errors, _ = check(
        _public_settings(app_is_https=True, public_is_https=False, public_base_url="http://exemple.tld"),
        surface="public",
    )
    assert any("PUBLIC_BASE_URL" in e and "HTTPS" in e for e in errors)


def test_matrix_public_base_url_absent_intranet_ok():
    # Intranet seul configuré (public_base_url absente) : la surface intranet
    # ne doit rien exiger côté public.
    errors, _ = check(_prod_settings(app_is_https=True, public_is_https=False, public_base_url=None))
    assert errors == []


def test_matrix_public_base_url_absent_public_surface_errors():
    # La même absence, mais évaluée en surface publique en prod : erreur
    # explicite (pas un simple HTTPS manquant silencieux).
    errors, _ = check(
        _public_settings(public_is_https=False, public_base_url=None), surface="public"
    )
    assert any("PUBLIC_BASE_URL" in e and "absente" in e for e in errors)


# ---------------------------------------------------------------------------
# Surface "public" (hotfix post-C3, constaté au premier déploiement NAS) : le
# conteneur public n'a JAMAIS les identifiants de la base principale
# (`.env.public.production.example` : « laisser vide », isolation F3). Le
# validateur ne doit donc pas exiger APSYS_DB_PASS côté public — mais doit y
# exiger le MIROIR, vital pour cette application.
# ---------------------------------------------------------------------------

def _public_settings(**overrides):
    """Configuration RÉELLE d'un `.env.public` de production sain : base
    principale volontairement vide, miroir renseigné."""
    base = dict(
        db_user="",
        db_pass="",
        mirror_database_url="mysql+pymysql://apsys_qr_public_reader:p@db/apsys_qr_mirror",
        mirror_db_user="apsys_qr_public_reader",
        mirror_db_pass="un-mot-de-passe-solide-456",
    )
    base.update(overrides)
    return _prod_settings(**base)


def test_public_surface_empty_main_db_pass_is_not_an_error():
    # Reproduction de la panne NAS du 2026-07-21 : avec le check intranet,
    # l'app publique ne pouvait JAMAIS démarrer en production documentée.
    errors, _ = check(_public_settings(), surface="public")
    assert errors == []


def test_intranet_surface_still_requires_main_db_pass():
    # Non-régression : la surface par défaut (intranet + CLI) exige toujours
    # la base principale.
    errors, _ = check(_prod_settings(db_pass=""))
    assert any("APSYS_DB_PASS" in e for e in errors)


def test_public_surface_missing_mirror_credentials_is_error():
    errors, _ = check(_public_settings(mirror_database_url="", mirror_db_pass=""), surface="public")
    assert any("miroir" in e.lower() for e in errors)


def test_public_surface_example_mirror_password_is_error():
    errors, _ = check(
        _public_settings(mirror_db_pass="change-me-mirror-password"), surface="public"
    )
    assert any("MIRROR_DB_PASS" in e for e in errors)


def test_public_surface_main_db_pass_present_is_warning():
    # Un APSYS_DB_PASS renseigné côté public n'empêche pas de démarrer, mais
    # signale une entorse à l'isolation F3 (ou le bouchon posé en attendant ce
    # hotfix) — à nettoyer.
    errors, warnings = check(_public_settings(db_pass="bouchon-temporaire-123"), surface="public")
    assert errors == []
    assert any("APSYS_DB_PASS" in w for w in warnings)
