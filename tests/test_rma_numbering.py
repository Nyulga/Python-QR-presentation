"""Numérotation des dossiers SAV : reset annuel, démarrage à froid, concurrence.

Prouve les invariants de ``DocumentCounterRepository.reserve_next_rma_number`` :

1. **Reset annuel** (SQLite) : une file de numérotation PAR ANNÉE (clé
   ``rma_2026``, ``rma_2027``…), l'année étant INJECTÉE — le premier dossier de
   chaque année est ``RMA-AAAA-000001``, décision PO D5.
2. **Démarrage à froid** : la ligne compteur absente est semée au plus grand
   numéro DÉJÀ présent en base + 1 (scénario de restauration : la table des
   compteurs peut être perdue, les dossiers non).
3. **Aucune régression sur les compteurs BL / FAB / BDL** : le registre
   ``_DOCUMENT_TYPES`` et le format ``PREFIXE000001`` sont inchangés.
4. **Concurrence RÉELLE** (MariaDB testcontainers, 15 threads) : le verrou
   ``SELECT ... FOR UPDATE`` garantit unicité et suite contiguë. ``with_for_update``
   étant un no-op sur SQLite, ce test DOIT tourner sur MariaDB (auto-skip sinon).
"""

from __future__ import annotations

import threading
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.domain.models import Base, Client, DocumentCounter, RmaCase
from app.domain.repositories.document_counter import DocumentCounterRepository
from app.domain.rma import constants
from app.domain.rma.errors import InvalidRmaNumberError

pytest_plugins = ["conftest_mariadb"]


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


def _seed_case(db, number: str, client_id: int) -> RmaCase:
    """Insère un dossier avec un numéro IMPOSÉ (sans passer par le compteur)."""
    case = RmaCase(
        rma_number=number,
        client_id=client_id,
        client_name="Client",
        status=constants.STATUS_OPEN,
        priority=constants.DEFAULT_PRIORITY,
        origin=constants.DEFAULT_ORIGIN,
    )
    db.add(case)
    db.flush()
    return case


@pytest.fixture()
def client_id(db) -> int:
    client = Client(nom="Client")
    db.add(client)
    db.flush()
    return client.id


# ---------------------------------------------------------------------------
# 1) Reset annuel — l'année est INJECTÉE, jamais lue à l'horloge
# ---------------------------------------------------------------------------
def test_premier_numero_d_une_annee_vierge(db):
    assert DocumentCounterRepository(db).reserve_next_rma_number(2026) == "RMA-2026-000001"


def test_suite_monotone_dans_une_meme_annee(db):
    repo = DocumentCounterRepository(db)
    numeros = [repo.reserve_next_rma_number(2026) for _ in range(5)]
    assert numeros == [f"RMA-2026-{n:06d}" for n in range(1, 6)]


def test_chaque_annee_repart_a_un(db):
    # Cœur de la décision PO D5 : passer à l'année suivante NE remet PAS un
    # compteur à zéro, il en ouvre un autre — donc aucune collision possible
    # entre deux millésimes, même si des dossiers 2026 s'ouvrent encore en 2027.
    repo = DocumentCounterRepository(db)
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000001"
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000002"
    assert repo.reserve_next_rma_number(2027) == "RMA-2027-000001"
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000003"
    assert repo.reserve_next_rma_number(2027) == "RMA-2027-000002"
    assert repo.reserve_next_rma_number(2028) == "RMA-2028-000001"


def test_une_ligne_de_compteur_par_annee(db):
    repo = DocumentCounterRepository(db)
    repo.reserve_next_rma_number(2026)
    repo.reserve_next_rma_number(2026)
    repo.reserve_next_rma_number(2027)
    db.commit()
    compteurs = dict(
        db.execute(
            select(DocumentCounter.counter_key, DocumentCounter.next_value).where(
                DocumentCounter.counter_key.like("rma_%")
            )
        ).all()
    )
    assert compteurs == {"rma_2026": 3, "rma_2027": 2}


