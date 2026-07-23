"""Mission Sync SQL gouvernance publication — réglages ``publish_reference`` /
``publish_sav_contact`` (Lot 1, domaine pur).

Tests unitaires SANS base : ``PublicSheetSettingsMixin.public_product_sheet_settings``
ne dépend que de ``self.get(...)`` (facade KV), stubbée ici. Verrouille R1/R2 :
une clé absente du JSON existant (installs pré-mission) retombe sur ``True``
(défaut) — jamais ``False`` par accident de lecture, jamais de régression de
publication au déploiement.
"""

from __future__ import annotations

from app.domain.repositories.app_setting_public_sheet import PublicSheetSettingsMixin


class _FakeSettings(PublicSheetSettingsMixin):
    """Double minimal : seul ``get`` est requis par le mixin sous test."""

    def __init__(self, raw: str = "") -> None:
        self._raw = raw

    def get(self, key: str, default: str = "") -> str:
        return self._raw or default


def test_defaults_are_true_when_no_settings_stored():
    """R2 — aucune ligne ``app_settings`` du tout (install neuve) → True/True."""
    settings = _FakeSettings("").public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is True


def test_missing_keys_in_existing_json_default_to_true():
    """R2 — scénario exact du risque : un JSON existant (install PRÉ-mission,
    sans les 2 nouvelles clés) ne doit JAMAIS faire retomber les flags à False."""
    raw = '{"fields": ["client", "statut"], "custom_field_ids": [3]}'
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is True
    # Le reste du JSON existant est préservé (pas d'effet de bord du lot).
    assert settings["fields"] == ["client", "statut"]
    assert settings["custom_field_ids"] == [3]


def test_explicit_false_is_honored():
    """Un décochage explicite et persisté est bien lu False (pas écrasé par le défaut)."""
    raw = '{"publish_reference": false, "publish_sav_contact": false}'
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["publish_reference"] is False
    assert settings["publish_sav_contact"] is False


def test_explicit_true_is_honored():
    raw = '{"publish_reference": true, "publish_sav_contact": true}'
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is True


def test_only_one_flag_decoche_leaves_the_other_true():
    raw = '{"publish_sav_contact": false}'
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is False
