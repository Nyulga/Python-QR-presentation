"""Routes web SAV / RMA (lot S3b) : réception, diagnostic, commentaires, PJ, conversion.

Complète ``test_rma_web_routes`` (S3a) sur la seconde moitié de la surface
interne. Trois invariants de SÉCURITÉ y sont verrouillés explicitement, en plus
du patron transverse (permission sur chaque route, CSRF sur chaque POST, erreur
métier -> flash jamais 500) :

  1. **Commentaires internes** — un utilisateur sans
     ``rma.view_internal_comments`` ne reçoit AUCUN commentaire ``internal``, ni
     dans le CONTEXTE de rendu ni dans le HTML.
  2. **IDOR au téléchargement** — une pièce jointe d'un AUTRE dossier (ou
     supprimée logiquement) renvoie 404, jamais son contenu.
  3. **Aperçu sans binaire** — la projection du détail n'embarque pas le
     ``content`` (vérifié sur la projection elle-même, pas sur le HTML).

Plafonds ABAISSÉS par la fixture (photo 64 o, document 128 o, quota 2 par
dossier) : les refus de taille et de quota se testent alors en quelques dizaines
d'octets, et la LECTURE BORNÉE de la route (``max des deux + 1``) est réellement
franchie par les cas « trop gros » — sans manipuler des mégaoctets en test.
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

# Mêmes caractéristiques que la suite S3a : tests HTTP dominés par le hachage de
# mot de passe (connexion réelle) -> ``slow`` (joués dans ``-m unit`` et la
# suite complète, hors boucle de dev rapide).
pytestmark = pytest.mark.slow

# Plafonds de test (octets) — cf. docstring du module. Photo et document sont
# VOLONTAIREMENT différents : la borne de lecture doit retenir le plus HAUT.
_MAX_BYTES = 64
_MAX_DOC_BYTES = 128
_MAX_ATTACHMENTS = 2

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32  # 40 octets : sous le plafond
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 32
PDF_BYTES = b"%PDF-1.4" + b"\x00" * 32
NOT_AN_IMAGE = b"ceci n'est pas une image" + b"\x00" * 8
TOO_BIG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 5000  # bien au-delà du plafond ET du cap


@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_RMA_ATTACHMENT_MAX_BYTES", str(_MAX_BYTES))
    monkeypatch.setenv("APSYS_RMA_DOCUMENT_MAX_BYTES", str(_MAX_DOC_BYTES))
    monkeypatch.setenv("APSYS_RMA_MAX_ATTACHMENTS_PER_CASE", str(_MAX_ATTACHMENTS))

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


# ---------------------------------------------------------------------------
# Seed helpers
# ---------------------------------------------------------------------------
_PWD = "Sup3r-Secret-Pwd!"


def _seed_user(factory, username, role):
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


def _seed_role_without_rma(factory, name="sansrma"):
    """Rôle personnalisé : peut se connecter, AUCUNE permission RMA."""
    from app.domain.models import Role

    db = factory()
    try:
        if db.query(Role).filter(Role.name == name).first() is None:
            db.add(Role(name=name, is_system=False))
            db.commit()
    finally:
        db.close()
    return name


def _seed_client(factory, nom="ACME"):
    from app.domain.models import Client

    db = factory()
    try:
        row = Client(nom=nom)
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def _seed_case(factory, client_id, client_name="ACME", *, status="OPEN", resolution=None):
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        case = RmaRepository(db).create_case(
            year=2026, client_id=client_id, client_name=client_name, status=status
        )
        if resolution is not None:
            case.resolution = resolution
        db.commit()
        return case.id
    finally:
        db.close()


def _seed_item(factory, case_id, serial="SN0001"):
    from app.domain.models import RmaCase
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        repo = RmaRepository(db)
        item = repo.add_item(db.get(RmaCase, case_id), serial_normalized=serial)
        db.commit()
        return item.id
    finally:
        db.close()


def _seed_comment(factory, case_id, *, content="secret atelier", visibility="internal"):
    from app.domain.models import RmaCase
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        comment = RmaRepository(db).add_comment(
            db.get(RmaCase, case_id), content=content, visibility=visibility
        )
        db.commit()
        return comment.id
    finally:
        db.close()


def _seed_attachment(factory, case_id, *, content=PNG_BYTES, deleted=False, filename="photo.png"):
    """Insère une PJ DIRECTEMENT (repo) — court-circuite volontairement les
    plafonds du cas d'usage : ces tests-là visent la lecture, pas la validation."""
    from app.domain.models import RmaCase
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        repo = RmaRepository(db)
        attachment = repo.add_attachment(
            db.get(RmaCase, case_id),
            content=content,
            kind="photo",
            content_type="image/png",
            filename=filename,
        )
        if deleted:
            repo.soft_delete_attachment(attachment)
        db.commit()
        return attachment.id
    finally:
        db.close()


