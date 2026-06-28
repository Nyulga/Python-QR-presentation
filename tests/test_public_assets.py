"""Tests de PublicAssetManager (audit A04).

Ce module couvre la classe extraite de ``MirrorSyncService`` :

1. Tests **purs** (sans base) : helpers de nettoyage/validation + statuts par
   défaut. Repris du filet de caractérisation, ils prouvent que l'extraction a
   préservé le comportement à l'identique.
2. Tests **d'intégration** (testcontainers MariaDB, auto-skip sans Docker) :
   `save` / `statuses` contre une vraie base miroir — les chemins qui frappent
   la base et n'avaient **aucune couverture** avant le refactor (verrou exigé
   par l'audit avant de déplacer le code).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.domain.public_assets import PublicAssetManager, sniff_asset_content_type

# Enregistre la fixture mariadb_engine (auto-skip si Docker absent).
pytest_plugins = ["conftest_mariadb"]

# Échantillon PNG minimal valide (magic bytes + remplissage neutre).
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


# ---------------------------------------------------------------------------
# Helpers purs : _safe_filename
# ---------------------------------------------------------------------------


def test_safe_filename_strips_paths_and_specials():
    assert PublicAssetManager._safe_filename("/etc/passwd") == "passwd"
    assert PublicAssetManager._safe_filename("C:\\windows\\evil.exe") == "evil.exe"
    assert PublicAssetManager._safe_filename("a b@c#.pdf") == "a-b-c-.pdf"
    assert PublicAssetManager._safe_filename("") == "asset"


def test_safe_filename_truncates_to_160():
    long_name = "x" * 500 + ".pdf"
    assert len(PublicAssetManager._safe_filename(long_name)) == 160


# ---------------------------------------------------------------------------
# Helpers purs : _clean_sav_mail_url
# ---------------------------------------------------------------------------


def test_clean_sav_mail_url_accepts_plain_email():
    assert PublicAssetManager._clean_sav_mail_url("sav@example.com") == "mailto:sav@example.com"


def test_clean_sav_mail_url_strips_existing_mailto_and_query():
    assert (
        PublicAssetManager._clean_sav_mail_url("mailto:sav@example.com?subject=x")
        == "mailto:sav@example.com"
    )


def test_clean_sav_mail_url_rejects_invalid():
    assert PublicAssetManager._clean_sav_mail_url("pas-un-email") == ""
    assert PublicAssetManager._clean_sav_mail_url("") == ""


# ---------------------------------------------------------------------------
# Statuts par défaut (purs)
# ---------------------------------------------------------------------------


def test_default_statuses_covers_all_assets_disabled():
    statuses = PublicAssetManager.default_statuses()
    assert set(statuses) == set(PublicAssetManager.PUBLIC_ASSETS)
    for key, status in statuses.items():
        assert status["enabled"] is False
        assert status["asset_key"] == key
        assert status["has_file"] is False


def test_default_statuses_seeds_sav_templates_only_for_sav():
    statuses = PublicAssetManager.default_statuses()
    assert statuses["sav_contact"]["mail_subject_template"] == (
        PublicAssetManager.DEFAULT_SAV_MAIL_SUBJECT
    )
    assert statuses["photo"]["mail_subject_template"] == ""


# ---------------------------------------------------------------------------
# Gardes sans base miroir configurée (purs)
# ---------------------------------------------------------------------------


def test_statuses_returns_defaults_when_mirror_not_configured():
    manager = PublicAssetManager(SimpleNamespace(mirror_database_url=""))
    assert manager.statuses(1) == PublicAssetManager.default_statuses()


def test_save_errors_when_mirror_not_configured():
    manager = PublicAssetManager(SimpleNamespace(mirror_database_url=""))
    ok, message = manager.save({"photo": {"enabled": True}}, 1)
    assert ok is False
    assert "miroir" in message.lower()


# ---------------------------------------------------------------------------
# Intégration MariaDB (testcontainers) — chemins base miroir
# ---------------------------------------------------------------------------


# Schéma de la table miroir = baseline Alembic miroir (alembic/mirror/versions/
# 0001_mirror_baseline). Depuis la mission prod, le manager ne crée PLUS la table
# (plus de DDL au runtime) : c'est la migration qui la pose. La fixture reproduit
# donc ce DDL pour simuler une base miroir migrée.
_MIRROR_FAMILY_ASSETS_DDL = """
CREATE TABLE mirror_public_family_assets (
  product_family_id INT NOT NULL DEFAULT 0,
  asset_key VARCHAR(80) NOT NULL,
  enabled TINYINT(1) NOT NULL DEFAULT 0,
  title VARCHAR(120) NOT NULL,
  filename VARCHAR(180) NULL,
  content_type VARCHAR(100) NULL,
  content LONGBLOB NULL,
  external_url TEXT NULL,
  mail_subject_template TEXT NULL,
  mail_body_header_template TEXT NULL,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (product_family_id, asset_key),
  KEY idx_mirror_public_family_assets_family (product_family_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""


@pytest.fixture()
def asset_manager(mariadb_engine):
    """PublicAssetManager pointant la base miroir = conteneur MariaDB de test.

    Le conteneur sert de **base miroir migrée** : la fixture pose la table
    ``mirror_public_family_assets`` (DDL = baseline Alembic miroir), car le
    manager ne fait plus de DDL au runtime. Chaque test repart d'une table propre.
    """
    from sqlalchemy import text

    # render_as_string(hide_password=False) : sinon le mot de passe est masqué (***).
    mirror_url = mariadb_engine.url.render_as_string(hide_password=False)
    settings_stub = SimpleNamespace(
        mirror_database_url=mirror_url,
        db_connect_timeout_seconds=10,
    )
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_family_assets"))
        conn.execute(text(_MIRROR_FAMILY_ASSETS_DDL))
    yield PublicAssetManager(settings_stub)
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_family_assets"))


def test_save_then_statuses_roundtrip(asset_manager):
    ok, _ = asset_manager.save(
        {
            "photo": {
                "enabled": True,
                "title": "Ma photo",
                "file": {"content": PNG, "content_type": "image/png", "filename": "p.png"},
            }
        },
        product_family_id=7,
    )
    assert ok is True

    statuses = asset_manager.statuses(7)
    assert statuses["photo"]["enabled"] is True
    assert statuses["photo"]["title"] == "Ma photo"
    assert statuses["photo"]["has_file"] is True
    assert statuses["photo"]["filename"] == "p.png"

    # Une autre famille reste vierge (isolation par product_family_id).
    assert asset_manager.statuses(8)["photo"]["enabled"] is False


def test_save_sav_contact_normalizes_email(asset_manager):
    ok, _ = asset_manager.save(
        {"sav_contact": {"enabled": True, "external_url": "sav@example.com"}},
        product_family_id=3,
    )
    assert ok is True
    assert asset_manager.statuses(3)["sav_contact"]["external_url"] == "mailto:sav@example.com"


def test_save_sav_contact_rejects_invalid_email(asset_manager):
    ok, message = asset_manager.save(
        {"sav_contact": {"enabled": True, "external_url": "pas-un-email"}},
        product_family_id=4,
    )
    assert ok is False
    assert "sav" in message.lower()


def test_save_rejects_file_with_wrong_signature(asset_manager):
    # HTML déguisé en PNG : type déclaré autorisé mais signature incohérente.
    ok, message = asset_manager.save(
        {
            "photo": {
                "enabled": True,
                "file": {"content": b"<html></html>", "content_type": "image/png", "filename": "x.png"},
            }
        },
        product_family_id=5,
    )
    assert ok is False
    assert "signature" in message.lower()


def test_save_update_preserves_file_when_not_resent(asset_manager):
    """ON DUPLICATE KEY : un second enregistrement sans fichier conserve l'existant."""
    asset_manager.save(
        {
            "photo": {
                "enabled": True,
                "title": "T1",
                "file": {"content": PNG, "content_type": "image/png", "filename": "a.png"},
            }
        },
        product_family_id=9,
    )
    asset_manager.save(
        {"photo": {"enabled": False, "title": "T2"}},
        product_family_id=9,
    )

    status = asset_manager.statuses(9)["photo"]
    assert status["enabled"] is False
    assert status["title"] == "T2"
    assert status["has_file"] is True  # contenu conservé via COALESCE(VALUES(content), content)
    assert status["filename"] == "a.png"


def test_sniff_used_by_validation_is_importable():
    # Garde-fou : la détection magic bytes vit bien dans public_assets.
    assert sniff_asset_content_type(PNG) == "image/png"
    assert sniff_asset_content_type(b"<html>") is None
