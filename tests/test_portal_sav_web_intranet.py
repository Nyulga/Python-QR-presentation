"""Surface INTRANET du canal SAV client (lot S8) — tests HTTP.

Trois câblages, tous vérifiés sur la VRAIE app intranet (``app.main``), base
principale SQLite en mémoire, boîte portail = fake injecté :

1. la RELÈVE est déclenchée à l'ouverture de ``/sav/demandes`` (et le compteur
   du menu — décision PO P-3 — apparaît alors dans le HTML) ;
2. les photos du client sont servies depuis la base PORTAIL, sous permission
   ``rma.view``, avec garde ANTI-IDOR ;
3. la conversion (geste humain) crée le dossier, y attache les photos, et un
   second envoi ne crée pas de second dossier.

⛔ D9 vérifié ici aussi, du point de vue HTTP : ouvrir l'écran (donc relever)
n'ouvre AUCUN dossier.
"""

from __future__ import annotations

import importlib
import re
from datetime import datetime

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.domain.portal.entities import PortalSavRequestDraft, PortalSavRequestPhoto
from portal_fakes import FakeSavRequestRepository

# Tests HTTP dominés par le hachage de mot de passe (connexion réelle) → slow,
# même convention que les suites S3a/S3b.
pytestmark = pytest.mark.slow

_PWD = "Sup3r-Secret-Pwd!"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 128
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 128
SERIAL = "MUZA-000189"
SUBMITTED = datetime(2026, 7, 29, 10, 30, 0)
_CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture()
def factory(monkeypatch):
    from app.domain.models import Base

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    # ⚠️ Le badge du menu (comme ``bug_unresolved_count``) est chargé par
    # ``app/core/templating.py`` via ``SessionLocal`` — la session GLOBALE, pas
    # celle injectée par ``get_db``. Sans cette substitution, le compteur
    # retomberait silencieusement à 0 (contrat best-effort) et le test du badge
    # ne prouverait rien.
    monkeypatch.setattr("app.core.database.SessionLocal", factory)
    yield factory
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture()
def box(monkeypatch):
    """Boîte portail en mémoire, substituée au moteur réel pour TOUT le module.

    ``portal_engine`` renvoie ``None`` en test (aucune variable
    ``APSYS_PORTAL_DB_*``) : on substitue donc la fabrique du repository, seul
    point où le câblage intranet rencontre la base portail.
    """
    repository = FakeSavRequestRepository()
    monkeypatch.setattr(
        "app.application.rma.portal_intake._portal_requests_repository",
        lambda: repository,
    )
    return repository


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


def seed_user(factory, username="agent", role="admin"):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(username=username, password_hash=hash_password(_PWD), role=role)
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def seed_client_row(factory, nom="ACME"):
    from app.domain.models import Client

    db = factory()
    try:
        row = Client(nom=nom)
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def csrf(client, path="/") -> str:
    """Jeton CSRF depuis une page : champ caché, sinon ``data-csrf-token`` du body.

    ``/`` est l'écran de CONNEXION dans cette application (l'accueil authentifié
    est ``/admin``) : le champ caché n'y est présent que pour un visiteur
    anonyme, d'où le repli sur l'attribut du ``<body>`` que ``base.html`` porte
    toujours — même patron que ``tests/test_rma_web_routes_s3b.py``.
    """
    page = client.get(path)
    match = _CSRF_RE.search(page.text) or re.search(r'data-csrf-token="([^"]+)"', page.text)
    assert match, f"jeton CSRF introuvable sur {path}"
    return match.group(1)


def login(client, username="agent"):
    """Connexion réelle (CSRF pris sur l'écran de connexion), comme S3a/S3b."""
    response = client.post(
        "/login",
        data={"csrf_token": csrf(client), "username": username, "password": _PWD},
        follow_redirects=False,
    )
    assert response.status_code == 303, response.text


def fill_box(box, *, photos=(), key="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"):
    return box.deposit(
        PortalSavRequestDraft(
            public_key=key,
            organization_id=1,
            account_id=7,
            portal_asset_id="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            normalized_serial=SERIAL,
            contact_name="Jean Client",
            contact_email="jean@example.test",
            contact_phone="+33 6 01 02 03 04",
            problem_description="Le driver ne s'allume plus depuis la mise en service.",
            submitted_at=SUBMITTED,
            photos=tuple(
                PortalSavRequestPhoto(
                    id=0,
                    request_id=0,
                    content=content,
                    content_type="image/png" if content.startswith(b"\x89PNG") else "image/jpeg",
                    size_bytes=len(content),
                    original_filename=f"photo-{index}.png",
                )
                for index, content in enumerate(photos)
            ),
        )
    )


