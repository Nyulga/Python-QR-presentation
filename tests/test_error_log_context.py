"""Tests du journal de bugs — Lot 3 (contexte enrichi + redaction renforcée).

Couvre :
- redaction de la query string (secrets masqués, taille bornée) ;
- capture rédigée du corps de requête : formulaire urlencoded, fichier uploadé
  (jamais lu), JSON imbriqué, urlencoded brut, binaire, corps > 8 Ko tronqué,
  rien en cache ⇒ None, cookies jamais capturés ;
- enrichissement de `build_error_record` (route, environnement, version, user-
  agent, referer, user_id) + valeurs par défaut du déploiement ;
- résolution best-effort de `username` / `user_role` depuis `user_id` ;
- bout-en-bout via `persist_error` (contexte + utilisateur en base).

Le corps de requête est simulé par un faux objet requête qui n'expose que ce que
Starlette met en cache (`_form` / `_body`) : les helpers ne lisent jamais le flux.
"""

from __future__ import annotations

from app.core.logging import (
    build_error_record,
    persist_error,
    redact_query_string,
    redact_request_body,
)
from app.domain.repositories import ErrorLogRepository


class _DummyError(Exception):
    """Exception de test, jamais levée hors de ce module."""


def _record(**overrides):
    try:
        raise _DummyError("boom")
    except _DummyError as exc:
        return build_error_record(exc, request_id="r", source="intranet", **overrides)


# --- Faux objets requête (n'exposent que le cache Starlette) -----------------


class _FakeHeaders:
    def __init__(self, data: dict[str, str]):
        self._data = {k.lower(): v for k, v in data.items()}

    def get(self, key: str, default: str = "") -> str:
        return self._data.get(key.lower(), default)


class _FakeForm:
    """Imite ``FormData`` : ``multi_items()`` renvoie des (clé, valeur)."""

    def __init__(self, items):
        self._items = list(items)

    def multi_items(self):
        return list(self._items)


class _FakeUpload:
    """Imite un ``UploadFile`` (n'est pas une ``str``) : contenu jamais lu."""

    def __init__(self, filename: str):
        self.filename = filename


class _FakeRequest:
    def __init__(self, *, form=None, body=None, headers=None):
        if form is not None:
            self._form = form
        if body is not None:
            self._body = body
        self.headers = _FakeHeaders(headers or {})


# ---------------------------------------------------------------------------
# Query string
# ---------------------------------------------------------------------------


def test_redact_query_string_masks_secrets():
    out = redact_query_string("page=2&token=abcdef&user=bob")
    assert "abcdef" not in out
    assert "token=***redacted***" in out
    assert "user=bob" in out


def test_redact_query_string_empty_returns_none():
    assert redact_query_string("") is None
    assert redact_query_string(None) is None


def test_redact_query_string_bounded():
    out = redact_query_string("q=" + "x" * 10000)
    assert len(out) <= 4096


# ---------------------------------------------------------------------------
# Corps de requête
# ---------------------------------------------------------------------------