def test_annee_invalide_refusee_avant_toute_ecriture(db):
    repo = DocumentCounterRepository(db)
    with pytest.raises(InvalidRmaNumberError):
        repo.reserve_next_rma_number(26)
    db.commit()
    assert db.execute(select(DocumentCounter)).scalars().all() == []


# ---------------------------------------------------------------------------
# 2) Démarrage à froid : seed au MAX existant + 1
# ---------------------------------------------------------------------------
def test_demarrage_a_froid_reprend_apres_le_plus_grand_numero_existant(db, client_id):
    # Scénario de restauration : les dossiers sont là, la ligne compteur non.
    _seed_case(db, "RMA-2026-000003", client_id)
    _seed_case(db, "RMA-2026-000007", client_id)
    db.commit()
    # 7 (max) + 1 = 8, PAS 3 (un COUNT+1 aurait redistribué un numéro).
    assert DocumentCounterRepository(db).reserve_next_rma_number(2026) == "RMA-2026-000008"


def test_demarrage_a_froid_ignore_les_autres_annees(db, client_id):
    _seed_case(db, "RMA-2025-000042", client_id)
    _seed_case(db, "RMA-2027-000099", client_id)
    db.commit()
    assert DocumentCounterRepository(db).reserve_next_rma_number(2026) == "RMA-2026-000001"


def test_demarrage_a_froid_ignore_les_numeros_corrompus(db, client_id):
    # Une ligne aberrante ne doit pas empêcher l'ouverture d'un dossier.
    _seed_case(db, "RMA-2026-000005", client_id)
    _seed_case(db, "PAS-UN-NUMERO", client_id)
    db.commit()
    assert DocumentCounterRepository(db).reserve_next_rma_number(2026) == "RMA-2026-000006"


def test_demarrage_a_froid_au_dela_du_padding(db, client_id):
    _seed_case(db, "RMA-2026-1000000", client_id)
    db.commit()
    assert DocumentCounterRepository(db).reserve_next_rma_number(2026) == "RMA-2026-1000001"


def test_un_numero_supprime_n_est_jamais_repris(db, client_id):
    repo = DocumentCounterRepository(db)
    premier = repo.reserve_next_rma_number(2026)
    case = _seed_case(db, repo.reserve_next_rma_number(2026), client_id)
    db.commit()
    assert (premier, case.rma_number) == ("RMA-2026-000001", "RMA-2026-000002")

    db.delete(case)
    db.commit()
    # Le compteur ne redescend jamais : un trou est acceptable, une
    # réutilisation ne l'est pas.
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000003"


# ---------------------------------------------------------------------------
# 3) Non-régression des compteurs existants (BL / FAB / BDL)
# ---------------------------------------------------------------------------
def test_le_registre_des_documents_existants_est_inchange():
    from app.domain.repositories.document_counter import _DOCUMENT_TYPES

    assert set(_DOCUMENT_TYPES) == {"delivery_note", "manufacturing_sheet", "bundle"}


def test_le_format_des_numeros_existants_est_inchange(db):
    repo = DocumentCounterRepository(db)
    assert repo.reserve_next_serial("delivery_note") == "BL000001"
    assert repo.reserve_next_serial("manufacturing_sheet") == "FAB000001"
    assert repo.reserve_next_serial("bundle") == "BDL000001"


def test_compteurs_rma_et_documents_sont_independants(db):
    repo = DocumentCounterRepository(db)
    assert repo.reserve_next_serial("delivery_note") == "BL000001"
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000001"
    assert repo.reserve_next_serial("delivery_note") == "BL000002"
    assert repo.reserve_next_rma_number(2026) == "RMA-2026-000002"


