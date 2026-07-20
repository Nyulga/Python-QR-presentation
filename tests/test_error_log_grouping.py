"""Tests du journal de bugs — Lot 2 (regroupement par empreinte + occurrences).

Couvre :
- normalisation de chemin et calcul d'empreinte (fingerprint) ;
- regroupement : même exception répétée ⇒ 1 bug groupé + N occurrences ;
  exceptions différentes ⇒ groupes distincts ; réapparition après résolution ⇒
  nouveau groupe (détection de régression) ;
- lecture/purge des occurrences, rétention par ancienneté ;
- contrat best-effort de ``persist_error`` (ne lève jamais) + bout-en-bout ;
- MariaDB (testcontainers) : incréments concurrents sérialisés (1 seul groupe).

Les tests SQLite utilisent la fixture ``db_session`` / ``sqlite_session_factory``
de conftest.py. Le test de concurrence utilise MariaDB (auto-skip sans Docker).
"""

from __future__ import annotations

import threading

import pytest

from app.core.logging import (
    build_error_record,
    compute_fingerprint,
    normalize_path,
    persist_error,
)
from app.domain.repositories import ErrorLogRepository

# Enregistre les fixtures MariaDB (module non-conftest) auprès de pytest.
pytest_plugins = ["conftest_mariadb"]


class _DummyError(Exception):
    """Exception de test, jamais levée hors de ce module."""


def _payload(*, path: str = "/x", source: str = "intranet", method: str = "GET",
             message: str = "boom", route_pattern: str | None = None) -> dict:
    """Construit un payload via ``build_error_record``.

    L'exception est levée à une ligne fixe de ce module : le cadre applicatif de
    repli (le fichier de test n'est pas sous ``app/``) est donc constant, ce qui
    rend l'empreinte stable d'un appel à l'autre pour des arguments identiques.
    """
    try:
        raise _DummyError(message)
    except _DummyError as exc:
        return build_error_record(
            exc, request_id="r", method=method, path=path, source=source,
            route_pattern=route_pattern,
        )


# ---------------------------------------------------------------------------
# Normalisation de chemin + empreinte
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("/product/123", "/product/{id}"),
        ("/product/1/edit", "/product/{id}/edit"),
        ("/admin/bugs", "/admin/bugs"),
        ("/p/abc123def456", "/p/{id}"),  # jeton opaque hex >= 12
        ("", ""),
    ],
)
def test_normalize_path(raw, expected):
    assert normalize_path(raw) == expected


def test_fingerprint_deterministic_and_distinct():
    base = dict(source="intranet", method="POST", path_normalized="/product/{id}",
                exc_type="IntegrityError", app_frame="app/x.py:10")
    fp1 = compute_fingerprint(**base)
    fp2 = compute_fingerprint(**base)
    assert fp1 == fp2 and len(fp1) == 64
    # Un composant différent ⇒ empreinte différente.
    assert compute_fingerprint(**{**base, "exc_type": "ValueError"}) != fp1


def test_build_error_record_includes_fingerprint_stable_under_id():
    # Deux ids différents sur la même route normalisée ⇒ même empreinte.
    p1 = _payload(path="/product/1")
    p2 = _payload(path="/product/2")
    assert p1["fingerprint"] == p2["fingerprint"]
    assert len(p1["fingerprint"]) == 64


def test_build_error_record_route_pattern_preferred():
    # Le gabarit de route l'emporte sur l'heuristique de chemin.
    p = _payload(path="/product/7", route_pattern="/product/{id}")
    p_ref = _payload(path="/product/999", route_pattern="/product/{id}")
    assert p["fingerprint"] == p_ref["fingerprint"]


# ---------------------------------------------------------------------------
# Regroupement (repository)
# ---------------------------------------------------------------------------


def test_same_exception_grouped_single_group_n_occurrences(db_session):
    repo = ErrorLogRepository(db_session)
    for i in range(10):
        repo.record_occurrence(_payload(path=f"/product/{i}"))
    db_session.commit()

    assert repo.count() == 1
    group = repo.list_recent()[0]
    assert group["occurrence_count"] == 10
    assert repo.count_occurrences(group["id"]) == 10


