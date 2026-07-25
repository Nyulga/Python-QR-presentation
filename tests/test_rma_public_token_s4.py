"""Lien public d'un dossier SAV : régénération, révocation, étiquette (lot S4).

Deux moitiés dans ce fichier.

**Cas d'usage** (rapides, sans HTTP) — l'invariant central du lot est le §4.1 du
brief : régénérer doit VRAIMENT tuer l'ancienne URL. Un test qui vérifierait
seulement « le jeton a changé » ne suffit pas ; on capture l'ancien jeton et on
vérifie que ``find_by_public_token(ancien)`` ne rend plus rien. S'y ajoutent
l'idempotence de la révocation, le retour possible après révocation, et le §4.3 :
la valeur du jeton n'apparaît NULLE PART dans le journal.

**Routes** (marquées ``slow`` : connexion réelle, donc hachage de mot de passe) —
la matrice CSRF / permission des deux POST, la granularité RBAC entre
``rma.print_label`` (imprimer) et ``rma.edit`` (toucher au lien), et le §4.2 :
sur un dossier révoqué, la route d'impression REFUSE — elle ne régénère pas en
douce et ne produit pas de PDF au QR mort.

L'URL passée au générateur est capturée par un espion : c'est ainsi qu'on
vérifie qu'elle porte le jeton opaque et AUCUN numéro de série (acquis du LOT 4).
"""

from __future__ import annotations

import importlib
import re

import pytest
from starlette.testclient import TestClient

from app.core.config import get_settings

_PWD = "Sup3r-Secret-Pwd!"
# Domaine public déterministe pour les assertions d'URL (jamais une vraie URL de
# production : c'est un domaine de test, comme partout dans la suite).
_PUBLIC_BASE = "https://public.test"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------
@pytest.fixture()
def factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_MIRROR_PUBLIC_BASE_URL", _PUBLIC_BASE)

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


def _seed_role(factory, name, permissions=()):
    """Rôle personnalisé portant EXACTEMENT les permissions demandées.

    Sert la granularité RBAC du lot : « imprimer » et « toucher au lien public »
    sont deux droits distincts, et on veut le prouver dans les deux sens.
    """
    from app.domain.models import Role, RolePermission

    db = factory()
    try:
        role = db.query(Role).filter(Role.name == name).first()
        if role is None:
            role = Role(name=name, is_system=False)
            db.add(role)
            db.flush()
        for permission in permissions:
            db.add(RolePermission(role_id=role.id, permission=permission))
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


def _seed_case(factory, client_id, client_name="ACME", *, status="OPEN"):
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        case = RmaRepository(db).create_case(
            year=2026, client_id=client_id, client_name=client_name, status=status
        )
        db.commit()
        return case.id
    finally:
        db.close()


def _seed_item(factory, case_id, serial="SN000123"):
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


def _seed_admin_user(factory):
    """Utilisateur ``admin`` : a ``rma.print_label`` ET ``rma.edit`` au seed."""
    return _seed_user(factory, "adm", "admin")


def _token(factory, case_id):
    from app.domain.models import RmaCase

    db = factory()
    try:
        return db.get(RmaCase, case_id).public_token
    finally:
        db.close()


def _revoke_directly(factory, case_id):
    """Met le jeton à NULL sans passer par le cas d'usage (état de départ)."""
    from app.domain.models import RmaCase

    db = factory()
    try:
        db.get(RmaCase, case_id).public_token = None
        db.commit()
    finally:
        db.close()


def _events(factory, case_id):
    from app.domain.repositories.rma import RmaRepository

    db = factory()
    try:
        return RmaRepository(db).events_of(case_id)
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
    page = client.get(path)
    assert page.status_code == 200, page.text
    match = re.search(r'name="csrf_token" value="([^"]+)"', page.text) or re.search(
        r'data-csrf-token="([^"]+)"', page.text
    )
    assert match, f"aucun jeton CSRF dans {path}"
    return match.group(1)


# ===========================================================================
# 1) Cas d'usage — le cœur du lot
# ===========================================================================
def _run(factory, case_id, func, username="adm", role="admin", **kwargs):
    """Joue un cas d'usage sur une session dédiée et retourne son résultat."""
    from app.domain.models import RmaCase, User

    db = factory()
    try:
        user = db.query(User).filter(User.username == username).first()
        if user is None:
            user = User(username=username, password_hash="x", role=role)
            db.add(user)
            db.flush()
        return func(db, user, db.get(RmaCase, case_id), **kwargs)
    finally:
        db.close()


