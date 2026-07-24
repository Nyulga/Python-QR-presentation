"""Liste paginee/filtrable des dossiers SAV (lot S3a) : ``count`` + ``list_recent``.

Ces methodes de repository alimentent la route ``GET /sav/dossiers``. On les
verifie ISOLEMENT (SQLite, sans HTTP) : WHERE dynamiques sur les quatre axes
(statut, client, affecte, recherche), pagination (limit/offset) et tri.

Lecture seule : aucun ``commit`` (verrouille par ailleurs par
``test_rma_storage.test_aucun_commit_dans_le_repository``).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.domain.models import Base, Client, User
from app.domain.repositories.rma import RmaRepository
from app.domain.rma import constants


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)()
    yield session
    session.close()
    engine.dispose()


def _client(db, nom="Client A") -> Client:
    row = Client(nom=nom)
    db.add(row)
    db.flush()
    return row


def _user(db, username="agent") -> User:
    row = User(username=username, password_hash="x", role="admin")
    db.add(row)
    db.flush()
    return row


def _case(repo, client, *, status=constants.STATUS_OPEN, assignee=None, year=2026):
    case = repo.create_case(
        year=year,
        client_id=client.id,
        client_name=client.nom,
        status=status,
    )
    if assignee is not None:
        case.assignee_user_id = assignee.id
        case.assignee_username = assignee.username
        repo.db.flush()
    return case


# ---------------------------------------------------------------------------
# count / list_recent : sans filtre
# ---------------------------------------------------------------------------
def test_liste_vide(db):
    repo = RmaRepository(db)
    assert repo.count() == 0
    assert repo.list_recent() == []


def test_count_et_liste_sans_filtre(db):
    repo = RmaRepository(db)
    client = _client(db)
    _case(repo, client)
    _case(repo, client)
    _case(repo, client)
    assert repo.count() == 3
    assert len(repo.list_recent()) == 3


# ---------------------------------------------------------------------------
# WHERE dynamiques : chaque axe
# ---------------------------------------------------------------------------
def test_filtre_statut(db):
    repo = RmaRepository(db)
    client = _client(db)
    _case(repo, client, status=constants.STATUS_OPEN)
    _case(repo, client, status=constants.STATUS_OPEN)
    _case(repo, client, status=constants.STATUS_DRAFT)

    assert repo.count(status=constants.STATUS_OPEN) == 2
    assert repo.count(status=constants.STATUS_DRAFT) == 1
    ouverts = repo.list_recent(status=constants.STATUS_OPEN)
    assert {c.status for c in ouverts} == {constants.STATUS_OPEN}


def test_filtre_client(db):
    repo = RmaRepository(db)
    a = _client(db, "Alpha")
    b = _client(db, "Beta")
    _case(repo, a)
    _case(repo, a)
    _case(repo, b)

    assert repo.count(client_id=a.id) == 2
    assert repo.count(client_id=b.id) == 1
    assert {c.client_id for c in repo.list_recent(client_id=b.id)} == {b.id}


def test_filtre_affecte(db):
    repo = RmaRepository(db)
    client = _client(db)
    agent = _user(db, "agent1")
    _case(repo, client, assignee=agent)
    _case(repo, client)  # non affecte

    assert repo.count(assignee_user_id=agent.id) == 1
    affectes = repo.list_recent(assignee_user_id=agent.id)
    assert [c.assignee_user_id for c in affectes] == [agent.id]


def test_filtre_recherche_numero_et_nom(db):
    repo = RmaRepository(db)
    alpha = _client(db, "Alpha SARL")
    beta = _client(db, "Beta SA")
    case_alpha = _case(repo, alpha)
    _case(repo, beta)

    # Recherche par nom client.
    assert repo.count(query="Alpha") == 1
    assert {c.client_id for c in repo.list_recent(query="Alpha")} == {alpha.id}
    # Recherche par numero RMA (fragment).
    fragment = case_alpha.rma_number[-6:]
    assert repo.count(query=fragment) >= 1
    # Recherche bornee a 100 caracteres (ne leve pas sur une saisie geante).
    assert repo.count(query="x" * 5000) == 0


def test_filtres_combines(db):
    repo = RmaRepository(db)
    a = _client(db, "Alpha")
    b = _client(db, "Beta")
    agent = _user(db, "agent1")
    _case(repo, a, status=constants.STATUS_OPEN, assignee=agent)
    _case(repo, a, status=constants.STATUS_DRAFT, assignee=agent)
    _case(repo, b, status=constants.STATUS_OPEN, assignee=agent)

    assert repo.count(status=constants.STATUS_OPEN, client_id=a.id, assignee_user_id=agent.id) == 1


# ---------------------------------------------------------------------------
# Pagination + tri
# ---------------------------------------------------------------------------
def test_pagination_offset_et_limit(db):
    repo = RmaRepository(db)
    client = _client(db)
    for _ in range(5):
        _case(repo, client)

    page1 = repo.list_recent(limit=2, offset=0)
    page2 = repo.list_recent(limit=2, offset=2)
    page3 = repo.list_recent(limit=2, offset=4)
    assert len(page1) == 2
    assert len(page2) == 2
    assert len(page3) == 1
    # Aucun recouvrement entre les pages (ordre total stable).
    ids = [c.id for c in page1 + page2 + page3]
    assert len(ids) == len(set(ids)) == 5


def test_tri_recent_par_defaut_plus_recent_dabord(db):
    repo = RmaRepository(db)
    client = _client(db)
    premier = _case(repo, client)
    dernier = _case(repo, client)

    rows = repo.list_recent()
    # created_at desc, id desc : le dernier cree apparait en tete.
    assert rows[0].id == dernier.id
    assert rows[-1].id == premier.id


def test_limit_borne_ne_leve_pas(db):
    repo = RmaRepository(db)
    client = _client(db)
    _case(repo, client)
    # Une limite absurde est bornee, un offset negatif rabattu a 0.
    assert len(repo.list_recent(limit=10_000, offset=-5)) == 1
