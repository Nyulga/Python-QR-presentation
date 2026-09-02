"""Lecture publique bundle — ``visible_fields`` après le lot P3 (tests purs).

Depuis P3 la synchro écrit TOUJOURS la clé ``visible_fields`` dans le payload :
une liste VIDE est un état légitime (aucune référence du bundle ne publie de
champ) et ne doit PAS réinjecter les colonnes historiques. Le repli reste
réservé aux payloads d'HÉRITAGE, antérieurs à la clé.
"""

from __future__ import annotations

import json

from app.domain.public_mirror import _map_public_bundle_row


def _row(payload: dict) -> dict:
    return {
        "serial": "BDL000001",
        "label": "",
        "payload_json": json.dumps(payload, ensure_ascii=False),
        "synced_at": None,
    }


def test_liste_vide_reste_vide():
    bundle = _map_public_bundle_row(_row({"visible_fields": [], "items": []}))
    assert bundle["visible_fields"] == []


def test_payload_herite_sans_cle_recoit_les_colonnes_historiques():
    bundle = _map_public_bundle_row(_row({"items": []}))
    assert [field["key"] for field in bundle["visible_fields"]] == [
        "product_serial",
        "product_family",
        "sous_ensemble",
        "date_fab",
    ]


def test_cle_absente_d_un_item_toleree_par_le_mapping():
    """Un item qui ne publie pas ``product_serial`` (politique de SA référence)
    ressort avec une série vide — jamais d'exception, jamais de valeur inventée."""
    bundle = _map_public_bundle_row(
        _row(
            {
                "visible_fields": [{"key": "product_serial", "label": "Numero de serie"}],
                "items": [{"public_token": "Xk7Qm2Lp9Rt4"}],
            }
        )
    )
    assert bundle["items"][0]["product_serial"] == ""
    assert bundle["items"][0]["public_token"] == "Xk7Qm2Lp9Rt4"
