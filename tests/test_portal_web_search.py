"""Recherche par série + fiche portail (``/client/search``, ``/client/assets``) — Lot 4.

Bout-en-bout sur la vraie app publique (helpers ``portal_app``/``do_login``
partagés avec ``test_portal_web_auth``) ; lecteurs miroir INJECTÉS (fiches
factices piégées avec des tokens QR pour prouver la sanitisation A9).

Couverture (spec §15 « Autorisation produit et bundle » + « Sécurité HTTP ») :
POST/Redirect/GET sans série en URL, UN SEUL chemin générique (inexistant /
autre entreprise / révoqué / refus de débit / miroir non synchronisé),
revérification du droit au GET de la fiche, aucune fuite de token dans le HTML,
liens ``/product?sn=`` coupés sur la fiche bundle portail, home publique sans
recherche anonyme (cutover 410 intact).
"""

from __future__ import annotations

from app.portal_web.fiche import sanitize_public_bundle, sanitize_public_product
from test_portal_web_auth import (
    do_login,
    portal_app,
    session_form_csrf,
)

PRODUCT_SERIAL = "MUZA-000189"
BUNDLE_SERIAL = "BDL000002"

# Fiches factices VOLONTAIREMENT piégées : tokens présents partout où une
# synchro future pourrait en glisser — rien ne doit atteindre le HTML (A9).
PRODUCT_FICHE = {
    "serial": PRODUCT_SERIAL,
    "product_family_id": 4,
    "public_token": "TOKEN-PRODUIT-SECRET",
    "qr_url": "https://services.example/p/TOKEN-PRODUIT-SECRET",
    "values": {
        "serial": PRODUCT_SERIAL,
        "product_family": "Muza",
        "sous_ensemble": "Driver",
        "public_token": "TOKEN-PRODUIT-SECRET",
    },
    "payload": [
        {"key": "serial", "label": "Numero de serie", "value": PRODUCT_SERIAL},
        {"key": "product_family", "label": "Produit", "value": "Muza"},
        {"key": "qr_url", "label": "QR", "value": "https://services.example/p/TOKEN-PRODUIT-SECRET"},
    ],
    "nameplate": None,
    "synced_at": None,
}
BUNDLE_FICHE = {
    "serial": BUNDLE_SERIAL,
    "label": "CMD-77",
    "public_token": "TOKEN-BUNDLE-SECRET",
    "items": [
        {
            "product_serial": PRODUCT_SERIAL,
            "serial": PRODUCT_SERIAL,
            "product_family": "Muza",
            "sous_ensemble": "Driver",
            "date_fab": "2026-01",
            "public_token": "TOKEN-ITEM-SECRET",
        }
    ],
    "family_ids": [4],
    "visible_fields": [
        {"key": "product_serial", "label": "Numero de serie"},
        {"key": "product_family", "label": "Produit"},
        {"key": "public_token", "label": "Jeton"},  # colonne piégée : à couper
    ],
    "synced_at": None,
}


def readers() -> dict:
    """Lecteurs miroir factices injectés dans la composition."""
    return {
        "read_product": lambda serial: dict(PRODUCT_FICHE) if serial == PRODUCT_SERIAL else None,
        "read_bundle": lambda serial: dict(BUNDLE_FICHE) if serial == BUNDLE_SERIAL else None,
    }


def grant_product(env, organization=None):
    return env.services.assets.grant(
        (organization or env.organization).id, "product", PRODUCT_SERIAL
    )


def search(client, serial: str, *, csrf: str | None = None):
    return client.post(
        "/client/search",
        data={"serial": serial, "csrf_token": csrf or session_form_csrf(client)},
    )


# ---------------------------------------------------------------------------
# Recherche (POST /client/search)
# ---------------------------------------------------------------------------


def test_search_sans_session_redirige_vers_login():
    with portal_app() as (_env, client):
        response = client.post("/client/search", data={"serial": PRODUCT_SERIAL})
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_search_csrf_invalide_refuse():
    with portal_app() as (env, client):
        grant_product(env)
        do_login(client)
        response = client.post(
            "/client/search", data={"serial": PRODUCT_SERIAL, "csrf_token": "faux"}
        )
        assert response.status_code == 403


def test_search_introuvable_redirection_et_message_generiques():
    with portal_app() as (_env, client):
        do_login(client)
        response = search(client, "INCONNUE-42")
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"
        home = client.get("/client?result=notfound")
        assert "Produit introuvable ou non accessible." in home.text
        # Et surtout : la série cherchée n'apparaît nulle part (ni URL ni page).
        assert "INCONNUE-42" not in response.headers["location"]
        assert "INCONNUE-42" not in home.text


