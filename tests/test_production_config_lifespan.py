"""Durcissement C3 — le lifespan refuse de démarrer en production sur config invalide.

Complète `tests/test_config_validation.py` (qui teste `check()` en pur) : ici on
prouve l'INTÉGRATION réelle dans `app.main.lifespan` / `app.public_main.lifespan`
— exactement le critère de sortie de la fiche mission : « un conteneur
volontairement mal configuré refuse de démarrer ».

Chaque test pilote directement le context manager async `lifespan(app)` (pas de
serveur réel) : c'est le code exécuté au démarrage ASGI. Le validateur de schéma
et la tâche de fond de synchronisation miroir sont neutralisés quand nécessaire
(hors périmètre de ce test — déjà couverts par `test_schema_validation.py`) pour
isoler strictement le comportement de la garde de configuration.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.core.production_config_validation import ConfigValidationError


def _settings(*, is_production: bool, **overrides) -> SimpleNamespace:
    """Configuration SAINE par défaut (production ou dev), surchargée par test."""
    base = dict(
        is_production=is_production,
        env="production" if is_production else "development",
        secret_key="x" * 48,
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
        portal_database_url="",
        portal_db_user="",
        portal_db_pass="",
        # Attributs supplémentaires lus par le reste du lifespan main.py (tâche
        # de fond miroir) — valeur réelle pour que la coroutine créée puis
        # annulée immédiatement ne lève pas avant le premier ``await``.
        mirror_sync_interval_hours=24.0,
        # Watchdog sauvegardes (v1.24.0) : 0 = désactivé — hors périmètre de
        # ces tests (couvert par test_backup_watchdog.py), aucune tâche créée.
        backup_watchdog_max_age_hours=0.0,
        # Relève SAV portail (lot S8) : 0 = boucle de fond DÉSACTIVÉE — même
        # raison et même patron que le watchdog ci-dessus (hors périmètre de ces
        # tests, couvert par tests/test_portal_sav_intake*.py), aucune tâche
        # créée. Attribut OBLIGATOIRE ici : ``app.main.lifespan`` le lit pour
        # décider s'il démarre la boucle, et ce faux ``settings`` doit porter
        # tout ce que le lifespan consulte.
        portal_sav_intake_interval_minutes=0.0,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _run(coro_factory):
    """Exécute un context manager async ``lifespan(app)`` jusqu'au bout (ou lève)."""

    async def _enter():
        async with coro_factory():
            pass

    asyncio.run(_enter())


# --------------------------------------------------------------------------
# app.main (intranet) — lifespan complet, y compris la tâche de fond miroir.
# --------------------------------------------------------------------------
def test_main_lifespan_refuses_startup_with_invalid_prod_config(monkeypatch):
    """Critère de sortie : conteneur mal configuré → refus + message actionnable."""
    import app.main as main_module

    bad = _settings(is_production=True, secret_key="trop-court")
    monkeypatch.setattr(main_module, "settings", bad)

    with pytest.raises(ConfigValidationError) as exc_info:
        _run(lambda: main_module.lifespan(main_module.app))
    assert "APSYS_SECRET_KEY" in str(exc_info.value)


def test_main_lifespan_error_message_lists_every_bad_variable(monkeypatch):
    """Plusieurs erreurs simultanées → message actionnable listant CHAQUE variable."""
    import app.main as main_module

    bad = _settings(is_production=True, secure_cookies=False, app_is_https=False)
    monkeypatch.setattr(main_module, "settings", bad)

    with pytest.raises(ConfigValidationError) as exc_info:
        _run(lambda: main_module.lifespan(main_module.app))
    message = str(exc_info.value)
    assert "HTTPS" in message
    assert "SECURE_COOKIES" in message


def test_main_lifespan_proceeds_past_config_gate_with_valid_config(monkeypatch):
    """Config prod VALIDE : la garde de configuration ne bloque pas — le lifespan
    continue (schéma neutralisé ici, hors périmètre de ce test)."""
    import app.main as main_module

    good = _settings(is_production=True)
    monkeypatch.setattr(main_module, "settings", good)
    monkeypatch.setattr(main_module, "validate_main_schema", lambda: None)
    monkeypatch.setattr(main_module, "legacy_engine", lambda: None)

    _run(lambda: main_module.lifespan(main_module.app))  # ne lève pas


