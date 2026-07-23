"""Tests de charge ciblés (durcissement C7 point 11).

Patron du test de charge C6 (tests/test_legacy_consult.py) : bornes GÉNÉREUSES
anti-dérive (détecter une régression grossière — boucle O(n²), requête par
ligne...), PAS des SLA de production. Harnais SQLite en mémoire (pas de
Docker requis) — ces 4 surfaces n'ont pas de sémantique SQL spécifique à
MariaDB (contrairement au test C6 sur ``FOR UPDATE``/EXPLAIN), donc SQLite
suffit à mesurer le comportement applicatif sous volume.

4 cibles (fiche mère §C7) : login intranet, recherche produits web,
``GET /api/mobile/products`` paginé (page ~50 sur volume ~10k), import
catalogue.
"""

from __future__ import annotations

import importlib
import re
import time

import pytest
from sqlalchemy import create_engine, insert
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings

ROW_COUNT = 10_000


@pytest.fixture()
def sqlite_factory(monkeypatch):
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
def client(sqlite_factory, monkeypatch):
    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.core.login_rate_guard import LoginRateGuard

    # Rate-limit de connexion neutralisé (web ET API) : ce test ENCHAÎNE
    # plusieurs connexions depuis la même IP par nature (mesure de charge),
    # pas une attaque — même patron que les autres suites de charge/pagination
    # (cf. test_mobile_products_pagination.py). L'autouse _fresh_login_guard
    # de conftest.py pose déjà un garde neuf aux seuils de PRODUCTION ; on le
    # remplace ici par un seuil large, pour CE fichier seulement.
    generous_guard = LoginRateGuard(ip_max=1000, user_max=1000, window_seconds=300)
    monkeypatch.setattr(
        importlib.import_module("app.web.routes.auth"), "_login_guard", generous_guard
    )
    monkeypatch.setattr(
        importlib.import_module("app.api.routes.auth"), "_login_guard", generous_guard
    )

    main = importlib.import_module("app.main")

    def override_get_db():
        db = sqlite_factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        yield TestClient(main.app, client=("127.0.0.1", 50000))
    finally:
        main.app.dependency_overrides.pop(get_db, None)


def _seed_user(factory, username, role="operateur", password="Sup3r-Secret-Pwd!"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _seed_products(factory, count):
    from app.domain.models import Product

    db = factory()
    try:
        db.execute(
            insert(Product),
            [
                {
                    "serial": f"CHG{i:06d}",
                    "produit": "Module",
                    "statut": "Stock",
                    "emplacement": "Stock",
                }
                for i in range(1, count + 1)
            ],
        )
        db.commit()
    finally:
        db.close()


# --------------------------------------------------------------------------
# 1) Login intranet répété.
# --------------------------------------------------------------------------
@pytest.mark.slow
def test_charge_login_intranet_repete(client, sqlite_factory):
    """10 connexions web réelles complètes (rendu page login + hachage
    Argon2id + rendu /admin + déconnexion, AUCUN raccourci) restent dans un
    temps raisonnable — détecte une dérive grossière du chemin de connexion,
    pas un SLA. Borne large et mesurée EMPIRIQUEMENT sur cet environnement
    (Argon2id est délibérément coûteux, spec sécurité — cf. STATUS §12) :
    observé ~19-20 s/cycle complet (page+hash+page+logout), borne à 60 s/cycle
    en moyenne pour absorber la variance CI sans devenir un SLA serré."""
    _seed_user(sqlite_factory, "charge_user")
    n = 10

    started = time.perf_counter()
    for _ in range(n):
        page = client.get("/")
        match = re.search(r'name="csrf_token" value="([^"]+)"', page.text)
        login_token = match.group(1) if match else ""
        resp = client.post(
            "/login",
            data={
                "username": "charge_user",
                "password": "Sup3r-Secret-Pwd!",
                "csrf_token": login_token,
            },
            follow_redirects=False,
        )
        assert resp.status_code == 303
        logout_token = re.search(
            r'name="csrf_token" value="([^"]+)"', client.get("/admin").text
        ).group(1)
        client.post("/logout", data={"csrf_token": logout_token})
    duration = time.perf_counter() - started
    assert duration < 60 * n, f"{n} connexions intranet trop lentes : {duration:.1f}s"


# --------------------------------------------------------------------------
# 2) Recherche produits web sur volume ~10k.
# --------------------------------------------------------------------------
@pytest.mark.slow
def test_charge_recherche_produits_web_10k(client, sqlite_factory):
    _seed_user(sqlite_factory, "charge_search")
    _seed_products(sqlite_factory, ROW_COUNT)

    page = client.get("/")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)
    login = client.post(
        "/login",
        data={"username": "charge_search", "password": "Sup3r-Secret-Pwd!", "csrf_token": token},
        follow_redirects=False,
    )
    assert login.status_code == 303

    started = time.perf_counter()
    resp = client.get("/products", params={"q": "CHG009"})
    duration = time.perf_counter() - started
    assert resp.status_code == 200
    assert "CHG009" in resp.text
    assert duration < 10, f"recherche produits sur {ROW_COUNT} lignes trop lente : {duration:.2f}s"


