"""Durcissement C1 — compteurs de documents metier (numeros BL / FAB / BDL).

Prouve les invariants du service ``DocumentCounterRepository`` et de la
migration 0022 :

1. **Pas de reutilisation apres suppression** (SQLite, 3 types) : supprimer le
   dernier document puis en recreer un ne reprend JAMAIS le numero supprime —
   contrairement a l'ancien ``COUNT(*)+1``.
2. **Concurrence reelle** (MariaDB testcontainers, 3 types) : 15 creations
   simultanees sur la meme file — le verrou ``SELECT ... FOR UPDATE`` garantit
   unicite totale, suite contigue, zero exception. ``with_for_update`` etant un
   no-op sur SQLite, ce test DOIT tourner sur MariaDB (auto-skip sinon).
3. **Migration 0022** (MariaDB) : seed au ``MAX+1`` sur base peuplee, downgrade,
   puis re-upgrade (scenario de restauration).
"""

from __future__ import annotations

import pathlib
import threading
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, make_url, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.domain.models import Base, Bundle, DeliveryNote, DocumentCounter, ManufacturingSheet
from app.domain.repositories import (
    BundleRepository,
    DeliveryNoteRepository,
    DocumentCounterRepository,
    ManufacturingSheetRepository,
)

_ROOT = pathlib.Path(__file__).resolve().parent.parent

# Fournit la fixture ``mariadb_engine`` (conteneur MariaDB session-scoped) utilisee
# par le test de concurrence. Auto-skip integre si Docker est absent.
pytest_plugins = ["conftest_mariadb"]

MySqlContainer = pytest.importorskip(
    "testcontainers.mysql", reason="testcontainers[mysql] absent — pip install .[dev]"
).MySqlContainer
from conftest_mariadb import start_mariadb_container  # noqa: E402


# --------------------------------------------------------------------------
# Fabriques de documents (un seul document, par type) — reutilisees par
# plusieurs tests. Chacune renvoie l'objet cree (avec ``.serial``).
# --------------------------------------------------------------------------
def _create_delivery_note(db, user, index: int) -> DeliveryNote:
    return DeliveryNoteRepository(db).create_from_entries(
        fields=[{"id": 1, "label": "Transporteur"}],
        entries=[{"serial": f"SN{index:04d}", "values": {"1": "DHL"}}],
        user=user,
        order_number=f"CMD-{index}",
    )


def _create_manufacturing_sheet(db, user, index: int) -> ManufacturingSheet:
    return ManufacturingSheetRepository(db).create_from_entries(
        fields=[{"id": 1, "label": "Poste"}],
        entries=[{"serial": f"SN{index:04d}", "values": {"1": "P1"}}],
        user=user,
    )


def _create_bundle(db, user, index: int) -> Bundle:
    return BundleRepository(db).create_bundle([f"SN{index:04d}"], f"Lot {index}", user)


# counter_key → (fabrique, prefixe, repo de suppression). ``delete`` prend le
# serial et retire le document.
_TYPES = {
    "delivery_note": (
        _create_delivery_note,
        "BL",
        lambda db, serial: DeliveryNoteRepository(db).delete(serial),
    ),
    "manufacturing_sheet": (
        _create_manufacturing_sheet,
        "FAB",
        lambda db, serial: ManufacturingSheetRepository(db).delete(serial),
    ),
    "bundle": (
        _create_bundle,
        "BDL",
        lambda db, serial: BundleRepository(db).delete_bundle(serial),
    ),
}


@pytest.fixture()
def sqlite_factory():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


def _seed_user(factory):
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(
            username="c1_user", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
        )
        db.add(user)
        db.commit()
        return SimpleNamespace(id=user.id, username=user.username)
    finally:
        db.close()


# --------------------------------------------------------------------------
# 1) Pas de reutilisation apres suppression du dernier document (SQLite).
# --------------------------------------------------------------------------
@pytest.mark.parametrize("counter_key", list(_TYPES))
def test_serial_not_reused_after_deleting_last(sqlite_factory, counter_key):
    create, prefix, delete = _TYPES[counter_key]
    user = _seed_user(sqlite_factory)
    db = sqlite_factory()
    try:
        first = create(db, user, 1)
        db.commit()
        second = create(db, user, 2)
        db.commit()
        assert first.serial == f"{prefix}000001"
        assert second.serial == f"{prefix}000002"

        # On supprime le DERNIER document cree (celui qui porte le plus grand
        # numero) : l'ancien COUNT(*)+1 aurait alors readistribue 000002.
        assert delete(db, second.serial) is not None
        db.commit()

        third = create(db, user, 3)
        db.commit()
        # Le numero supprime N'EST PAS repris : le compteur ne redescend jamais.
        assert third.serial == f"{prefix}000003"
    finally:
        db.close()