def test_regeneration_tue_vraiment_l_ancienne_url(factory):
    """§4.1 — INVARIANT DU LOT : l'ancien jeton ne résout plus AUCUN dossier.

    On ne se contente pas de « le jeton a changé » : on rejoue la lecture
    publique (``find_by_public_token``) avec l'ANCIENNE valeur.
    """
    from app.application.rma import regenerate_public_token
    from app.domain.repositories.rma import RmaRepository

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    ancien = _token(factory, case_id)
    assert ancien, "le jeton est posé dès la création (create_case)"

    nouveau = _run(factory, case_id, regenerate_public_token)

    assert nouveau != ancien
    db = factory()
    try:
        repo = RmaRepository(db)
        assert repo.find_by_public_token(ancien) is None, "l'ancienne URL est TOUJOURS vivante"
        assert repo.find_by_public_token(nouveau).id == case_id
    finally:
        db.close()


def test_revocation_met_la_colonne_a_null(factory):
    from app.application.rma import revoke_public_token
    from app.domain.repositories.rma import RmaRepository

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    ancien = _token(factory, case_id)

    _run(factory, case_id, revoke_public_token)

    assert _token(factory, case_id) is None
    db = factory()
    try:
        assert RmaRepository(db).find_by_public_token(ancien) is None
    finally:
        db.close()


def test_revocation_idempotente(factory):
    """Révoquer deux fois ne lève pas et n'écrit pas un second événement."""
    from app.application.rma import revoke_public_token
    from app.domain.rma.constants import EVENT_TOKEN_REVOKED

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)

    _run(factory, case_id, revoke_public_token)
    _run(factory, case_id, revoke_public_token)

    types = [e.event_type for e in _events(factory, case_id)]
    assert types.count(EVENT_TOKEN_REVOKED) == 1
    assert _token(factory, case_id) is None


def test_regeneration_apres_revocation_redonne_un_lien(factory):
    """Chemin de retour : on redonne une adresse au client après l'avoir coupée."""
    from app.application.rma import regenerate_public_token, revoke_public_token
    from app.domain.repositories.rma import RmaRepository

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)

    _run(factory, case_id, revoke_public_token)
    assert _token(factory, case_id) is None
    nouveau = _run(factory, case_id, regenerate_public_token)

    assert nouveau
    db = factory()
    try:
        assert RmaRepository(db).find_by_public_token(nouveau).id == case_id
    finally:
        db.close()


def test_revocation_et_regeneration_permises_sur_dossier_terminal(factory):
    """Aucune garde d'état : couper l'accès APRÈS clôture est le geste utile."""
    from app.application.rma import regenerate_public_token, revoke_public_token

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid, status="CLOSED")

    _run(factory, case_id, revoke_public_token)
    assert _token(factory, case_id) is None
    assert _run(factory, case_id, regenerate_public_token)


def test_evenements_ecrits_avec_le_bon_type(factory):
    from app.application.rma import regenerate_public_token, revoke_public_token
    from app.domain.rma.constants import EVENT_TOKEN_REGENERATED, EVENT_TOKEN_REVOKED

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)

    _run(factory, case_id, regenerate_public_token)
    _run(factory, case_id, revoke_public_token)

    types = [e.event_type for e in _events(factory, case_id)]
    assert types[-2:] == [EVENT_TOKEN_REGENERATED, EVENT_TOKEN_REVOKED]


def test_le_jeton_n_apparait_nulle_part_dans_le_journal(factory):
    """§4.3 — ni métadonnées, ni old/new values, ni description.

    Le journal est lisible par tout porteur de ``rma.view`` : il ne doit pas
    contenir la clé d'accès publique. On teste sur les DEUX jetons (celui de la
    création et celui de la régénération).
    """
    from app.application.rma import record_label_printed, regenerate_public_token

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    initial = _token(factory, case_id)
    regenere = _run(factory, case_id, regenerate_public_token)
    _run(factory, case_id, record_label_printed, copies=3)

    champs = []
    for event in _events(factory, case_id):
        champs += [
            str(event.description or ""),
            str(event.old_values or ""),
            str(event.new_values or ""),
            str(event.event_metadata or ""),
        ]
    journal = "\n".join(champs)
    assert initial not in journal
    assert regenere not in journal


def test_trace_d_impression_consigne_les_copies_pas_le_jeton(factory):
    from app.application.rma import record_label_printed
    from app.domain.rma.constants import EVENT_LABEL_PRINTED

    cid = _seed_client(factory)
    case_id = _seed_case(factory, cid)
    _run(factory, case_id, record_label_printed, copies=4)

    events = [e for e in _events(factory, case_id) if e.event_type == EVENT_LABEL_PRINTED]
    assert len(events) == 1
    assert '"copies": 4' in str(events[0].event_metadata)


