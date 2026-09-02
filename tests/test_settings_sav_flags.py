"""Écran Réglages SAV (lot P5) — câblage POST des interrupteurs, round-trip réel.

Migration SANS perte d'assertion des 3 tests de
``test_settings_mirror_sync_publish_flags.py`` (supprimé au lot P5) : mêmes
sujets — case absente du POST = décochée, cases cochées persistées, décochage
INDÉPENDANT — mais sur le cas d'usage du nouvel écran
(``enregistrer_reglages_sav``) et sur les clés encore effectives
(``rma_public_enabled`` / ``public_sav_enabled`` ; les ex-clés
``publish_reference``/``publish_sav_contact`` sont obsolètes et ne sont plus
écrites nulle part). Nécessite MariaDB : ``AppSettingRepository.set`` utilise
``INSERT ... ON DUPLICATE KEY UPDATE`` (dialecte MySQL), incompatible SQLite.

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
    # ``enregistrer_reglages_sav`` fait un ``db.commit()`` interne — la session
    # partagée (scope=session) n'est PAS rollback-able après coup (cf.
    # ``conftest_mariadb.mariadb_session``). Nom d'utilisateur UNIQUE par test
    # pour ne jamais violer la contrainte ``users.username`` entre les tests
    # de ce module (nettoyage explicite requis pour les données committées,
    # ici via des noms disjoints).
    from app.domain.models import User

    user = User(username=username, role="admin", password_hash="x")
    session.add(user)
    session.flush()
    return user


def _clean_settings(mariadb_engine):
    from sqlalchemy import text

    with mariadb_engine.begin() as conn:
        conn.execute(text("DELETE FROM app_settings"))


def test_post_persists_both_flags_unchecked(mariadb_engine, mariadb_session):
    """Les 2 cases ABSENTES du form (décochées) → persistées False, relues False."""
    from app.application.settings.reglages_sav import enregistrer_reglages_sav
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    user = _seed_user(mariadb_session, "sav_admin_unchecked")
    mariadb_session.commit()

    form = _FakeForm({"rma_public_fields[]": ["received_at"]})  # ni rma_public_enabled ni public_sav_enabled
    enregistrer_reglages_sav(mariadb_session, form, user)

    repo = AppSettingRepository(mariadb_session)
    assert repo.mirror_sync_settings()["rma_public_enabled"] is False
    # env=True pour prouver que c'est bien la BASE (False) qui répond.
    assert repo.public_sav_enabled(True) is False


def test_post_persists_both_flags_checked(mariadb_engine, mariadb_session):
    from app.application.settings.reglages_sav import enregistrer_reglages_sav
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    user = _seed_user(mariadb_session, "sav_admin_checked")
    mariadb_session.commit()

    form = _FakeForm(
        {
            "rma_public_enabled": "1",
            "public_sav_enabled": "1",
            "rma_public_fields[]": ["received_at", "closed_at"],
        }
    )
    enregistrer_reglages_sav(mariadb_session, form, user)

    repo = AppSettingRepository(mariadb_session)
    sync = repo.mirror_sync_settings()
    assert sync["rma_public_enabled"] is True
    # Champs retenus après liste blanche, dans l'ordre de la liste blanche.
    assert sync["rma_public_fields"] == ["received_at", "closed_at"]
    assert repo.public_sav_enabled(False) is True


def test_post_can_decoche_only_sav_leaving_rma_true(mariadb_engine, mariadb_session):
    """Décochage indépendant : surface /sav décochée seule, la consultation
    client (rma) reste cochée — et l'infrastructure de synchro (``enabled``)
    n'est PAS touchée par l'écran SAV."""
    from app.application.settings.reglages_sav import enregistrer_reglages_sav
    from app.domain.repositories import AppSettingRepository

    _clean_settings(mariadb_engine)
    user = _seed_user(mariadb_session, "sav_admin_partial")
    mariadb_session.commit()

    repo = AppSettingRepository(mariadb_session)
    # Infrastructure posée AVANT (écran Sync SQL) : elle doit survivre au POST SAV.
    repo.set_mirror_sync_settings(True, ["public_product_sheet"], user)
    mariadb_session.commit()

    form = _FakeForm({"rma_public_enabled": "1"})  # public_sav_enabled absent
    enregistrer_reglages_sav(mariadb_session, form, user)

    sync = repo.mirror_sync_settings()
    assert sync["rma_public_enabled"] is True
    assert repo.public_sav_enabled(True) is False
    assert sync["enabled"] is True, (
        "L'écran Réglages SAV ne règle pas l'infrastructure : ``enabled`` doit "
        "rester tel que l'écran Sync SQL l'a posé."
    )
