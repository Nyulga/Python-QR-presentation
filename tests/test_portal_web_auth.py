"""Routes ``/client/*`` d'authentification (Lot 3) — tests HTTP bout-en-bout.

``TestClient`` sur la VRAIE app publique (``app.public_main``), services
portail injectés en mémoire via ``set_portal_web_services_for_tests`` (les
sémantiques SQL sont prouvées par ``test_portal_repositories``). Environnement
de test = hors production → cookies SANS préfixe ``__Host-`` ni ``Secure``
(arbitrage A1) : ``apsys-portal`` / ``apsys-portal-csrf``.

Couverture (spec §15 « Sécurité HTTP » — périmètre auth) : portail désactivé,
CSRF double-soumission et jeton lié à la session, message de connexion UNIQUE
(corps identique compte inconnu / mauvais mot de passe), limiteurs IP et
identifiant, cookie de session (attributs, rotation, invalidation), parcours
``force_password_change``, en-têtes no-store/noindex, absence d'OpenAPI.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from datetime import datetime
from types import SimpleNamespace

from starlette.testclient import TestClient

from app.application.portal.asset_access import PortalAssetAccessService
from app.application.portal.audit import PortalAuditService
from app.application.portal.authentication import PortalAuthenticationService
from app.application.portal.catalog import PortalCatalogService
from app.application.portal.sav_requests import PortalSavRequestService
from app.application.portal.sessions import PortalSessionService
from app.core.rate_limit import RateLimiter
from app.portal_web import composition
from app.portal_web.composition import PortalWebServices
from portal_fakes import (
    FakeAccountRepository,
    FakeAssetAccessRepository,
    FakeAuditRepository,
    FakeOrganizationRepository,
    FakeSavRequestRepository,
    FakeSessionRepository,
    MutableClock,
    fake_hash,
)

PASSWORD = "Secret-1234!"
NEW_PASSWORD = "Nouveau-5678?!"
SESSION_COOKIE = "apsys-portal"
CSRF_COOKIE = "apsys-portal-csrf"

_HIDDEN_CSRF_RE = re.compile(r'name="csrf_token" value="([^"]+)"')


def make_web_env(
    *,
    login_ip_attempts: int = 5,
    login_user_attempts: int = 5,
    password_attempts: int = 5,
    search_session_attempts: int = 20,
    search_ip_attempts: int = 40,
    asset_view_session_attempts: int = 60,
    products_list_session_attempts: int = 60,
    products_list_ip_attempts: int = 120,
    delivery_notes_list_session_attempts: int = 60,
    delivery_notes_list_ip_attempts: int = 120,
    delivery_note_detail_session_attempts: int = 60,
    delivery_note_detail_ip_attempts: int = 120,
    # Canal SAV client (lot S8) : mêmes défauts que la configuration réelle.
    sav_session_attempts: int = 5,
    sav_ip_attempts: int = 10,
    sav_max_photos: int = 4,
    sav_photo_max_bytes: int = 8 * 1024 * 1024,
    sav_daily_quota: int = 5,
    inactivity_seconds: int = 1800,
    absolute_seconds: int = 28800,
    force_change: bool = False,
    read_product=None,
    read_bundle=None,
    read_assets=None,
    read_products=None,
    read_delivery_notes=None,
    read_delivery_note_detail=None,
):
    """Environnement portail en mémoire : 1 entreprise, 2 comptes, limiteurs neufs."""
    clock = MutableClock(datetime(2026, 7, 11, 9, 0, 0))
    organizations = FakeOrganizationRepository()
    accounts = FakeAccountRepository(organizations)
    sessions_repo = FakeSessionRepository()
    audit = PortalAuditService(FakeAuditRepository(), clock=clock.now)

    def verify(password: str, stored: str | None) -> bool:
        return stored is not None and stored == fake_hash(password)

    organization = organizations.create(
        public_key="11111111-1111-4111-8111-111111111111",
        display_name="USAP",
        created_by_user_id=None,
    )
    account = accounts.create(
        organization_id=organization.id,
        username_normalized="usap",
        password_hash=fake_hash(PASSWORD),
        force_password_change=force_change,
    )
    second = accounts.create(
        organization_id=organization.id,
        username_normalized="client2",
        password_hash=fake_hash(PASSWORD),
        force_password_change=False,
    )
    access_repo = FakeAssetAccessRepository()
    sav_repo = FakeSavRequestRepository()
    catalog = PortalCatalogService(
        access_repo,
        read_products=read_products or (lambda serials: []),
        read_delivery_notes=read_delivery_notes or (lambda serials: []),
        read_delivery_note_detail=read_delivery_note_detail or (lambda serial, serials: None),
    )
    services = PortalWebServices(
        authentication=PortalAuthenticationService(
            accounts,
            audit,
            verify_password=verify,
            hash_password_func=fake_hash,
            clock=clock.now,
        ),
        sessions=PortalSessionService(
            sessions_repo,
            accounts,
            audit,
            inactivity_seconds=inactivity_seconds,
            absolute_seconds=absolute_seconds,
            clock=clock.now,
        ),
        assets=PortalAssetAccessService(access_repo, audit, clock=clock.now),
        audit=audit,
        organizations=organizations,
        login_ip_limiter=RateLimiter(login_ip_attempts, 900),
        login_user_limiter=RateLimiter(login_user_attempts, 900),
        password_limiter=RateLimiter(password_attempts, 3600),
        search_session_limiter=RateLimiter(search_session_attempts, 600),
        search_ip_limiter=RateLimiter(search_ip_attempts, 600),
        asset_view_session_limiter=RateLimiter(asset_view_session_attempts, 600),
        products_list_session_limiter=RateLimiter(products_list_session_attempts, 600),
        products_list_ip_limiter=RateLimiter(products_list_ip_attempts, 600),
        delivery_notes_list_session_limiter=RateLimiter(delivery_notes_list_session_attempts, 600),
        delivery_notes_list_ip_limiter=RateLimiter(delivery_notes_list_ip_attempts, 600),
        delivery_note_detail_session_limiter=RateLimiter(delivery_note_detail_session_attempts, 600),
        delivery_note_detail_ip_limiter=RateLimiter(delivery_note_detail_ip_attempts, 600),
        catalog=catalog,
        sav_requests=PortalSavRequestService(
            sav_repo,
            audit,
            max_photos=sav_max_photos,
            photo_max_bytes=sav_photo_max_bytes,
            daily_quota=sav_daily_quota,
            clock=clock.now,
        ),
        sav_session_limiter=RateLimiter(sav_session_attempts, 600),
        sav_ip_limiter=RateLimiter(sav_ip_attempts, 600),
        # Lecteurs miroir factices : aucune fiche par défaut (les tests du Lot 4
        # injectent les leurs) — le miroir réel n'est jamais touché ici.
        read_product=read_product or (lambda serial: None),
        read_bundle=read_bundle or (lambda serial: None),
        read_assets=read_assets or (lambda family_id, product=None: {}),
    )
    return SimpleNamespace(
        clock=clock,
        organizations=organizations,
        accounts=accounts,
        sessions_repo=sessions_repo,
        access_repo=access_repo,
        sav_repo=sav_repo,
        services=services,
        organization=organization,
        account=account,
        second_account=second,
    )


@contextmanager
def portal_app(**env_kwargs):
    """App publique avec portail factice injecté ; remis au réel en sortie."""
    env = make_web_env(**env_kwargs)
    composition.set_portal_web_services_for_tests(env.services)
    try:
        from app.public_main import app

        with TestClient(app, base_url="http://localhost", follow_redirects=False) as client:
            yield env, client
    finally:
        composition.set_portal_web_services_for_tests(None)


def do_login(client: TestClient, username: str = "usap", password: str = PASSWORD):
    """GET (pose le cookie CSRF anonyme) puis POST de connexion apparié."""
    client.get("/client/login")
    return client.post(
        "/client/login",
        data={
            "username": username,
            "password": password,
            "csrf_token": client.cookies.get(CSRF_COOKIE, ""),
        },
    )


def session_form_csrf(client: TestClient, page: str = "/client") -> str:
    """Extrait le jeton CSRF lié à la session depuis une page authentifiée."""
    match = _HIDDEN_CSRF_RE.search(client.get(page).text)
    assert match, "champ csrf_token introuvable dans la page authentifiée"
    return match.group(1)


# ---------------------------------------------------------------------------
# Portail désactivé / exposition
# ---------------------------------------------------------------------------


def test_portail_non_configure_routes_404():
    """Sans APSYS_PORTAL_DB_* (ni override), /client* « n'existe pas »."""
    composition.set_portal_web_services_for_tests(None)
    from app.public_main import app

    with TestClient(app, base_url="http://localhost", follow_redirects=False) as client:
        assert client.get("/client/login").status_code == 404
        assert client.get("/client").status_code == 404
        assert client.post("/client/logout").status_code == 404


