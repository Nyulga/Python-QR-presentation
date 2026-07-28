"""Stockage SAV / RMA (lot S1) : 5 tables, repository minimal, invariants.

Deux niveaux :
- **SQLite** (rapide, sans Docker) : aller-retour sur les 5 tables, refus du
  doublon de série, tolérance des séries NULL, suppression logique, requête
  « autre dossier actif », invariants de conception vérifiés par introspection
  (numéro immuable, journal append-only, aucun ``commit`` dans le repository) ;
- **MariaDB réelle** (testcontainers, auto-skip sans Docker) : ce que SQLite ne
  peut pas prouver — le LONGBLOB > 64 Ko (piège documenté), les FK réellement
  appliquées (CASCADE / SET NULL / RESTRICT) et l'unicité composite avec NULL.
"""

from __future__ import annotations

import inspect
import pathlib
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.domain.models import (
    Base,
    Client,
    Product,
    RmaAttachment,
    RmaCase,
    RmaComment,
    RmaEvent,
    RmaItem,
    User,
)
from app.domain.repositories.rma import RmaRepository
from app.domain.rma import constants

pytest_plugins = ["conftest_mariadb"]

_REPO_SOURCE = (
    pathlib.Path(__file__).resolve().parents[1] / "app" / "domain" / "repositories" / "rma.py"
)


# ---------------------------------------------------------------------------
# Fixtures SQLite
# ---------------------------------------------------------------------------
@pytest.fixture()
def sqlite_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


@pytest.fixture()
def db(sqlite_factory):
    session = sqlite_factory()
    yield session
    session.rollback()
    session.close()


@pytest.fixture()
def client(db) -> Client:
    row = Client(nom="Client SAV")
    db.add(row)
    db.flush()
    return row


@pytest.fixture()
def repo(db) -> RmaRepository:
    return RmaRepository(db)


def _case(repo: RmaRepository, client: Client, **kwargs) -> RmaCase:
    kwargs.setdefault("year", 2026)
    kwargs.setdefault("status", constants.STATUS_OPEN)
    return repo.create_case(client_id=client.id, client_name=client.nom, **kwargs)


# ---------------------------------------------------------------------------
# Aller-retour sur les 5 tables
# ---------------------------------------------------------------------------
def test_roundtrip_des_cinq_tables(db, repo, client):
    case = _case(repo, client, contact="M. Dupont", description="Ne s'allume plus")
    item = repo.add_item(case, serial_normalized="AA0001", declared_fault="HS")
    event = repo.add_event(
        case,
        event_type=constants.EVENT_CASE_CREATED,
        rma_item_id=item.id,
        username="alice",
        role="admin",
        description="Dossier créé",
        new_values='{"status": "OPEN"}',
    )
    comment = repo.add_comment(case, content="À diagnostiquer lundi", author_username="alice")
    attachment = repo.add_attachment(
        case, content=b"binaire", kind=constants.ATTACHMENT_KIND_PHOTO, filename="photo.jpg"
    )
    db.commit()

    relu = repo.find_by_id(case.id)
    assert relu is not None
    assert relu.rma_number == "RMA-2026-000001"
    assert relu.client_id == client.id
    assert relu.client_name == "Client SAV"
    assert relu.contact == "M. Dupont"
    assert relu.status == constants.STATUS_OPEN
    assert relu.priority == constants.DEFAULT_PRIORITY
    assert relu.origin == constants.DEFAULT_ORIGIN
    assert relu.public_token, "jeton public non posé à la création"
    assert relu.created_at is not None

    assert [i.id for i in repo.items_of(case.id)] == [item.id]
    assert repo.items_of(case.id)[0].declared_fault == "HS"
    assert [e.id for e in repo.events_of(case.id)] == [event.id]
    assert repo.events_of(case.id)[0].event_metadata is None
    assert repo.events_of(case.id)[0].new_values == '{"status": "OPEN"}'
    assert [c.id for c in repo.comments_of(case.id)] == [comment.id]
    assert repo.comments_of(case.id)[0].visibility == constants.VISIBILITY_INTERNAL
    assert [a.id for a in repo.attachments_of(case.id)] == [attachment.id]
    assert repo.attachments_of(case.id)[0].content == b"binaire"
    # ``size_bytes`` est dérivé du contenu réel, jamais déclaré par l'appelant.
    assert repo.attachments_of(case.id)[0].size_bytes == len(b"binaire")