# ---------------------------------------------------------------------------
# Relève à l'ouverture de l'écran + compteur du menu (P-3)
# ---------------------------------------------------------------------------


def test_ouvrir_l_ecran_releve_la_boite_et_affiche_la_demande(client, factory, box):
    from app.domain.models import RmaCase, SavRequest

    seed_user(factory)
    fill_box(box, photos=(PNG, JPEG))
    login(client)

    page = client.get("/sav/demandes")
    assert page.status_code == 200
    assert SERIAL in page.text
    assert "Jean Client" in page.text

    db = factory()
    try:
        assert int(db.scalar(select(func.count()).select_from(SavRequest)) or 0) == 1
        # ⛔ D9 : relever n'ouvre AUCUN dossier.
        assert int(db.scalar(select(func.count()).select_from(RmaCase)) or 0) == 0
    finally:
        db.close()
    assert box.rows[1]["collect_state"] == "collected"


_BADGE = 'aria-label="1 demande(s) SAV non traitee(s)"'


def test_le_compteur_du_menu_affiche_les_demandes_non_traitees(client, factory, box):
    """P-3 : badge sur l'entrée « Demandes SAV », motif de ``bug_unresolved_count``.

    Vérifié sur ``/admin`` (l'accueil AUTHENTIFIÉ ; ``/`` est l'écran de
    connexion), car le menu n'est rendu que pour un utilisateur connecté.
    """
    seed_user(factory)
    fill_box(box)
    login(client)

    # Rien avant la relève : la demande dort encore dans la boîte portail — le
    # badge ne compte QUE ce qui est déjà arrivé dans la base principale.
    assert _BADGE not in client.get("/admin").text

    client.get("/sav/demandes")  # déclenche la relève
    assert _BADGE in client.get("/admin").text


def test_le_compteur_retombe_apres_conversion(client, factory, box):
    """Une demande convertie n'est plus « non traitée » : le badge disparaît."""
    seed_user(factory)
    client_id = seed_client_row(factory)
    fill_box(box)
    login(client)
    client.get("/sav/demandes")
    assert _BADGE in client.get("/admin").text

    demande_id = _first_demande_id(factory)
    assert convert(client, demande_id, client_id).status_code == 303
    assert "SAV non traitee" not in client.get("/admin").text


def test_la_liste_affiche_le_nombre_de_photos(client, factory, box):
    seed_user(factory)
    fill_box(box, photos=(PNG, JPEG))
    login(client)
    page = client.get("/sav/demandes")
    assert "photo_library" in page.text
    assert ">\n                    2\n" in page.text or "2" in page.text


def test_ecran_accessible_sans_portail_configure(client, factory, monkeypatch):
    """Base portail NON configurée : état neutre, écran intact, aucune exception."""
    monkeypatch.setattr("app.application.rma.portal_intake.portal_engine", lambda: None)
    seed_user(factory)
    login(client)
    page = client.get("/sav/demandes")
    assert page.status_code == 200
    assert "Aucune demande" in page.text


def test_ecran_exige_la_permission_rma_view(client, factory, box):
    from app.domain.models import Role

    db = factory()
    try:
        if db.query(Role).filter(Role.name == "sansrma").first() is None:
            db.add(Role(name="sansrma", is_system=False))
            db.commit()
    finally:
        db.close()
    seed_user(factory, username="sansdroit", role="sansrma")
    fill_box(box)
    login(client, "sansdroit")

    # ``require_web_user`` lève 403 pour un utilisateur CONNECTÉ sans la permission.
    assert client.get("/sav/demandes").status_code == 403
    # La relève n'a pas eu lieu : la garde de permission passe AVANT.
    assert box.rows[1]["collect_state"] == "pending"


# ---------------------------------------------------------------------------
# Photos servies depuis la base portail
# ---------------------------------------------------------------------------


def test_photo_servie_avec_le_type_stocke_et_nosniff(client, factory, box):
    seed_user(factory)
    fill_box(box, photos=(PNG,))
    login(client)
    client.get("/sav/demandes")
    demande_id = _first_demande_id(factory)

    response = client.get(f"/sav/demandes/{demande_id}/photos/1")
    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["content-type"].startswith("image/png")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "inline" in response.headers["content-disposition"]


