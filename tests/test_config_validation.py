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
        is_https=True,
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
    errors, _ = check(_prod_settings(is_https=False))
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
    errors, _ = check(_prod_settings(is_production=False, is_https=False, secure_cookies=False))
    assert errors == []
