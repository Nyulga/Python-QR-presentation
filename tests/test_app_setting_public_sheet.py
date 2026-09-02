"""Lecture TOLÉRANTE de ``public_product_sheet_settings`` après le lot P5.

Depuis les lots P2/P3, la sélection globale de champs (``fields``,
``custom_field_ids``, ``bundle_fields``, ``publish_reference``,
``publish_sav_contact``) n'a plus aucune autorité — le lot P5 cesse de l'écrire.
Mais les JSON déjà en base (installs pré-P5) la portent ENCORE : ce fichier
verrouille le contrat de lecture — ne jamais planter dessus, ne jamais la
laisser ressortir, et relire fidèlement les clés encore effectives
(``bundle_show_order_number``, ``delivery_note_fields``,
``delivery_note_custom_field_ids``). Aucune purge en base dans ce lot.

Tests unitaires SANS base : le mixin ne dépend que de ``self.get(...)``
(facade KV), stubbée ici.
"""

from __future__ import annotations

from app.domain.repositories.app_setting_public_sheet import PublicSheetSettingsMixin

OBSOLETE_KEYS = (
    "fields",
    "custom_field_ids",
    "bundle_fields",
    "publish_reference",
    "publish_sav_contact",
)


class _FakeSettings(PublicSheetSettingsMixin):
    """Double minimal : seul ``get`` est requis par le mixin sous test."""

    def __init__(self, raw: str = "") -> None:
        self._raw = raw

    def get(self, key: str, default: str = "") -> str:
        return self._raw or default


def test_defaults_when_no_settings_stored():
    """Install neuve : n° de commande bundle affiché, listes BL vides (opt-in)."""
    settings = _FakeSettings("").public_product_sheet_settings()
    assert settings["bundle_show_order_number"] is True
    assert settings["delivery_note_fields"] == []
    assert settings["delivery_note_custom_field_ids"] == []


def test_legacy_json_with_obsolete_keys_is_read_without_error_and_without_leak():
    """Le scénario exact du risque P5 : un JSON pré-P5 complet (avec les 5 clés
    obsolètes) doit se relire SANS erreur, les clés obsolètes ne ressortent PAS,
    et les clés encore effectives sont relues fidèlement."""
    raw = (
        '{"fields": ["serial", "client"], "custom_field_ids": [3],'
        ' "bundle_fields": ["product_serial"], "publish_reference": false,'
        ' "publish_sav_contact": true, "bundle_show_order_number": false,'
        ' "delivery_note_fields": ["order_number"],'
        ' "delivery_note_custom_field_ids": [7]}'
    )
    settings = _FakeSettings(raw).public_product_sheet_settings()
    for key in OBSOLETE_KEYS:
        assert key not in settings, (
            f"La clé obsolète {key!r} ne doit plus sortir du repository : plus "
            "aucun consommateur ne doit pouvoir s'y raccrocher par accident."
        )
    assert settings["bundle_show_order_number"] is False
    assert settings["delivery_note_fields"] == ["order_number"]
    assert settings["delivery_note_custom_field_ids"] == [7]


def test_explicit_values_of_effective_keys_are_honored():
    raw = '{"bundle_show_order_number": false, "delivery_note_fields": [" order_number ", ""]}'
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["bundle_show_order_number"] is False
    # Normalisation : espaces retirés, entrées vides ignorées.
    assert settings["delivery_note_fields"] == ["order_number"]


def test_invalid_json_falls_back_to_defaults():
    settings = _FakeSettings("{pas du json").public_product_sheet_settings()
    assert settings["bundle_show_order_number"] is True
    assert settings["delivery_note_fields"] == []
    assert settings["delivery_note_custom_field_ids"] == []


def test_wrong_types_are_neutralized_not_crashing():
    """Types inattendus (base éditée à la main) : listes non-listes → vides,
    ids non numériques ignorés, doublons écrasés."""
    raw = (
        '{"delivery_note_fields": "pas-une-liste",'
        ' "delivery_note_custom_field_ids": ["7", "x", 7, -1, 0]}'
    )
    settings = _FakeSettings(raw).public_product_sheet_settings()
    assert settings["delivery_note_fields"] == []
    assert settings["delivery_note_custom_field_ids"] == [7]
