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
        "fields": [
            {"label": "Fabricant", "value": "INNLED"},
            {"label": "Contact", "value": "contact@innled.fr"},
        ],
        "made_in_france": True,
        "specs": [
            {"label": "Alimentation", "value": "230 V ~ 50 Hz"},
            {"label": "Puissance", "value": "240 W"},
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
    assert [f["label"] for f in np["fields"]] == ["Fabricant", "Contact"]
    assert np["fields"][0]["value"] == "INNLED"
    assert np["made_in_france"] is True
    assert [s["label"] for s in np["specs"]] == ["Alimentation", "Puissance"]
    assert np["specs"][0]["value"] == "230 V ~ 50 Hz"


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