def test_recherche_par_numero_et_par_jeton_public(db, repo, client):
    case = _case(repo, client)
    db.commit()
    assert repo.find_by_number(case.rma_number).id == case.id
    assert repo.find_by_public_token(case.public_token).id == case.id
    assert repo.find_by_number("RMA-2026-999999") is None
    assert repo.find_by_public_token("inexistant") is None


def test_les_jetons_publics_sont_distincts(db, repo, client):
    jetons = {_case(repo, client).public_token for _ in range(5)}
    db.commit()
    assert len(jetons) == 5


def test_numerotation_par_annee_dans_le_repository(db, repo, client):
    premier = _case(repo, client, year=2026)
    second = _case(repo, client, year=2026)
    autre_annee = _case(repo, client, year=2027)
    db.commit()
    assert premier.rma_number == "RMA-2026-000001"
    assert second.rma_number == "RMA-2026-000002"
    # Reset annuel (décision PO D5) : la nouvelle année repart à 000001.
    assert autre_annee.rma_number == "RMA-2027-000001"


# ---------------------------------------------------------------------------
# UNIQUE(rma_case_id, serial_normalized)
# ---------------------------------------------------------------------------
def test_doublon_de_serie_refuse_dans_un_meme_dossier(db, repo, client):
    case = _case(repo, client)
    repo.add_item(case, serial_normalized="AA0001")
    db.commit()
    with pytest.raises(IntegrityError):
        repo.add_item(case, serial_normalized="AA0001")
    db.rollback()


def test_meme_serie_autorisee_dans_deux_dossiers_differents(db, repo, client):
    premier = _case(repo, client)
    second = _case(repo, client)
    repo.add_item(premier, serial_normalized="AA0001")
    repo.add_item(second, serial_normalized="AA0001")
    db.commit()
    assert len(repo.items_of(premier.id)) == 1
    assert len(repo.items_of(second.id)) == 1


def test_plusieurs_produits_sans_serie_dans_un_meme_dossier(db, repo, client):
    # Un UNIQUE composite tolère plusieurs NULL (SQLite comme MariaDB) : c'est
    # ce qui permet d'enregistrer plusieurs pièces détachées non identifiées.
    case = _case(repo, client)
    repo.add_item(case, declared_fault="Pièce sans série n°1")
    repo.add_item(case, declared_fault="Pièce sans série n°2")
    db.commit()
    items = repo.items_of(case.id)
    assert len(items) == 2
    assert all(item.serial_normalized is None for item in items)


# ---------------------------------------------------------------------------
# Suppression LOGIQUE (décision PO D7)
# ---------------------------------------------------------------------------
def test_suppression_logique_d_un_commentaire(db, repo, client):
    case = _case(repo, client)
    comment = repo.add_comment(case, content="Erreur de saisie")
    db.commit()

    repo.soft_delete_comment(comment)
    db.commit()

    assert comment.deleted_at is not None
    assert repo.comments_of(case.id) == []
    assert [c.id for c in repo.comments_of(case.id, include_deleted=True)] == [comment.id]
    # La ligne est TOUJOURS en base : suppression logique, jamais physique.
    assert db.execute(select(RmaComment).where(RmaComment.id == comment.id)).scalar_one()


def test_suppression_logique_idempotente(db, repo, client):
    case = _case(repo, client)
    comment = repo.add_comment(case, content="x")
    db.commit()
    repo.soft_delete_comment(comment)
    premiere_date = comment.deleted_at
    repo.soft_delete_comment(comment)
    assert comment.deleted_at == premiere_date


def test_suppression_logique_d_une_piece_jointe(db, repo, client):
    case = _case(repo, client)
    attachment = repo.add_attachment(
        case, content=b"x", kind=constants.ATTACHMENT_KIND_DOCUMENT
    )
    db.commit()
    repo.soft_delete_attachment(attachment)
    db.commit()
    assert repo.attachments_of(case.id) == []
    assert len(repo.attachments_of(case.id, include_deleted=True)) == 1
    # Le binaire reste stocké (une pièce jointe SAV est une preuve).
    assert db.get(RmaAttachment, attachment.id).content == b"x"


# ---------------------------------------------------------------------------
# « Un AUTRE dossier actif retient-il cette série ? » (cadrage §3.6)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("statut", sorted(constants.ACTIVE_STATUSES))
def test_un_dossier_actif_retient_la_serie(db, repo, client, statut):
    case = _case(repo, client, status=statut)
    repo.add_item(case, serial_normalized="AA0001")
    db.commit()
    assert repo.has_other_active_case_for_serial("AA0001") is True