# --------------------------------------------------------------------------
# 2) Concurrence reelle sur MariaDB : verrou FOR UPDATE = unicite + monotonie.
# --------------------------------------------------------------------------
@pytest.mark.concurrency
@pytest.mark.parametrize("counter_key", list(_TYPES))
def test_concurrent_reservations_are_unique_and_monotonic(mariadb_engine, counter_key):
    create, prefix, _ = _TYPES[counter_key]

    # Purge des 3 tables + du compteur pour repartir d'un etat connu (l'engine
    # est partage a l'echelle de la session de tests).
    from app.core.security import hash_password
    from app.domain.models import User

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    setup = factory()
    try:
        setup.query(DeliveryNote).delete()
        setup.query(ManufacturingSheet).delete()
        setup.query(Bundle).delete()
        setup.query(DocumentCounter).delete()
        setup.query(User).filter(User.username == "c1_conc").delete()
        user_row = User(
            username="c1_conc", password_hash=hash_password("Sup3r-Secret-Pwd!"), role="admin"
        )
        setup.add(user_row)
        setup.commit()
        user = SimpleNamespace(id=user_row.id, username=user_row.username)

        # Materialise la ligne compteur AVANT la rafale (en production la
        # migration 0022 la seme ; ici on cree un premier document). La rafale
        # teste donc le vrai chemin chaud : FOR UPDATE sur une ligne existante.
        first = create(setup, user, 0)
        setup.commit()
        assert first.serial == f"{prefix}000001"
    finally:
        setup.close()

    n_threads = 15
    barrier = threading.Barrier(n_threads)
    serials: list[str] = []
    unexpected: list[BaseException] = []
    lock = threading.Lock()

    def worker(index: int) -> None:
        db = factory()
        try:
            barrier.wait()
            document = create(db, user, index)
            db.commit()
            with lock:
                serials.append(document.serial)
        except BaseException as exc:  # noqa: BLE001 - remonte pour l'assertion
            db.rollback()
            with lock:
                unexpected.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=worker, args=(i + 1,)) for i in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not unexpected, f"Exceptions inattendues (verrou defaillant ?) : {unexpected}"
    # Unicite totale : aucun doublon malgre 15 reservations simultanees.
    assert len(serials) == n_threads
    assert len(set(serials)) == n_threads, f"Doublons detectes : {sorted(serials)}"
    # Suite strictement contigue 000002..000016 (000001 = document d'amorcage).
    numbers = sorted(int(s[len(prefix):]) for s in serials)
    assert numbers == list(range(2, n_threads + 2)), f"Suite non contigue : {numbers}"

    # Le compteur en base pointe bien apres le dernier numero attribue.
    check = factory()
    try:
        counter = check.execute(
            select(DocumentCounter).where(DocumentCounter.counter_key == counter_key)
        ).scalar_one()
        assert int(counter.next_value) == n_threads + 2
    finally:
        check.close()


# --------------------------------------------------------------------------
# 3) Migration 0022 : seed au MAX+1 sur base peuplee, downgrade, re-upgrade.
# --------------------------------------------------------------------------
@pytest.mark.integration
def test_migration_0022_seeds_from_max_and_is_reversible(monkeypatch):
    try:
        container = start_mariadb_container()
    except Exception as exc:  # noqa: BLE001 — Docker indisponible (auto-skip)
        pytest.skip(f"Docker/MariaDB indisponible : {exc}")

    try:
        url = make_url(container.get_connection_url())
        monkeypatch.setenv("APSYS_DB_HOST", url.host or "127.0.0.1")
        monkeypatch.setenv("APSYS_DB_PORT", str(url.port or 3306))
        monkeypatch.setenv("APSYS_DB_NAME", url.database or "test")
        monkeypatch.setenv("APSYS_DB_USER", url.username or "test")
        monkeypatch.setenv("APSYS_DB_PASS", url.password or "test")
        monkeypatch.setenv("APSYS_SECRET_KEY", "counters-migration-secret-key-0123456789")
        get_settings.cache_clear()

        from alembic import command
        from alembic.config import Config

        cfg = Config(str(_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(_ROOT / "alembic"))

        engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        try:
            # 1) Migre JUSTE AVANT 0022 : les tables documents existent, pas encore
            #    le compteur. On peuple avec des serials a trous.
            command.upgrade(cfg, "0021_roles_permissions")
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO delivery_notes (serial, product_count, bundle_count) "
                        "VALUES ('BL000003', 0, 0), ('BL000007', 0, 0)"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO manufacturing_sheets (serial, product_count) "
                        "VALUES ('FAB000002', 0), ('FAB000005', 0)"
                    )
                )
                conn.execute(text("INSERT INTO bundles (serial) VALUES ('BDL000009')"))

            # 2) upgrade 0022 : les compteurs sont semes au MAX numerique + 1,
            #    PAS a COUNT+1 (sinon delivery_note vaudrait 3, pas 8).
            command.upgrade(cfg, "0022_document_counters")
            with engine.connect() as conn:
                seeded = dict(
                    conn.execute(
                        text("SELECT counter_key, next_value FROM document_counters")
                    ).all()
                )
            assert seeded == {
                "delivery_note": 8,
                "manufacturing_sheet": 6,
                "bundle": 10,
            }, seeded

            # 3) Une reservation via le service repart bien apres le max existant
            #    (lit la valeur semee = 8). NB : ``reserve_next_serial`` incremente
            #    le compteur mais ne persiste PAS de document ; ce numero est donc
            #    « en vol » et sera perdu au downgrade (drop de la table) — un trou
            #    de numerotation acceptable, jamais une reutilisation.
            factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
            db = factory()
            try:
                serial = DocumentCounterRepository(db).reserve_next_serial("delivery_note")
                db.commit()
                assert serial == "BL000008"
            finally:
                db.close()

            # 4) Downgrade : la table compteur disparait, les documents restent.
            command.downgrade(cfg, "0021_roles_permissions")
            with engine.connect() as conn:
                tables = set(
                    conn.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = DATABASE()"
                        )
                    ).scalars()
                )
            assert "document_counters" not in tables

            # 5) Restauration : re-upgrade → compteur reconstruit DETERMINISTIQUEMENT
            #    au max des serials TOUJOURS presents (aucun nouveau document
            #    persiste depuis, cf. note en 3), donc a l'identique de l'etape 2.
            command.upgrade(cfg, "0022_document_counters")
            with engine.connect() as conn:
                reseeded = dict(
                    conn.execute(
                        text("SELECT counter_key, next_value FROM document_counters")
                    ).all()
                )
            assert reseeded == {
                "delivery_note": 8,
                "manufacturing_sheet": 6,
                "bundle": 10,
            }, reseeded
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
        container.stop()