def test_search_serie_d_une_autre_entreprise_indistinguable():
    with portal_app() as (env, client):
        other = env.organizations.create(
            public_key="22222222-2222-4222-8222-222222222222",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        grant_product(env, organization=other)  # le droit existe… chez l'AUTRE
        do_login(client)
        response = search(client, PRODUCT_SERIAL)
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"


def test_search_droit_revoque_indistinguable():
    with portal_app() as (env, client):
        access = grant_product(env)
        env.services.assets.revoke(access.id, organization_id=env.organization.id)
        do_login(client)
        assert search(client, PRODUCT_SERIAL).headers["location"] == "/client?result=notfound"


def test_search_succes_redirige_vers_identifiant_opaque_et_normalise():
    with portal_app() as (env, client):
        access = grant_product(env)
        do_login(client)
        response = search(client, "  muza-000189  ")  # normalisation au passage
        assert response.status_code == 303
        location = response.headers["location"]
        assert location == f"/client/assets/{access.portal_asset_id}"
        assert PRODUCT_SERIAL not in location  # jamais la série en URL (spec §8)


def test_search_rate_limit_reponse_generique_meme_pour_un_droit_valide():
    with portal_app(search_session_attempts=2, **readers()) as (env, client):
        grant_product(env)
        do_login(client)
        csrf = session_form_csrf(client)
        assert search(client, PRODUCT_SERIAL, csrf=csrf).status_code == 303
        assert search(client, PRODUCT_SERIAL, csrf=csrf).status_code == 303
        # 3e recherche : refus de débit → MÊME redirection que « introuvable »,
        # alors que le droit est parfaitement valide (anti-énumération §11).
        blocked = search(client, PRODUCT_SERIAL, csrf=csrf)
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/client?result=notfound"


def test_search_force_password_change_bloque():
    with portal_app(force_change=True, **readers()) as (env, client):
        grant_product(env)
        do_login(client)
        response = client.post(
            "/client/search", data={"serial": PRODUCT_SERIAL, "csrf_token": "x"}
        )
        assert response.status_code == 303
        assert response.headers["location"] == "/client/password"


# ---------------------------------------------------------------------------
# Fiche (GET /client/assets/{portal_asset_id})
# ---------------------------------------------------------------------------


def test_fiche_produit_autorisee_rendue_sans_aucun_token():
    with portal_app(**readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        page = client.get(f"/client/assets/{access.portal_asset_id}")
        assert page.status_code == 200
        # Mission fiche-plaque unique (D1, décision PO 2026-07-24) : la plaque est
        # désormais la surface UNIQUE — les mini-cartes de champs publics sont
        # retirées de product/show.html, y compris pour l'espace client portail
        # (même vue mirror_public). Le n° de série et le sous-ensemble « Driver »
        # restent rendus par le hero ; « Muza » (product_family) n'apparaissait
        # QUE dans les cartes retirées et ne s'affiche donc plus ici (attendu).
        assert PRODUCT_SERIAL in page.text and "Driver" in page.text
        # A9 : AUCUN token QR ni URL de QR dans le HTML (top/values/payload piégés).
        assert "TOKEN-" not in page.text
        assert "services.example" not in page.text


def test_fiche_usage_normal_reste_intact_sous_la_borne():
    """Durcissement C7 point 2 : plusieurs affichages consécutifs LÉGITIMES
    (navigation normale : rechargement, retour arrière) restent tous servis
    tant que la borne par session n'est pas atteinte — le limiteur ne doit
    JAMAIS gêner un usage normal."""
    with portal_app(asset_view_session_attempts=3, **readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        url = f"/client/assets/{access.portal_asset_id}"
        assert client.get(url).status_code == 200
        assert client.get(url).status_code == 200
        assert client.get(url).status_code == 200


def test_fiche_rate_limit_reponse_generique_meme_pour_un_droit_valide():
    """Durcissement C7 point 2 (arbitrage coordinateur post-C5, backlog point 5) :
    au-delà de la borne PAR SESSION, l'affichage de fiche répond par la MÊME
    redirection générique que « introuvable » — jamais un 429 distinctif côté
    client (anti-énumération, même patron que la recherche), alors que le
    droit est parfaitement valide."""
    with portal_app(asset_view_session_attempts=2, **readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        url = f"/client/assets/{access.portal_asset_id}"
        assert client.get(url).status_code == 200
        assert client.get(url).status_code == 200
        # 3e affichage : refus de débit -> MÊME redirection que « introuvable ».
        blocked = client.get(url)
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/client?result=notfound"


def test_fiche_refus_uniforme_inconnu_autre_entreprise_revoque():
    with portal_app(**readers()) as (env, client):
        other = env.organizations.create(
            public_key="33333333-3333-4333-8333-333333333333",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        other_access = grant_product(env, organization=other)
        revoked = env.services.assets.grant(env.organization.id, "product", "REVOQUEE-1")
        env.services.assets.revoke(revoked.id, organization_id=env.organization.id)
        do_login(client)

        responses = [
            client.get("/client/assets/00000000-0000-4000-8000-000000000000"),
            client.get(f"/client/assets/{other_access.portal_asset_id}"),
            client.get(f"/client/assets/{revoked.portal_asset_id}"),
        ]
        for response in responses:
            assert response.status_code == 303
            assert response.headers["location"] == "/client?result=notfound"


def test_revocation_immediate_mid_session_tombe_a_la_requete_suivante():
    """Révocation immédiate (audit C5, surface 8) : un droit révoqué PENDANT
    une session active rend la fiche — accessible à l'instant t — générique dès
    la requête SUIVANTE (spec §8 : le droit est revérifié à chaque affichage),
    sans casser la session elle-même."""
    with portal_app(**readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        url = f"/client/assets/{access.portal_asset_id}"
        assert client.get(url).status_code == 200  # droit actif : fiche rendue
        # L'admin révoque le droit alors que la session client reste vivante.
        env.services.assets.revoke(access.id, organization_id=env.organization.id)
        # Requête suivante, MÊME URL opaque, MÊME session : refus générique.
        response = client.get(url)
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"
        # La session n'est PAS cassée par la perte du droit : l'espace reste ouvert.
        assert client.get("/client").status_code == 200


def test_fiche_sans_session_redirige_login():
    with portal_app(**readers()) as (env, client):
        access = grant_product(env)
        response = client.get(f"/client/assets/{access.portal_asset_id}")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_fiche_droit_sans_fiche_miroir_redirection_generique():
    """Droit posé mais miroir pas (encore) synchronisé : générique, pas de 500."""
    with portal_app(**readers()) as (env, client):
        orphan = env.services.assets.grant(env.organization.id, "product", "SANS-MIROIR-1")
        do_login(client)
        response = client.get(f"/client/assets/{orphan.portal_asset_id}")
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"


def test_fiche_bundle_liens_coupes_et_colonne_piegee_absente():
    with portal_app(**readers()) as (env, client):
        access = env.services.assets.grant(env.organization.id, "bundle", BUNDLE_SERIAL)
        do_login(client)
        page = client.get(f"/client/assets/{access.portal_asset_id}")
        assert page.status_code == 200
        assert BUNDLE_SERIAL in page.text and "CMD-77" in page.text
        # Le produit membre est affiché en TEXTE : jamais de lien /product?sn=
        # (la série ne doit pas finir dans une URL — spec §8).
        assert PRODUCT_SERIAL in page.text
        assert 'href="/product' not in page.text
        # A9 : tokens absents (bundle, item) et colonne « Jeton » coupée.
        assert "TOKEN-" not in page.text
        assert "Jeton" not in page.text


# ---------------------------------------------------------------------------
# Pages d'accueil (portail et publique)
# ---------------------------------------------------------------------------


def test_home_portail_contient_le_formulaire_de_recherche():
    with portal_app() as (_env, client):
        do_login(client)
        page = client.get("/client")
        assert 'action="/client/search"' in page.text
        assert 'name="serial"' in page.text


def test_home_publique_sans_champ_sn_et_lien_espace_client():
    """Spec §9.1 : pas de champ anonyme ``sn`` sur l'accueil, lien espace client.

    Depuis la refonte v1.31.0 les anciennes URL ``?sn=`` ne renvoient plus 410
    mais une redirection série→jeton (303) ou un 404 générique (ici miroir non
    configuré → série non résolue → 404, jamais 410).
    """
    with portal_app() as (_env, client):
        home = client.get("/")
        assert home.status_code == 200
        assert 'name="sn"' not in home.text  # plus de recherche anonyme par ?sn=
        assert "/client/login" in home.text
        assert "espace client" in home.text.lower()
        # Rétrocompat : ancienne URL ?sn= → plus de 410 (série non résolue → 404).
        assert client.get("/", params={"sn": "AA0001"}, follow_redirects=False).status_code == 404
        assert client.get("/lookup", params={"sn": "AA0001"}, follow_redirects=False).status_code == 404


# ---------------------------------------------------------------------------
# Sanitisation (unitaires)
# ---------------------------------------------------------------------------


def test_sanitize_public_product_expurge_partout():
    clean = sanitize_public_product(PRODUCT_FICHE)
    assert "public_token" not in clean and "qr_url" not in clean
    assert "public_token" not in clean["values"]
    assert all(item["key"] not in ("public_token", "qr_url") for item in clean["payload"])
    # Les champs légitimes survivent.
    assert clean["values"]["product_family"] == "Muza"
    assert any(item["key"] == "serial" for item in clean["payload"])
    # L'original n'est pas muté (copies).
    assert "public_token" in PRODUCT_FICHE


def test_sanitize_public_bundle_expurge_items_et_colonnes():
    clean = sanitize_public_bundle(BUNDLE_FICHE)
    assert "public_token" not in clean
    assert all("public_token" not in item for item in clean["items"])
    assert all(field["key"] != "public_token" for field in clean["visible_fields"])
    assert clean["items"][0]["product_serial"] == PRODUCT_SERIAL
    assert "public_token" in BUNDLE_FICHE  # original intact
