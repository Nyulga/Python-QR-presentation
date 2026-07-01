"""Save logistique mobile : sélection des champs custom à enregistrer.

Vérifie que `_logistique_custom_fields_for_product` ajoute aux champs globaux
les champs **spécifiques** (étape logistique, actifs) du sous-ensemble du produit
— parité avec la fin de fabrication. C'est le cœur de l'ajout serveur qui permet
la saisie « par lot » des champs spécifiques côté mobile (le save n'itérait
auparavant que les globaux).

On teste la sélection de champs (lecture, SQLite-safe) sans toucher au save lui
même (`save_values` est en dialecte MySQL, non exécutable sous SQLite).
"""

from __future__ import annotations

from app.api.routes.mobile import (
    _logistique_custom_fields_for_product,
    _specific_fields_by_serial,
)
from app.domain.models import ProductCustomField
from app.domain.repositories import ProductFieldRepository

# category_id arbitraire : la FK n'est pas appliquée sous SQLite et
# active_specific_fields filtre seulement sur category_id/stage/is_active.
_CAT_ID = 5


def test_logistique_fields_add_active_logistique_specific(db_session):
    db_session.add_all(
        [
            ProductCustomField(
                field_key="bl_caisson", label="BL caisson", field_type="text",
                entry_stage="logistique", is_active=True, category_id=_CAT_ID,
            ),
            ProductCustomField(
                field_key="spec_prod", label="Spec production", field_type="text",
                entry_stage="production", is_active=True, category_id=_CAT_ID,
            ),
            ProductCustomField(
                field_key="masque", label="Masque", field_type="text",
                entry_stage="logistique", is_active=False, category_id=_CAT_ID,
            ),
        ]
    )
    db_session.flush()
    repo = ProductFieldRepository(db_session)

    result = _logistique_custom_fields_for_product(
        repo, [{"id": 1, "label": "Global"}], {"sous_ensemble_id": _CAT_ID}
    )
    labels = [f["label"] for f in result]

    assert "Global" in labels            # base (globaux) conservée
    assert "BL caisson" in labels        # spécifique logistique actif → inclus
    assert "Spec production" not in labels  # autre étape → exclu
    assert "Masque" not in labels        # inactif → exclu


def test_logistique_fields_without_subensemble_returns_base(db_session):
    repo = ProductFieldRepository(db_session)

    result = _logistique_custom_fields_for_product(
        repo, [{"id": 1, "label": "Global"}], {"sous_ensemble_id": None}
    )

    assert [f["label"] for f in result] == ["Global"]


def test_specific_fields_by_serial_maps_and_shares_for_homogeneous_lot(db_session):
    db_session.add(
        ProductCustomField(
            field_key="bl", label="BL", field_type="text",
            entry_stage="logistique", is_active=True, category_id=_CAT_ID,
        )
    )
    db_session.flush()
    repo = ProductFieldRepository(db_session)
    rows = [
        {"serial": "AA1", "sous_ensemble_id": _CAT_ID},
        {"serial": "AA2", "sous_ensemble_id": _CAT_ID},
        {"serial": "AA3", "sous_ensemble_id": 0},  # sans sous-ensemble
    ]

    out = _specific_fields_by_serial(repo, rows, "logistique")

    assert set(out) == {"AA1", "AA2"}          # AA3 (sans sous-ensemble) exclu
    assert [f["label"] for f in out["AA1"]] == ["BL"]
    assert out["AA1"] == out["AA2"]            # lot homogène → même liste partagée
