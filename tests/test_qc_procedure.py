"""Procédure QC (v2.61.0) : texte d'aide + PDF par point de contrôle.

Couvre le repository (help_text, upload/lecture/suppression du PDF, validation
magic-bytes) et les routes web (upload multipart, service PDF, suppression) +
l'endpoint mobile de service du PDF.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

PDF_BYTES = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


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


def _seed_admin(factory, username="qc_admin", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role="admin"))
        db.commit()
        return username, password
    finally:
        db.close()


def _seed_rule(factory, label="Controle visuel"):
    from app.domain.models import QualityControlRule

    db = factory()
    try:
        rule = QualityControlRule(
            product_name="Cat A",
            label=label,
            step_order=1,
            step_name="Etape 1",
            is_blocking=True,
            sort_order=1,
            is_active=True,
        )
        db.add(rule)
        db.commit()
        return rule.id
    finally:
        db.close()


def _login(client, username, password):
    response = client.post("/api/mobile/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def _csrf(client):
    page = client.get("/settings/clients")
    assert page.status_code == 200, page.text
    return re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)


# ---- Repository ----------------------------------------------------------


def test_help_text_and_pdf_flags_in_rule_dict(factory):
    from app.domain.models import QualityControlRule
    from app.domain.repositories import QualityControlRuleRepository

    rule_id = _seed_rule(factory)
    db = factory()
    try:
        repo = QualityControlRuleRepository(db)
        repo.update_rule(rule_id, "Controle visuel", 1, 1, "Etape 1", True, help_text="  Vérifier le joint  ")
        db.commit()

        rule = db.get(QualityControlRule, rule_id)
        data = QualityControlRuleRepository._rule_dict(rule)
        assert data["help_text"] == "Vérifier le joint"
        assert data["has_procedure_pdf"] is False
    finally:
        db.close()


def test_set_get_clear_procedure_pdf(factory):
    from app.domain.repositories import QualityControlRuleRepository

    rule_id = _seed_rule(factory)
    db = factory()
    try:
        repo = QualityControlRuleRepository(db)
        ok, _ = repo.set_procedure_pdf(rule_id, "Ma Procédure.pdf", PDF_BYTES)
        db.commit()
        assert ok

        pdf = repo.get_procedure_pdf(rule_id)
        assert pdf is not None
        assert pdf["content"] == PDF_BYTES
        assert pdf["content_type"] == "application/pdf"
        assert pdf["filename"].endswith(".pdf")

        assert repo.clear_procedure_pdf(rule_id)
        db.commit()
        assert repo.get_procedure_pdf(rule_id) is None
    finally:
        db.close()


def test_set_procedure_pdf_rejects_non_pdf(factory):
    from app.domain.repositories import QualityControlRuleRepository

    rule_id = _seed_rule(factory)
    db = factory()
    try:
        repo = QualityControlRuleRepository(db)
        ok, message = repo.set_procedure_pdf(rule_id, "fake.pdf", b"<html>not a pdf</html>")
        assert not ok
        assert "PDF" in message
        assert repo.get_procedure_pdf(rule_id) is None
    finally:
        db.close()


# ---- Routes --------------------------------------------------------------


@pytest.mark.slow
def test_upload_serve_and_delete_procedure_web_and_mobile(client, factory):
    username, password = _seed_admin(factory)
    rule_id = _seed_rule(factory)
    _login(client, username, password)
    token = _csrf(client)

    up = client.post(
        "/settings/quality-controls/procedure",
        data={"csrf_token": token, "rule_id": str(rule_id)},
        files={"procedure_pdf": ("proc.pdf", PDF_BYTES, "application/pdf")},
        follow_redirects=False,
    )
    assert up.status_code in (302, 303), up.text

    # Service web (opérateur/admin)
    served = client.get(f"/quality-controls/{rule_id}/procedure.pdf")
    assert served.status_code == 200
    assert served.headers["content-type"] == "application/pdf"
    assert served.content.startswith(b"%PDF-")

    # Service mobile (auth API, rôle scan)
    mob = client.get(f"/api/mobile/quality/procedure/{rule_id}.pdf")
    assert mob.status_code == 200
    assert mob.content.startswith(b"%PDF-")

    # Suppression → 404 ensuite
    token = _csrf(client)
    rm = client.post(
        "/settings/quality-controls/procedure/delete",
        data={"csrf_token": token, "rule_id": str(rule_id)},
        follow_redirects=False,
    )
    assert rm.status_code in (302, 303)
    assert client.get(f"/quality-controls/{rule_id}/procedure.pdf").status_code == 404


@pytest.mark.slow
def test_upload_rejects_non_pdf(client, factory):
    username, password = _seed_admin(factory)
    rule_id = _seed_rule(factory)
    _login(client, username, password)
    token = _csrf(client)

    client.post(
        "/settings/quality-controls/procedure",
        data={"csrf_token": token, "rule_id": str(rule_id)},
        files={"procedure_pdf": ("fake.pdf", b"<html></html>", "application/pdf")},
        follow_redirects=False,
    )
    assert client.get(f"/quality-controls/{rule_id}/procedure.pdf").status_code == 404