def test_aucune_route_client_dans_openapi():
    """Spec §8 : aucune route portail dans le schéma (docs restent désactivées)."""
    with portal_app() as (_env, _client):
        from app.public_main import app

        paths = app.openapi().get("paths", {})
        assert not any(path.startswith("/client") for path in paths)


# ---------------------------------------------------------------------------
# Connexion
# ---------------------------------------------------------------------------


def test_page_login_pose_le_cookie_csrf_et_le_champ_correspond():
    with portal_app() as (_env, client):
        response = client.get("/client/login")
        assert response.status_code == 200
        cookie = client.cookies.get(CSRF_COOKIE)
        assert cookie and len(cookie) >= 32
        hidden = _HIDDEN_CSRF_RE.search(response.text)
        assert hidden and hidden.group(1) == cookie


def test_login_sans_csrf_refuse():
    with portal_app() as (_env, client):
        client.get("/client/login")
        response = client.post(
            "/client/login", data={"username": "usap", "password": PASSWORD, "csrf_token": ""}
        )
        assert response.status_code == 403
        assert client.cookies.get(SESSION_COOKIE) is None


def test_login_csrf_depareille_refuse():
    with portal_app() as (_env, client):
        client.get("/client/login")
        response = client.post(
            "/client/login",
            data={"username": "usap", "password": PASSWORD, "csrf_token": "x" * 43},
        )
        assert response.status_code == 403


