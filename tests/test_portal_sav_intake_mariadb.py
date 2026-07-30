"""Boîte aux lettres SAV portail — intégration MariaDB RÉELLE (lot S8).

Ce que les fakes ne peuvent pas prouver, et qui n'existe que sur une vraie base :

1. le SQL du repository (``SqlPortalSavRequestRepository``) : dépôt atomique
   demande + photos, quota compté en base, relève, marquage idempotent ;
2. le **LONGBLOB** : une photo de plus de 64 Ko traverse l'aller-retour intacte
   (un ``BLOB`` MariaDB plafonne à 64 Ko — piège déjà payé sur le PDF de
   procédure QC, migration 0020) ;
3. la **SÉRIALISATION** de deux relèves concurrentes (``SELECT … FOR UPDATE``) :
   une seule relève la demande, l'écriture principale n'a lieu qu'UNE fois.

L'anti-double-conversion sous concurrence réelle vit dans un module DÉDIÉ,
``tests/test_rma_conversion_concurrency.py`` : il porte sur la base PRINCIPALE
(fixture ``mariadb_engine``), donc sur un autre conteneur — un module, un
conteneur.

Auto-skip sans Docker (même convention que le reste de la suite).
"""

from __future__ import annotations

import os
import pathlib
import threading
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.domain.portal.entities import PortalSavRequestDraft, PortalSavRequestPhoto

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402

_ROOT = pathlib.Path(__file__).resolve().parent.parent
_ENV_KEYS = (
    "APSYS_PORTAL_DB_HOST",
    "APSYS_PORTAL_DB_PORT",
    "APSYS_PORTAL_DB_NAME",
    "APSYS_PORTAL_DB_USER",
    "APSYS_PORTAL_DB_PASS",
)

SERIAL = "MUZA-000189"
SUBMITTED = datetime(2026, 7, 29, 10, 30, 0)  # secondes rondes : DATETIME MariaDB
# 200 Ko : très au-delà des 64 Ko d'un BLOB, bien en-deçà du plafond de 8 Mo.
BIG_PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 800


@pytest.fixture(scope="module")
def portal_engine():
    """Conteneur MariaDB migré à head (chaîne portail) — partagé par le module."""
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    saved = {key: os.environ.get(key) for key in _ENV_KEYS}
    try:
        url = make_url(container.get_connection_url())
        os.environ.update(
            {
                "APSYS_PORTAL_DB_HOST": url.host or "127.0.0.1",
                "APSYS_PORTAL_DB_PORT": str(url.port or 3306),
                "APSYS_PORTAL_DB_NAME": url.database or "test",
                "APSYS_PORTAL_DB_USER": url.username or "test",
                "APSYS_PORTAL_DB_PASS": url.password or "test",
            }
        )
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic" / "portal"))
        command.upgrade(cfg, "head")

        engine = create_engine(get_settings().portal_database_url, pool_pre_ping=True)
        yield engine
        engine.dispose()
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        get_settings.cache_clear()  # ne pas polluer la config des autres tests
        container.stop()


@pytest.fixture()
def box(portal_engine):
    """Repository SAV neuf sur tables VIDES (+ une entreprise et un compte)."""
    from app.domain.portal_repositories.portal_accounts import SqlPortalAccountRepository
    from app.domain.portal_repositories.portal_organizations import (
        SqlPortalOrganizationRepository,
    )
    from app.domain.portal_repositories.portal_sav_requests import (
        SqlPortalSavRequestRepository,
    )

    with portal_engine.begin() as conn:
        # Ordre inverse des FK : enfants avant parents.
        for table in (
            "portal_sav_request_photos",
            "portal_sav_requests",
            "portal_audit_logs",
            "portal_sessions",
            "portal_asset_access",
            "portal_organization_clients",
            "portal_accounts",
            "portal_organizations",
        ):
            conn.execute(text(f"DELETE FROM {table}"))  # noqa: S608 — nom constant
    organization = SqlPortalOrganizationRepository(portal_engine).create(
        public_key="11111111-1111-4111-8111-111111111111",
        display_name="USAP",
        created_by_user_id=None,
    )
    account = SqlPortalAccountRepository(portal_engine).create(
        organization_id=organization.id,
        username_normalized="usap",
        password_hash="h:secret",
        force_password_change=False,
    )
    repository = SqlPortalSavRequestRepository(portal_engine)
    repository.test_organization_id = organization.id  # type: ignore[attr-defined]
    repository.test_account_id = account.id  # type: ignore[attr-defined]
    return repository


