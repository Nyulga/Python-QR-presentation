"""Plaque signalétique — synchro miroir → lecture publique (#6, lot 3).

Tests unitaires purs (sans base) : le bloc plaque est publié comme entrée « méta »
``_nameplate`` dans le payload miroir (comme ``_sav_*``), exclue de l'affichage
des champs, et re-décodée en dict structuré ``nameplate`` à la lecture.
"""

from __future__ import annotations

import json

from app.domain.public_mirror import _map_public_product_row


def test_nameplate_meta_decoded_and_excluded_from_visible_payload():
    block = {
        "made_in_france": True,
        "sections": [
            {"title": "Identité", "rows": [{"label": "Fabricant", "value": "INNLED"}]},
            {
                "title": "Conformité",
                "rows": [
                    {"label": "Alimentation", "value": "230 V ~ 50 Hz"},
                    {"label": "Puissance", "value": "240 W"},
                ],
            },
        ],
    }
    payload = [
        {"key": "serial", "label": "N° de série", "value": "AA0057"},
        {"key": "_nameplate", "label": "", "value": json.dumps(block, ensure_ascii=False)},
    ]
    row = {"serial": "AA0057", "product_family_id": 1, "payload_json": json.dumps(payload)}

    mapped = _map_public_product_row(row, "AA0057")

    # La clé méta n'apparaît jamais comme champ affiché.
    assert "_nameplate" not in [item["key"] for item in mapped["payload"]]
    # Décodée en dict structuré.
    np = mapped["nameplate"]
    assert np is not None
    assert np["made_in_france"] is True
    assert [s["title"] for s in np["sections"]] == ["Identité", "Conformité"]
    assert np["sections"][0]["rows"][0]["value"] == "INNLED"
    assert [r["label"] for r in np["sections"][1]["rows"]] == ["Alimentation", "Puissance"]


def test_resolve_sections_text_field_specs():
    """Le résolveur transforme un gabarit (text/field/specs) en lignes concrètes."""
    from app.domain.repositories import NameplateRepository

    sections = [
        {"title": "Identité", "rows": [{"label": "Fabricant", "kind": "text", "value": "INNLED"}]},
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},  # vide → retiré
            ],
        },
        {"title": "Conformité", "rows": [{"label": "", "kind": "specs", "value": ""}]},
    ]
    product_values = {"serial": "AA0057", "client": ""}
    reference_specs = [{"label": "Alimentation", "value": "230 V"}]

    resolved = NameplateRepository.resolve_sections(sections, product_values, reference_specs)

    assert [s["title"] for s in resolved] == ["Identité", "Identification", "Conformité"]
    # text : valeur telle quelle.
    assert resolved[0]["rows"][0] == {"label": "Fabricant", "value": "INNLED"}
    # field : serial rempli, client vide → seule la ligne serial reste.
    assert resolved[1]["rows"] == [{"label": "N° série", "value": "AA0057"}]
    # specs : déployé depuis la référence.
    assert resolved[2]["rows"] == [{"label": "Alimentation", "value": "230 V"}]


def test_resolve_sections_drops_empty_section():
    """Une section dont aucune ligne ne se résout est retirée."""
    from app.domain.repositories import NameplateRepository

    sections = [{"title": "Vide", "rows": [{"label": "Client", "kind": "field", "value": "client"}]}]
    resolved = NameplateRepository.resolve_sections(sections, {"client": ""}, [])
    assert resolved == []


def test_nameplate_absent_when_no_meta():
    payload = [{"key": "serial", "label": "N° de série", "value": "AA0001"}]
    row = {"serial": "AA0001", "product_family_id": 1, "payload_json": json.dumps(payload)}
    mapped = _map_public_product_row(row, "AA0001")
    assert mapped["nameplate"] is None


def test_nameplate_none_on_corrupt_json():
    payload = [{"key": "_nameplate", "label": "", "value": "{pas du json"}]
    row = {"serial": "AA0001", "product_family_id": 1, "payload_json": json.dumps(payload)}
    mapped = _map_public_product_row(row, "AA0001")
    assert mapped["nameplate"] is None