# ===========================================================================
# 2) Routes — matrice CSRF / permission, granularité RBAC, PDF
# ===========================================================================
_S4_POST_ACTIONS = [("token/regenerate", "rma.edit"), ("token/revoke", "rma.edit")]


@pytest.mark.slow
@pytest.mark.parametrize("action", [a[0] for a in _S4_POST_ACTIONS])
def test_action_sans_csrf_refuse(client, factory, action):
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "adm")
    resp = client.post(f"/sav/dossiers/{case_id}/{action}", data={}, follow_redirects=False)
    assert resp.status_code == 419


@pytest.mark.slow
@pytest.mark.parametrize("action", [a[0] for a in _S4_POST_ACTIONS])
def test_action_csrf_invalide_refuse(client, factory, action):
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "adm")
    resp = client.post(
        f"/sav/dossiers/{case_id}/{action}",
        data={"csrf_token": "faux"},
        follow_redirects=False,
    )
    assert resp.status_code == 419


@pytest.mark.slow
@pytest.mark.parametrize("action,permission", _S4_POST_ACTIONS)
def test_action_refuse_sans_permission(client, factory, action, permission):
    """CSRF VALIDE : le refus vient bien du RBAC, pas du jeton."""
    role = _seed_role(factory, "sansrma")
    _seed_user(factory, "norma", role)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "norma")
    token = _csrf(client)
    resp = client.post(
        f"/sav/dossiers/{case_id}/{action}",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 403, f"{action} ({permission})"


@pytest.mark.slow
def test_pdf_non_connecte_redirige(client, factory):
    case_id = _seed_case(factory, _seed_client(factory))
    resp = client.get(f"/sav/dossiers/{case_id}/label.pdf", follow_redirects=False)
    assert resp.status_code in (302, 303)
    assert resp.headers["location"] == "/"


@pytest.mark.slow
def test_imprimeur_sans_rma_edit_ne_peut_pas_revoquer(client, factory):
    """Granularité §3.4, sens 1 : imprimer n'autorise pas à couper l'accès client."""
    role = _seed_role(factory, "imprimeur", ("rma.view", "rma.print_label"))
    _seed_user(factory, "impr", role)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "impr")
    token = _csrf(client, f"/sav/dossiers/{case_id}")

    for action in ("token/revoke", "token/regenerate"):
        resp = client.post(
            f"/sav/dossiers/{case_id}/{action}",
            data={"csrf_token": token},
            follow_redirects=False,
        )
        assert resp.status_code == 403, action
    assert _token(factory, case_id) is not None


@pytest.mark.slow
def test_editeur_sans_print_label_ne_peut_pas_imprimer(client, factory):
    """Granularité §3.4, sens 2 : décider sur le dossier n'autorise pas l'atelier."""
    role = _seed_role(factory, "editeur", ("rma.view", "rma.edit"))
    _seed_user(factory, "edit", role)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "edit")
    resp = client.get(f"/sav/dossiers/{case_id}/label.pdf", follow_redirects=False)
    assert resp.status_code == 403


@pytest.mark.slow
def test_pdf_servi_avec_un_nom_de_fichier_propre(client, factory):
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _seed_item(factory, case_id)
    _login(client, "adm")

    resp = client.get(f"/sav/dossiers/{case_id}/label.pdf")

    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("application/pdf")
    assert resp.content.startswith(b"%PDF")
    disposition = resp.headers["content-disposition"]
    assert disposition == 'attachment; filename="sav-RMA-2026-000001-J8165.pdf"'


def _spy_generator(monkeypatch):
    """Capture les arguments passés au générateur par la route."""
    from app.web.routes import rma as rma_routes

    captured: dict = {}
    original = rma_routes.rma_label_pdf

    def spy(rma_number, client_name, serials, qr_url, copies=1):
        captured.update(
            rma_number=rma_number,
            client_name=client_name,
            serials=serials,
            qr_url=qr_url,
            copies=copies,
        )
        return original(rma_number, client_name, serials, qr_url, copies=copies)

    monkeypatch.setattr(rma_routes, "rma_label_pdf", spy)
    return captured


@pytest.mark.slow
@pytest.mark.parametrize("demande,attendu", [("0", 1), ("-3", 1), ("1", 1), ("8", 8), ("99", 8)])
def test_copies_ramenees_dans_les_bornes(client, factory, monkeypatch, demande, attendu):
    """Une planche J8165 porte 8 étiquettes : la route borne, elle ne fait pas confiance."""
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    captured = _spy_generator(monkeypatch)
    _login(client, "adm")

    resp = client.get(f"/sav/dossiers/{case_id}/label.pdf?copies={demande}")

    assert resp.status_code == 200, resp.text
    assert captured["copies"] == attendu


