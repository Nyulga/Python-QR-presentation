"""Routes ``/client/products``, ``/client/delivery-notes[/{serial}]`` (Lot 4)
— tests HTTP bout-en-bout.

``TestClient`` sur la vraie app publique, lecteurs miroir INJECTÉS via
``portal_app(read_products=..., read_delivery_notes=..., read_delivery_note_detail=...)``
(helpers partagés avec ``test_portal_web_auth``/``test_portal_web_search``).

Couverture (brief Lot 4) : multi-tenant (liste ET détail), anti-énumération
(BL inexistant = inaccessible = même réponse), aucune colonne non publiée dans
le HTML rendu, tri/filtre/pagination, rate-limit, parcours liste → détail →
fiche produit par id opaque, non-régression recherche/fiche existantes.
"""

from __future__ import annotations

from test_portal_web_auth import do_login, portal_app, session_form_csrf
from test_portal_web_search import PRODUCT_SERIAL, grant_product

PRODUCTS_MIRROR = [
    {
        "serial": "MUZA-000189",
        "values": {"serial": "MUZA-000189", "product_family": "Muza"},
        "visible_fields": [
            {"key": "serial", "label": "Numero de serie"},
            {"key": "product_family", "label": "Produit"},
        ],
    },
    {
        "serial": "ZEN-000200",
        "values": {"serial": "ZEN-000200", "product_family": "Zenith", "secret": "LEAK-ME"},
        "visible_fields": [
            {"key": "serial", "label": "Numero de serie"},
            {"key": "product_family", "label": "Produit"},
        ],
    },
]

NOTE_HEADER = {
    "serial": "BL-1000",
    "header_fields": [{"key": "order_number", "label": "N&deg; commande", "value": "CMD-42"}],
    "line_columns": [{"key": "product_family", "label": "Produit"}],
    "bundles": [],
    "accessible_line_count": 1,
}

NOTE_DETAIL = {
    "serial": "BL-1000",
    "header_fields": [{"key": "order_number", "label": "N° commande", "value": "CMD-42"}],
    "line_columns": [{"key": "product_family", "label": "Produit"}],
    "lines": [
        {
            "values": {"product_family": "Muza"},
            "bundle_serial": "",
            "normalized_serial": "MUZA-000189",
        }
    ],
    "bundles": [],
}


def catalog_readers(**overrides):
    defaults = dict(
        read_products=lambda serials: [p for p in PRODUCTS_MIRROR if p["serial"] in serials],
        read_delivery_notes=lambda serials: [NOTE_HEADER],
        read_delivery_note_detail=lambda serial, serials: (
            NOTE_DETAIL if serial == "BL-1000" else None
        ),
    )
    defaults.update(overrides)
    return defaults


# ---------------------------------------------------------------------------
# Onglet Produits
# ---------------------------------------------------------------------------


def test_produits_sans_session_redirige_login():
    with portal_app(**catalog_readers()) as (_env, client):
        response = client.get("/client/products")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_produits_force_password_change_bloque():
    with portal_app(force_change=True, **catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        response = client.get("/client/products")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/password"


def test_produits_liste_les_series_accessibles_uniquement():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)  # MUZA-000189 seulement
        do_login(client)
        page = client.get("/client/products")
        assert page.status_code == 200
        assert "MUZA-000189" in page.text
        assert "ZEN-000200" not in page.text


def test_produits_colonne_non_publiee_absente_du_html():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)
        access2 = env.services.assets.grant(env.organization.id, "product", "ZEN-000200")
        assert access2 is not None
        do_login(client)
        page = client.get("/client/products")
        assert "LEAK-ME" not in page.text
        assert "secret" not in page.text.lower() or "LEAK-ME" not in page.text


def test_produits_lien_fiche_utilise_id_opaque():
    with portal_app(**catalog_readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        page = client.get("/client/products")
        assert f"/client/assets/{access.portal_asset_id}" in page.text
        assert "sn=" not in page.text


def test_produits_recherche_filtre_sur_colonnes_publiees():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)
        env.services.assets.grant(env.organization.id, "product", "ZEN-000200")
        do_login(client)
        page = client.get("/client/products", params={"q": "Zenith"})
        assert "ZEN-000200" in page.text
        assert "MUZA-000189" not in page.text