def test_login_reponse_identique_compte_inconnu_et_mauvais_mot_de_passe():
    """Anti-énumération : CORPS strictement identique (pas seulement le message)."""
    with portal_app() as (_env, client):
        bad_password = do_login(client, "usap", "Mauvais-9999!")
        unknown_account = do_login(client, "fantome", "Mauvais-9999!")
        assert bad_password.status_code == unknown_account.status_code == 200
        assert bad_password.text == unknown_account.text
        assert "Identifiant ou mot de passe incorrect." in bad_password.text


def test_login_succes_cookie_de_session_et_redirection():
    with portal_app() as (_env, client):
        response = do_login(client)
        assert response.status_code == 303
        assert response.headers["location"] == "/client"
        set_cookie = response.headers["set-cookie"]
        assert SESSION_COOKIE + "=" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
        assert "Path=/" in set_cookie
        assert "Max-Age=28800" in set_cookie
        # Hors production : PAS de Secure ni de préfixe __Host- (arbitrage A1).
        assert "Secure" not in set_cookie
        assert "__Host-" not in set_cookie


def test_login_deja_connecte_redirige_vers_espace():
    with portal_app() as (_env, client):
        do_login(client)
        response = client.get("/client/login")
        assert response.status_code == 303
        assert response.headers["location"] == "/client"


def test_rate_limit_ip_sur_la_connexion():
    with portal_app(login_ip_attempts=3) as (_env, client):
        for _ in range(3):
            assert do_login(client, "usap", "Mauvais-9999!").status_code == 200
        blocked = do_login(client, "usap", "Mauvais-9999!")
        assert blocked.status_code == 429
        assert "Trop de tentatives" in blocked.text


def test_rate_limit_par_identifiant_independant_de_l_ip():
    with portal_app(login_ip_attempts=100, login_user_attempts=3) as (_env, client):
        for _ in range(3):
            do_login(client, "usap", "Mauvais-9999!")
        assert do_login(client, "usap", "Mauvais-9999!").status_code == 429
        # Un AUTRE identifiant passe encore : la clé est bien l'identifiant.
        assert do_login(client, "client2", "Mauvais-9999!").status_code == 200


# ---------------------------------------------------------------------------
# Espace client (session)
# ---------------------------------------------------------------------------