@pytest.mark.parametrize("statut", sorted(constants.TERMINAL_STATUSES))
def test_un_dossier_termine_ne_retient_plus_la_serie(db, repo, client, statut):
    case = _case(repo, client, status=statut)
    repo.add_item(case, serial_normalized="AA0001")
    db.commit()
    assert repo.has_other_active_case_for_serial("AA0001") is False


def test_un_dossier_ne_se_bloque_pas_lui_meme(db, repo, client):
    case = _case(repo, client, status=constants.STATUS_IN_REPAIR)
    repo.add_item(case, serial_normalized="AA0001")
    db.commit()
    assert repo.has_other_active_case_for_serial("AA0001", exclude_case_id=case.id) is False


def test_un_autre_dossier_actif_bloque_bien(db, repo, client):
    ancien = _case(repo, client, status=constants.STATUS_CLOSED)
    actif = _case(repo, client, status=constants.STATUS_UNDER_DIAGNOSIS)
    courant = _case(repo, client, status=constants.STATUS_OPEN)
    for case in (ancien, actif, courant):
        repo.add_item(case, serial_normalized="AA0001")
    db.commit()
    # Le dossier courant est exclu, le clôturé ne compte pas → reste ``actif``.
    assert repo.has_other_active_case_for_serial("AA0001", exclude_case_id=courant.id) is True
    # En retirant AUSSI le dossier actif, plus rien ne retient la série.
    assert repo.has_other_active_case_for_serial("AA0001", exclude_case_id=actif.id) is True
    assert repo.has_other_active_case_for_serial("ZZ9999") is False


def test_serie_vide_ne_bloque_jamais(db, repo, client):
    case = _case(repo, client)
    repo.add_item(case, declared_fault="sans série")
    db.commit()
    assert repo.has_other_active_case_for_serial("") is False
    assert repo.has_other_active_case_for_serial(None) is False


# ---------------------------------------------------------------------------
# Invariants de conception (introspection — peine de rejet en revue)
# ---------------------------------------------------------------------------
def test_le_journal_est_append_only():
    # Aucune méthode d'écriture autre que l'ajout ne doit exister pour les
    # événements : corriger un événement erroné, c'est en écrire un nouveau.
    noms = {nom for nom, _ in inspect.getmembers(RmaRepository, inspect.isfunction)}
    interdits = {n for n in noms if "event" in n and ("update" in n or "delete" in n)}
    assert not interdits, f"le journal ne doit connaître aucune mutation : {interdits}"
    assert "add_event" in noms


def test_le_numero_de_dossier_n_est_jamais_modifiable():
    # ``rma_number`` est produit par ``create_case`` et n'est ensuite qu'une
    # CLÉ DE LECTURE (``find_by_number``) : aucune méthode d'ÉCRITURE ne doit
    # l'accepter en paramètre, sous peine de rendre le numéro réattribuable.
    lecteurs = {"find_by_id", "find_by_number", "find_by_public_token"}
    for nom, fonction in inspect.getmembers(RmaRepository, inspect.isfunction):
        if nom.startswith("_") or nom in lecteurs or nom.endswith("_of"):
            continue
        parametres = set(inspect.signature(fonction).parameters)
        assert "rma_number" not in parametres, f"{nom} (écriture) accepte rma_number"


def test_aucun_commit_dans_le_repository():
    # Règle de transaction du projet : le commit appartient à l'appelant.
    source = _REPO_SOURCE.read_text(encoding="utf-8")
    assert ".commit()" not in source
    assert "db.commit" not in source


def test_les_references_api_rma_restent_confinees_au_contrat_mobile_s6():
    # Lot S1 : le socle était DORMANT (aucune couche ne le référençait). Lot S2 :
    # la couche APPLICATION (cas d'usage) l'active LÉGITIMEMENT. Lot S3a : la
    # couche WEB (routes ``app/web/routes/rma.py`` + templates ``app/templates/
    # rma/``) l'expose LÉGITIMEMENT. Lot S6 ouvre désormais DEUX points API :
    # les routes mobiles dédiées et la résolution du jeton RMA. Toute autre
    # référence API demeure une extension de surface non cadrée.
    racine = pathlib.Path(__file__).resolve().parents[1] / "app"
    autorises = {"api/routes/mobile/rma.py", "api/routes/mobile/dashboard.py"}
    fautifs: list[str] = []
    for dossier in ("api",):
        base = racine / dossier
        if not base.exists():
            continue
        for fichier in base.rglob("*"):
            if not fichier.is_file() or fichier.suffix not in {".py", ".html"}:
                continue
            contenu = fichier.read_text(encoding="utf-8", errors="ignore")
            relatif = fichier.relative_to(racine).as_posix()
            references_rma = (
                "domain.rma" in contenu or "RmaRepository" in contenu or "rma_cases" in contenu
            )
            if references_rma and relatif not in autorises:
                fautifs.append(relatif)
    assert not fautifs, (
        f"référence RMA hors des surfaces API autorisées par S6 : {fautifs}"
    )


