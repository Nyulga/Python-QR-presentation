"""Écran Réglages Logistique (lot P5) — round-trip réel + clés obsolètes non écrites.

Vérifie que ``enregistrer_reglages_logistique`` persiste RÉELLEMENT les
réglages de documents publics (colonnes BL, champs logistique,
``bundle_show_order_number``) ET — assertion centrale du lot P5 — que le JSON
écrit ne porte PLUS AUCUNE clé obsolète (``fields``, ``custom_field_ids``,
``bundle_fields``, ``publish_reference``, ``publish_sav_contact``). Nécessite
MariaDB : ``AppSettingRepository.set`` utilise ``ON DUPLICATE KEY UPDATE``
(dialecte MySQL), incompatible SQLite.

Auto-skip sans Docker (cf. conftest_mariadb.py).
"""

from __future__ import annotations

import json

pytest_plugins = ["conftest_mariadb"]

OBSOLETE_KEYS = (
    "fields",
    "custom_field_ids",
    "bundle_fields",
    "publish_reference",
    "publish_sav_contact",
)


class _FakeForm:
    def __init__(self, values: dict | None = None) -> None:
        self._values = values or {}

    def get(self, key, default=""):
        return self._values.get(key, default)

    def getlist(self, key):
        value = self._values.get(key)
        if value is None:
            return []
        return value if isinstance(value, list) else [value]


def _seed_user(session, username):
    # Commit interne du cas d'usage → noms d'utilisateur disjoints par test
    # (même contrainte que ``test_settings_sav_flags.py``).
    from app.domain.models import User

    user = User(username=username, role="admin", password_hash="x")
    session.add(user)
    session.flush()
    return user


def _clean_settings(mariadb_engine):
    from sqlalchemy import text

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings"))


def _raw_stored_json(mariadb_engine) -> dict:
    from sqlalchemy import text

    with mariadb_engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT setting_value FROM app_settings"
                " WHERE setting_key = 'public_product_sheet_settings'"
            )
        ).fetchone()
    assert row is not None, "Le réglage doit exister après l'enregistrement."
    return json.loads(row[0])


def test_post_persists_document_settings_and_writes_no_obsolete_key(
    mariadb_engine, mariadb_session
):
    from app.application.settings.reglages_logistique import (
        enregistrer_reglages_logistique,
    )
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    user = _seed_user(mariadb_session, "logi_admin_checked")
    mariadb_session.commit()

    form = _FakeForm(
        {
            "public_delivery_note_fields[]": ["order_number", "product_family"],
            "bundle_show_order_number": "1",
        }
    )
    enregistrer_reglages_logistique(mariadb_session, form, user)

    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["delivery_note_fields"] == ["order_number", "product_family"]
    assert settings["bundle_show_order_number"] is True

    # L'assertion CENTRALE du lot : le JSON écrit ne porte plus les clés
    # obsolètes de la sélection globale (l'autorité est aux références).
    raw = _raw_stored_json(mariadb_engine)
    for key in OBSOLETE_KEYS:
        assert key not in raw, (
            f"La clé obsolète {key!r} ne doit PLUS être écrite dans "
            "public_product_sheet_settings (lot P5)."
        )


def test_post_unchecked_bundle_order_number_is_persisted_false(
    mariadb_engine, mariadb_session
):
    """Case absente du POST = décochée : ``bundle_show_order_number`` False,
    listes BL vides (opt-in refermé)."""
    from app.application.settings.reglages_logistique import (
        enregistrer_reglages_logistique,
    )
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    user = _seed_user(mariadb_session, "logi_admin_unchecked")
    mariadb_session.commit()

    enregistrer_reglages_logistique(mariadb_session, _FakeForm({}), user)

    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["bundle_show_order_number"] is False
    assert settings["delivery_note_fields"] == []
    assert settings["delivery_note_custom_field_ids"] == []


def test_legacy_json_is_read_tolerantly_then_rewritten_clean(
    mariadb_engine, mariadb_session
):
    """Un JSON pré-P5 en base (avec les 5 clés obsolètes) : la lecture ne plante
    pas et n'expose pas les clés obsolètes ; le lot ne les PURGE pas tant qu'on
    n'enregistre rien ; un enregistrement depuis l'écran Logistique réécrit un
    JSON propre (conséquence assumée, documentée)."""
    from sqlalchemy import text

    from app.application.settings.reglages_logistique import (
        enregistrer_reglages_logistique,
    )
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    legacy = {
        "fields": ["serial", "client"],
        "custom_field_ids": [3],
        "bundle_fields": ["product_serial"],
        "publish_reference": False,
        "publish_sav_contact": True,
        "bundle_show_order_number": False,
        "delivery_note_fields": ["order_number"],
        "delivery_note_custom_field_ids": [],
    }
    with mariadb_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO app_settings (setting_key, setting_value)"
                " VALUES ('public_product_sheet_settings', :value)"
            ),
            {"value": json.dumps(legacy, ensure_ascii=False)},
        )
    user = _seed_user(mariadb_session, "logi_admin_legacy")
    mariadb_session.commit()

    # Lecture tolérante : clés effectives relues, obsolètes absentes du résultat.
    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["bundle_show_order_number"] is False
    assert settings["delivery_note_fields"] == ["order_number"]
    for key in OBSOLETE_KEYS:
        assert key not in settings

    # Pas de purge tant qu'on n'écrit pas : le JSON stocké garde ses vieilles clés.
    assert "fields" in _raw_stored_json(mariadb_engine)

    # Un enregistrement depuis l'écran réécrit un JSON limité aux clés effectives.
    enregistrer_reglages_logistique(
        mariadb_session, _FakeForm({"bundle_show_order_number": "1"}), user
    )
    raw = _raw_stored_json(mariadb_engine)
    assert raw["bundle_show_order_number"] is True
    for key in OBSOLETE_KEYS:
        assert key not in raw
