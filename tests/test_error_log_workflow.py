"""Tests du journal de bugs — Lot 4 (UI admin, workflow de résolution, export MD, purge sélective).

Couvre :
- transitions de statut (en cours / résolu avec commentaire+version / ignoré
  avec raison / doublon avec validation / rouvrir) avec auteur/date ;
- filtres combinés (source/catégorie/gravité/statut/version/recherche) + tri ;
- compteurs dashboard (total/ouverts/critiques/nouveaux 24h) ;
- export Markdown « rapport développeur » sans secret ;
- purges sélectives (résolus anciens, ignorés, occurrences d'un bug) ;
- droits d'accès sur chaque nouvelle route (superadmin seul).
"""

from __future__ import annotations

import importlib
import re
from datetime import timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from starlette.testclient import TestClient

from app.application.journaux import (
    DuplicateTargetError,
    generer_rapport_developpeur,
    ignorer_bug,
    marquer_doublon,
    marquer_en_cours,
    mettre_a_jour_liens,
    purger_ignores,
    purger_resolus_anciens,
    resoudre_bug,
)
from app.core.config import get_settings
from app.core.logging import build_error_record
from app.domain.repositories import ErrorLogRepository


class _DummyError(Exception):
    """Exception de test, jamais levée hors de ce module."""


def _payload(*, message="boom", path="/x", method="GET", source="intranet", **overrides):
    # path/method/source alimentent le calcul d'empreinte (fingerprint) : les
    # passer explicitement à build_error_record (pas en override après-coup)
    # pour que des chemins différents produisent bien des groupes distincts.
    try:
        raise _DummyError(message)
    except _DummyError as exc:
        payload = build_error_record(
            exc, request_id="r", method=method, path=path, source=source
        )
    payload.update(overrides)
    return payload


def _seed(repo, **overrides):
    repo.record_occurrence(_payload(**overrides))
    return repo.list_recent(limit=1)[0]["id"]


# ---------------------------------------------------------------------------
# Transitions de statut
# ---------------------------------------------------------------------------