def _seed_demande(factory, *, serial="SN0001", nom="Client Test", statut="nouvelle"):
    from app.domain.models import SavRequest

    db = factory()
    try:
        row = SavRequest(
            serial=serial,
            nom=nom,
            email="client@example.test",
            telephone="0102030405",
            probleme="Ne s'allume plus",
            statut=statut,
        )
        db.add(row)
        db.commit()
        return row.id
    finally:
        db.close()


def _login(client, username):
    home = client.get("/")
    token = re.search(r'name="csrf_token" value="([^"]+)"', home.text).group(1)
    resp = client.post(
        "/login",
        data={"csrf_token": token, "username": username, "password": _PWD},
        follow_redirects=False,
    )
    assert resp.status_code == 303, resp.text


def _csrf(client, path="/"):
    """Jeton CSRF depuis une page accessible.

    ``base.html`` porte TOUJOURS ``data-csrf-token`` sur ``<body>`` : ``/`` sert
    donc de source de jeton même pour un utilisateur SANS aucune permission (les
    tests de refus 403 ont besoin d'un CSRF *valide*, sans quoi le 419 masquerait
    le contrôle RBAC qu'on veut vérifier).
    """
    page = client.get(path)
    assert page.status_code == 200, page.text
    match = re.search(r'name="csrf_token" value="([^"]+)"', page.text) or re.search(
        r'data-csrf-token="([^"]+)"', page.text
    )
    assert match, f"aucun jeton CSRF dans {path}"
    return match.group(1)


def _item(factory, item_id):
    from app.domain.models import RmaItem

    db = factory()
    try:
        return db.get(RmaItem, item_id)
    finally:
        db.close()


def _event_types(factory, case_id):
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        return [e.event_type for e in RmaRepository(db).events_of(case_id)]
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Patron transverse : CSRF + permission sur CHAQUE nouvelle action POST
# ---------------------------------------------------------------------------
# (chemin relatif au dossier, permission requise). Les identifiants de
# sous-ressource sont arbitraires : CSRF puis permission tranchent AVANT tout
# chargement — c'est précisément l'ordre qu'on verrouille ici.
_S3B_ACTIONS = [
    ("items/1/receive", "rma.receive"),
    ("items/1/diagnose", "rma.diagnose"),
    ("comments", "rma.add_comments"),
    ("comments/1/delete", "rma.add_comments"),
    ("attachments", "rma.manage_attachments"),
    ("attachments/1/delete", "rma.manage_attachments"),
]


@pytest.mark.parametrize("action", [a[0] for a in _S3B_ACTIONS])
def test_action_sans_csrf_refuse(client, factory, action):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = client.post(f"/sav/dossiers/{case_id}/{action}", data={}, follow_redirects=False)
    assert resp.status_code == 419


@pytest.mark.parametrize("action", [a[0] for a in _S3B_ACTIONS])
def test_action_csrf_invalide_refuse(client, factory, action):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = client.post(
        f"/sav/dossiers/{case_id}/{action}",
        data={"csrf_token": "faux"},
        follow_redirects=False,
    )
    assert resp.status_code == 419