def test_main_lifespan_dev_mode_strictly_unaffected(monkeypatch):
    """Mode dev : AUCUNE friction nouvelle, même avec un secret catastrophique —
    la garde de configuration ne s'exécute que si ``is_production`` est vrai."""
    import app.main as main_module

    dev_with_bad_secret = _settings(
        is_production=False, secret_key="trop-court", secure_cookies=False, app_is_https=False
    )
    monkeypatch.setattr(main_module, "settings", dev_with_bad_secret)
    monkeypatch.setattr(main_module, "validate_main_schema", lambda: None)
    monkeypatch.setattr(main_module, "legacy_engine", lambda: None)

    _run(lambda: main_module.lifespan(main_module.app))  # ne lève pas


# --------------------------------------------------------------------------
# app.public_main — même garde, mais AUCUNE écriture en base principale (F3).
# --------------------------------------------------------------------------
def test_public_lifespan_refuses_startup_with_invalid_prod_config(monkeypatch):
    # Hotfix post-C3 : l'exemple « invalide » ne peut plus être db_pass vide
    # (c'est la configuration NORMALE du conteneur public, cf. .env.public) —
    # on prend une erreur indépendante de la surface (secret faible).
    import app.public_main as public_module

    bad = _settings(is_production=True, secret_key="trop-court")
    monkeypatch.setattr(public_module, "settings", bad)

    with pytest.raises(ConfigValidationError) as exc_info:
        _run(lambda: public_module.lifespan(public_module.app))
    assert "APSYS_SECRET_KEY" in str(exc_info.value)


def _public_prod_settings(**overrides):
    """`.env.public` de production RÉEL : base principale vide, miroir présent."""
    base = dict(
        is_production=True,
        db_user="",
        db_pass="",
        mirror_database_url="mysql+pymysql://apsys_qr_public_reader:p@db/apsys_qr_mirror",
        mirror_db_user="apsys_qr_public_reader",
        mirror_db_pass="un-mot-de-passe-solide-456",
    )
    base.update(overrides)
    return _settings(**base)


def test_public_lifespan_accepts_empty_main_db_pass_with_mirror(monkeypatch):
    """Reproduction de la panne NAS 2026-07-21 (hotfix post-C3) : `.env.public`
    documenté (APSYS_DB_* vides, miroir renseigné) doit PASSER la garde de
    configuration — avant le hotfix, ConfigValidationError « APSYS_DB_PASS »
    rendait l'app publique indémarrable en production."""
    import app.public_main as public_module

    monkeypatch.setattr(public_module, "settings", _public_prod_settings())
    # Le lifespan échoue ENSUITE (moteur miroir réel absent dans ce harness) —
    # preuve que la garde de configuration, elle, est passée.
    with pytest.raises(RuntimeError) as exc_info:
        _run(lambda: public_module.lifespan(public_module.app))
    assert not isinstance(exc_info.value, ConfigValidationError)


def test_public_lifespan_refuses_when_mirror_credentials_missing(monkeypatch):
    """Côté public, c'est le MIROIR qui est vital : absent = refus fail-closed
    dès la garde de configuration (et non un crash plus tard)."""
    import app.public_main as public_module

    bad = _public_prod_settings(mirror_database_url="", mirror_db_pass="")
    monkeypatch.setattr(public_module, "settings", bad)

    with pytest.raises(ConfigValidationError) as exc_info:
        _run(lambda: public_module.lifespan(public_module.app))
    assert "miroir" in str(exc_info.value).lower()


def test_public_lifespan_proceeds_past_config_gate_with_valid_config(monkeypatch):
    import app.public_main as public_module

    good = _public_prod_settings()
    monkeypatch.setattr(public_module, "settings", good)
    # Moteur miroir réel absent dans ce harness → le lifespan refuse ENSUITE
    # pour une raison différente, preuve suffisante que la garde de
    # CONFIGURATION elle-même n'a pas bloqué avant.
    with pytest.raises(RuntimeError) as exc_info:
        _run(lambda: public_module.lifespan(public_module.app))
    assert "miroir" in str(exc_info.value).lower()
    assert not isinstance(exc_info.value, ConfigValidationError)


def test_public_lifespan_dev_mode_strictly_unaffected(monkeypatch):
    import app.public_main as public_module

    dev_with_bad_secret = _settings(is_production=False, secret_key="trop-court", db_pass="")
    monkeypatch.setattr(public_module, "settings", dev_with_bad_secret)

    _run(lambda: public_module.lifespan(public_module.app))  # ne lève pas