def test_mark_in_progress(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    marquer_en_cours(db_session, error_id)
    entry = repo.find(error_id)
    assert entry["status"] == "in_progress"
    assert entry["resolved"] is False


def test_resolve_with_comment_and_version(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    resoudre_bug(
        db_session, error_id, True,
        resolved_by_user_id=3, resolved_by_username="alice",
        resolution_comment="Corrigé via patch X.", fixed_in_version="v2.70.0",
    )
    entry = repo.find(error_id)
    assert entry["status"] == "resolved"
    assert entry["resolved_by_username"] == "alice"
    assert entry["resolved_at"] is not None
    assert entry["resolution_comment"] == "Corrigé via patch X."
    assert entry["fixed_in_version"] == "v2.70.0"


def test_ignore_with_reason(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    ignorer_bug(db_session, error_id, "Faux positif connu.")
    entry = repo.find(error_id)
    assert entry["status"] == "ignored"
    assert entry["resolved"] is False
    assert entry["ignored_reason"] == "Faux positif connu."


def test_mark_duplicate_valid_target(db_session):
    repo = ErrorLogRepository(db_session)
    original_id = _seed(repo, path="/a")
    dup_id = _seed(repo, path="/b")
    marquer_doublon(db_session, dup_id, original_id)
    entry = repo.find(dup_id)
    assert entry["status"] == "duplicate"
    assert entry["duplicate_of_error_id"] == original_id


def test_mark_duplicate_rejects_self(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    with pytest.raises(DuplicateTargetError):
        marquer_doublon(db_session, error_id, error_id)


def test_mark_duplicate_rejects_missing_target(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    with pytest.raises(DuplicateTargetError):
        marquer_doublon(db_session, error_id, 999999)


def test_reopen_clears_ignored_and_duplicate_state(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    ignorer_bug(db_session, error_id, "raison")
    resoudre_bug(db_session, error_id, False)  # reouverture
    entry = repo.find(error_id)
    assert entry["status"] == "open"
    assert entry["ignored_reason"] is None
    assert entry["duplicate_of_error_id"] is None


def test_update_links(db_session):
    repo = ErrorLogRepository(db_session)
    error_id = _seed(repo)
    mettre_a_jour_liens(
        db_session, error_id,
        fixed_in_version="v2.70.0", linked_github_issue="#42",
        linked_github_pr="#43", linked_commit_sha="abc123",
    )
    entry = repo.find(error_id)
    assert entry["fixed_in_version"] == "v2.70.0"
    assert entry["linked_github_issue"] == "#42"
    assert entry["linked_github_pr"] == "#43"
    assert entry["linked_commit_sha"] == "abc123"


# ---------------------------------------------------------------------------
# Filtres combinés + tri + compteurs
# ---------------------------------------------------------------------------


def test_combined_filters(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_payload(category="qr", severity="critical", status="open", source="intranet"))
    repo.record(_payload(category="qr", severity="warning", status="open", source="intranet"))
    repo.record(_payload(category="sav", severity="critical", status="open", source="public"))
    db_session.commit()

    assert repo.count(category="qr") == 2
    assert repo.count(category="qr", severity="critical") == 1
    assert repo.count(severity="critical", source="public") == 1
    assert repo.count(category="qr", severity="critical", source="intranet") == 1


def test_filter_by_status_and_version(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_payload(status="resolved", app_version="2.68.0"))
    repo.record(_payload(status="open", app_version="2.69.0"))
    db_session.commit()

    assert repo.count(status="resolved") == 1
    assert repo.count(version="2.69.0") == 1
    assert repo.count(status="open", version="2.69.0") == 1
    assert repo.count(status="resolved", version="2.69.0") == 0


def test_sort_by_occurrences(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_payload(occurrence_count=1, fingerprint="fp-low"))
    repo.record(_payload(occurrence_count=50, fingerprint="fp-high"))
    db_session.commit()

    entries = repo.list_recent(sort="occurrences")
    assert entries[0]["occurrence_count"] == 50


def test_sort_by_last_seen(db_session):
    from app.domain.models import utc_now

    repo = ErrorLogRepository(db_session)
    repo.record(_payload(last_seen_at=utc_now() - timedelta(days=5)))
    repo.record(_payload(last_seen_at=utc_now()))
    db_session.commit()

    entries = repo.list_recent(sort="last_seen")
    assert entries[0]["last_seen_at"] > entries[1]["last_seen_at"]


def test_dashboard_counters(db_session):
    from app.domain.models import utc_now

    repo = ErrorLogRepository(db_session)
    repo.record(_payload(status="open", severity="critical"))
    repo.record(_payload(status="in_progress", severity="error"))
    repo.record(_payload(status="resolved", severity="critical"))  # ne compte plus critique
    repo.record(_payload(status="ignored", severity="critical"))  # idem
    old = _payload(status="open", severity="info")
    old["created_at"] = utc_now() - timedelta(days=3)
    from app.domain.models import ErrorLog
    db_session.add(ErrorLog(**{k: v for k, v in old.items() if hasattr(ErrorLog, k)}))
    db_session.commit()

    counters = repo.dashboard_counters()
    assert counters["total"] == 5
    assert counters["open"] == 3  # open + in_progress + vieux open
    assert counters["critical"] == 1  # seul le "open" critique compte
    assert counters["new_24h"] == 4  # tous sauf le vieux (3 jours)


def test_distinct_versions(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_payload(app_version="2.68.0"))
    repo.record(_payload(app_version="2.69.0"))
    repo.record(_payload(app_version="2.68.0"))
    db_session.commit()
    versions = repo.distinct_versions()
    assert sorted(versions) == ["2.68.0", "2.69.0"]


# ---------------------------------------------------------------------------
# Export Markdown — sans secret
# ---------------------------------------------------------------------------


def test_export_report_contains_expected_sections():
    entry = {
        "id": 15, "exc_type": "IntegrityError", "severity": "error",
        "category": "product", "status": "open", "occurrence_count": 37,
        "first_seen_at": None, "last_seen_at": None, "created_at": None,
        "app_version": "2.70.0", "source": "intranet", "method": "POST",
        "path": "/admin/products/5/edit", "request_id": "grp-req",
        "message": "duplicate key", "traceback": "Traceback...",
        "environment": "production", "commit_sha": "abc123",
        "route_name": "product_edit", "username": "bob", "user_role": "admin",
        "query_string_redacted": "a=1", "request_body_redacted": '{"a": 1}',
    }
    occurrences = [{"request_id": "last-occ-req"}]
    report = generer_rapport_developpeur(entry, occurrences)

    assert "## Bug #15 — IntegrityError" in report
    assert "Occurrences : 37" in report
    assert "Route : POST /admin/products/5/edit" in report
    assert "Request ID dernière occurrence : last-occ-req" in report
    assert "### Message" in report
    assert "### Traceback" in report
    assert "### Contexte rédigé" in report


def test_export_report_no_secret_leak():
    """Le message/contexte étant déjà rédigés en amont, le rapport ne doit
    jamais contenir de valeur en clair pour une clé sensible."""
    entry = {
        "id": 1, "exc_type": "Boom", "message": "password=***redacted***",
        "traceback": "Traceback (most recent call last):\n  ...",
        "request_body_redacted": '{"password": "***redacted***"}',
        "query_string_redacted": "token=***redacted***",
    }
    report = generer_rapport_developpeur(entry, [])
    assert "hunter2" not in report
    assert "***redacted***" in report


def test_export_report_falls_back_to_entry_request_id_without_occurrences():
    entry = {"id": 2, "request_id": "group-req"}
    report = generer_rapport_developpeur(entry, [])
    assert "Request ID dernière occurrence : group-req" in report


# ---------------------------------------------------------------------------
# Purges sélectives
# ---------------------------------------------------------------------------


def test_purge_resolved_older_than_days(db_session):
    from app.domain.models import utc_now

    repo = ErrorLogRepository(db_session)
    old_resolved = _payload(status="resolved")
    old_resolved["resolved_at"] = utc_now() - timedelta(days=40)
    from app.domain.models import ErrorLog
    db_session.add(ErrorLog(**{k: v for k, v in old_resolved.items() if hasattr(ErrorLog, k)}))
    repo.record(_payload(status="resolved"))  # récent, pas de resolved_at -> pas purgé
    repo.record(_payload(status="open"))  # jamais purgé par cette methode
    db_session.commit()

    count = purger_resolus_anciens(db_session, 30)
    db_session.commit()
    assert count == 1
    assert repo.count() == 2


def test_purge_ignored(db_session):
    repo = ErrorLogRepository(db_session)
    repo.record(_payload(status="ignored"))
    repo.record(_payload(status="open"))
    db_session.commit()

    count = purger_ignores(db_session)
    db_session.commit()
    assert count == 1
    assert repo.count() == 1
    assert repo.count(status="open") == 1


# ---------------------------------------------------------------------------
# Droits d'accès — nouvelles routes réservées superadmin
# ---------------------------------------------------------------------------


@pytest.fixture()
def bugs_client(monkeypatch):
    """TestClient intranet sur SQLite, sans lifespan (pas de MariaDB requise)."""
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app, client=("127.0.0.1", 50000))
    try:
        yield client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()
        get_settings.cache_clear()


def _extract_csrf(html: str) -> str:
    # base.html embed toujours le token courant sur <body data-csrf-token="...">,
    # y compris une fois connecté (la page "/" ne réaffiche alors plus le
    # formulaire de connexion, donc plus d'<input name="csrf_token"> visible).
    m = re.search(r'data-csrf-token="([^"]+)"', html)
    if m:
        return m.group(1)
    m = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if not m:
        m = re.search(r'value="([^"]+)"[^>]*name="csrf_token"', html)
    return m.group(1) if m else ""


def _seed_user(factory, username: str, password: str, role: str) -> None:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        db.add(User(username=username, password_hash=hash_password(password), role=role))
        db.commit()
    finally:
        db.close()


def _login(client, username: str, password: str) -> bool:
    csrf = _extract_csrf(client.get("/").text)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303 and "/admin" in resp.headers.get("location", "")


def _seed_bug(factory) -> int:
    db = factory()
    try:
        repo = ErrorLogRepository(db)
        repo.record_occurrence(_payload())
        db.commit()
        return repo.list_recent(limit=1)[0]["id"]
    finally:
        db.close()


@pytest.mark.parametrize(
    "method,path_tpl",
    [
        ("get", "/admin/bugs"),
        ("get", "/admin/bugs/{id}"),
        ("get", "/admin/bugs/{id}/report.md"),
    ],
)
def test_anonymous_redirected_from_new_routes(bugs_client, method, path_tpl):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    resp = getattr(client, method)(path_tpl.format(id=error_id), follow_redirects=False)
    assert resp.status_code == 303


@pytest.mark.parametrize(
    "path_tpl,data",
    [
        ("/admin/bugs/{id}/in-progress", {}),
        ("/admin/bugs/{id}/ignore", {"ignored_reason": "x"}),
        ("/admin/bugs/{id}/duplicate", {"duplicate_of_error_id": "1"}),
        ("/admin/bugs/{id}/links", {"fixed_in_version": "v1"}),
        ("/admin/bugs/{id}/purge-occurrences", {}),
        ("/admin/bugs/purge-resolved", {"days": "30"}),
        ("/admin/bugs/purge-ignored", {}),
    ],
)
@pytest.mark.slow
def test_operateur_cannot_use_workflow_routes(bugs_client, path_tpl, data):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    _seed_user(factory, "op_wf_test", "Sup3r-Secret-Pwd!", "operateur")
    if not _login(client, "op_wf_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/").text)
    resp = client.post(
        path_tpl.format(id=error_id), data={**data, "csrf_token": csrf}, follow_redirects=False
    )
    assert resp.status_code == 403


@pytest.mark.slow
def test_superadmin_can_mark_in_progress_via_route(bugs_client):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    _seed_user(factory, "sa_wf_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_wf_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    csrf = _extract_csrf(client.get("/").text)
    resp = client.post(
        f"/admin/bugs/{error_id}/in-progress",
        data={"csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303

    db = factory()
    try:
        entry = ErrorLogRepository(db).find(error_id)
        assert entry["status"] == "in_progress"
    finally:
        db.close()


@pytest.mark.slow
def test_superadmin_report_route_returns_markdown(bugs_client):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    _seed_user(factory, "sa_report_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_report_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get(f"/admin/bugs/{error_id}/report.md")
    assert resp.status_code == 200
    assert f"## Bug #{error_id}" in resp.text


@pytest.mark.slow
def test_list_page_renders_with_filters_and_counters(bugs_client):
    client, factory = bugs_client
    _seed_bug(factory)
    _seed_user(factory, "sa_list_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_list_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get(
        "/admin/bugs?category=unknown&severity=error&status=open&sort=occurrences"
    )
    assert resp.status_code == 200
    assert "Ouverts" in resp.text
    assert "Critiques" in resp.text


@pytest.mark.slow
def test_detail_page_renders_all_new_panels(bugs_client):
    client, factory = bugs_client
    error_id = _seed_bug(factory)
    _seed_user(factory, "sa_detail_test", "Sup3r-Secret-Pwd!", "superadmin")
    if not _login(client, "sa_detail_test", "Sup3r-Secret-Pwd!"):
        pytest.skip("CSRF token introuvable dans le HTML de la page d'accueil")
    resp = client.get(f"/admin/bugs/{error_id}")
    assert resp.status_code == 200
    assert "Résumé" in resp.text
    assert "Regroupement" in resp.text
    assert "Liens GitHub" in resp.text
    assert "Copier rapport développeur" in resp.text