def test_le_statut_produit_sav_et_le_flux_mobile_restent_intouches():
    # Décision PO D4 : on réutilise le statut produit existant, on n'en crée
    # aucun ; le module RMA ne doit pas s'être invité dans le batch mobile.
    import re

    from app.domain.constants import SAV_STATUS

    assert SAV_STATUS == "SAV"
    batch = (
        pathlib.Path(__file__).resolve().parents[1]
        / "app"
        / "application"
        / "mobile_batch"
        / "__init__.py"
    )
    source = batch.read_text(encoding="utf-8")
    # Motifs ANCRÉS (un simple « rma » matcherait « normalize_serial »/« format »).
    for motif in (r"\brma\b", r"\brma_\w+", r"\bRma\w+", r"domain\.rma"):
        assert not re.search(motif, source), f"mobile_batch référence le module RMA ({motif})"


# ---------------------------------------------------------------------------
# MariaDB réelle : ce que SQLite ne peut pas prouver
# ---------------------------------------------------------------------------
_PURGE_MARIADB = (
    # Ordre imposé par les FK : les dossiers (et, en cascade, leurs enfants)
    # AVANT le client, qui est protégé par ON DELETE RESTRICT.
    "DELETE FROM rma_cases WHERE client_name = 'Client SAV MariaDB'",
    "DELETE FROM clients WHERE nom = 'Client SAV MariaDB'",
    "DELETE FROM users WHERE username = 'rma_tech'",
    "DELETE FROM Serial_Number WHERE serial = 'RMASN0001'",
    "DELETE FROM document_counters WHERE counter_key LIKE 'rma_%'",
)


def _purge_mariadb(engine) -> None:
    """Purge NOS lignes de test dans une transaction courte et autonome.

    L'engine MariaDB est partagé par TOUTE la session de tests : on ne touche
    donc jamais à la base entière, seulement aux lignes que ce module crée. La
    transaction est ouverte et refermée immédiatement (``engine.begin()``), pour
    ne laisser aucun verrou derrière elle.
    """
    with engine.begin() as conn:
        for requete in _PURGE_MARIADB:
            conn.execute(text(requete))


@pytest.fixture()
def mariadb_context(mariadb_engine):
    """Session MariaDB + client / produit / utilisateur dédiés, purgés après coup.

    ⚠️ La purge finale ET la fermeture de session sont dans un ``finally`` : un
    test qui laisse une transaction en échec (cas nominal du test ON DELETE
    RESTRICT) rendrait sinon sa connexion au pool AVEC ses verrous, et le test
    suivant échouerait sur un « Lock wait timeout exceeded » sans rapport avec
    ce qu'il vérifie (constaté pendant l'écriture de ce lot).
    """
    from app.core.security import hash_password

    _purge_mariadb(mariadb_engine)
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    session = factory()
    try:
        client = Client(nom="Client SAV MariaDB")
        user = User(
            username="rma_tech", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
        )
        product = Product(serial="RMASN0001", produit="Luminaire", statut="Expédié")
        session.add_all([client, user, product])
        session.commit()

        yield SimpleNamespace(session=session, client=client, user=user, product=product)
    finally:
        session.rollback()
        session.close()
        _purge_mariadb(mariadb_engine)


def test_mariadb_piece_jointe_de_plus_de_64ko_stockee_et_relue_intacte(mariadb_context):
    # PIÈGE DOCUMENTÉ : ``LargeBinary`` seul = BLOB MariaDB 64 Ko, qui aurait
    # TRONQUÉ silencieusement ce contenu. La variante LONGBLOB est explicite.
    session = mariadb_context.session
    repo = RmaRepository(session)
    case = repo.create_case(
        year=2026,
        client_id=mariadb_context.client.id,
        client_name=mariadb_context.client.nom,
        status=constants.STATUS_OPEN,
    )
    contenu = bytes(range(256)) * 2048  # 512 Ko, bien au-delà des 64 Ko du BLOB
    assert len(contenu) > 64 * 1024
    attachment = repo.add_attachment(
        case,
        content=contenu,
        kind=constants.ATTACHMENT_KIND_PHOTO,
        content_type="image/jpeg",
        filename="grande-photo.jpg",
    )
    session.commit()
    session.expire_all()

    relu = session.get(RmaAttachment, attachment.id)
    assert len(relu.content) == len(contenu), "contenu tronqué (BLOB au lieu de LONGBLOB ?)"
    assert relu.content == contenu
    assert relu.size_bytes == len(contenu)


