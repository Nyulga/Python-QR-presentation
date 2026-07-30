"""Durcissement C2 — plafonds de corps HTTP et bornes d'upload.

Couvre :
- le middleware ``BodyLimitMiddleware`` : rejet 413 sur ``Content-Length`` déclaré
  trop grand, sur flux réel dépassant le plafond, et sur corps *chunked* sans
  ``Content-Length`` ; réponse JSON pour l'API, texte pour le web ; corps sous le
  plafond accepté ;
- la borne dédiée de ``/api/mobile/login`` (route anonyme, avant authentification) ;
- les bornes/validations d'upload des photos de bon de livraison (taille +
  signature réelle).
"""

from __future__ import annotations

import importlib

import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from app.core.body_limit import BodyLimitMiddleware
from app.core.config import get_settings


# --------------------------------------------------------------------------
# Middleware BodyLimit — app Starlette minimale, plafond bas (rapide).
# --------------------------------------------------------------------------
async def _echo(request):
    body = await request.body()
    return PlainTextResponse(f"got {len(body)}")


def _limited_app(max_bytes: int, path_overrides: dict[str, int] | None = None) -> Starlette:
    app = Starlette(
        routes=[
            Route("/echo", _echo, methods=["POST"]),
            Route("/api/echo", _echo, methods=["POST"]),
            Route("/client/sav", _echo, methods=["POST"]),
            Route("/client/sav/detail", _echo, methods=["POST"]),
            Route("/client/savoir", _echo, methods=["POST"]),
        ]
    )
    app.add_middleware(
        BodyLimitMiddleware, max_bytes=max_bytes, path_overrides=path_overrides
    )
    return app


def test_content_length_over_cap_rejected():
    client = TestClient(_limited_app(1000))
    resp = client.post("/echo", content=b"x" * 2000)
    assert resp.status_code == 413
    assert "text/plain" in resp.headers["content-type"]


def test_api_path_gets_json_413():
    client = TestClient(_limited_app(1000))
    resp = client.post("/api/echo", content=b"x" * 2000)
    assert resp.status_code == 413
    assert "application/json" in resp.headers["content-type"]
    assert resp.json()["ok"] is False


def test_body_under_cap_passes():
    client = TestClient(_limited_app(1000))
    resp = client.post("/echo", content=b"x" * 500)
    assert resp.status_code == 200
    assert resp.text == "got 500"


def test_path_override_releve_le_plafond_pour_le_seul_chemin_designe():
    """Lot S8 : ``POST /client/sav`` est le SEUL upload de l'app publique.

    Il reçoit un plafond DÉDIÉ (4 photos × 8 Mo) sans que le plafond global de la
    surface publique — calibré « aucun upload » — soit relevé pour autant.
    """
    client = TestClient(_limited_app(1000, {"/client/sav": 5000}))
    # Le chemin désigné accepte au-delà du plafond global…
    assert client.post("/client/sav", content=b"x" * 3000).status_code == 200
    # …et ses sous-chemins aussi (préfixe de segment)…
    assert client.post("/client/sav/detail", content=b"x" * 3000).status_code == 200
    # …mais il garde SON propre plafond.
    assert client.post("/client/sav", content=b"x" * 6000).status_code == 413
    # Tout le reste reste au plafond global, y compris un chemin dont le nom
    # COMMENCE par la même chaîne sans être un sous-chemin (« /client/savoir »).
    assert client.post("/echo", content=b"x" * 3000).status_code == 413
    assert client.post("/client/savoir", content=b"x" * 3000).status_code == 413


def test_path_override_compte_aussi_le_flux_reel():
    """Le plafond dédié borne le FLUX, pas seulement le ``Content-Length``."""

    def stream():
        for _ in range(60):
            yield b"x" * 100  # 6000 octets, en morceaux, sans Content-Length

    client = TestClient(_limited_app(1000, {"/client/sav": 5000}))
    assert client.post("/client/sav", content=stream()).status_code == 413


def test_app_publique_pose_le_plafond_dedie_du_depot_sav():
    """Le câblage réel : ``app.public_main`` déclare bien l'exception /client/sav."""
    from app.core.body_limit import BodyLimitMiddleware as Middleware

    public_main = importlib.import_module("app.public_main")
    settings = get_settings()
    declared = [
        middleware
        for middleware in public_main.app.user_middleware
        if middleware.cls is Middleware
    ]
    assert declared, "BodyLimitMiddleware absent de l'app publique"
    overrides = declared[0].kwargs["path_overrides"]
    assert overrides == {"/client/sav": settings.portal_sav_max_request_body_bytes}
    # Le plafond dédié doit tenir 4 photos de 8 Mo + l'enrobage multipart.
    assert (
        settings.portal_sav_max_request_body_bytes
        > settings.portal_sav_max_photos * settings.portal_sav_photo_max_bytes
    )
    # …et le plafond GLOBAL de l'app publique reste bas.
    assert settings.public_max_request_body_bytes <= 1 * 1024 * 1024


def test_chunked_body_without_content_length_rejected():
    """Corps *chunked* (générateur → pas de ``Content-Length``) dépassant le
    plafond : coupé par le comptage du flux réel, pas par l'en-tête."""

    def stream():
        for _ in range(20):
            yield b"x" * 100  # 2000 octets au total, en 20 morceaux

    client = TestClient(_limited_app(1000))
    resp = client.post("/echo", content=stream())
    assert resp.status_code == 413