@pytest.mark.parametrize("action,permission", _S3B_ACTIONS)
def test_action_refuse_sans_permission(client, factory, action, permission):
    """Rôle sans AUCUNE permission RMA : CSRF valide, le refus vient bien du RBAC."""
    role = _seed_role_without_rma(factory)
    _seed_user(factory, "norma", role)
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "norma")
    token = _csrf(client)
    resp = client.post(
        f"/sav/dossiers/{case_id}/{action}",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 403, f"{action} ({permission})"


def test_operateur_refuse_pieces_jointes(client, factory):
    """Granularité RBAC : l'opérateur a rma.view/receive/diagnose/add_comments
    mais PAS ``rma.manage_attachments`` — il ne peut ni téléverser ni télécharger."""
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_id)
    _login(client, "op")

    assert client.get(f"/sav/dossiers/{case_id}/attachments/{attachment_id}").status_code == 403
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/attachments",
        data={"csrf_token": token},
        files={"file": ("photo.png", PNG_BYTES, "image/png")},
        follow_redirects=False,
    )
    assert resp.status_code == 403


@pytest.mark.parametrize(
    "path",
    ["/sav/demandes", "/sav/demandes/1/convertir", "/sav/dossiers/1/attachments/1"],
)
def test_get_non_connecte_redirige(client, path):
    resp = client.get(path, follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert resp.headers["location"] == "/"


# ---------------------------------------------------------------------------
# INVARIANT 1 — commentaires internes filtrés à la ROUTE
# ---------------------------------------------------------------------------
def _detail_context(client, factory, monkeypatch, username, case_id):
    """Rend le détail en capturant le CONTEXTE passé au template."""
    from app.web.routes import rma as rma_routes

    captured: dict = {}
    original = rma_routes.render

    def spy(request, template, context, *args, **kwargs):
        captured["context"] = context
        return original(request, template, context, *args, **kwargs)

    monkeypatch.setattr(rma_routes, "render", spy)
    _login(client, username)
    resp = client.get(f"/sav/dossiers/{case_id}")
    assert resp.status_code == 200, resp.text
    return captured["context"], resp.text


def test_commentaire_interne_invisible_sans_permission(client, factory, monkeypatch):
    """L'opérateur n'a PAS ``rma.view_internal_comments`` : ni contexte, ni HTML."""
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _seed_comment(factory, case_id, content="SECRET-INTERNE", visibility="internal")
    _seed_comment(factory, case_id, content="VISIBLE-CLIENT", visibility="customer")

    context, html = _detail_context(client, factory, monkeypatch, "op", case_id)

    visibilites = [c.visibility for c in context["comments"]]
    assert "internal" not in visibilites
    assert [c.content for c in context["comments"]] == ["VISIBLE-CLIENT"]
    assert context["can_view_internal_comments"] is False
    assert "SECRET-INTERNE" not in html
    assert "VISIBLE-CLIENT" in html


def test_commentaire_interne_visible_avec_permission(client, factory, monkeypatch):
    """L'admin détient ``rma.view_internal_comments`` : il voit les deux."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _seed_comment(factory, case_id, content="SECRET-INTERNE", visibility="internal")
    _seed_comment(factory, case_id, content="VISIBLE-CLIENT", visibility="customer")

    context, html = _detail_context(client, factory, monkeypatch, "adm", case_id)

    assert sorted(c.content for c in context["comments"]) == ["SECRET-INTERNE", "VISIBLE-CLIENT"]
    assert context["can_view_internal_comments"] is True
    assert "SECRET-INTERNE" in html


def test_suppression_commentaire_interne_refusee_sans_droit_de_le_voir(client, factory):
    """Durcissement : on ne supprime pas (par id forgé) ce qu'on ne peut pas lire."""
    from app.domain.models import RmaComment

    _seed_user(factory, "op", "operateur")  # rma.add_comments, PAS view_internal
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    comment_id = _seed_comment(factory, case_id, visibility="internal")
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments/{comment_id}/delete",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # flash « introuvable », jamais 500

    db = factory()
    try:
        assert db.get(RmaComment, comment_id).deleted_at is None  # NON supprimé
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Commentaires — ajout / suppression logique
# ---------------------------------------------------------------------------
def test_ajout_commentaire(client, factory):
    from app.domain.repositories.rma import RmaRepository

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments",
        data={"csrf_token": token, "content": "Client rappelé", "visibility": "customer"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        comments = RmaRepository(db).comments_of(case_id)
    finally:
        db.close()
    assert [(c.content, c.visibility, c.author_username) for c in comments] == [
        ("Client rappelé", "customer", "adm")
    ]


def test_ajout_commentaire_vide_flash_pas_500(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments",
        data={"csrf_token": token, "content": "   "},
        follow_redirects=False,
    )
    assert resp.status_code == 303


def test_ajout_commentaire_visibilite_invalide_flash_pas_500(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments",
        data={"csrf_token": token, "content": "x", "visibility": "public"},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # InvalidRmaValueError -> flash


def test_commentaire_permis_sur_dossier_clos(client, factory):
    """Règle S2 : commenter reste possible sur un dossier terminal."""
    from app.domain.repositories.rma import RmaRepository

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid, status="CLOSED", resolution="REPAIRED")
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments",
        data={"csrf_token": token, "content": "Post-clôture"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert len(RmaRepository(db).comments_of(case_id)) == 1
    finally:
        db.close()


def test_suppression_commentaire_logique(client, factory):
    from app.domain.models import RmaComment

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    comment_id = _seed_comment(factory, case_id, visibility="customer")
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/comments/{comment_id}/delete",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        row = db.get(RmaComment, comment_id)
        assert row is not None  # jamais de DELETE physique (D7)
        assert row.deleted_at is not None
    finally:
        db.close()


def test_suppression_commentaire_autre_dossier_introuvable(client, factory):
    """ANTI-IDOR : un commentaire d'un AUTRE dossier n'est pas supprimable."""
    from app.domain.models import RmaComment

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_a = _seed_case(factory, cid)
    case_b = _seed_case(factory, cid)
    comment_id = _seed_comment(factory, case_b, visibility="customer")
    _login(client, "adm")
    token = _csrf(client, f"/sav/dossiers/{case_a}")
    resp = client.post(
        f"/sav/dossiers/{case_a}/comments/{comment_id}/delete",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert db.get(RmaComment, comment_id).deleted_at is None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Réception / diagnostic par produit
# ---------------------------------------------------------------------------
def test_reception_renseigne_les_champs_et_journalise(client, factory):
    from app.domain.rma import constants

    _seed_user(factory, "op", "operateur")  # détient rma.receive
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_id)
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/items/{item_id}/receive",
        data={
            "csrf_token": token,
            "received_at": "2026-07-20T09:30",
            "cosmetic_state": "Rayures façade",
            "accessories": "Câble + notice",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    item = _item(factory, item_id)
    assert item.received_at is not None
    assert item.cosmetic_state == "Rayures façade"
    assert item.accessories == "Câble + notice"
    assert constants.EVENT_ITEM_RECEIVED in _event_types(factory, case_id)


def test_reception_sans_date_retombe_sur_maintenant(client, factory):
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_id)
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/items/{item_id}/receive",
        data={"csrf_token": token, "received_at": ""},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _item(factory, item_id).received_at is not None


def test_diagnostic_renseigne_les_champs_et_journalise(client, factory):
    from app.domain.rma import constants

    _seed_user(factory, "op", "operateur")  # détient rma.diagnose
    tech_id = _seed_user(factory, "tech", "operateur")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_id)
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/items/{item_id}/diagnose",
        data={
            "csrf_token": token,
            "diagnosis": "Alimentation HS",
            "action_taken": "Driver remplacé",
            "result": "Réparé",
            "technician_user_id": str(tech_id),
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    item = _item(factory, item_id)
    assert item.diagnosis == "Alimentation HS"
    assert item.action_taken == "Driver remplacé"
    assert item.result == "Réparé"
    assert item.technician_username == "tech"
    assert item.processed_at is not None
    assert constants.EVENT_ITEM_DIAGNOSED in _event_types(factory, case_id)


@pytest.mark.parametrize("action", ["receive", "diagnose"])
def test_reception_diagnostic_refuses_sur_dossier_terminal(client, factory, action):
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid, status="CLOSED", resolution="REPAIRED")
    item_id = _seed_item(factory, case_id)
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/items/{item_id}/{action}",
        data={"csrf_token": token, "diagnosis": "x", "cosmetic_state": "x"},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # CaseNotEditableError -> flash, jamais 500

    item = _item(factory, item_id)
    assert item.received_at is None
    assert item.diagnosis is None


@pytest.mark.parametrize("action", ["receive", "diagnose"])
def test_produit_autre_dossier_introuvable(client, factory, action):
    """ANTI-IDOR : un ``item_id`` d'un autre dossier n'est pas une cible valide."""
    _seed_user(factory, "op", "operateur")
    cid = _seed_client(factory)
    case_a = _seed_case(factory, cid)
    case_b = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_b, serial="SN0002")
    _login(client, "op")
    token = _csrf(client, f"/sav/dossiers/{case_a}")
    resp = client.post(
        f"/sav/dossiers/{case_a}/items/{item_id}/{action}",
        data={"csrf_token": token, "diagnosis": "x", "cosmetic_state": "x"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    item = _item(factory, item_id)
    assert item.received_at is None
    assert item.diagnosis is None


# ---------------------------------------------------------------------------
# Pièces jointes — upload (validation portée par le cas d'usage S2)
# ---------------------------------------------------------------------------
def _upload(client, case_id, token, content, *, filename="photo.png", kind="photo", **extra):
    return client.post(
        f"/sav/dossiers/{case_id}/attachments",
        data={"csrf_token": token, "kind": kind, **extra},
        files={"file": (filename, content, "image/png")},
        follow_redirects=False,
    )


def _attachments(factory, case_id):
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        return RmaRepository(db).attachments_preview(case_id)
    finally:
        db.close()


def test_upload_image_valide(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = _upload(client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), PNG_BYTES)
    assert resp.status_code == 303

    rows = _attachments(factory, case_id)
    assert len(rows) == 1
    assert rows[0]["content_type"] == "image/png"  # déduit des magic bytes, pas du nom
    assert rows[0]["size_bytes"] == len(PNG_BYTES)
    assert rows[0]["uploaded_by"] == "adm"


def test_upload_pdf_valide(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = _upload(
        client,
        case_id,
        _csrf(client, f"/sav/dossiers/{case_id}"),
        PDF_BYTES,
        filename="rapport.pdf",
        kind="document",
    )
    assert resp.status_code == 303
    assert _attachments(factory, case_id)[0]["content_type"] == "application/pdf"


def test_upload_contenu_bidon_refuse_flash_pas_500(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    # Nom et content-type MENTENT (photo.png / image/png) : seule la signature fait foi.
    resp = _upload(client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), NOT_AN_IMAGE)
    assert resp.status_code == 303
    assert _attachments(factory, case_id) == []


def test_upload_sans_fichier_flash(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = client.post(
        f"/sav/dossiers/{case_id}/attachments",
        data={"csrf_token": _csrf(client, f"/sav/dossiers/{case_id}")},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _attachments(factory, case_id) == []


def test_upload_trop_volumineux_refuse(client, factory):
    """Le fichier dépasse le plafond ET la borne de lecture : refus, rien stocké."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    resp = _upload(client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), TOO_BIG)
    assert resp.status_code == 303
    assert _attachments(factory, case_id) == []


def test_lecture_upload_bornee_par_les_settings(factory):
    """La borne de lecture vaut le plafond le PLUS HAUT + 1 (jamais illimitée).

    Les deux plafonds sont VOLONTAIREMENT distincts dans la fixture (photo 64 o,
    document 128 o) : l'égalité ci-dessous ne passerait pas si la route retenait
    le mauvais des deux, ou lisait sans borne.
    """
    from app.web.routes.rma import _upload_read_cap

    assert _upload_read_cap() == max(_MAX_BYTES, _MAX_DOC_BYTES) + 1
    assert _MAX_DOC_BYTES != _MAX_BYTES


def test_upload_quota_par_dossier(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    for _ in range(_MAX_ATTACHMENTS):
        assert (
            _upload(
                client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), PNG_BYTES
            ).status_code
            == 303
        )
    # Une de plus : quota atteint -> flash, pas 500, rien de stocké en plus.
    resp = _upload(client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), JPEG_BYTES)
    assert resp.status_code == 303
    assert len(_attachments(factory, case_id)) == _MAX_ATTACHMENTS


def test_upload_rattachement_produit_autre_dossier_refuse(client, factory):
    """ANTI-IDOR : ``rma_item_id`` doit appartenir au dossier de l'URL."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_a = _seed_case(factory, cid)
    case_b = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_b, serial="SN0002")
    _login(client, "adm")
    resp = _upload(
        client,
        case_a,
        _csrf(client, f"/sav/dossiers/{case_a}"),
        PNG_BYTES,
        rma_item_id=str(item_id),
    )
    assert resp.status_code == 303
    assert _attachments(factory, case_a) == []


def test_upload_rattachement_produit_du_dossier(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    item_id = _seed_item(factory, case_id)
    _login(client, "adm")
    resp = _upload(
        client,
        case_id,
        _csrf(client, f"/sav/dossiers/{case_id}"),
        PNG_BYTES,
        rma_item_id=str(item_id),
    )
    assert resp.status_code == 303
    assert _attachments(factory, case_id)[0]["rma_item_id"] == item_id


# ---------------------------------------------------------------------------
# Pièces jointes — téléchargement (IDOR) et aperçu SANS binaire
# ---------------------------------------------------------------------------
def test_download_sert_le_binaire(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_id)
    _login(client, "adm")

    resp = client.get(f"/sav/dossiers/{case_id}/attachments/{attachment_id}")
    assert resp.status_code == 200
    assert resp.content == PNG_BYTES
    assert resp.headers["content-type"].startswith("image/png")
    assert resp.headers["content-disposition"] == 'attachment; filename="photo.png"'
    assert resp.headers["x-content-type-options"] == "nosniff"


def test_download_idor_autre_dossier_404(client, factory):
    """INVARIANT : la PJ d'un AUTRE dossier n'est PAS servie, même avec la permission."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_a = _seed_case(factory, cid)
    case_b = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_b, content=JPEG_BYTES)
    _login(client, "adm")

    resp = client.get(f"/sav/dossiers/{case_a}/attachments/{attachment_id}")
    assert resp.status_code == 404
    assert JPEG_BYTES not in resp.content


def test_download_supprimee_logiquement_404(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_id, deleted=True)
    _login(client, "adm")
    assert client.get(f"/sav/dossiers/{case_id}/attachments/{attachment_id}").status_code == 404


def test_download_inexistante_404(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _login(client, "adm")
    assert client.get(f"/sav/dossiers/{case_id}/attachments/9999").status_code == 404


def test_download_nom_de_fichier_assaini(client, factory):
    """Un nom hostile ne peut pas casser l'en-tête ``Content-Disposition``."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_id, filename='../a"; x\r\nY: 1.png')
    _login(client, "adm")

    disposition = client.get(
        f"/sav/dossiers/{case_id}/attachments/{attachment_id}"
    ).headers["content-disposition"]
    assert '"' not in disposition.replace('filename="', "").rstrip('"')
    assert "\r" not in disposition and "\n" not in disposition


def test_apercu_pieces_jointes_sans_binaire(client, factory, monkeypatch):
    """INVARIANT : la projection du détail n'embarque JAMAIS le ``content``."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _seed_attachment(factory, case_id)

    context, _html = _detail_context(client, factory, monkeypatch, "adm", case_id)
    rows = context["attachments"]
    assert len(rows) == 1
    assert set(rows[0]) == {
        "id",
        "rma_item_id",
        "filename",
        "content_type",
        "size_bytes",
        "kind",
        "visibility",
        "uploaded_by",
        "created_at",
    }
    assert "content" not in rows[0]


def test_apercu_exclut_les_pieces_supprimees(client, factory):
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _seed_attachment(factory, case_id, deleted=True)
    assert _attachments(factory, case_id) == []


def test_suppression_piece_jointe_logique(client, factory):
    from app.domain.models import RmaAttachment

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_id)
    _login(client, "adm")
    resp = client.post(
        f"/sav/dossiers/{case_id}/attachments/{attachment_id}/delete",
        data={"csrf_token": _csrf(client, f"/sav/dossiers/{case_id}")},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        row = db.get(RmaAttachment, attachment_id)
        assert row.deleted_at is not None  # logique : le binaire reste (preuve)
        assert row.content == PNG_BYTES
    finally:
        db.close()
    # Et elle n'est plus téléchargeable.
    assert client.get(f"/sav/dossiers/{case_id}/attachments/{attachment_id}").status_code == 404


def test_suppression_piece_jointe_autre_dossier_refusee(client, factory):
    from app.domain.models import RmaAttachment

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_a = _seed_case(factory, cid)
    case_b = _seed_case(factory, cid)
    attachment_id = _seed_attachment(factory, case_b)
    _login(client, "adm")
    resp = client.post(
        f"/sav/dossiers/{case_a}/attachments/{attachment_id}/delete",
        data={"csrf_token": _csrf(client, f"/sav/dossiers/{case_a}")},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert db.get(RmaAttachment, attachment_id).deleted_at is None
    finally:
        db.close()


def test_piece_jointe_permise_sur_dossier_clos(client, factory):
    """Règle S2 : une pièce peut être ajoutée à un dossier clos (c'est une preuve)."""
    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid, status="CLOSED", resolution="REPAIRED")
    _login(client, "adm")
    resp = _upload(client, case_id, _csrf(client, f"/sav/dossiers/{case_id}"), PNG_BYTES)
    assert resp.status_code == 303
    assert len(_attachments(factory, case_id)) == 1


# ---------------------------------------------------------------------------
# Demandes publiques : liste, filtre, pagination, conversion
# ---------------------------------------------------------------------------
def test_demandes_refuse_sans_permission(client, factory):
    role = _seed_role_without_rma(factory)
    _seed_user(factory, "norma", role)
    _login(client, "norma")
    assert client.get("/sav/demandes").status_code == 403


def test_demandes_liste_et_filtre_statut(client, factory):
    _seed_user(factory, "op", "operateur")  # rma.view suffit
    _seed_demande(factory, serial="SN-NOUVELLE", statut="nouvelle")
    _seed_demande(factory, serial="SN-ENCOURS", statut="en_cours")
    _login(client, "op")

    toutes = client.get("/sav/demandes")
    assert toutes.status_code == 200
    assert "SN-NOUVELLE" in toutes.text and "SN-ENCOURS" in toutes.text

    filtree = client.get("/sav/demandes", params={"statut": "nouvelle"})
    assert filtree.status_code == 200
    assert "SN-NOUVELLE" in filtree.text
    assert "SN-ENCOURS" not in filtree.text


def test_demandes_statut_inconnu_ignore(client, factory):
    """Une valeur forgée hors ENUM retombe sur « tous » (jamais d'erreur SQL)."""
    _seed_user(factory, "op", "operateur")
    _seed_demande(factory, serial="SN-NOUVELLE")
    _login(client, "op")
    resp = client.get("/sav/demandes", params={"statut": "n-importe-quoi"})
    assert resp.status_code == 200
    assert "SN-NOUVELLE" in resp.text


def test_demandes_page_hors_bornes_ramenee(client, factory):
    _seed_user(factory, "op", "operateur")
    _seed_demande(factory, serial="SN-NOUVELLE")
    _login(client, "op")
    resp = client.get("/sav/demandes", params={"page": 99})
    assert resp.status_code == 200
    assert "SN-NOUVELLE" in resp.text


def test_repository_demandes_pagination(factory):
    """Pagination du repository : ordre récent -> ancien, bornes respectées."""
    from app.domain.repositories.sav import SavRepository

    for index in range(5):
        _seed_demande(factory, serial=f"SN{index}")
    _seed_demande(factory, serial="SN-ENCOURS", statut="en_cours")

    db = factory()
    try:
        repo = SavRepository(db)
        assert repo.count() == 6
        assert repo.count(statut="en_cours") == 1
        page1 = repo.list_recent(limit=2, offset=0)
        page2 = repo.list_recent(limit=2, offset=2)
        assert len(page1) == 2 and len(page2) == 2
        assert {d.id for d in page1}.isdisjoint({d.id for d in page2})
        # Bornes : limite négative ramenée à >= 1, offset négatif à 0.
        assert len(repo.list_recent(limit=-5, offset=-3)) == 1
    finally:
        db.close()


def test_conversion_formulaire_refuse_sans_permission(client, factory):
    _seed_user(factory, "op", "operateur")  # rma.view mais PAS rma.create
    demande_id = _seed_demande(factory)
    _login(client, "op")
    assert client.get(f"/sav/demandes/{demande_id}/convertir").status_code == 403


def test_conversion_formulaire_demande_introuvable(client, factory):
    _seed_user(factory, "adm", "admin")
    _login(client, "adm")
    resp = client.get("/sav/demandes/9999/convertir", follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert resp.headers["location"].startswith("/sav/demandes")


def test_conversion_sans_csrf_refuse(client, factory):
    _seed_user(factory, "adm", "admin")
    demande_id = _seed_demande(factory)
    _login(client, "adm")
    resp = client.post(
        f"/sav/demandes/{demande_id}/convertir", data={"client_id": "1"}, follow_redirects=False
    )
    assert resp.status_code == 419


def test_conversion_refuse_sans_permission(client, factory):
    _seed_user(factory, "op", "operateur")
    _seed_client(factory)
    demande_id = _seed_demande(factory)
    _login(client, "op")
    resp = client.post(
        f"/sav/demandes/{demande_id}/convertir",
        data={"csrf_token": _csrf(client), "client_id": "1"},
        follow_redirects=False,
    )
    assert resp.status_code == 403


def test_conversion_cree_le_dossier_et_bascule_la_demande(client, factory):
    from app.domain.models import RmaCase, RmaItem, SavRequest

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory, "ACME")
    demande_id = _seed_demande(factory, serial="SN0042")
    _login(client, "adm")
    token = _csrf(client, f"/sav/demandes/{demande_id}/convertir")

    resp = client.post(
        f"/sav/demandes/{demande_id}/convertir",
        data={"csrf_token": token, "client_id": str(cid), "priority": "HIGH"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/sav/dossiers/")

    db = factory()
    try:
        case = db.query(RmaCase).filter(RmaCase.demande_sav_id == demande_id).one()
        assert case.origin == "PUBLIC_FORM"
        assert case.client_id == cid
        assert case.priority == "HIGH"
        assert case.status == "OPEN"
        assert "client@example.test" in (case.contact or "")
        item = db.query(RmaItem).filter(RmaItem.rma_case_id == case.id).one()
        assert item.serial_normalized == "SN0042"
        assert db.get(SavRequest, demande_id).statut == "en_cours"
    finally:
        db.close()

    detail = client.get(resp.headers["location"])
    assert detail.status_code == 200


def test_conversion_client_introuvable_flash_pas_500(client, factory):
    from app.domain.models import SavRequest

    _seed_user(factory, "adm", "admin")
    demande_id = _seed_demande(factory)
    _login(client, "adm")
    resp = client.post(
        f"/sav/demandes/{demande_id}/convertir",
        data={"csrf_token": _csrf(client), "client_id": "9999"},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        assert db.get(SavRequest, demande_id).statut == "nouvelle"  # inchangée
    finally:
        db.close()


def test_conversion_demande_inexistante_flash_pas_500(client, factory):
    from app.domain.models import RmaCase

    _seed_user(factory, "adm", "admin")
    cid = _seed_client(factory)
    _login(client, "adm")
    resp = client.post(
        "/sav/demandes/9999/convertir",
        data={"csrf_token": _csrf(client), "client_id": str(cid)},
        follow_redirects=False,
    )
    assert resp.status_code == 303  # DemandeNotFoundError -> flash, jamais 500

    db = factory()
    try:
        assert db.query(RmaCase).count() == 0  # aucun dossier orphelin
    finally:
        db.close()
