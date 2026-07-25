"""Changement de rôle dédié (``POST /users/change-role``) et gardes d'escalade.

Contexte : jusqu'ici la page ``/users`` n'avait qu'un formulaire d'upsert
exigeant un mot de passe — changer le rôle de quelqu'un obligeait donc à
réinitialiser son mot de passe, et le rôle n'était qu'une pastille de lecture
dans la liste. Ce lot ajoute une action dédiée, et ferme au passage le
contournement du formulaire d'upsert (qui permettait de reprendre un compte
superadmin en le « recréant », alors que la réinitialisation directe l'interdit).

Le point qu'on oublie et qui est vérifié explicitement ici : un changement de
rôle DOIT incrémenter ``session_version``, sinon une rétrogradation ne prend
effet qu'à la prochaine déconnexion — la personne garde ses anciens droits en
séance.
"""

from __future__ import annotations

import importlib
import logging
import re
from urllib.parse import parse_qs, urlparse

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings


@pytest.fixture()
def users_client(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APSYS_SECRET_KEY", "temporary-test-secret-key-that-is-long-enough")
    monkeypatch.setenv("APSYS_ALLOWED_HOSTS", "testserver,localhost,127.0.0.1")
    monkeypatch.setenv("APSYS_ALLOWED_NETWORKS", "127.0.0.0/8")
    monkeypatch.setenv("APSYS_REQUIRE_AUTHENTICATION", "false")

    from starlette.testclient import TestClient

    from app.core.database import get_db
    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr("app.core.database.SessionLocal", factory)

    main = importlib.import_module("app.main")

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(main.app, client=("127.0.0.1", 50000)) as test_client:
            yield test_client, factory
    finally:
        main.app.dependency_overrides.pop(get_db, None)


PASSWORD = "Sup3r-Secret-Pwd!"


def _seed_user(factory, username: str, role: str, password: str = PASSWORD) -> int:
    from app.core.security import hash_password
    from app.domain.models import User

    db = factory()
    try:
        user = User(username=username, password_hash=hash_password(password), role=role)
        db.add(user)
        db.commit()
        return user.id
    finally:
        db.close()


def _seed_role(factory, name: str, permissions: tuple[str, ...] = ()) -> None:
    from app.domain.models import Role, RolePermission

    db = factory()
    try:
        role = Role(name=name, is_system=False)
        db.add(role)
        db.flush()
        for permission in permissions:
            db.add(RolePermission(role_id=role.id, permission=permission))
        db.commit()
    finally:
        db.close()


def _extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    return match.group(1) if match else ""


def _login(client, username: str, password: str = PASSWORD) -> bool:
    csrf = _extract_csrf(client.get("/").text)
    if not csrf:
        return False
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    return resp.status_code == 303


def _users_csrf(client) -> str:
    return _extract_csrf(client.get("/users").text)


def _any_csrf(client) -> str:
    """Jeton CSRF de la session COURANTE, quel que soit le rôle connecté.

    Indispensable après un changement de compte : la connexion fait tourner la
    session, donc un jeton prélevé avant reste attaché à l'ancienne — il
    renverrait 419 et masquerait la garde qu'on veut vérifier. Le jeton est
    porté par la session, pas par la page : on prend la première page que le
    rôle courant a le droit de voir (un rôle « gestionnaire » n'a pas accès à
    ``/admin``, un rôle « admin » n'a pas accès à ``/users``).
    """
    for path in ("/users", "/admin", "/"):
        token = _extract_csrf(client.get(path).text)
        if token:
            return token
    return ""


def _msg(resp) -> str:
    """Message porté par la redirection PRG (décodé)."""
    return parse_qs(urlparse(resp.headers["location"]).query).get("msg", [""])[0]


def _snapshot(factory, username: str):
    from app.domain.repositories import UserRepository

    db = factory()
    try:
        user = UserRepository(db).find_by_username(username)
        if user is None:
            return None
        return {
            "role": user.role,
            "session_version": user.session_version,
            "password_hash": user.password_hash,
        }
    finally:
        db.close()


def _change_role(client, csrf: str, user_id: int, role: str):
    return client.post(
        "/users/change-role",
        data={"csrf_token": csrf, "user_id": user_id, "role": role},
        follow_redirects=False,
    )


# --- Matrice CSRF / permission ------------------------------------------------


def test_change_role_without_csrf_is_refused(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")

    resp = client.post(
        "/users/change-role", data={"user_id": target_id, "role": "admin"}, follow_redirects=False
    )
    assert resp.status_code == 419
    assert _snapshot(factory, "cible")["role"] == "operateur"


def test_change_role_with_invalid_csrf_is_refused(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")

    resp = _change_role(client, "jeton-qui-ne-correspond-pas", target_id, "admin")
    assert resp.status_code == 419
    assert _snapshot(factory, "cible")["role"] == "operateur"


def test_change_role_requires_the_permission(users_client):
    """``utilisateurs.gerer`` n'est accordée à aucun rôle au seed : l'admin est refusé."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    _seed_user(factory, "adm", "admin")

    assert _login(client, "sup")
    client.post("/logout", data={"csrf_token": _any_csrf(client)})

    assert _login(client, "adm")
    resp = _change_role(client, _any_csrf(client), target_id, "admin")
    assert resp.status_code == 403
    assert _snapshot(factory, "cible")["role"] == "operateur"


def test_change_role_anonymous_is_redirected(users_client):
    client, factory = users_client
    target_id = _seed_user(factory, "cible", "operateur")
    _seed_user(factory, "sup", "superadmin")
    assert _login(client, "sup")
    csrf = _any_csrf(client)
    client.post("/logout", data={"csrf_token": csrf})

    resp = client.post(
        "/users/change-role",
        data={"csrf_token": csrf, "user_id": target_id, "role": "admin"},
        follow_redirects=False,
    )
    assert resp.status_code in (303, 419)
    assert _snapshot(factory, "cible")["role"] == "operateur"


# --- Changement nominal -------------------------------------------------------


def test_change_role_nominal_bumps_session_version_and_keeps_password(users_client):
    """Le rôle change, la session de la cible est invalidée, le mot de passe intact."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")
    before = _snapshot(factory, "cible")

    resp = _change_role(client, _users_csrf(client), target_id, "admin")
    assert resp.status_code == 303

    after = _snapshot(factory, "cible")
    assert after["role"] == "admin"
    # C'est le mécanisme d'invalidation de session : sans cet incrément, une
    # rétrogradation ne prendrait effet qu'à la prochaine déconnexion.
    assert after["session_version"] == before["session_version"] + 1
    # Aucune réinitialisation de mot de passe au passage — c'est tout l'objet
    # de cette route dédiée.
    assert after["password_hash"] == before["password_hash"]


def test_demoted_user_loses_access_without_logging_out(users_client):
    """Preuve fonctionnelle de l'incrément : la séance en cours tombe."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "admin")

    from starlette.testclient import TestClient

    main = importlib.import_module("app.main")
    with TestClient(main.app, client=("127.0.0.1", 50000)) as victim:
        assert _login(victim, "cible")
        assert victim.get("/admin", follow_redirects=False).status_code == 200

        assert _login(client, "sup")
        assert _change_role(client, _users_csrf(client), target_id, "operateur").status_code == 303

        # Même cookie de session, sans nouvelle connexion : l'accès est perdu.
        assert victim.get("/admin", follow_redirects=False).status_code != 200


def test_change_role_accepts_a_custom_role(users_client):
    """Le besoin d'origine : affecter un rôle sur mesure à un compte."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    _seed_role(factory, "Manager", ("produits.consulter",))
    assert _login(client, "sup")

    resp = _change_role(client, _users_csrf(client), target_id, "Manager")
    assert resp.status_code == 303
    assert _snapshot(factory, "cible")["role"] == "Manager"


# --- Les gardes ---------------------------------------------------------------


def test_unknown_role_is_refused(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")
    before = _snapshot(factory, "cible")

    resp = _change_role(client, _users_csrf(client), target_id, "role-qui-n-existe-pas")
    assert resp.status_code == 303
    assert "inconnu" in _msg(resp)
    assert _snapshot(factory, "cible") == before


def test_own_role_cannot_be_changed(users_client):
    """Protection contre l'auto-enfermement, superadmin compris."""
    client, factory = users_client
    own_id = _seed_user(factory, "sup", "superadmin")
    _seed_user(factory, "autre_super", "superadmin")
    assert _login(client, "sup")

    resp = _change_role(client, _users_csrf(client), own_id, "operateur")
    assert resp.status_code == 303
    assert "propre role" in _msg(resp)
    assert _snapshot(factory, "sup")["role"] == "superadmin"


def test_last_superadmin_cannot_be_demoted(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    _seed_role(factory, "gestionnaire", ("utilisateurs.gerer",))
    actor_id = _seed_user(factory, "gest", "gestionnaire")
    superadmin_id = _seed_user(factory, "sup2", "superadmin")
    assert actor_id and superadmin_id

    # Le superadmin connecté ne peut pas se rétrograder lui-même (garde
    # « propre rôle ») : on met donc en scène un SECOND superadmin, qu'on
    # rétrograde d'abord pour que « sup » redevienne le dernier.
    assert _login(client, "sup")
    assert _change_role(client, _users_csrf(client), superadmin_id, "operateur").status_code == 303
    assert _snapshot(factory, "sup2")["role"] == "operateur"

    from app.domain.repositories import UserRepository

    db = factory()
    try:
        last_superadmin_id = UserRepository(db).find_by_username("sup").id
    finally:
        db.close()
    client.post("/logout", data={"csrf_token": _any_csrf(client)})
    assert _login(client, "gest")

    resp = _change_role(client, _any_csrf(client), last_superadmin_id, "operateur")
    assert resp.status_code == 303
    assert "dernier superadmin" in _msg(resp)
    assert _snapshot(factory, "sup")["role"] == "superadmin"


def test_superadmin_can_be_demoted_when_another_one_remains(users_client):
    """Besoin explicite du PO : rétrograder un superadmin non-dernier est permis."""
    client, factory = users_client
    _seed_user(factory, "super_a", "superadmin")
    target_id = _seed_user(factory, "super_b", "superadmin")
    assert _login(client, "super_a")

    resp = _change_role(client, _users_csrf(client), target_id, "operateur")
    assert resp.status_code == 303
    assert _snapshot(factory, "super_b")["role"] == "operateur"


def test_non_superadmin_cannot_grant_superadmin_via_change_role(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    _seed_role(factory, "gestionnaire", ("utilisateurs.gerer",))
    _seed_user(factory, "gest", "gestionnaire")
    target_id = _seed_user(factory, "cible", "operateur")

    assert _login(client, "sup")
    client.post("/logout", data={"csrf_token": _any_csrf(client)})
    assert _login(client, "gest")

    resp = _change_role(client, _any_csrf(client), target_id, "superadmin")
    assert resp.status_code == 303
    assert "attribuer le role superadmin" in _msg(resp)
    assert _snapshot(factory, "cible")["role"] == "operateur"


def test_non_superadmin_cannot_grant_superadmin_via_users_save(users_client):
    """La même clé maîtresse est fermée sur les DEUX routes."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    _seed_role(factory, "gestionnaire", ("utilisateurs.gerer",))
    _seed_user(factory, "gest", "gestionnaire")

    assert _login(client, "sup")
    client.post("/logout", data={"csrf_token": _any_csrf(client)})
    assert _login(client, "gest")

    resp = client.post(
        "/users/save",
        data={
            "csrf_token": _any_csrf(client),
            "username": "nouveau_super",
            "password": PASSWORD,
            "role": "superadmin",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303
    assert _snapshot(factory, "nouveau_super") is None


def test_non_superadmin_cannot_demote_a_superadmin(users_client):
    """Garde 4bis (ajout) : symétrique du refus de /users/save sur un superadmin."""
    client, factory = users_client
    _seed_user(factory, "super_a", "superadmin")
    _seed_user(factory, "super_b", "superadmin")
    _seed_role(factory, "gestionnaire", ("utilisateurs.gerer",))
    _seed_user(factory, "gest", "gestionnaire")

    assert _login(client, "super_a")
    from app.domain.repositories import UserRepository

    db = factory()
    try:
        target_id = UserRepository(db).find_by_username("super_b").id
    finally:
        db.close()
    client.post("/logout", data={"csrf_token": _any_csrf(client)})
    assert _login(client, "gest")

    resp = _change_role(client, _any_csrf(client), target_id, "operateur")
    assert resp.status_code == 303
    assert "peut modifier le role d'un superadmin" in _msg(resp)
    assert _snapshot(factory, "super_b")["role"] == "superadmin"


def test_change_role_on_unknown_user_is_refused(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    assert _login(client, "sup")

    resp = _change_role(client, _users_csrf(client), 999_999, "admin")
    assert resp.status_code == 303
    assert "introuvable" in _msg(resp)


# --- Fermeture du contournement du formulaire d'upsert (§5.3) ----------------


def test_users_save_refuses_to_touch_an_existing_superadmin(users_client):
    """L'upsert ÉCRASAIT le mot de passe : on pouvait reprendre un superadmin."""
    client, factory = users_client
    _seed_user(factory, "super_a", "superadmin")
    _seed_user(factory, "super_b", "superadmin")
    assert _login(client, "super_a")
    before = _snapshot(factory, "super_b")

    resp = client.post(
        "/users/save",
        data={
            "csrf_token": _users_csrf(client),
            "username": "super_b",
            "password": "Mot-De-Passe-Pirate1!",
            "role": "operateur",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 303

    after = _snapshot(factory, "super_b")
    assert after["role"] == "superadmin"
    # Le mot de passe du superadmin visé est INCHANGÉ : c'était la faille.
    assert after["password_hash"] == before["password_hash"]


def test_users_save_still_creates_and_updates_ordinary_accounts(users_client):
    """Non-régression : le formulaire d'upsert garde son usage normal."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    assert _login(client, "sup")
    csrf = _users_csrf(client)

    created = client.post(
        "/users/save",
        data={"csrf_token": csrf, "username": "ordinaire", "password": PASSWORD, "role": "operateur"},
        follow_redirects=False,
    )
    assert created.status_code == 303
    assert _snapshot(factory, "ordinaire")["role"] == "operateur"

    updated = client.post(
        "/users/save",
        data={
            "csrf_token": csrf,
            "username": "ordinaire",
            "password": "Autre-Pwd-Valide1!",
            "role": "admin",
        },
        follow_redirects=False,
    )
    assert updated.status_code == 303
    assert _snapshot(factory, "ordinaire")["role"] == "admin"


# --- Journalisation -----------------------------------------------------------


def test_role_change_is_logged_without_any_secret(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    target_id = _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")
    csrf = _users_csrf(client)

    # Robustesse suite complète, MÊME PIÈGE QUE tests/test_permission_resolver.py:53 :
    # tout test qui joue une migration Alembic passe par ``alembic/env.py``, qui
    # appelle ``fileConfig`` — dont ``disable_existing_loggers`` vaut True par
    # défaut. Le logger de cette route, créé à l'import, se retrouve donc
    # ``disabled`` pour le RESTE de la session, et n'émet plus rien. Vérifié
    # directement : ``fileConfig('alembic.ini')`` ⇒ ``disabled = True``. En
    # production l'application ne passe jamais par le fileConfig d'Alembic.
    logger = logging.getLogger("app.web.routes.users")
    logger.disabled = False

    # Handler posé sur le logger visé plutôt que `caplog` (qui capte via la
    # racine) : l'assertion ne dépend ainsi d'aucun état global de handlers.
    records: list[logging.LogRecord] = []

    class _Collector(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            records.append(record)

    collector = _Collector(level=logging.WARNING)
    previous_level = logger.level
    logger.addHandler(collector)
    logger.setLevel(logging.WARNING)
    try:
        assert _change_role(client, csrf, target_id, "admin").status_code == 303
    finally:
        logger.removeHandler(collector)
        logger.setLevel(previous_level)

    # Une redirection 303 est AUSSI ce que renvoie un refus de garde : sans cette
    # vérification, un refus silencieux passerait pour un succès et l'absence de
    # ligne de journal serait imputée à tort au mécanisme de capture.
    assert _snapshot(factory, "cible")["role"] == "admin"

    entries = [r.getMessage() for r in records if "role_changed" in r.getMessage()]
    assert len(entries) == 1
    logged = entries[0]
    assert "actor=sup" in logged
    assert "target=cible" in logged
    assert "from=operateur" in logged
    assert "to=admin" in logged
    hash_prefix = _snapshot(factory, "cible")["password_hash"][:12]
    assert hash_prefix not in logged


# --- Rendu de la page ---------------------------------------------------------


def test_users_page_offers_a_role_selector_per_row(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    _seed_user(factory, "cible", "operateur")
    assert _login(client, "sup")

    html = client.get("/users").text
    assert 'action="/users/change-role"' in html
    assert 'name="role"' in html


def test_last_superadmin_row_keeps_a_read_only_chip(users_client):
    """Aucun sélecteur sur une ligne que les gardes refuseraient de toute façon."""
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    assert _login(client, "sup")

    html = client.get("/users").text
    assert 'action="/users/change-role"' not in html


def test_non_superadmin_never_sees_the_superadmin_option(users_client):
    client, factory = users_client
    _seed_user(factory, "sup", "superadmin")
    _seed_role(factory, "gestionnaire", ("utilisateurs.gerer",))
    _seed_user(factory, "gest", "gestionnaire")
    _seed_user(factory, "cible", "operateur")

    assert _login(client, "sup")
    csrf = _users_csrf(client)
    client.post("/logout", data={"csrf_token": csrf})
    assert _login(client, "gest")

    html = client.get("/users").text
    assert 'value="superadmin"' not in html