# --------------------------------------------------------------------------
# /api/mobile/login — borne dédiée basse (route anonyme).
# --------------------------------------------------------------------------
@pytest.fixture()
def main_client(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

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
        engine.dispose()
        get_settings.cache_clear()


def test_login_rejects_oversized_json(main_client):
    """Un gros JSON anonyme sur /api/mobile/login est coupé (413) AVANT toute
    vérification d'identifiant — le corps n'est pas chargé intégralement."""
    huge = "A" * (200 * 1024)  # 200 Ko >> login_max_body_bytes (64 Ko)
    resp = main_client.post(
        "/api/mobile/login", json={"username": "x", "password": huge}
    )
    assert resp.status_code == 413


def test_login_normal_body_not_blocked(main_client):
    """Un login normal (petit corps) n'est pas affecté par la borne : il suit son
    cours et échoue en 401 (aucun utilisateur en base), pas en 413."""
    resp = main_client.post(
        "/api/mobile/login", json={"username": "nobody", "password": "whatever"}
    )
    assert resp.status_code == 401


def _limited_app_with_logging(max_bytes: int, *, log_events: bool) -> Starlette:
    """Même app minimale que ``_limited_app``, avec ``log_events`` explicite
    (durcissement C7 point 10)."""
    app = Starlette(routes=[Route("/echo", _echo, methods=["POST"])])
    app.add_middleware(BodyLimitMiddleware, max_bytes=max_bytes, log_events=log_events)
    return app


@pytest.fixture()
def sqlite_session_local(monkeypatch):
    """Branche ``app.core.database.SessionLocal`` sur une base SQLite jetable —
    ``record_system_event`` (mini-Sentry) ouvre sa PROPRE session via ce nom,
    hors du cycle ``get_db`` (durcissement C7 point 10)."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)
    yield factory
    engine.dispose()
    get_settings.cache_clear()


def test_413_with_log_events_true_logs_a_security_event_with_route(sqlite_session_local):
    """Durcissement C7 point 10 : ``log_events=True`` (posture ``app.main``,
    intranet/API mobile) journalise le 413 dans le mini-Sentry existant
    (``error_logs``, catégorie ``security``), route incluse — sans spam
    (regroupement par catégorie du mini-Sentry : un martèlement produit UNE
    ligne, pas une par requête)."""
    from app.domain.repositories import ErrorLogRepository

    client = TestClient(_limited_app_with_logging(1000, log_events=True))
    for _ in range(3):
        assert client.post("/echo", content=b"x" * 2000).status_code == 413

    db = sqlite_session_local()
    try:
        rows = ErrorLogRepository(db).list_recent(limit=50)
        security_413_rows = [
            r for r in rows
            if r["category"] == "security" and "trop volumineux" in r["message"]
        ]
        assert len(security_413_rows) == 1, security_413_rows
        assert security_413_rows[0]["occurrence_count"] >= 3
        assert "/echo" in security_413_rows[0]["message"]
    finally:
        db.close()


def test_413_with_log_events_false_never_logs(sqlite_session_local):
    """Isolation F3 : ``log_events=False`` (défaut, posture ``app.public_main``)
    ne journalise JAMAIS dans la base principale, même sous martèlement — le
    même dépassement de corps que le test précédent, mais aucune écriture."""
    from app.domain.repositories import ErrorLogRepository

    client = TestClient(_limited_app_with_logging(1000, log_events=False))
    for _ in range(3):
        assert client.post("/echo", content=b"x" * 2000).status_code == 413

    db = sqlite_session_local()
    try:
        assert ErrorLogRepository(db).list_recent(limit=50) == []
    finally:
        db.close()


# --------------------------------------------------------------------------
# Photos de bon de livraison — borne de taille + signature réelle (magic bytes).
# --------------------------------------------------------------------------
_PNG_1x1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06"
    b"\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00"
    b"\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture()
def note_factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()
    get_settings.cache_clear()


def _seed_note(factory):
    from app.core.security import hash_password
    from app.domain.models import DeliveryNote, User

    db = factory()
    try:
        user = User(
            username="c2_user", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
        )
        db.add(user)
        note = DeliveryNote(serial="BL000001", product_count=1, bundle_count=0)
        db.add(note)
        db.commit()
        return user.id, note.id
    finally:
        db.close()


def test_photo_oversized_rejected(note_factory):
    from app.domain.repositories import DeliveryNoteRepository

    _uid, note_id = _seed_note(note_factory)
    db = note_factory()
    try:
        repo = DeliveryNoteRepository(db)
        oversized = b"\xff\xd8\xff" + b"0" * (repo.MAX_PHOTO_BYTES + 1)
        ok, message, _ = repo.add_photo(note_id, oversized, "image/jpeg", "x.jpg", object())
        assert ok is False
        assert "lourde" in message.lower()
    finally:
        db.close()


def test_photo_bad_signature_rejected(note_factory):
    """Taille OK et Content-Type déclaré ``image/png``, mais octets non-image :
    refusé par la validation des *magic bytes*."""
    from app.domain.repositories import DeliveryNoteRepository

    _uid, note_id = _seed_note(note_factory)
    db = note_factory()
    try:
        repo = DeliveryNoteRepository(db)
        ok, message, _ = repo.add_photo(
            note_id, b"this is not an image at all", "image/png", "fake.png", object()
        )
        assert ok is False
        assert "signature" in message.lower()
    finally:
        db.close()


def test_photo_valid_png_accepted(note_factory):
    from app.domain.repositories import DeliveryNoteRepository

    _uid, note_id = _seed_note(note_factory)
    db = note_factory()
    try:
        repo = DeliveryNoteRepository(db)
        ok, _message, photo_id = repo.add_photo(
            note_id, _PNG_1x1, "image/png", "colis.png", object()
        )
        assert ok is True
        assert photo_id is not None
    finally:
        db.close()
