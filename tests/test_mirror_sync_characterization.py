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
from app.domain.services import build_serial_url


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


# A19 : `build_serial_url` (app.domain.services) est l'unique implémentation ;
# MirrorSyncService l'utilise désormais directement (plus de `_build_serial_url`).
def test_build_serial_url_uses_template_and_encodes_serial():
    url = build_serial_url(
        "ab 0001",
        "https://intra.example",
        "{mirror_base_url}/product?sn={serial_url}",
        mirror_base_url="https://public.example/",
    )
    assert url == "https://public.example/product?sn=AB%200001"


def test_build_serial_url_falls_back_on_bad_template():
    url = build_serial_url(
        "AB0001",
        "https://intra.example",
        "{cle_inconnue}",
        mirror_base_url="https://public.example",
    )
    assert url == "https://public.example/product?sn=AB0001"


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
