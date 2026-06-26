"""Tests de caractérisation de MirrorSyncService (audit A04).

Filet de sécurité AVANT refactor du god class : ces tests verrouillent le
comportement observable de la surface pure/testable du service (nettoyage de
config, helpers de formatage, gardes de `run`) pour que toute décomposition
ultérieure préserve exactement le comportement actuel.

Aucune base requise : les classmethods/staticmethods sont pures, et les gardes
de `run` sont exercées avec un stub de settings (`mirror_database_url` vide).
"""

from __future__ import annotations

from types import SimpleNamespace

from app.domain.mirror_sync import MirrorSyncService


# ---------------------------------------------------------------------------
# Nettoyage de configuration (liste blanche stricte)
# ---------------------------------------------------------------------------


def test_clean_datasets_keeps_only_known_and_dedups():
    result = MirrorSyncService.clean_datasets(
        ["public_product_sheet", "inconnu", "public_product_sheet", "", None]  # type: ignore[list-item]
    )
    assert result == ["public_product_sheet"]


def test_clean_datasets_empty_when_nothing_allowed():
    assert MirrorSyncService.clean_datasets(["x", "y"]) == []


def test_clean_public_fields_forces_serial_first():
    result = MirrorSyncService.clean_public_fields(["client", "statut"])
    assert result[0] == "serial"
    assert "client" in result and "statut" in result


def test_clean_public_fields_keeps_serial_position_if_present():
    result = MirrorSyncService.clean_public_fields(["serial", "client"])
    assert result == ["serial", "client"]


def test_clean_public_fields_drops_unknown_and_dedups():
    result = MirrorSyncService.clean_public_fields(["client", "client", "bidon"])
    assert result == ["serial", "client"]


def test_clean_public_bundle_fields_forces_product_serial_first():
    result = MirrorSyncService.clean_public_bundle_fields(["client", "statut"])
    assert result[0] == "product_serial"
    assert "client" in result and "statut" in result


# ---------------------------------------------------------------------------
# Helpers de formatage (purs)
# ---------------------------------------------------------------------------


def test_serial_key_normalizes_uppercase_and_strip():
    assert MirrorSyncService._serial_key("ab 0001") == "AB 0001"
    assert MirrorSyncService._serial_key("  xy-9 ") == "XY-9"
    assert MirrorSyncService._serial_key(None) == ""


def test_public_value_none_becomes_empty_string():
    assert MirrorSyncService._public_value(None) == ""
    assert MirrorSyncService._public_value(0) == "0"
    assert MirrorSyncService._public_value("ok") == "ok"


def test_safe_filename_strips_paths_and_specials():
    assert MirrorSyncService._safe_filename("/etc/passwd") == "passwd"
    assert MirrorSyncService._safe_filename("C:\\windows\\evil.exe") == "evil.exe"
    assert MirrorSyncService._safe_filename("a b@c#.pdf") == "a-b-c-.pdf"
    assert MirrorSyncService._safe_filename("") == "asset"


def test_safe_filename_truncates_to_160():
    long_name = "x" * 500 + ".pdf"
    assert len(MirrorSyncService._safe_filename(long_name)) == 160


def test_clean_sav_mail_url_accepts_plain_email():
    assert MirrorSyncService._clean_sav_mail_url("sav@example.com") == "mailto:sav@example.com"


def test_clean_sav_mail_url_strips_existing_mailto_and_query():
    assert (
        MirrorSyncService._clean_sav_mail_url("mailto:sav@example.com?subject=x")
        == "mailto:sav@example.com"
    )


def test_clean_sav_mail_url_rejects_invalid():
    assert MirrorSyncService._clean_sav_mail_url("pas-un-email") == ""
    assert MirrorSyncService._clean_sav_mail_url("") == ""


def test_build_serial_url_uses_template_and_encodes_serial():
    url = MirrorSyncService._build_serial_url(
        "ab 0001",
        "https://intra.example",
        "{mirror_base_url}/product?sn={serial_url}",
        mirror_base_url="https://public.example/",
    )
    assert url == "https://public.example/product?sn=AB%200001"


def test_build_serial_url_falls_back_on_bad_template():
    url = MirrorSyncService._build_serial_url(
        "AB0001",
        "https://intra.example",
        "{cle_inconnue}",
        mirror_base_url="https://public.example",
    )
    assert url == "https://public.example/product?sn=AB0001"


# ---------------------------------------------------------------------------
# Statuts d'assets par défaut (purs)
# ---------------------------------------------------------------------------


def test_default_public_asset_statuses_covers_all_assets_disabled():
    statuses = MirrorSyncService.default_public_asset_statuses()
    assert set(statuses) == set(MirrorSyncService.PUBLIC_ASSETS)
    for key, status in statuses.items():
        assert status["enabled"] is False
        assert status["asset_key"] == key
        assert status["has_file"] is False


def test_default_public_asset_statuses_seeds_sav_templates_only_for_sav():
    statuses = MirrorSyncService.default_public_asset_statuses()
    assert statuses["sav_contact"]["mail_subject_template"] == (
        MirrorSyncService.DEFAULT_SAV_MAIL_SUBJECT
    )
    assert statuses["photo"]["mail_subject_template"] == ""


# ---------------------------------------------------------------------------
# Gardes de run() (sans base miroir)
# ---------------------------------------------------------------------------


def test_run_rejects_when_no_allowed_dataset():
    service = MirrorSyncService(None, SimpleNamespace(mirror_database_url=""))  # type: ignore[arg-type]
    result = service.run(["inconnu"])
    assert result["status"] == "error"
    assert result["counts"] == {}


def test_run_rejects_when_mirror_db_not_configured():
    service = MirrorSyncService(None, SimpleNamespace(mirror_database_url=""))  # type: ignore[arg-type]
    result = service.run(["public_product_sheet"])
    assert result["status"] == "error"
    assert "miroir" in result["message"].lower()
