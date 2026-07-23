"""Mission Sync SQL gouvernance publication (Lot 2) — câblage POST des 2 cases.

Vérifie que ``enregistrer_sync_miroir`` (application/settings/fiche_publique.py)
lit ``publish_reference``/``publish_sav_contact`` dans le formulaire et les
persiste RÉELLEMENT (round-trip) — nécessite MariaDB : ``AppSettingRepository.set``
utilise ``INSERT ... ON DUPLICATE KEY UPDATE`` (dialecte MySQL), incompatible SQLite.

Auto-skip sans Docker (cf. conftest_mariadb.py).
"""

from __future__ import annotations

pytest_plugins = ["conftest_mariadb"]


class _FakeForm:
    """Formulaire minimal (``.get``/``.getlist``) — mêmes clés qu'un POST réel."""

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
    # ``enregistrer_sync_miroir`` fait un ``db.commit()`` interne — la session
    # partagée (scope=session) n'est PAS rollback-able après coup (cf.
    # ``conftest_mariadb.mariadb_session``). Nom d'utilisateur UNIQUE par test
    # pour ne jamais violer la contrainte ``users.username`` entre les tests
    # de ce module (même pattern que ``sync_env`` : nettoyage explicite requis
    # pour les données committées, ici via des noms disjoints).
    from app.domain.models import User

    user = User(username=username, role="admin", password_hash="x")
    session.add(user)
    session.flush()
    return user


def test_post_persists_both_flags_unchecked(mariadb_engine, mariadb_session):
    """Les 2 cases ABSENTES du form (décochées) → persistées False, relues False."""
    from sqlalchemy import text

    from app.application.settings.fiche_publique import enregistrer_sync_miroir
    from app.domain.repositories import AppSettingRepository

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings"))
    user = _seed_user(mariadb_session, "sync_admin_unchecked")
    mariadb_session.commit()

    form = _FakeForm({"public_fields[]": ["client"]})  # ni publish_reference ni publish_sav_contact
    enregistrer_sync_miroir(mariadb_session, form, user)

    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["publish_reference"] is False
    assert settings["publish_sav_contact"] is False


def test_post_persists_both_flags_checked(mariadb_engine, mariadb_session):
    from sqlalchemy import text

    from app.application.settings.fiche_publique import enregistrer_sync_miroir
    from app.domain.repositories import AppSettingRepository

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings"))
    user = _seed_user(mariadb_session, "sync_admin_checked")
    mariadb_session.commit()

    form = _FakeForm({"publish_reference": "1", "publish_sav_contact": "1"})
    enregistrer_sync_miroir(mariadb_session, form, user)

    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is True


def test_post_can_decoche_only_sav_leaving_reference_true(mariadb_engine, mariadb_session):
    """Décochage indépendant : SAV décoché seul, référence reste cochée."""
    from sqlalchemy import text

    from app.application.settings.fiche_publique import enregistrer_sync_miroir
    from app.domain.repositories import AppSettingRepository

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings"))
    user = _seed_user(mariadb_session, "sync_admin_partial")
    mariadb_session.commit()

    form = _FakeForm({"publish_reference": "1"})  # publish_sav_contact absent
    enregistrer_sync_miroir(mariadb_session, form, user)

    settings = AppSettingRepository(mariadb_session).public_product_sheet_settings()
    assert settings["publish_reference"] is True
    assert settings["publish_sav_contact"] is False