def test_espace_sans_session_redirige_vers_login():
    with portal_app() as (_env, client):
        response = client.get("/client")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_espace_avec_session_et_en_tetes_no_store_partout():
    with portal_app() as (_env, client):
        do_login(client)
        page = client.get("/client")
        assert page.status_code == 200
        assert "USAP" in page.text and "usap" in page.text
        # Spec §11 : no-store/noindex sur TOUTES les réponses /client*, y
        # compris la page de connexion (le middleware couvre tout le préfixe).
        for response in (page, client.get("/client/login")):
            assert response.headers["cache-control"] == "no-store"
            assert response.headers["pragma"] == "no-cache"
            assert response.headers["x-robots-tag"] == "noindex, nofollow"
        # Même les REDIRECTIONS (navigateur vierge → 303 login) sont couvertes.
        from app.public_main import app

        with TestClient(app, base_url="http://localhost", follow_redirects=False) as fresh:
            anonymous = fresh.get("/client")
            assert anonymous.status_code == 303
            assert anonymous.headers["cache-control"] == "no-store"
            assert anonymous.headers["x-robots-tag"] == "noindex, nofollow"


def test_session_inactivite_expire_et_redirige():
    with portal_app(inactivity_seconds=300) as (env, client):
        do_login(client)
        assert client.get("/client").status_code == 200
        env.clock.advance(minutes=6)
        response = client.get("/client")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_session_expiration_absolue():
    with portal_app(inactivity_seconds=10**6, absolute_seconds=3600) as (env, client):
        do_login(client)
        env.clock.advance(minutes=61)
        assert client.get("/client").status_code == 303


# ---------------------------------------------------------------------------
# Déconnexion
# ---------------------------------------------------------------------------


def test_logout_revoque_efface_le_cookie_et_protege_par_csrf():
    with portal_app() as (_env, client):
        do_login(client)
        # CSRF invalide sur une session vivante : refus, session intacte.
        assert client.post("/client/logout", data={"csrf_token": "faux"}).status_code == 403
        assert client.get("/client").status_code == 200

        csrf = session_form_csrf(client)
        response = client.post("/client/logout", data={"csrf_token": csrf})
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"
        assert 'apsys-portal=""' in response.headers["set-cookie"]
        assert client.get("/client").status_code == 303  # session bien morte


def test_logout_sans_session_reste_idempotent():
    with portal_app() as (_env, client):
        response = client.post("/client/logout", data={"csrf_token": ""})
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_session_fixation_cookie_arbitraire_non_honore():
    """Résistance à la fixation (audit C5, surface 3) : un cookie de session
    INVENTÉ n'ouvre aucune session, et la connexion émet via ``Set-Cookie`` un
    token NEUF choisi par le serveur — jamais celui présenté par le client."""
    with portal_app() as (_env, client):
        forged = "valeur-de-session-inventee-par-un-attaquant"
        client.cookies.set(SESSION_COOKIE, forged)
        # Avant toute connexion : le cookie forgé ne vaut rien (303 login).
        assert client.get("/client").status_code == 303
        # Connexion réelle : le serveur pose un token ALÉATOIRE via Set-Cookie ;
        # la valeur forgée ne devient JAMAIS l'identifiant de session.
        login = do_login(client)
        set_cookie = login.headers["set-cookie"]
        assert f"{SESSION_COOKIE}=" in set_cookie
        assert forged not in set_cookie


def test_rejeu_cookie_revoque_apres_logout_refuse():
    """Rejeu d'un cookie révoqué (audit C5, surface 3) : rejouer le cookie
    d'une session déconnectée ne rouvre jamais l'accès — la révocation est
    revérifiée à CHAQUE requête, pas seulement effacée côté navigateur."""
    with portal_app() as (_env, client):
        do_login(client)
        token = client.cookies.get(SESSION_COOKIE)
        assert client.get("/client").status_code == 200
        csrf = session_form_csrf(client)
        assert client.post("/client/logout", data={"csrf_token": csrf}).status_code == 303
        # Un attaquant qui aurait capturé le cookie le rejoue : refus (session
        # bien révoquée en base, pas seulement oubliée du navigateur).
        client.cookies.set(SESSION_COOKIE, token)
        assert client.get("/client").status_code == 303


# ---------------------------------------------------------------------------
# Changement de mot de passe (dont première connexion)
# ---------------------------------------------------------------------------


