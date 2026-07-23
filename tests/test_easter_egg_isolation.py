"""Tests d'isolation de l'easter egg T-Rex (intranet uniquement).

On verifie que l'easter egg :
- est totalement absent de l'application publique (aucune route, aucune
  reference textuelle dans public_main, les templates publics ou le service
  worker) ;
- renvoie 404 cote public meme avec une ancienne URL connue du GIF ou des
  assets internes ;
- reste disponible et charge cote intranet (assets servis, partial inclus pour
  une session authentifiee).

Les tests intranet reutilisent les fixtures de conftest.py (TestClient sur
SQLite). Les tests publics construisent un TestClient dedie sur
``app.public_main`` avec un environnement minimal.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from starlette.testclient import TestClient

import app as app_pkg
from app.core.config import get_settings

# Jetons interdits cote public : toute trace de l'easter egg.
FORBIDDEN_TOKENS = ("t-rex", "easter", "egg=1", "internal-static", "static_internal")

APP_DIR = Path(app_pkg.__file__).resolve().parent


def _seed_user(session_factory, username="egg_user", password="Sup3r-Secret-Pwd!", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = session_factory()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        return username, password
    finally:
        db.close()


@pytest.fixture()
def intranet(monkeypatch):
    """Client intranet (app.main) sur SQLite, SANS lancer le lifespan.

    Le lifespan de l'app intranet exige MariaDB (``ensure_quality_control_schema``).
    On construit donc le TestClient sans context-manager (comme test_web_smoke) :
    le lifespan ne tourne pas, et les requetes passent par l'override SQLite.
    Renvoie ``(client, session_factory)``.
    """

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
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        get_settings.cache_clear()


@pytest.fixture()
def public_client(monkeypatch):
    """TestClient branche sur l'application publique (app.public_main)."""

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")

    public_main = importlib.import_module("app.public_main")
    public_main = importlib.reload(public_main)  # recharge avec l'env de test
    try:
        with TestClient(public_main.app, client=("127.0.0.1", 50000)) as client:
            yield client
    finally:
        get_settings.cache_clear()


# --------------------------------------------------------------------------
# Cote PUBLIC : aucune trace, 404 sur toutes les URL connues.
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "/static/media/t-rex.gif",  # ancienne URL connue du GIF
        "/internal-static/media/t-rex.gif",
        "/internal-static/easter-egg.js",
        "/internal-static/easter-egg.css",
    ],
)
def test_public_returns_404_for_easter_egg_assets(public_client, url):
    assert public_client.get(url).status_code == 404


def test_public_home_has_no_easter_egg_reference(public_client):
    response = public_client.get("/")
    assert response.status_code == 200
    lowered = response.text.lower()
    for token in FORBIDDEN_TOKENS:
        assert token not in lowered, f"Reference interdite cote public : {token}"


def test_public_egg_param_does_not_trigger_anything(public_client):
    response = public_client.get("/?egg=1")
    assert response.status_code == 200
    lowered = response.text.lower()
    for token in FORBIDDEN_TOKENS:
        assert token not in lowered


# --------------------------------------------------------------------------
# Sources publiques : aucune reference textuelle a l'easter egg.
# --------------------------------------------------------------------------


def _public_source_files() -> list[Path]:
    files = [
        APP_DIR / "public_main.py",
        APP_DIR / "static" / "sw.js",
        APP_DIR / "static" / "manifest.json",
        APP_DIR / "static" / "js" / "app.js",  # JS partage intranet/public
    ]
    public_templates_dir = APP_DIR / "templates" / "public"
    files.extend(sorted(public_templates_dir.glob("*.html")))
    files.append(APP_DIR / "templates" / "product" / "show.html")
    return [path for path in files if path.exists()]


def test_public_sources_contain_no_easter_egg_reference():
    offenders: list[str] = []
    for path in _public_source_files():
        content = path.read_text(encoding="utf-8", errors="ignore").lower()
        for token in FORBIDDEN_TOKENS:
            if token in content:
                offenders.append(f"{path.name}: {token}")
    assert not offenders, f"References easter egg dans des sources publiques : {offenders}"


def test_service_worker_does_not_precache_gif():
    sw = (APP_DIR / "static" / "sw.js").read_text(encoding="utf-8", errors="ignore").lower()
    assert "t-rex" not in sw
    assert "media/t-rex.gif" not in sw


# --------------------------------------------------------------------------
# Cote INTRANET : assets servis + partial inclus pour une session authentifiee.
# --------------------------------------------------------------------------


def test_intranet_serves_internal_easter_egg_assets(intranet):
    client, _ = intranet
    gif = client.get("/internal-static/media/t-rex.gif")
    assert gif.status_code == 200
    js = client.get("/internal-static/easter-egg.js")
    assert js.status_code == 200
    assert "easter-egg" in js.text


@pytest.mark.slow
def test_intranet_anonymous_pages_do_not_load_easter_egg(intranet):
    client, _ = intranet
    # Page de connexion (user=None) : aucun chargement de l'easter egg.
    response = client.get("/")
    assert response.status_code == 200
    assert "internal-static" not in response.text.lower()


@pytest.mark.slow
def test_intranet_authenticated_page_loads_easter_egg(intranet):
    client, factory = intranet
    username, password = _seed_user(factory)
    login = client.post(
        "/api/mobile/login", json={"username": username, "password": password}
    )
    assert login.status_code == 200, login.text

    response = client.get("/admin?egg=1")
    assert response.status_code == 200
    assert "/internal-static/easter-egg.js" in response.text
