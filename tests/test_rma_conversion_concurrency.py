"""Garde ANTI-DOUBLE-CONVERSION d'une demande SAV — concurrence RÉELLE (lot S8).

Reportée du lot S7. Le verrou ne se prouve que sur MariaDB : SQLite IGNORE
``SELECT … FOR UPDATE`` (SQLAlchemy ne l'émet pas pour ce dialecte), et un fake
synchrone ne peut pas produire deux transactions concurrentes.

Module DÉDIÉ (un seul conteneur, celui de ``mariadb_engine``) : le SQL de la
boîte aux lettres portail vit dans ``tests/test_portal_sav_intake_mariadb.py``,
qui démarre le SIEN sur la chaîne portail.
"""

from __future__ import annotations

import threading
from datetime import datetime

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

pytest_plugins = ["conftest_mariadb"]

SUBMITTED = datetime(2026, 7, 29, 10, 30, 0)  # secondes rondes : DATETIME MariaDB
# 1213 = ER_LOCK_DEADLOCK : InnoDB désigne une transaction VICTIME sous forte
# contention. Comportement NORMAL du moteur (pas un défaut du verrou) : compté
# comme un refus PROPRE, puisqu'aucun dossier n'est créé.
_DEADLOCK_MYSQL_CODE = 1213


@pytest.mark.concurrency
def test_deux_conversions_concurrentes_donnent_un_seul_dossier(mariadb_engine):
    """⚠️ 8 conversions simultanées de la MÊME demande ⇒ UN SEUL dossier.

    Le verrou de la ligne ``demandes_sav`` (``SavRepository.get_for_update``) est
    pris au DÉBUT de la transaction de conversion, avant le contrôle « déjà
    converti » : les tentatives se sérialisent, la première crée le dossier,
    toutes les autres lèvent ``DemandeAlreadyConvertedError`` — jamais un second
    dossier, jamais un 500.

    ⚠️ ``rma_cases.demande_sav_id`` n'est PAS UNIQUE en base (aucune migration de
    la chaîne principale n'est autorisée dans ce lot) : cet invariant est tenu par
    la garde APPLICATIVE, et c'est précisément ce que ce test vérifie.
    """
    from sqlalchemy.exc import OperationalError

    from app.application.rma import convert_demande_to_case
    from app.core.security import hash_password
    from app.domain.models import Client, RmaCase, SavRequest, User
    from app.domain.repositories.sav import SavRepository
    from app.domain.rma.errors import DemandeAlreadyConvertedError

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    setup = factory()
    try:
        # Millésime 2091 DÉDIÉ à ce test. ⚠️ Ne JAMAIS réutiliser 2097/2098/2099 :
        # ``tests/test_rma_numbering.py`` s'en sert et vérifie que ses compteurs
        # PARTENT DE 1. Le conteneur ``mariadb_engine`` étant partagé par toute la
        # session, un compteur laissé derrière soi fait échouer ce test-là — c'est
        # arrivé au premier run complet de ce lot (2098 : rangs 2..9 au lieu de
        # 1..8). D'où ce millésime isolé ET le nettoyage final ci-dessous.
        setup.execute(text("DELETE FROM rma_cases WHERE rma_number LIKE 'RMA-2091-%'"))
        setup.execute(text("DELETE FROM document_counters WHERE counter_key = 'rma_2091'"))
        setup.execute(text("DELETE FROM demandes_sav WHERE serial = 'MUZA-CONVCONC'"))
        setup.execute(text("DELETE FROM clients WHERE nom = 'Client double conversion'"))
        setup.execute(text("DELETE FROM users WHERE username = 'conv_conc'"))
        setup.commit()
        client_row = Client(nom="Client double conversion")
        user = User(
            username="conv_conc",
            password_hash=hash_password("Sup3r-Secret-Pwd!"),
            role="admin",
        )
        setup.add_all([client_row, user])
        setup.commit()
        demande = SavRepository(setup).create_from_portal(
            serial="MUZA-CONVCONC",
            nom="Jean Client",
            email="jean@example.test",
            telephone=None,
            probleme="Double conversion concurrente a empecher.",
            created_at=SUBMITTED,
        )
        setup.commit()
        demande_id, client_id, client_name, user_id = (
            demande.id,
            client_row.id,
            client_row.nom,
            user.id,
        )
    finally:
        setup.close()

    n_threads = 8
    barrier = threading.Barrier(n_threads)
    created: list[str] = []
    refused: list[int] = []
    unexpected: list[BaseException] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        session = factory()
        try:
            barrier.wait()
            case = convert_demande_to_case(
                session,
                session.get(User, user_id),
                demande_id,
                client_id=client_id,
                client_name=client_name,
                year=2091,
            )
            with lock:
                created.append(case.rma_number)
        except DemandeAlreadyConvertedError:
            with lock:
                refused.append(index)
        except OperationalError as exc:
            orig = getattr(exc, "orig", None)
            code = orig.args[0] if orig is not None and orig.args else None
            with lock:
                (refused if code == _DEADLOCK_MYSQL_CODE else unexpected).append(
                    index if code == _DEADLOCK_MYSQL_CODE else exc
                )
        except BaseException as exc:  # noqa: BLE001 — remonté pour l'assertion
            with lock:
                unexpected.append(exc)
        finally:
            session.close()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    verify = factory()
    try:
        assert not unexpected, f"Exceptions inattendues (garde defaillante ?) : {unexpected}"
        assert len(created) == 1, f"UN SEUL dossier attendu, obtenu : {created}"
        assert len(refused) == n_threads - 1
        total = verify.scalar(
            select(func.count())
            .select_from(RmaCase)
            .where(RmaCase.demande_sav_id == demande_id)
        )
        assert int(total or 0) == 1, "la base ne doit porter qu'UN dossier pour cette demande"
        row = verify.get(SavRequest, demande_id)
        assert row is not None and row.statut == "en_cours"

        # NETTOYAGE : le conteneur ``mariadb_engine`` est partagé par toute la
        # session de tests. On ne laisse ni dossier, ni compteur, ni demande
        # derrière soi — un test qui salit la base d'un autre est un test cassé.
        # Items et événements partent en CASCADE avec leur dossier (FK
        # ``ON DELETE CASCADE``) : aucun DELETE global sur ces tables, qui
        # emporterait les données des AUTRES tests.
        verify.execute(text("DELETE FROM rma_cases WHERE rma_number LIKE 'RMA-2091-%'"))
        verify.execute(text("DELETE FROM document_counters WHERE counter_key = 'rma_2091'"))
        verify.execute(text("DELETE FROM demandes_sav WHERE serial = 'MUZA-CONVCONC'"))
        verify.execute(text("DELETE FROM clients WHERE nom = 'Client double conversion'"))
        verify.execute(text("DELETE FROM users WHERE username = 'conv_conc'"))
        verify.commit()
    finally:
        verify.close()