def test_produits_multi_tenant_isole():
    with portal_app(**catalog_readers()) as (env, client):
        other = env.organizations.create(
            public_key="44444444-4444-4444-8444-444444444444",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        grant_product(env, organization=other)  # MUZA chez l'autre entreprise
        do_login(client)  # connecté sur env.organization
        page = client.get("/client/products")
        assert "MUZA-000189" not in page.text
        assert "Aucun produit" in page.text


def test_produits_rate_limit_reponse_generique():
    with portal_app(products_list_session_attempts=1, **catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        assert client.get("/client/products").status_code == 200
        blocked = client.get("/client/products")
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/client?result=notfound"


# ---------------------------------------------------------------------------
# Onglet Bons de livraison
# ---------------------------------------------------------------------------


def test_bl_sans_session_redirige_login():
    with portal_app(**catalog_readers()) as (_env, client):
        response = client.get("/client/delivery-notes")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_bl_liste_les_bons_visibles():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        page = client.get("/client/delivery-notes")
        assert page.status_code == 200
        assert "BL-1000" in page.text
        assert "CMD-42" in page.text


def test_bl_liste_vide_sans_droit_produit():
    with portal_app(**catalog_readers()) as (env, client):
        do_login(client)  # aucun produit rattaché → aucun BL visible
        page = client.get("/client/delivery-notes")
        assert "BL-1000" not in page.text


def test_bl_lien_detail_utilise_le_numero_publiable():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        page = client.get("/client/delivery-notes")
        assert "/client/delivery-notes/BL-1000" in page.text


def test_bl_rate_limit_reponse_generique():
    with portal_app(delivery_notes_list_session_attempts=1, **catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        assert client.get("/client/delivery-notes").status_code == 200
        blocked = client.get("/client/delivery-notes")
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/client?result=notfound"


# ---------------------------------------------------------------------------
# Détail BL
# ---------------------------------------------------------------------------


def test_detail_bl_sans_session_redirige_login():
    with portal_app(**catalog_readers()) as (_env, client):
        response = client.get("/client/delivery-notes/BL-1000")
        assert response.status_code == 303
        assert response.headers["location"] == "/client/login"


def test_detail_bl_rendu_avec_lien_produit_par_id_opaque():
    with portal_app(**catalog_readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        page = client.get("/client/delivery-notes/BL-1000")
        assert page.status_code == 200
        assert "CMD-42" in page.text
        assert "Muza" in page.text
        assert f"/client/assets/{access.portal_asset_id}" in page.text
        # La série produit ne doit JAMAIS apparaître dans le HTML détail BL.
        assert PRODUCT_SERIAL not in page.text


def test_detail_bl_inexistant_redirection_generique():
    with portal_app(**catalog_readers()) as (env, client):
        grant_product(env)
        do_login(client)
        response = client.get("/client/delivery-notes/BL-INCONNU")
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"


def test_detail_bl_sans_droit_produit_redirection_generique_identique():
    """Anti-énumération : BL existant mais entreprise sans AUCUN produit
    accessible (donc aucune ligne visible) → MÊME redirection que « inexistant »."""
    with portal_app(**catalog_readers()) as (env, client):
        do_login(client)  # aucun grant
        response = client.get("/client/delivery-notes/BL-1000")
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"


def test_detail_bl_autre_entreprise_meme_redirection():
    with portal_app(**catalog_readers()) as (env, client):
        other = env.organizations.create(
            public_key="55555555-5555-4555-8555-555555555555",
            display_name="AUTRE",
            created_by_user_id=None,
        )
        grant_product(env, organization=other)
        do_login(client)  # connecté sur env.organization, sans droit
        response = client.get("/client/delivery-notes/BL-1000")
        assert response.status_code == 303
        assert response.headers["location"] == "/client?result=notfound"


def test_detail_bl_rate_limit_reponse_generique():
    with portal_app(
        delivery_note_detail_session_attempts=1, **catalog_readers()
    ) as (env, client):
        grant_product(env)
        do_login(client)
        assert client.get("/client/delivery-notes/BL-1000").status_code == 200
        blocked = client.get("/client/delivery-notes/BL-1000")
        assert blocked.status_code == 303
        assert blocked.headers["location"] == "/client?result=notfound"


# ---------------------------------------------------------------------------
# Parcours complet + non-régression
# ---------------------------------------------------------------------------


def test_parcours_liste_produits_puis_fiche():
    with portal_app(**catalog_readers(), read_product=lambda serial: (
        {
            "serial": PRODUCT_SERIAL,
            "product_family_id": 4,
            "values": {"serial": PRODUCT_SERIAL, "product_family": "Muza"},
            "payload": [{"key": "serial", "label": "Numero de serie", "value": PRODUCT_SERIAL}],
            "nameplate": None,
            "synced_at": None,
        }
        if serial == PRODUCT_SERIAL
        else None
    )) as (env, client):
        access = grant_product(env)
        do_login(client)
        products_page = client.get("/client/products")
        assert f"/client/assets/{access.portal_asset_id}" in products_page.text
        fiche = client.get(f"/client/assets/{access.portal_asset_id}")
        assert fiche.status_code == 200
        assert "Muza" in fiche.text


def test_navigation_onglets_presente_sur_l_accueil():
    with portal_app(**catalog_readers()) as (_env, client):
        do_login(client)
        home = client.get("/client")
        assert 'href="/client/products"' in home.text
        assert 'href="/client/delivery-notes"' in home.text


def test_non_regression_recherche_toujours_fonctionnelle():
    with portal_app(**catalog_readers()) as (env, client):
        access = grant_product(env)
        do_login(client)
        csrf = session_form_csrf(client)
        response = client.post(
            "/client/search", data={"serial": PRODUCT_SERIAL, "csrf_token": csrf}
        )
        assert response.status_code == 303
        assert response.headers["location"] == f"/client/assets/{access.portal_asset_id}"
