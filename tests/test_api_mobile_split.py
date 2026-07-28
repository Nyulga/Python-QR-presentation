"""Contrat de cablage du paquet API mobile.

Le decoupage de ``app.api.routes.mobile`` doit rester invisible pour l'APK :
les methodes, chemins, noms de routes et leur ordre restent ceux de l'ancien
module ``mobile.py``.
"""

from __future__ import annotations

from app.api.routes import mobile


EXPECTED_MOBILE_ROUTES = [
    ("GET", "/mobile/dashboard", "api_mobile_dashboard"),
    ("GET", "/mobile/resolve-token", "api_mobile_resolve_token"),
    ("GET", "/mobile/manufacturing", "api_mobile_manufacturing"),
    ("POST", "/mobile/manufacturing/save", "api_mobile_manufacturing_save"),
    ("POST", "/mobile/manufacturing/stock", "api_mobile_manufacturing_stock"),
    ("POST", "/mobile/manufacturing/bundle", "api_mobile_manufacturing_bundle"),
    ("GET", "/mobile/logistique/context", "api_mobile_logistique_context"),
    ("POST", "/mobile/ship", "api_mobile_ship"),
    ("GET", "/mobile/bundle/list", "api_mobile_bundle_list"),
    ("GET", "/mobile/delivery-note/{serial}/photos", "api_mobile_delivery_note_photos"),
    ("POST", "/mobile/delivery-note/{serial}/photo", "api_mobile_delivery_note_photo_add"),
    ("GET", "/mobile/rma/cases", "api_mobile_rma_cases"),
    ("GET", "/mobile/rma/cases/{case_id}", "api_mobile_rma_case_detail"),
    ("POST", "/mobile/rma/cases", "api_mobile_rma_case_create"),
    ("POST", "/mobile/rma/cases/{case_id}/items", "api_mobile_rma_item_add"),
    ("POST", "/mobile/rma/cases/{case_id}/items/{item_id}/receive", "api_mobile_rma_item_receive"),
    ("POST", "/mobile/rma/cases/{case_id}/attachments", "api_mobile_rma_attachment_add"),
]


def test_mobile_split_router_preserves_route_contract():
    routes = []
    for route in mobile.router.routes:
        methods = sorted((route.methods or set()) - {"HEAD"})
        for method in methods:
            routes.append((method, route.path, route.name))

    assert routes == EXPECTED_MOBILE_ROUTES