# ---------------------------------------------------------------------------
# 4) Concurrence RÉELLE sur MariaDB (le verrou ne se prouve que là)
# ---------------------------------------------------------------------------
@pytest.mark.concurrency
def test_mariadb_reservations_concurrentes_uniques_et_contigues(mariadb_engine):
    """15 réservations simultanées sur la même année : aucun doublon, suite contiguë.

    Chaque thread ouvre un VRAI dossier (le numéro est persisté), ce qui teste le
    chemin chaud complet : verrou du compteur + insertion, dans une seule
    transaction, exactement comme le fera le cas d'usage de création en S2.
    """
    from app.core.security import hash_password
    from app.domain.models import User

    annee = 2099  # millésime dédié au test : aucune interférence avec le reste
    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)

    setup = factory()
    try:
        setup.execute(text("DELETE FROM rma_cases WHERE rma_number LIKE 'RMA-2099-%'"))
        setup.execute(text("DELETE FROM document_counters WHERE counter_key = 'rma_2099'"))
        setup.execute(text("DELETE FROM clients WHERE nom = 'Client concurrence RMA'"))
        setup.execute(text("DELETE FROM users WHERE username = 'rma_conc'"))
        client = Client(nom="Client concurrence RMA")
        user = User(
            username="rma_conc", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
        )
        setup.add_all([client, user])
        setup.commit()
        contexte = SimpleNamespace(client_id=client.id, user_id=user.id, username=user.username)

        # Matérialise la ligne compteur AVANT la rafale : la rafale teste donc
        # le FOR UPDATE sur une ligne EXISTANTE (le vrai chemin chaud), pas la
        # course à la création initiale.
        premier = DocumentCounterRepository(setup).reserve_next_rma_number(annee)
        _persist_case(setup, premier, contexte)
        setup.commit()
        assert premier == "RMA-2099-000001"
    finally:
        setup.close()

    n_threads = 15
    barriere = threading.Barrier(n_threads)
    numeros: list[str] = []
    inattendues: list[BaseException] = []
    verrou = threading.Lock()

    def worker() -> None:
        session = factory()
        try:
            barriere.wait()
            numero = DocumentCounterRepository(session).reserve_next_rma_number(annee)
            _persist_case(session, numero, contexte)
            session.commit()
            with verrou:
                numeros.append(numero)
        except BaseException as exc:  # noqa: BLE001 — remonté pour l'assertion
            session.rollback()
            with verrou:
                inattendues.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=worker) for _ in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    verif = factory()
    try:
        assert not inattendues, f"Exceptions inattendues (verrou défaillant ?) : {inattendues}"
        assert len(numeros) == n_threads
        assert len(set(numeros)) == n_threads, f"Doublons détectés : {sorted(numeros)}"

        # Suite strictement contiguë 000002..000016 (000001 = dossier d'amorçage).
        rangs = sorted(int(n.rsplit("-", 1)[1]) for n in numeros)
        assert rangs == list(range(2, n_threads + 2)), f"Suite non contiguë : {rangs}"
        # Tous les numéros portent bien le millésime demandé.
        assert all(n.startswith("RMA-2099-") for n in numeros)

        # Le compteur pointe après le dernier numéro attribué.
        compteur = verif.execute(
            select(DocumentCounter).where(DocumentCounter.counter_key == "rma_2099")
        ).scalar_one()
        assert int(compteur.next_value) == n_threads + 2

        # Et les 16 dossiers sont bien TOUS en base (aucune écriture perdue).
        persistes = verif.execute(
            select(RmaCase.rma_number).where(RmaCase.rma_number.like("RMA-2099-%"))
        ).scalars().all()
        assert len(persistes) == n_threads + 1
        assert len(set(persistes)) == n_threads + 1
    finally:
        verif.execute(text("DELETE FROM rma_cases WHERE rma_number LIKE 'RMA-2099-%'"))
        verif.execute(text("DELETE FROM document_counters WHERE counter_key = 'rma_2099'"))
        verif.execute(text("DELETE FROM clients WHERE nom = 'Client concurrence RMA'"))
        verif.execute(text("DELETE FROM users WHERE username = 'rma_conc'"))
        verif.commit()
        verif.close()


