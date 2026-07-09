"""Photos d'emballage des bons de livraison (#9, v2.69.0).

Couvre : validation repo (type/taille), endpoint mobile d'upload (multipart +
CSRF), liste mobile, service du binaire côté web, et suppression web. Le contenu
est stocké en base (LONGBLOB) — traçabilité INTERNE, jamais publié.
"""

from __future__ import annotations

import importlib

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

# PNG 1×1 transparent valide (bytes).
_PNG_1x1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00"
    b"\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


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
    """Admin + un bon de livraison ; renvoie (serial_bl, note_id)."""
    from app.core.security import hash_password
    from app.domain.models import DeliveryNote, User

    db = factory()
    try:
        db.add(
            User(username="bl_user", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin")
        )
        note = DeliveryNote(serial="BL000001", order_number="CMD-1", product_count=1, bundle_count=0)
        db.add(note)
        db.commit()
        return note.serial, note.id
    finally:
        db.close()


def _login(client):
    r = client.post("/api/mobile/login", json={"username": "bl_user", "password": "Sup3r-Secret-Pwd!"})
    assert r.status_code == 200, r.text
    return r.json()["csrf_token"]


def test_repo_validation_and_crud(factory):
    from app.domain.models import User
    from app.domain.repositories import DeliveryNoteRepository

    serial, note_id = _seed(factory)
    db = factory()
    try:
        user = db.query(User).first()
        repo = DeliveryNoteRepository(db)
        # Type non-image refusé.
        ok, _, _ = repo.add_photo(note_id, b"not-an-image", "text/plain", "x.txt", user)
        assert ok is False
        # Photo vide refusée.
        ok, _, _ = repo.add_photo(note_id, b"", "image/png", "x.png", user)
        assert ok is False
        # Photo valide acceptée.
        ok, _, pid = repo.add_photo(note_id, _PNG_1x1, "image/png", "colis.png", user)
        assert ok is True and pid
        db.commit()
        assert repo.count_photos(note_id) == 1
        blob, ctype = repo.get_photo(pid)
        assert blob == _PNG_1x1 and ctype == "image/png"
        assert repo.delete_photo(pid) is True
        db.commit()
        assert repo.count_photos(note_id) == 0
    finally:
        db.close()


def test_mobile_upload_and_web_serve(client, factory):
    serial, note_id = _seed(factory)
    csrf = _login(client)

    # Upload mobile (multipart + csrf).
    resp = client.post(
        f"/api/mobile/delivery-note/{serial}/photo",
        data={"csrf_token": csrf},
        files={"photo": ("colis.png", _PNG_1x1, "image/png")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True and body["count"] == 1
    photo_id = body["photo_id"]

    # Liste mobile.
    lst = client.get(f"/api/mobile/delivery-note/{serial}/photos")
    assert lst.status_code == 200
    assert lst.json()["count"] == 1

    # Le binaire est servi côté web (interne).
    served = client.get(f"/logistique/delivery-note/photo/{photo_id}")
    assert served.status_code == 200
    assert served.headers["content-type"].startswith("image/")
    assert served.content == _PNG_1x1

    # BL inconnu → ok:false, pas de crash.
    bad = client.post(
        "/api/mobile/delivery-note/BLZZZZ/photo",
        data={"csrf_token": csrf},
        files={"photo": ("c.png", _PNG_1x1, "image/png")},
    )
    assert bad.status_code == 200 and bad.json()["ok"] is False