def test_different_fingerprints_distinct_groups(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload(path="/alpha"))
    repo.record_occurrence(_payload(path="/beta"))
    db_session.commit()
    assert repo.count() == 2


def test_reappearance_after_resolution_creates_new_group(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload(path="/product/1"))
    db_session.commit()
    first = repo.list_recent()[0]

    # On résout le groupe, puis la même erreur réapparaît.
    repo.set_resolved(first["id"], True)
    db_session.commit()
    repo.record_occurrence(_payload(path="/product/2"))
    db_session.commit()

    # 2 groupes de même empreinte : l'ancien résolu, un nouveau ouvert.
    assert repo.count() == 2
    assert repo.count(only_unresolved=True) == 1


def test_first_occurrence_creates_occurrence_row(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload())
    db_session.commit()
    group = repo.list_recent()[0]
    assert group["occurrence_count"] == 1
    assert repo.count_occurrences(group["id"]) == 1


def test_list_occurrences_returns_details(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload(path="/product/1", message="premier"))
    repo.record_occurrence(_payload(path="/product/2", message="second"))
    db_session.commit()
    group = repo.list_recent()[0]
    occ = repo.list_occurrences(group["id"])
    assert len(occ) == 2
    # Plus récente d'abord.
    assert occ[0]["message"] == "second"


# ---------------------------------------------------------------------------
# Purge / rétention
# ---------------------------------------------------------------------------


def test_purge_occurrences_for_keeps_group(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload())
    repo.record_occurrence(_payload())
    db_session.commit()
    group = repo.list_recent()[0]
    removed = repo.purge_occurrences_for(group["id"])
    db_session.commit()
    assert removed == 2
    assert repo.count() == 1  # le groupe reste
    assert repo.count_occurrences(group["id"]) == 0


def test_trim_occurrences_older_than_days(db_session):
    from datetime import timedelta

    from app.domain.models import ErrorLog, ErrorLogOccurrence, utc_now

    group = ErrorLog(source="intranet", status_code=500, fingerprint="fp", occurrence_count=2)
    db_session.add(group)
    db_session.flush()
    old = ErrorLogOccurrence(error_log_id=group.id, created_at=utc_now() - timedelta(days=40))
    recent = ErrorLogOccurrence(error_log_id=group.id, created_at=utc_now())
    db_session.add_all([old, recent])
    db_session.commit()

    removed = ErrorLogRepository(db_session).trim_occurrences_older_than_days(30)
    db_session.commit()
    assert removed == 1
    assert ErrorLogRepository(db_session).count_occurrences(group.id) == 1
    # Le groupe survit à la purge des occurrences.
    assert ErrorLogRepository(db_session).count() == 1


def test_trim_groups_older_than_days_removes_group_and_occurrences(db_session):
    from datetime import timedelta

    from app.domain.models import ErrorLog, ErrorLogOccurrence, utc_now

    old_group = ErrorLog(
        source="intranet", status_code=500, fingerprint="old",
        last_seen_at=utc_now() - timedelta(days=200),
    )
    fresh_group = ErrorLog(
        source="intranet", status_code=500, fingerprint="fresh", last_seen_at=utc_now()
    )
    db_session.add_all([old_group, fresh_group])
    db_session.flush()
    db_session.add(ErrorLogOccurrence(error_log_id=old_group.id, created_at=utc_now()))
    db_session.commit()

    removed = ErrorLogRepository(db_session).trim_groups_older_than_days(90)
    db_session.commit()
    assert removed == 1
    repo = ErrorLogRepository(db_session)
    assert repo.count() == 1  # seul le groupe frais reste
    assert repo.count_occurrences(old_group.id) == 0  # occurrences supprimées aussi


