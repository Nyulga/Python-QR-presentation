"""``PortalCatalogService`` — unitaires sur fakes (Lot 4, espace client).

Couvre : filtrage par droits ACTIFS uniquement (produits/BL), colonnes =
UNIQUEMENT la liste blanche publiée (``visible_fields``/``header_fields``),
recherche/tri/pagination en mémoire, résolution des liens produits/bundles du
détail BL par id opaque (jamais la série), anti-énumération (organisation sans
droit → listes vides / détail ``None``).
"""

from __future__ import annotations

from datetime import datetime

from app.application.portal.catalog import PortalCatalogService
from portal_fakes import FakeAssetAccessRepository

ORG = 1
OTHER_ORG = 2


def _access():
    return FakeAssetAccessRepository()


def _grant(access, organization_id, asset_type, serial, portal_asset_id):
    access.grant(
        organization_id=organization_id,
        asset_type=asset_type,
        normalized_serial=serial,
        portal_asset_id=portal_asset_id,
        source_asset_reference=None,
        granted_at=datetime(2026, 7, 22, 9, 0, 0),
    )


PRODUCTS_MIRROR = {
    "AA0001": {
        "serial": "AA0001",
        "values": {"serial": "AA0001", "product_family": "Muza", "sous_ensemble": "Driver"},
        "visible_fields": [
            {"key": "serial", "label": "Numero de serie"},
            {"key": "product_family", "label": "Produit"},
        ],
    },
    "AA0002": {
        "serial": "AA0002",
        "values": {"serial": "AA0002", "product_family": "Zenith", "sous_ensemble": "Caisson"},
        "visible_fields": [
            {"key": "serial", "label": "Numero de serie"},
            {"key": "product_family", "label": "Produit"},
        ],
        # Colonne hors liste blanche (piégée) : ne doit JAMAIS apparaître.
        "secret_family": "SECRET-FAMILY-LEAK",
    },
    "BB9999": {  # série d'une AUTRE entreprise : ne doit jamais transiter
        "serial": "BB9999",
        "values": {"serial": "BB9999", "product_family": "Intrus"},
        "visible_fields": [{"key": "serial", "label": "Numero de serie"}],
    },
}


def make_catalog(*, products=None, notes=None, detail=None):
    access = _access()

    def read_products(serials):
        return [PRODUCTS_MIRROR[s] for s in serials if s in PRODUCTS_MIRROR] if products is None else products

    def read_notes(serials):
        return notes or []

    def read_detail(serial, serials):
        return detail

    return access, PortalCatalogService(
        access,
        read_products=read_products,
        read_delivery_notes=read_notes,
        read_delivery_note_detail=read_detail,
    )


# ---------------------------------------------------------------------------
# Produits
# ---------------------------------------------------------------------------


def test_liste_produits_vide_sans_droit_actif():
    access, catalog = make_catalog()
    result = catalog.list_products(ORG)
    assert result.rows == []
    assert result.total == 0
    assert result.columns == []


def test_liste_produits_colonnes_limitees_a_la_liste_blanche():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    _grant(access, ORG, "product", "AA0002", "pid-2")
    result = catalog.list_products(ORG)
    keys = {c.key for c in result.columns}
    assert keys == {"serial", "product_family"}
    # La colonne "piégée" hors liste blanche n'apparaît NULLE PART.
    rendered = " ".join(v for row in result.rows for v in row.values.values())
    assert "SECRET-FAMILY-LEAK" not in rendered
    assert "secret_family" not in keys


def test_liste_produits_multi_tenant_ne_voit_que_ses_series():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    _grant(access, OTHER_ORG, "product", "BB9999", "pid-9")
    result = catalog.list_products(ORG)
    assert [row.values["serial"] for row in result.rows] == ["AA0001"]
    assert "BB9999" not in " ".join(v for row in result.rows for v in row.values.values())


def test_liste_produits_recherche_sur_colonnes_publiees():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    _grant(access, ORG, "product", "AA0002", "pid-2")
    result = catalog.list_products(ORG, search="zenith")
    assert [row.values["serial"] for row in result.rows] == ["AA0002"]


def test_liste_produits_tri_colonne_asc_et_desc():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    _grant(access, ORG, "product", "AA0002", "pid-2")
    asc = catalog.list_products(ORG, sort="product_family", direction="asc")
    desc = catalog.list_products(ORG, sort="product_family", direction="desc")
    assert [r.values["product_family"] for r in asc.rows] == ["Muza", "Zenith"]
    assert [r.values["product_family"] for r in desc.rows] == ["Zenith", "Muza"]


def test_liste_produits_tri_sur_colonne_inconnue_retombe_sur_serial():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    result = catalog.list_products(ORG, sort="colonne-inexistante")
    assert result.sort == "serial"


def test_liste_produits_pagination():
    access = _access()
    products = []
    for i in range(1, 61):  # 60 produits accessibles → 2 pages (50 + 10)
        serial = f"AA{i:04d}"
        products.append(
            {
                "serial": serial,
                "values": {"serial": serial, "product_family": "Muza"},
                "visible_fields": [
                    {"key": "serial", "label": "Numero de serie"},
                    {"key": "product_family", "label": "Produit"},
                ],
            }
        )
        _grant(access, ORG, "product", serial, f"pid-{i}")

    catalog = PortalCatalogService(
        access,
        read_products=lambda serials: [p for p in products if p["serial"] in serials],
        read_delivery_notes=lambda serials: [],
        read_delivery_note_detail=lambda serial, serials: None,
    )
    page1 = catalog.list_products(ORG, sort="serial", page=1)
    page2 = catalog.list_products(ORG, sort="serial", page=2)
    assert page1.total == 60
    assert page1.total_pages == 2
    assert len(page1.rows) == 50
    assert len(page2.rows) == 10
    assert page1.rows[0].values["serial"] != page2.rows[0].values["serial"]


