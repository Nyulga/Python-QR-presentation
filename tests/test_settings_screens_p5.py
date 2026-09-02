"""Écrans Réglages SAV et Réglages Logistique (lot P5) — GET, rendu, permission.

Ce que ce fichier prouve, pour CHACUN des deux nouveaux écrans :

1. **GET (état)** : le superadmin obtient la page et les cases y sont rendues
   avec l'état EFFECTIF lu en base (JSON semé par l'ORM) — y compris quand le
   JSON est un héritage pré-P5 portant encore les clés obsolètes.
2. **Permission** : ``admin`` (``reglages.modifier`` mais PAS
   ``reglages.systeme`` au seed) est refusé en GET **ET en POST forgé** — la
   permission est CONSERVÉE à l'identique au déménagement depuis Sync SQL
   (aucune redistribution RBAC dans ce lot).

⚠️ L'ÉCRITURE réelle (POST → base) n'est pas prouvable sur SQLite
(``AppSettingRepository.set`` = ``ON DUPLICATE KEY UPDATE``, dialecte MySQL) :
elle l'est sur MariaDB par ``test_settings_sav_flags.py`` et
``test_settings_logistique_flags.py``. La matrice RBAC générale couvre en plus
les deux GET (``test_rbac_non_regression_matrix.py``).
"""

from __future__ import annotations

import importlib
import json
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

PASSWORD = "Sup3r-Secret-Pwd!"


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def client(factory):
    from app.core.database import get_db

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_users(factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        for username, role in (("sup", "superadmin"), ("adm", "admin")):
            db.add(User(username=username, password_hash=hash_password(PASSWORD), role=role))
        db.commit()
    finally:
        db.close()


def _seed_setting(factory, key: str, value: str) -> None:
    """Sème une ligne ``app_settings`` par l'ORM (pas d'UPSERT MySQL sur SQLite)."""
    from app.domain.models import AppSetting

    db = factory()
    try:
        db.add(AppSetting(setting_key=key, setting_value=value))
        db.commit()
    finally:
        db.close()


def _login(client, username: str) -> None:
    response = client.post(
        "/api/mobile/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


def _checkbox(html: str, name: str) -> str:
    match = re.search(rf'type="checkbox"[^>]*name="{re.escape(name)}"[^>]*>', html)
    assert match, f"Case {name!r} introuvable dans la page."
    return match.group(0)


# ---------------------------------------------------------------------------
# Réglages SAV
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_sav_screen_renders_effective_state(client, factory):
    """GET /settings/sav : cases rendues avec l'état EFFECTIF lu en base
    (rma coché + 1 champ, /sav décoché malgré un env par défaut)."""
    _seed_users(factory)
    _seed_setting(
        factory,
        "mirror_sync_settings",
        json.dumps({"rma_public_enabled": True, "rma_public_fields": ["received_at"]}),
    )
    _seed_setting(factory, "public_sav_enabled_override", "0")
    _login(client, "sup")

    page = client.get("/settings/sav")
    assert page.status_code == 200
    html = page.text
    assert "checked" in _checkbox(html, "rma_public_enabled")
    assert "checked" not in _checkbox(html, "public_sav_enabled")
    # Le champ optionnel coché l'est, un autre non — la liste blanche EN DUR
    # reste la seule source des cases proposées.
    received = re.search(r'name="rma_public_fields\[\]" value="received_at"[^>]*>', html)
    closed = re.search(r'name="rma_public_fields\[\]" value="closed_at"[^>]*>', html)
    assert received and "checked" in received.group(0)
    assert closed and "checked" not in closed.group(0)


@pytest.mark.slow
def test_sav_screen_denied_in_get_and_forged_post_without_reglages_systeme(client, factory):
    """Permission CONSERVÉE au déménagement : GET refusé, et POST forgé refusé
    par le SERVEUR sans rien écrire (le CSRF est pris sur une page accessible
    au rôle, pour que le refus prouvé soit celui de la permission)."""
    _seed_users(factory)
    _login(client, "adm")

    assert client.get("/settings/sav", follow_redirects=False).status_code != 200

    page = client.get("/settings/public-product-sheet")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = client.post(
        "/settings/sav",
        data={"csrf_token": token, "rma_public_enabled": "1", "public_sav_enabled": "1"},
        follow_redirects=False,
    )
    assert response.status_code != 303

    from app.domain.models import AppSetting

    db = factory()
    try:
        assert db.query(AppSetting).count() == 0, (
            "Le refus doit précéder toute écriture."
        )
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Réglages Logistique
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_logistique_screen_renders_effective_state(client, factory):
    """GET /settings/logistique : colonnes BL cochées + n° de commande décoché,
    lus depuis un JSON PRÉ-P5 (clés obsolètes présentes → tolérées, ignorées)."""
    _seed_users(factory)
    _seed_setting(
        factory,
        "public_product_sheet_settings",
        json.dumps(
            {
                # Héritage pré-P5 : les clés obsolètes ne cassent ni la lecture
                # ni le rendu, et ne réapparaissent nulle part.
                "fields": ["serial", "client"],
                "publish_reference": False,
                "bundle_show_order_number": False,
                "delivery_note_fields": ["order_number"],
            }
        ),
    )
    _login(client, "sup")

    page = client.get("/settings/logistique")
    assert page.status_code == 200
    html = page.text
    assert "checked" not in _checkbox(html, "bundle_show_order_number")
    order_number = re.search(
        r'name="public_delivery_note_fields\[\]" value="order_number"[^>]*>', html
    )
    assert order_number and "checked" in order_number.group(0)
    # Aucune trace de la sélection globale obsolète sur ce nouvel écran.
    assert 'name="public_fields[]"' not in html
    assert 'name="publish_reference"' not in html


@pytest.mark.slow
def test_logistique_screen_denied_in_get_and_forged_post_without_reglages_systeme(
    client, factory
):
    _seed_users(factory)
    _login(client, "adm")

    assert client.get("/settings/logistique", follow_redirects=False).status_code != 200

    page = client.get("/settings/public-product-sheet")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    response = client.post(
        "/settings/logistique",
        data={"csrf_token": token, "bundle_show_order_number": "1"},
        follow_redirects=False,
    )
    assert response.status_code != 303

    from app.domain.models import AppSetting

    db = factory()
    try:
        assert db.query(AppSetting).count() == 0, (
            "Le refus doit précéder toute écriture."
        )
    finally:
        db.close()