@pytest.mark.slow
def test_url_du_qr_porte_le_jeton_et_aucun_numero_de_serie(client, factory, monkeypatch):
    """§3.3 — le QR encode le jeton opaque, JAMAIS une donnée métier (LOT 4).

    Le numéro de série reste imprimé en clair sur l'étiquette (il est passé au
    générateur), mais il ne doit pas entrer dans l'ADRESSE.
    """
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _seed_item(factory, case_id, serial="SN000123")
    jeton = _token(factory, case_id)
    captured = _spy_generator(monkeypatch)
    _login(client, "adm")

    assert client.get(f"/sav/dossiers/{case_id}/label.pdf").status_code == 200

    assert captured["qr_url"] == f"{_PUBLIC_BASE}/r/{jeton}"
    assert "SN000123" not in captured["qr_url"]
    assert captured["rma_number"] not in captured["qr_url"]
    # La série est bien SUR l'étiquette (lisible par un humain), juste pas dans l'URL.
    assert captured["serials"] == ["SN000123"]


@pytest.mark.slow
def test_impression_refusee_sur_jeton_revoque(client, factory, monkeypatch):
    """§4.2 — ni régénération silencieuse, ni PDF au QR mort : un refus explicite."""
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _revoke_directly(factory, case_id)
    captured = _spy_generator(monkeypatch)
    _login(client, "adm")

    resp = client.get(f"/sav/dossiers/{case_id}/label.pdf", follow_redirects=False)

    assert resp.status_code == 303
    assert resp.headers["location"].startswith(f"/sav/dossiers/{case_id}?msg=")
    assert captured == {}, "le générateur ne doit même pas être appelé"
    assert _token(factory, case_id) is None, "la route ne régénère JAMAIS en douce"


@pytest.mark.slow
def test_impression_journalisee(client, factory):
    from app.domain.rma.constants import EVENT_LABEL_PRINTED

    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    _login(client, "adm")

    assert client.get(f"/sav/dossiers/{case_id}/label.pdf?copies=2").status_code == 200

    events = [e for e in _events(factory, case_id) if e.event_type == EVENT_LABEL_PRINTED]
    assert len(events) == 1
    assert events[0].username == "adm"


@pytest.mark.slow
def test_pdf_dossier_introuvable_redirige(client, factory):
    _seed_admin_user(factory)
    _login(client, "adm")
    resp = client.get("/sav/dossiers/9999/label.pdf", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/sav/dossiers?msg=")


@pytest.mark.slow
def test_post_dossier_introuvable_redirige(client, factory):
    _seed_admin_user(factory)
    _seed_case(factory, _seed_client(factory))
    _login(client, "adm")
    token = _csrf(client)
    resp = client.post(
        "/sav/dossiers/9999/token/revoke",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert resp.headers["location"].startswith("/sav/dossiers?msg=")


# ---------------------------------------------------------------------------
# 3) Bout en bout via l'UI — le lien s'affiche, les actions le déplacent
# ---------------------------------------------------------------------------
@pytest.mark.slow
def test_parcours_complet_regenerer_puis_revoquer(client, factory):
    """Le détail affiche l'URL ; régénérer la change ; révoquer la fait disparaître.

    Vérifie AUSSI le §4.3 côté HTTP : aucun message de flash ne porte le jeton.
    """
    _seed_admin_user(factory)
    case_id = _seed_case(factory, _seed_client(factory))
    initial = _token(factory, case_id)
    _login(client, "adm")

    page = client.get(f"/sav/dossiers/{case_id}")
    assert page.status_code == 200
    assert f"{_PUBLIC_BASE}/r/{initial}" in page.text
    assert "Lien public &amp; étiquette" in page.text

    token = _csrf(client, f"/sav/dossiers/{case_id}")
    resp = client.post(
        f"/sav/dossiers/{case_id}/token/regenerate",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    regenere = _token(factory, case_id)
    assert regenere != initial
    assert initial not in resp.headers["location"]
    assert regenere not in resp.headers["location"]

    page = client.get(f"/sav/dossiers/{case_id}")
    assert f"{_PUBLIC_BASE}/r/{regenere}" in page.text
    assert initial not in page.text

    resp = client.post(
        f"/sav/dossiers/{case_id}/token/revoke",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert regenere not in resp.headers["location"]

    page = client.get(f"/sav/dossiers/{case_id}")
    assert "Lien public révoqué" in page.text
    assert f"{_PUBLIC_BASE}/r/" not in page.text