def draft(box, *, photos=(), submitted=SUBMITTED, serial=SERIAL, key=None):
    return PortalSavRequestDraft(
        public_key=key or "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        organization_id=box.test_organization_id,
        account_id=box.test_account_id,
        portal_asset_id="bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
        normalized_serial=serial,
        contact_name="Jean Client",
        contact_email="jean@example.test",
        contact_phone="+33 6 01 02 03 04",
        problem_description="Le driver ne s'allume plus depuis la mise en service.",
        submitted_at=submitted,
        photos=tuple(
            PortalSavRequestPhoto(
                id=0,
                request_id=0,
                content=content,
                content_type="image/png",
                size_bytes=len(content),
                original_filename=f"photo-{index}.png",
            )
            for index, content in enumerate(photos)
        ),
    )


# ---------------------------------------------------------------------------
# SQL du repository
# ---------------------------------------------------------------------------


def test_depot_ecrit_la_demande_et_ses_photos_en_un_bloc(box):
    request = box.deposit(draft(box, photos=(BIG_PNG,)))
    assert request.id > 0
    assert request.collect_state == "pending"
    assert request.photo_count == 1

    photos = box.photos_of(request.id, with_content=True)
    assert len(photos) == 1
    # ⚠️ LONGBLOB : 200 Ko rendus À L'OCTET (un BLOB aurait tronqué à 64 Ko).
    assert photos[0].content == BIG_PNG
    assert photos[0].size_bytes == len(BIG_PNG)
    assert len(BIG_PNG) > 64 * 1024, "le test perdrait son sens sous 64 Ko"


def test_quota_compte_en_base_sur_une_fenetre_glissante(box):
    box.deposit(draft(box, submitted=SUBMITTED, key="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"))
    box.deposit(
        draft(
            box,
            submitted=SUBMITTED - timedelta(days=2),
            key="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2",
        )
    )
    # Seule la demande RÉCENTE entre dans la fenêtre de 24 h.
    assert box.count_submitted_since(
        box.test_account_id, since=SUBMITTED - timedelta(days=1)
    ) == 1
    assert box.count_submitted_since(
        box.test_account_id, since=SUBMITTED - timedelta(days=3)
    ) == 2
    assert box.count_submitted_since(999_999, since=SUBMITTED - timedelta(days=3)) == 0


def test_public_key_est_unique(box):
    from sqlalchemy.exc import IntegrityError

    box.deposit(draft(box))
    with pytest.raises(IntegrityError):
        box.deposit(draft(box))  # même public_key


def test_releve_marque_collected_et_devient_no_op(box):
    request = box.deposit(draft(box))
    calls: list[int] = []

    collected = box.collect_one(
        request.id, persist_to_intranet=lambda row: calls.append(row.id) or 4242
    )
    assert collected is not None
    assert collected.collect_state == "collected"
    assert collected.collected_demande_id == 4242
    assert calls == [request.id]

    # Second passage : rien à faire, et l'écriture principale N'EST PAS rejouée.
    assert box.collect_one(request.id, persist_to_intranet=lambda row: 9999) is None
    assert calls == [request.id]
    assert box.get_by_demande_id(4242).id == request.id


