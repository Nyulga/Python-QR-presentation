"""Enforcement D3 bout-en-bout (route → cas d'usage → repo).

Prouve le CÂBLAGE : la route ``/settings/nameplate-identity`` calcule bien
``reglages.systeme`` et le transmet. Un ``admin`` (détient ``reglages.modifier``
mais PAS ``reglages.systeme`` au seed) ne peut pas dénouer une obligation ; un
``superadmin`` (toutes permissions par code) le peut.

Marqué ``slow`` (TestClient + app complète), comme ``test_nameplate.py``.
"""

from __future__ import annotations

import importlib
import json
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.domain.models import Base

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


def _seed(factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username="super", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="superadmin"))
        db.add(User(username="adm", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"))
        db.commit()
    finally:
        db.close()


def _login(client, username):
    r = client.post("/api/mobile/login", json={"username": username, "password": "Sup3r-Secret-Pwd!"})
    assert r.status_code == 200, r.text


def _csrf(client):
    page = client.get("/settings/public-product-sheet")
    assert page.status_code == 200, page.text
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1), page.text


def _save(client, token, sections):
    return client.post(
        "/settings/nameplate-identity",
        data={
            "csrf_token": token,
            "nameplate_enabled": "1",
            "nameplate_made_in_france": "1",
            "template_json": json.dumps(sections),
        },
        follow_redirects=False,
    )


def _fabricant_mandatory(db_factory):
    from app.domain.repositories import NameplateRepository

    db = db_factory()
    try:
        tpl = NameplateRepository(db).template()
        fab = next(
            (r for s in tpl["sections"] for r in s["rows"] if r.get("label") == "Fabricant"), None
        )
        return fab and fab.get("mandatory")
    finally:
        db.close()


@pytest.mark.slow
def test_admin_cannot_undo_obligation_but_superadmin_can(client, factory):
    _seed(factory)

    # 1) superadmin pose l'obligation sur Fabricant.
    _login(client, "super")
    token, _ = _csrf(client)
    resp = _save(client, token, [
        {"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED", "mandatory": True}]}
    ])
    assert resp.status_code in (302, 303), resp.text
    assert _fabricant_mandatory(factory) is True

    # 2) admin (reglages.modifier sans reglages.systeme) tente de dénouer → refusé (préservé).
    _login(client, "adm")
    token2, page = _csrf(client)
    # La case « Obligatoire » ne lui est même pas rendue (verrou éditeur D3).
    assert "data-np-row-mandatory" not in page
    resp2 = _save(client, token2, [
        {"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED", "mandatory": False}]}
    ])
    assert resp2.status_code in (302, 303), resp2.text
    assert _fabricant_mandatory(factory) is True  # obligation intacte

    # 3) superadmin peut réellement dénouer.
    _login(client, "super")
    token3, page3 = _csrf(client)
    assert "data-np-row-mandatory" in page3  # case rendue pour l'habilité
    resp3 = _save(client, token3, [
        {"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED", "mandatory": False}]}
    ])
    assert resp3.status_code in (302, 303), resp3.text
    assert _fabricant_mandatory(factory) is False