def test_retention_disabled_when_zero(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record_occurrence(_payload())
    db_session.commit()
    assert repo.trim_groups_older_than_days(0) == 0
    assert repo.trim_occurrences_older_than_days(0) == 0


# ---------------------------------------------------------------------------
# persist_error : contrat best-effort + bout-en-bout
# ---------------------------------------------------------------------------


def test_persist_error_never_raises_on_db_failure(monkeypatch):
    def boom():
        raise RuntimeError("db down")

    monkeypatch.setattr("app.core.database.SessionLocal", boom)
    # Ne doit rien lever : la journalisation est best-effort.
    persist_error(_payload())


def test_persist_error_groups_end_to_end(monkeypatch, sqlite_session_factory):
    # persist_error ouvre sa propre session : on la fait pointer sur le SQLite de test.
    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    for i in range(3):
        persist_error(_payload(path=f"/product/{i}"))

    db = sqlite_session_factory()
    try:
        repo = ErrorLogRepository(db)
        assert repo.count() == 1
        group = repo.list_recent()[0]
        assert group["occurrence_count"] == 3
        assert repo.count_occurrences(group["id"]) == 3
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Concurrence (MariaDB) : incréments sérialisés par le verrou FOR UPDATE
# ---------------------------------------------------------------------------


@pytest.mark.concurrency
def test_concurrent_increments_single_group(mariadb_engine):
    """N incréments concurrents de la même empreinte ⇒ 1 groupe, compteur exact.

    Le verrou ``SELECT ... FOR UPDATE`` sur le groupe sérialise les
    transactions concurrentes (InnoDB), sans quoi on obtiendrait des compteurs
    perdus ou plusieurs groupes.
    """
    from sqlalchemy import delete
    from sqlalchemy.orm import sessionmaker

    from app.domain.models import ErrorLog, ErrorLogOccurrence

    factory = sessionmaker(bind=mariadb_engine, autoflush=False, expire_on_commit=False)
    payload = _payload(path="/concurrent/1")
    fingerprint = payload["fingerprint"]

    # Nettoyage préalable (engine session-scoped partagé).
    cleanup = factory()
    try:
        ids = [r for r in cleanup.scalars(
            select_group_ids(ErrorLog, fingerprint)
        ).all()]
        if ids:
            cleanup.execute(
                delete(ErrorLogOccurrence).where(ErrorLogOccurrence.error_log_id.in_(ids))
            )
            cleanup.execute(delete(ErrorLog).where(ErrorLog.id.in_(ids)))
            cleanup.commit()
    finally:
        cleanup.close()

    # Amorce : 1 groupe + 1 occurrence.
    seed = factory()
    try:
        ErrorLogRepository(seed).record_occurrence(payload)
        seed.commit()
    finally:
        seed.close()

    n_threads = 8
    barrier = threading.Barrier(n_threads)
    errors: list[BaseException] = []

    def worker():
        try:
            barrier.wait()
            db = factory()
            try:
                ErrorLogRepository(db).record_occurrence(payload)
                db.commit()
            finally:
                db.close()
        except BaseException as exc:  # noqa: BLE001 - remonté pour l'assertion
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, f"Exceptions concurrentes : {errors}"

    check = factory()
    try:
        repo = ErrorLogRepository(check)
        groups = list(check.scalars(select_group_ids(ErrorLog, fingerprint)).all())
        assert len(groups) == 1, "Un seul groupe attendu pour l'empreinte"
        group_id = groups[0]
        group = repo.find(group_id)
        assert group["occurrence_count"] == 1 + n_threads
        assert repo.count_occurrences(group_id) == 1 + n_threads
        # Nettoyage final.
        repo.purge_occurrences_for(group_id)
        from sqlalchemy import delete as _delete
        check.execute(_delete(ErrorLog).where(ErrorLog.id == group_id))
        check.commit()
    finally:
        check.close()


def select_group_ids(ErrorLog, fingerprint):
    """Petit helper : ids des groupes d'une empreinte (lisibilité du test)."""
    from sqlalchemy import select

    return select(ErrorLog.id).where(ErrorLog.fingerprint == fingerprint)