# --------------------------------------------------------------------------
# 3) GET /api/mobile/products paginé, page ~50 sur volume ~10k.
# --------------------------------------------------------------------------
def test_charge_pagination_mobile_page_50_sur_10k(client, sqlite_factory):
    _seed_user(sqlite_factory, "charge_mobile")
    _seed_products(sqlite_factory, ROW_COUNT)
    login = client.post(
        "/api/mobile/login", json={"username": "charge_mobile", "password": "Sup3r-Secret-Pwd!"}
    )
    assert login.status_code == 200

    cursor = ""
    page_count = 0
    started = time.perf_counter()
    last_hop_duration = 0.0
    while page_count < 50:
        params = {"limit": 200}
        if cursor:
            params["cursor"] = cursor
        hop_started = time.perf_counter()
        payload = client.get("/api/mobile/products", params=params).json()
        last_hop_duration = time.perf_counter() - hop_started
        page_count += 1
        assert payload["has_more"] or page_count * 200 >= ROW_COUNT
        cursor = payload["next_cursor"]
        if not cursor:
            break
    total_duration = time.perf_counter() - started

    assert page_count >= 50, f"pas assez de lignes pour atteindre la page 50 ({page_count})"
    assert total_duration < 30, f"50 pages sur {ROW_COUNT} lignes trop lentes : {total_duration:.1f}s"
    # La 50e page ne doit pas être significativement plus lente que la 1re
    # (pas de dérive O(n) du curseur avec la profondeur de pagination).
    assert last_hop_duration < 2, f"page profonde (50) trop lente isolément : {last_hop_duration:.2f}s"


# --------------------------------------------------------------------------
# 4) Import catalogue (références).
# --------------------------------------------------------------------------
def test_charge_import_catalogue(sqlite_factory):
    from app.application.catalogue import importer_references_catalogue
    from app.core.security import hash_password
    from app.domain.models import Category, ProductFamily, User

    db = sqlite_factory()
    try:
        family = ProductFamily(name="Muza")
        db.add(family)
        db.flush()
        category = Category(nom="Tete", family_id=family.id)
        db.add(category)
        user = User(username="charge_import", password_hash=hash_password("x"), role="superadmin")
        db.add(user)
        db.commit()

        rows = [
            {"sous_ensemble": "Tete", "reference": f"CHGREF{i:05d}", "designation": f"Piece {i}"}
            for i in range(5_000)
        ]
        started = time.perf_counter()
        summary = importer_references_catalogue(db, user, rows)
        duration = time.perf_counter() - started

        assert len(summary["created"]) == 5_000
        assert summary["rejected"] == []
        # Borne anti-dérive UNIQUEMENT (revue C7) : nominal ~8 s, mais observé
        # > 30 s sous contention CPU (exécution combinée avec le test de login
        # Argon2id) — une dérive réelle (boucle O(n²), requête par ligne) se
        # chiffrerait en minutes, 120 s reste discriminant sans flaker.
        assert duration < 120, f"import catalogue 5000 références trop lent : {duration:.1f}s"
    finally:
        db.close()