def test_mariadb_colonne_content_est_bien_un_longblob(mariadb_engine):
    with mariadb_engine.connect() as conn:
        type_colonne = conn.execute(
            text(
                "SELECT DATA_TYPE FROM information_schema.columns "
                "WHERE table_schema = DATABASE() AND table_name = 'rma_attachments' "
                "AND column_name = 'content'"
            )
        ).scalar()
    assert type_colonne == "longblob", f"attendu longblob, obtenu {type_colonne}"


def test_mariadb_suppression_du_dossier_emporte_ses_enfants(mariadb_context):
    # FK CASCADE réellement appliquées (SQLite ne les impose pas par défaut).
    session = mariadb_context.session
    repo = RmaRepository(session)
    case = repo.create_case(
        year=2026,
        client_id=mariadb_context.client.id,
        client_name=mariadb_context.client.nom,
        status=constants.STATUS_OPEN,
    )
    item = repo.add_item(case, serial_normalized="RMASN0001", product_id=mariadb_context.product.id)
    repo.add_event(case, event_type=constants.EVENT_CASE_CREATED, rma_item_id=item.id)
    repo.add_comment(case, content="interne")
    repo.add_attachment(case, content=b"x", kind=constants.ATTACHMENT_KIND_PHOTO, rma_item_id=item.id)
    session.commit()
    case_id = case.id

    session.execute(text("DELETE FROM rma_cases WHERE id = :cid"), {"cid": case_id})
    session.commit()

    for modele in (RmaItem, RmaEvent, RmaComment, RmaAttachment):
        restant = session.execute(
            select(modele).where(modele.rma_case_id == case_id)
        ).scalars().all()
        assert restant == [], f"{modele.__tablename__} n'a pas été purgée en cascade"


def test_mariadb_client_avec_dossier_sav_non_supprimable(mariadb_context, mariadb_engine):
    # ON DELETE RESTRICT : la traçabilité SAV prime sur le ménage du registre.
    session = mariadb_context.session
    repo = RmaRepository(session)
    repo.create_case(
        year=2026,
        client_id=mariadb_context.client.id,
        client_name=mariadb_context.client.nom,
        status=constants.STATUS_OPEN,
    )
    session.commit()

    # Suppression tentée depuis une connexion SÉPARÉE et éphémère : l'échec
    # attendu laisse une transaction avortée, qu'on ne veut surtout pas voir
    # traîner sur la session partagée du contexte.
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    autre = factory()
    try:
        with pytest.raises(IntegrityError):
            autre.execute(
                text("DELETE FROM clients WHERE id = :cid"), {"cid": mariadb_context.client.id}
            )
            autre.commit()
    finally:
        autre.rollback()
        autre.close()

    # Le client est bien toujours là.
    session.expire_all()
    assert session.get(Client, mariadb_context.client.id) is not None


def test_mariadb_suppression_du_produit_conserve_l_item(mariadb_context):
    # FK SET NULL : le dossier survit à la disparition de la fiche produit, et
    # la série recopiée le garde lisible.
    session = mariadb_context.session
    repo = RmaRepository(session)
    case = repo.create_case(
        year=2026,
        client_id=mariadb_context.client.id,
        client_name=mariadb_context.client.nom,
        status=constants.STATUS_OPEN,
    )
    item = repo.add_item(case, serial_normalized="RMASN0001", product_id=mariadb_context.product.id)
    session.commit()

    session.execute(
        text("DELETE FROM Serial_Number WHERE id = :pid"), {"pid": mariadb_context.product.id}
    )
    session.commit()
    session.expire_all()

    relu = session.get(RmaItem, item.id)
    assert relu is not None
    assert relu.product_id is None
    assert relu.serial_normalized == "RMASN0001"


def test_mariadb_doublon_de_serie_refuse_et_null_tolere(mariadb_context):
    session = mariadb_context.session
    repo = RmaRepository(session)
    case = repo.create_case(
        year=2026,
        client_id=mariadb_context.client.id,
        client_name=mariadb_context.client.nom,
        status=constants.STATUS_OPEN,
    )
    repo.add_item(case, serial_normalized="RMASN0001")
    repo.add_item(case, serial_normalized=None)
    repo.add_item(case, serial_normalized=None)
    session.commit()
    assert len(repo.items_of(case.id)) == 3

    with pytest.raises(IntegrityError):
        repo.add_item(case, serial_normalized="RMASN0001")
    session.rollback()