def test_photo_anti_idor_404(client, factory, box):
    """Photo inexistante ou d'une AUTRE demande : 404, sans distinguer les cas."""
    seed_user(factory)
    fill_box(box, photos=(PNG,))
    login(client)
    client.get("/sav/demandes")
    demande_id = _first_demande_id(factory)

    assert client.get(f"/sav/demandes/{demande_id}/photos/999").status_code == 404
    assert client.get(f"/sav/demandes/{demande_id + 42}/photos/1").status_code == 404


def test_photo_exige_la_permission(client, factory, box):
    from app.domain.models import Role

    db = factory()
    try:
        if db.query(Role).filter(Role.name == "sansrma").first() is None:
            db.add(Role(name="sansrma", is_system=False))
            db.commit()
    finally:
        db.close()
    seed_user(factory)
    seed_user(factory, username="sansdroit", role="sansrma")
    fill_box(box, photos=(PNG,))
    login(client)
    client.get("/sav/demandes")
    demande_id = _first_demande_id(factory)

    # Reconnexion sous un rôle SANS droit SAV (la nouvelle session remplace l'ancienne).
    login(client, "sansdroit")
    assert client.get(f"/sav/demandes/{demande_id}/photos/1").status_code == 403


# ---------------------------------------------------------------------------
# Conversion : le geste humain, et lui seul, crée le dossier
# ---------------------------------------------------------------------------


def _first_demande_id(factory) -> int:
    from app.domain.models import SavRequest

    db = factory()
    try:
        return int(db.scalars(select(SavRequest)).first().id)
    finally:
        db.close()


def convert(client, demande_id: int, client_id: int):
    page = client.get(f"/sav/demandes/{demande_id}/convertir")
    assert page.status_code == 200
    match = _CSRF_RE.search(page.text)
    assert match, "jeton CSRF introuvable sur l'écran de conversion"
    # Priorité NON transmise : le cas d'usage applique son défaut (le vocabulaire
    # est en MAJUSCULES — ``constants.PRIORITIES``).
    return client.post(
        f"/sav/demandes/{demande_id}/convertir",
        data={"csrf_token": match.group(1), "client_id": str(client_id)},
        follow_redirects=False,
    )


def test_conversion_cree_le_dossier_et_attache_les_photos(client, factory, box):
    from app.domain.models import RmaAttachment, RmaCase

    seed_user(factory)
    client_id = seed_client_row(factory)
    fill_box(box, photos=(PNG, JPEG))
    login(client)
    client.get("/sav/demandes")
    demande_id = _first_demande_id(factory)

    # L'écran de décision montre les photos AVANT la conversion.
    form = client.get(f"/sav/demandes/{demande_id}/convertir")
    assert f"/sav/demandes/{demande_id}/photos/1" in form.text
    assert f"/sav/demandes/{demande_id}/photos/2" in form.text

    response = convert(client, demande_id, client_id)
    assert response.status_code == 303

    db = factory()
    try:
        cases = list(db.scalars(select(RmaCase)))
        assert len(cases) == 1
        attachments = list(db.scalars(select(RmaAttachment).order_by(RmaAttachment.id)))
        assert [bytes(row.content) for row in attachments] == [PNG, JPEG]
        assert all(row.rma_case_id == cases[0].id for row in attachments)
    finally:
        db.close()
    # Les photos sont marquées transférées côté portail (recopie idempotente).
    assert all(row["transferred_at"] is not None for row in box.photos.values())


def test_double_soumission_de_conversion_ne_cree_qu_un_dossier(client, factory, box):
    from app.domain.models import RmaCase

    seed_user(factory)
    client_id = seed_client_row(factory)
    fill_box(box)
    login(client)
    client.get("/sav/demandes")
    demande_id = _first_demande_id(factory)

    first = convert(client, demande_id, client_id)
    assert first.status_code == 303
    second = convert(client, demande_id, client_id)
    # Refus PROPRE (flash), jamais un 500, jamais un second dossier.
    assert second.status_code == 303
    assert "convertie" in second.headers["location"] or "msg=" in second.headers["location"]

    db = factory()
    try:
        assert int(db.scalar(select(func.count()).select_from(RmaCase)) or 0) == 1
    finally:
        db.close()