def test_echec_de_l_ecriture_principale_annule_le_marquage(box):
    request = box.deposit(draft(box))

    def exploding(_row):
        raise RuntimeError("base principale indisponible")

    with pytest.raises(RuntimeError):
        box.collect_one(request.id, persist_to_intranet=exploding)

    # La transaction PORTAIL a été annulée : la demande est toujours à relever.
    assert [row.id for row in box.claim_next_pending(limit=10)] == [request.id]


def test_claim_next_pending_ordonne_et_borne(box):
    ids = [
        box.deposit(
            draft(
                box,
                serial=f"MUZA-{index:06d}",
                submitted=SUBMITTED + timedelta(minutes=index),
                key=f"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaa{index:02d}",
            )
        ).id
        for index in range(3)
    ]
    assert [row.id for row in box.claim_next_pending(limit=10)] == ids
    assert [row.id for row in box.claim_next_pending(limit=2)] == ids[:2]


def test_marquage_de_photo_transferee_idempotent(box):
    request = box.deposit(draft(box, photos=(BIG_PNG,)))
    photo = box.photos_of(request.id, with_content=False)[0]

    assert box.mark_photo_transferred(photo.id, at=SUBMITTED) is True
    assert box.mark_photo_transferred(photo.id, at=SUBMITTED) is False
    assert box.photos_of(request.id, with_content=False, pending_transfer_only=True) == []
    assert len(box.photos_of(request.id, with_content=False)) == 1


def test_photo_counts_par_demande(box):
    first = box.deposit(draft(box, photos=(BIG_PNG, BIG_PNG)))
    second = box.deposit(
        draft(box, serial="MUZA-000190", key="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaab2")
    )
    box.collect_one(first.id, persist_to_intranet=lambda row: 11)
    box.collect_one(second.id, persist_to_intranet=lambda row: 22)

    assert box.photo_counts_by_demande_ids([11, 22, 33]) == {11: 2, 22: 0}
    assert box.photo_counts_by_demande_ids([]) == {}


# ---------------------------------------------------------------------------
# Concurrence RÉELLE — le verrou ne se prouve que là
# ---------------------------------------------------------------------------


@pytest.mark.concurrency
def test_deux_releves_concurrentes_ne_relevent_qu_une_fois(box):
    """⚠️ Deux relèves simultanées de la MÊME demande : une seule aboutit.

    Le verrou de ligne (``SELECT … FOR UPDATE``) est tenu pendant l'écriture
    principale : le perdant, une fois le verrou libéré, voit ``collected`` et
    renonce. L'écriture principale n'est donc appelée QU'UNE fois — c'est ce qui
    garantit qu'aucune demande n'est recopiée deux fois dans ``demandes_sav``.
    """
    request = box.deposit(draft(box))

    n_threads = 6
    barrier = threading.Barrier(n_threads)
    persisted: list[int] = []
    collected: list[int] = []
    skipped: list[int] = []
    unexpected: list[BaseException] = []
    lock = threading.Lock()

    def persist(row) -> int:
        with lock:
            persisted.append(row.id)
        return 7777

    def worker(index: int) -> None:
        try:
            barrier.wait()
            result = box.collect_one(request.id, persist_to_intranet=persist)
            with lock:
                (collected if result is not None else skipped).append(index)
        except BaseException as exc:  # noqa: BLE001 — remonté pour l'assertion
            with lock:
                unexpected.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not unexpected, f"Exceptions inattendues (verrou défaillant ?) : {unexpected}"
    assert len(collected) == 1, f"Une SEULE relève attendue, obtenu : {collected}"
    assert len(skipped) == n_threads - 1
    assert persisted == [request.id], (
        f"l'écriture principale doit être appelée UNE fois, appels : {persisted}"
    )
    with box._engine.connect() as conn:  # noqa: SLF001 — vérification d'état final
        state, demande_id = conn.execute(
            text(
                "SELECT collect_state, collected_demande_id FROM portal_sav_requests "
                "WHERE id = :id"
            ),
            {"id": request.id},
        ).one()
    assert (state, demande_id) == ("collected", 7777)
