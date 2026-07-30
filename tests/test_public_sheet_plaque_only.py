"""Fiche publique — la plaque comme surface UNIQUE (mission fiche-plaque unique, D1).

Rend directement le template ``product/show.html`` en mode ``mirror_public`` via
l'environnement Jinja réel (aucune base, aucun HTTP) et vérifie :
  - les mini-cartes de champs publics ont DISPARU ;
  - hero + plaque + Média/Ressources + Contact SAV restent rendus ;
  - aucune erreur Jinja si ``payload`` est absent de la fiche.

Auto-marqué ``unit`` (aucune fixture MariaDB).
"""

from __future__ import annotations

from app.core.templating import templates

_TEMPLATE = "product/show.html"


def _base_ctx():
    return {
        "mirror_public": True,
        "serial": "AA0057",
        "portal_view": False,
        "app_version": "1.34.0",
        "ui_texts": {},
        "ui_hidden_texts": set(),
        "user_permissions": frozenset(),
        "request": None,
        "csrf_token": "x",
        "path": (lambda p, **k: p),
    }


def _product(with_payload=True):
    product = {
        "values": {
            "serial": "AA0057",
            "product_family": "Famille A",
            "sous_ensemble": "SE",
            "reference_code": "R1",
            "reference_designation": "Désignation",
        },
        "nameplate": {
            "sections": [
                {"title": "Identité", "rows": [{"label": "Fabricant", "value": "INNLED"}]}
            ],
            "made_in_france": True,
        },
        "serial": "AA0057",
        "synced_at": None,
    }
    if with_payload:
        # Le miroir continue de fournir "payload" (choix zéro-risque §3) : le
        # template ne DOIT plus l'utiliser pour autant.
        product["payload"] = [
            {"key": "serial", "label": "N° de série", "value": "AA0057"},
            {"key": "statut", "label": "Statut", "value": "Expédié"},
        ]
    return product


def _render(product, assets=None):
    ctx = _base_ctx()
    ctx["product"] = product
    ctx["public_assets"] = assets or {}
    return templates.env.get_template(_TEMPLATE).render(**ctx)


def test_mini_cards_removed_but_plaque_and_hero_present():
    html = _render(_product(with_payload=True))
    # Le bloc mini-cartes (commentaire + valeur "statut") n'apparaît plus.
    assert "CARTES D" not in html
    assert "Plaque signalétique" in html  # plaque intacte
    assert "AA0057" in html  # hero (n° de série)
    # Une valeur qui n'était affichée QUE par les mini-cartes disparaît de la page.
    assert "Expédié" not in html


def test_renders_without_payload_key():
    """Aucune erreur Jinja si la fiche n'a pas de clé ``payload``."""
    html = _render(_product(with_payload=False))
    assert "Plaque signalétique" in html


def test_content_container_keeps_its_stacking_above_the_hero_arc():
    """ANO-5 — le conteneur de contenu doit porter ``position:relative;z-index:2``.

    L'arc décoratif du hero est ``position:absolute; bottom:-90px`` : il descend de
    90 px dans la zone de contenu, qui ne commence qu'à 40 px. Sans empilement sur
    le conteneur, l'arc peignait par-dessus les 50 px du haut de la plaque, soit son
    bandeau de titre entier (recouvrement mesuré : 50 px, identique en 375 px et en
    1280 px). Les enfants du hero portent déjà ce même empilement.

    LIMITE : ce test ne prouve PAS que l'affichage est correct — il ne mesure rien.
    Il garantit seulement qu'une régression future qui retirerait l'attribut sera vue.
    La preuve visuelle est la mesure navigateur (``getBoundingClientRect`` +
    ``elementFromPoint``) consignée dans ``docs/ai/NOTE_LIVRAISON_LOT_D.md``.
    """
    html = _render(_product(with_payload=True))
    assert "display:grid;gap:30px;position:relative;z-index:2;" in html


def test_media_and_sav_blocks_still_render():
    assets = {
        "photo": {"url": "/p.jpg", "title": "Photo"},
        "technical_document": {"url": "/doc.pdf", "title": "Doc technique"},
        "sav_contact": {"url": "mailto:sav@innled.fr", "title": "Contact SAV"},
    }
    html = _render(_product(with_payload=True), assets=assets)
    assert "Ressources" in html
    assert "Doc technique" in html
    assert "Contact SAV" in html