def test_liste_produits_page_hors_bornes_retombe_sur_derniere_page():
    access, catalog = make_catalog()
    _grant(access, ORG, "product", "AA0001", "pid-1")
    result = catalog.list_products(ORG, page=999)
    assert result.page == 1  # une seule page dispo


# ---------------------------------------------------------------------------
# Bons de livraison
# ---------------------------------------------------------------------------

NOTE_VISIBLE = {
    "serial": "BL-1",
    "header_fields": [{"key": "order_number", "label": "N° commande", "value": "CMD-1"}],
    "line_columns": [{"key": "product_family", "label": "Produit"}],
    "bundles": [],
    "accessible_line_count": 2,
}
NOTE_OTHER = {
    "serial": "BL-2",
    "header_fields": [{"key": "order_number", "label": "N° commande", "value": "CMD-2"}],
    "line_columns": [],
    "bundles": [],
    "accessible_line_count": 1,
}


def test_liste_bl_vide_sans_droit_actif():
    access, catalog = make_catalog()
    result = catalog.list_delivery_notes(ORG)
    assert result.rows == []


def test_liste_bl_recherche_et_tri():
    access, catalog = make_catalog(notes=[NOTE_VISIBLE, NOTE_OTHER])
    _grant(access, ORG, "product", "AA0001", "pid-1")
    result = catalog.list_delivery_notes(ORG, search="CMD-2")
    assert [row.serial for row in result.rows] == ["BL-2"]

    desc = catalog.list_delivery_notes(ORG, sort="order_number", direction="desc")
    assert [row.serial for row in desc.rows] == ["BL-2", "BL-1"]


def test_liste_bl_tri_par_nombre_de_produits_accessibles():
    access, catalog = make_catalog(notes=[NOTE_VISIBLE, NOTE_OTHER])
    _grant(access, ORG, "product", "AA0001", "pid-1")
    result = catalog.list_delivery_notes(ORG, sort="accessible_line_count", direction="desc")
    assert [row.serial for row in result.rows] == ["BL-1", "BL-2"]


def test_liste_bl_colonnes_limitees_a_la_liste_blanche():
    access, catalog = make_catalog(notes=[NOTE_VISIBLE])
    _grant(access, ORG, "product", "AA0001", "pid-1")
    result = catalog.list_delivery_notes(ORG)
    assert {c.key for c in result.columns} == {"order_number"}


# ---------------------------------------------------------------------------
# Détail BL
# ---------------------------------------------------------------------------


def test_detail_bl_sans_droit_actif_retourne_none():
    access, catalog = make_catalog(detail={"serial": "BL-1", "lines": [], "bundles": []})
    assert catalog.delivery_note_detail(ORG, "BL-1") is None


def test_detail_bl_resout_lien_produit_par_id_opaque_et_retire_la_serie():
    access, catalog = make_catalog(
        detail={
            "serial": "BL-1",
            "header_fields": [],
            "line_columns": [{"key": "product_family", "label": "Produit"}],
            "lines": [
                {"values": {"product_family": "Muza"}, "bundle_serial": "", "normalized_serial": "AA0001"}
            ],
            "bundles": [],
        }
    )
    _grant(access, ORG, "product", "AA0001", "pid-1")
    detail = catalog.delivery_note_detail(ORG, "BL-1")
    assert detail is not None
    assert detail["lines"][0]["product_portal_asset_id"] == "pid-1"
    assert "normalized_serial" not in detail["lines"][0]
    assert "AA0001" not in str(detail)  # jamais la série produit dans le rendu final


def test_detail_bl_ligne_sans_droit_actif_pas_de_lien():
    access, catalog = make_catalog(
        detail={
            "serial": "BL-1",
            "header_fields": [],
            "line_columns": [],
            "lines": [{"values": {}, "bundle_serial": "", "normalized_serial": "ZZ9999"}],
            "bundles": [],
        }
    )
    _grant(access, ORG, "product", "AA0001", "pid-1")  # droit différent de la ligne
    detail = catalog.delivery_note_detail(ORG, "BL-1")
    assert detail["lines"][0]["product_portal_asset_id"] is None


def test_detail_bl_resout_lien_bundle_par_id_opaque():
    access, catalog = make_catalog(
        detail={
            "serial": "BL-1",
            "header_fields": [],
            "line_columns": [],
            "lines": [],
            "bundles": [{"serial": "BND-1", "count": 2}],
        }
    )
    _grant(access, ORG, "product", "AA0001", "pid-1")  # nécessaire pour ne pas être None
    _grant(access, ORG, "bundle", "BND-1", "bid-1")
    detail = catalog.delivery_note_detail(ORG, "BL-1")
    assert detail["bundles"][0]["portal_asset_id"] == "bid-1"


def test_detail_bl_serial_vide_retourne_none():
    access, catalog = make_catalog(detail={"serial": "BL-1", "lines": [], "bundles": []})
    _grant(access, ORG, "product", "AA0001", "pid-1")
    assert catalog.delivery_note_detail(ORG, "") is None