def test_body_form_urlencoded_redacted():
    req = _FakeRequest(
        form=_FakeForm([("username", "bob"), ("password", "hunter2")]),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    out = redact_request_body(req)
    assert "hunter2" not in out
    assert "bob" in out
    assert "***redacted***" in out


def test_body_upload_file_never_read():
    req = _FakeRequest(
        form=_FakeForm([("photo", _FakeUpload("secret.png")), ("note", "ok")]),
    )
    out = redact_request_body(req)
    assert "***fichier***" in out
    assert "secret.png" not in out
    assert "ok" in out


def test_body_json_nested_redacted():
    req = _FakeRequest(
        body=b'{"user": {"password": "x", "name": "bob"}}',
        headers={"content-type": "application/json"},
    )
    out = redact_request_body(req)
    assert '"x"' not in out
    assert "***redacted***" in out
    assert "bob" in out


def test_body_binary_placeholder():
    req = _FakeRequest(
        body=b"\x89PNG\r\n\x1a\n\x00\x00", headers={"content-type": "image/png"}
    )
    assert redact_request_body(req) == "***binaire***"


def test_body_large_text_truncated_to_8kb():
    req = _FakeRequest(body=b"x" * 20000, headers={"content-type": "text/plain"})
    out = redact_request_body(req)
    assert len(out) <= 8192


def test_body_none_when_nothing_cached():
    # Ni _form ni _body : rien à capturer, on ne lit jamais le flux.
    assert redact_request_body(_FakeRequest()) is None


def test_body_cookie_header_never_captured():
    # Un cookie présent dans les en-têtes ne doit jamais finir dans le corps capturé.
    req = _FakeRequest(
        form=_FakeForm([("note", "ok")]),
        headers={"content-type": "application/x-www-form-urlencoded",
                 "cookie": "session=supersecret"},
    )
    out = redact_request_body(req)
    assert "supersecret" not in out


# ---------------------------------------------------------------------------
# build_error_record : enrichissement + valeurs par défaut
# ---------------------------------------------------------------------------


def test_build_error_record_context_fields():
    rec = _record(
        route_name="admin_bugs",
        user_id=7,
        user_agent="Mozilla/5.0",
        referer="http://intra/x",
        query_string_redacted="a=1",
        request_body_redacted='{"a": 1}',
    )
    assert rec["route_name"] == "admin_bugs"
    assert rec["user_id"] == 7
    assert rec["user_agent"] == "Mozilla/5.0"
    assert rec["referer"] == "http://intra/x"
    assert rec["query_string_redacted"] == "a=1"
    assert rec["request_body_redacted"] == '{"a": 1}'


def test_build_error_record_defaults_environment_and_version():
    rec = _record()
    # environment et app_version viennent du déploiement (settings / __init__).
    assert rec["environment"]
    assert rec["app_version"]


def test_build_error_record_anonymous_user_fields_empty():
    rec = _record()
    assert rec["user_id"] is None
    assert rec["user_role"] is None
    assert rec["username"] is None


def test_build_error_record_user_agent_truncated():
    rec = _record(user_agent="A" * 500)
    assert len(rec["user_agent"]) <= 255


# ---------------------------------------------------------------------------
# Résolution user_id -> username / user_role (best-effort, en base)
# ---------------------------------------------------------------------------


def test_resolve_user_context_fills_username_and_role(db_session):
    from app.core.logging import _resolve_user_context
    from app.core.security import hash_password
    from app.domain.models import User

    user = User(username="alice", password_hash=hash_password("Sup3r-Pwd!"), role="admin")
    db_session.add(user)
    db_session.commit()

    payload = {"user_id": user.id}
    _resolve_user_context(db_session, payload)
    assert payload["username"] == "alice"
    assert payload["user_role"] == "admin"


def test_resolve_user_context_noop_without_user_id(db_session):
    from app.core.logging import _resolve_user_context

    payload = {"user_id": None}
    _resolve_user_context(db_session, payload)
    assert payload.get("username") is None
    assert payload.get("user_role") is None


def test_persist_error_enriches_user_and_context(monkeypatch, sqlite_session_factory):
    from app.core.security import hash_password
    from app.domain.models import User

    seed = sqlite_session_factory()
    try:
        seed.add(User(username="bob", password_hash=hash_password("Sup3r-Pwd!"), role="operateur"))
        seed.commit()
        bob_id = seed.query(User).filter_by(username="bob").one().id
    finally:
        seed.close()

    monkeypatch.setattr("app.core.database.SessionLocal", sqlite_session_factory)
    persist_error(_record(user_id=bob_id, user_agent="UA/1", referer="http://x"))

    db = sqlite_session_factory()
    try:
        entry = ErrorLogRepository(db).list_recent()[0]
        assert entry["user_id"] == bob_id
        assert entry["username"] == "bob"
        assert entry["user_role"] == "operateur"
        assert entry["user_agent"] == "UA/1"
        assert entry["referer"] == "http://x"
    finally:
        db.close()
