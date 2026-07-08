"""Routage SAV public vers le distributeur (v2.60.0), côté lecture miroir.

Tests unitaires purs (sans base) sur :
- l'exclusion des entrées « méta » (_sav_email/_sav_title) de l'affichage tout
  en les gardant accessibles dans ``values`` ;
- le helper qui construit la base mailto du distributeur.
"""

from __future__ import annotations

import json

from app.domain.public_mirror import _distributeur_sav_base, _map_public_product_row


def test_meta_keys_excluded_from_visible_payload_but_kept_in_values():
    payload = [
        {"key": "serial", "label": "N° de série", "value": "AA0001"},
        {"key": "_sav_email", "label": "", "value": "sav@topbox.example"},
        {"key": "_sav_title", "label": "", "value": "TopBox"},
    ]
    row = {"serial": "AA0001", "product_family_id": 1, "payload_json": json.dumps(payload)}

    mapped = _map_public_product_row(row, "AA0001")

    visible_keys = [item["key"] for item in mapped["payload"]]
    assert "serial" in visible_keys
    assert "_sav_email" not in visible_keys
    assert "_sav_title" not in visible_keys
    # Toujours accessibles pour le routage interne.
    assert mapped["values"]["_sav_email"] == "sav@topbox.example"
    assert mapped["values"]["_sav_title"] == "TopBox"


def test_distributeur_base_built_from_meta():
    product = {"values": {"_sav_email": "sav@topbox.example", "_sav_title": "TopBox"}}

    base, title = _distributeur_sav_base(product)

    assert base == "mailto:sav@topbox.example"
    assert title == "TopBox"


def test_distributeur_base_empty_when_missing_or_invalid():
    assert _distributeur_sav_base({"values": {"_sav_email": "pas-un-email"}}) == ("", "")
    assert _distributeur_sav_base({"values": {}}) == ("", "")
    assert _distributeur_sav_base(None) == ("", "")