def test_premiere_connexion_force_le_changement_partout():
    with portal_app(force_change=True) as (_env, client):
        landing = do_login(client)
        assert landing.status_code == 303
        assert landing.headers["location"] == "/client/password"
        # Tant que le temporaire n'est pas remplacé, /client redirige aussi.
        assert client.get("/client").headers["location"] == "/client/password"
        page = client.get("/client/password")
        assert page.status_code == 200
        assert "temporaire doit" in page.text


def test_changement_confirmation_differente_refuse():
    with portal_app() as (_env, client):
        do_login(client)
        csrf = session_form_csrf(client, "/client/password")
        response = client.post(
            "/client/password",
            data={
                "current_password": PASSWORD,
                "new_password": NEW_PASSWORD,
                "new_password_confirm": NEW_PASSWORD + "x",
                "csrf_token": csrf,
            },
        )
        assert response.status_code == 200
        assert "confirmation ne correspond pas" in response.text


def test_changement_mot_de_passe_faible_griefs_affiches():
    with portal_app() as (_env, client):
        do_login(client)
        csrf = session_form_csrf(client, "/client/password")
        response = client.post(
            "/client/password",
            data={
                "current_password": PASSWORD,
                "new_password": "court",
                "new_password_confirm": "court",
                "csrf_token": csrf,
            },
        )
        assert "refus" in response.text and "12 caracteres minimum" in response.text


def test_changement_mot_de_passe_actuel_incorrect():
    with portal_app() as (_env, client):
        do_login(client)
        csrf = session_form_csrf(client, "/client/password")
        response = client.post(
            "/client/password",
            data={
                "current_password": "Faux-Actuel-1!",
                "new_password": NEW_PASSWORD,
                "new_password_confirm": NEW_PASSWORD,
                "csrf_token": csrf,
            },
        )
        assert "Mot de passe actuel incorrect." in response.text


def test_changement_succes_rotation_et_ancienne_session_morte():
    with portal_app() as (_env, client):
        do_login(client)
        old_token = client.cookies.get(SESSION_COOKIE)
        csrf = session_form_csrf(client, "/client/password")
        response = client.post(
            "/client/password",
            data={
                "current_password": PASSWORD,
                "new_password": NEW_PASSWORD,
                "new_password_confirm": NEW_PASSWORD,
                "csrf_token": csrf,
            },
        )
        assert response.status_code == 303
        assert response.headers["location"] == "/client?changed=1"
        new_token = client.cookies.get(SESSION_COOKIE)
        assert new_token and new_token != old_token

        confirmation = client.get("/client?changed=1")
        assert "bien" in confirmation.text  # bandeau de confirmation

        # L'ANCIEN token est mort (session_version bumpée + rotation).
        client.cookies.set(SESSION_COOKIE, old_token)
        assert client.get("/client").status_code == 303

        # Reconnexion : l'ancien mot de passe ne passe plus, le nouveau oui.
        client.cookies.delete(SESSION_COOKIE)
        assert "Identifiant ou mot de passe incorrect." in do_login(client, "usap", PASSWORD).text
        assert do_login(client, "usap", NEW_PASSWORD).status_code == 303


def test_changement_csrf_lie_a_la_session_pas_reutilisable():
    """Un jeton volé sur la session A ne vaut rien sur la session B (spec §10.3)."""
    with portal_app() as (_env, client_a):
        do_login(client_a)
        csrf_a = session_form_csrf(client_a)

        from app.public_main import app

        with TestClient(app, base_url="http://localhost", follow_redirects=False) as client_b:
            do_login(client_b, "client2", PASSWORD)
            response = client_b.post(
                "/client/password",
                data={
                    "current_password": PASSWORD,
                    "new_password": NEW_PASSWORD,
                    "new_password_confirm": NEW_PASSWORD,
                    "csrf_token": csrf_a,
                },
            )
            assert response.status_code == 403


def test_rate_limit_changement_par_session():
    with portal_app(password_attempts=2) as (_env, client):
        do_login(client)
        csrf = session_form_csrf(client, "/client/password")
        payload = {
            "current_password": "Faux-Actuel-1!",
            "new_password": NEW_PASSWORD,
            "new_password_confirm": NEW_PASSWORD,
            "csrf_token": csrf,
        }
        assert client.post("/client/password", data=payload).status_code == 200
        assert client.post("/client/password", data=payload).status_code == 200
        blocked = client.post("/client/password", data=payload)
        assert blocked.status_code == 429
        assert "Trop de tentatives" in blocked.text