def _persist_case(session, numero: str, contexte) -> RmaCase:
    case = RmaCase(
        rma_number=numero,
        client_id=contexte.client_id,
        client_name="Client concurrence RMA",
        status=constants.STATUS_OPEN,
        priority=constants.DEFAULT_PRIORITY,
        origin=constants.DEFAULT_ORIGIN,
        created_by_user_id=contexte.user_id,
        created_by_username=contexte.username,
    )
    session.add(case)
    session.flush()
    return case


@pytest.mark.concurrency
def test_mariadb_deux_annees_concurrentes_ne_se_bloquent_pas(mariadb_engine):
    """Deux millésimes en parallèle : files INDÉPENDANTES, chacune part à 000001.

    Complément direct du reset annuel : la nuit du 31 décembre, deux créations
    simultanées peuvent viser deux années différentes — elles verrouillent alors
    DEUX lignes compteur distinctes, sans se sérialiser l'une l'autre.

    C'est AUSSI le seul test qui exerce le DÉMARRAGE À FROID sous rafale : ici
    aucune ligne compteur ne préexiste (contrairement au test précédent, qui
    amorce volontairement le chemin chaud). C'est le scénario du 1er janvier.

    ⚠️ Engine DÉDIÉ (et non la fixture partagée) : pendant l'amorçage à froid,
    chaque thread emprunte BRIÈVEMENT une seconde connexion (la transaction
    autonome de ``_bootstrap_counter_row``). Le pool par défaut — 5 + 10 —
    serait saturé par 16 threads × 2 connexions, ce qui ferait échouer le test
    sur une limite de POOL sans rien dire du verrouillage. On dimensionne donc
    le pool pour le pire cas afin de ne mesurer que ce qu'on veut mesurer.
    """
    annees = (2097, 2098)
    n_par_annee = 8
    engine = create_engine(
        mariadb_engine.url,
        pool_size=n_par_annee * len(annees) * 2 + 4,
        max_overflow=10,
        pool_pre_ping=True,
    )
    try:
        _deux_annees_concurrentes(engine, annees, n_par_annee)
    finally:
        engine.dispose()


def _deux_annees_concurrentes(engine, annees, n_par_annee) -> None:
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    nettoyage = factory()
    try:
        nettoyage.execute(
            text("DELETE FROM document_counters WHERE counter_key IN ('rma_2097', 'rma_2098')")
        )
        nettoyage.commit()
    finally:
        nettoyage.close()

    barriere = threading.Barrier(n_par_annee * len(annees))
    resultats: list[str] = []
    inattendues: list[BaseException] = []
    verrou = threading.Lock()

    def worker(annee: int) -> None:
        session = factory()
        try:
            barriere.wait()
            numero = DocumentCounterRepository(session).reserve_next_rma_number(annee)
            session.commit()
            with verrou:
                resultats.append(numero)
        except BaseException as exc:  # noqa: BLE001
            session.rollback()
            with verrou:
                inattendues.append(exc)
        finally:
            session.close()

    threads = [
        threading.Thread(target=worker, args=(annee,))
        for annee in annees
        for _ in range(n_par_annee)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    verif = factory()
    try:
        assert not inattendues, f"Exceptions inattendues : {inattendues}"
        for annee in annees:
            de_l_annee = sorted(n for n in resultats if n.startswith(f"RMA-{annee}-"))
            assert len(de_l_annee) == n_par_annee
            assert len(set(de_l_annee)) == n_par_annee, f"Doublons {annee} : {de_l_annee}"
            rangs = sorted(int(n.rsplit("-", 1)[1]) for n in de_l_annee)
            # Chaque année part bien de 1, indépendamment de l'autre.
            assert rangs == list(range(1, n_par_annee + 1)), f"{annee} : {rangs}"
    finally:
        verif.execute(
            text("DELETE FROM document_counters WHERE counter_key IN ('rma_2097', 'rma_2098')")
        )
        verif.commit()
        verif.close()
