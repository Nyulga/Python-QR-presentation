"""Diff lisible des logs de traçabilité (recette prod BUG-6)."""

from __future__ import annotations

import json

from app.domain.log_diff import readable_log_changes


def test_status_change_shows_only_status_with_label():
    before = json.dumps({"id": 42, "serial": "0000020", "statut": "Contrôle qualité en cours",
                         "created_at": "2026-07-10", "updated_by_user_id": 1})
    after = json.dumps({"id": 42, "serial": "0000020", "statut": "Fiche de fin de fab",
                        "created_at": "2026-07-10", "updated_by_user_id": 1})
    changes = readable_log_changes(before, after)
    assert changes == [
        {"label": "Statut", "before": "Contrôle qualité en cours", "after": "Fiche de fin de fab"}
    ]


def test_hidden_technical_fields_never_shown():
    before = json.dumps({"id": 1, "created_at": "a", "updated_at": "b", "deleted_at": None,
                         "created_by_user_id": 1, "statut": "X"})
    after = json.dumps({"id": 2, "created_at": "c", "updated_at": "d", "deleted_at": "e",
                        "created_by_user_id": 9, "statut": "X"})
    # Seuls des champs techniques changent → aucun changement significatif.
    assert readable_log_changes(before, after) == []


def test_boolean_facture_rendered_in_french():
    changes = readable_log_changes(
        json.dumps({"facture": False}), json.dumps({"facture": True})
    )
    assert changes == [{"label": "Facturé", "before": "non", "after": "oui"}]


def test_non_json_values_return_none_for_raw_fallback():
    assert readable_log_changes("pas du json", "non plus") is None


def test_empty_values_are_comparable_not_none():
    # Deux vides = objets vides comparables → liste vide (pas de repli brut).
    assert readable_log_changes("", "") == []


def test_qc_control_log_shows_only_readable_result():
    """Le log ``controle_qualite`` n'affiche que « Résultat contrôle » en clair —
    les champs techniques (checks, controle_*, completed_steps…) sont masqués."""
    before = json.dumps(
        {
            "serial": "0000020",
            "checks": [],
            "completed_steps": 0,
            "controle_visuel": "en_attente",
            "controle_fonctionnel": "en_attente",
            "controle_etiquette": "en_attente",
            "resultat": "en_attente",
        }
    )
    after = json.dumps(
        {
            "serial": "0000020",
            "checks": [{"rule_id": "1", "label": "éclat de peinture", "value": "ok"}],
            "completed_steps": 1,
            "controle_visuel": "ok",
            "controle_fonctionnel": "ok",
            "controle_etiquette": "ok",
            "resultat": "ok",
        }
    )
    assert readable_log_changes(before, after) == [
        {"label": "Résultat contrôle", "before": "en attente", "after": "conforme"}
    ]


def test_assignment_multiple_fields_ordered():
    before = json.dumps({"produit": "Numéro de série non affecté", "statut": "Non affecte", "reference_id": None})
    after = json.dumps({"produit": "Tête T4", "statut": "Contrôle qualité en cours", "reference_id": 1})
    changes = readable_log_changes(before, after)
    labels = [c["label"] for c in changes]
    # Statut avant Sous-ensemble avant Référence (ordre défini).
    assert labels == ["Statut", "Sous-ensemble", "Référence"]
    assert changes[0] == {"label": "Statut", "before": "Non affecte", "after": "Contrôle qualité en cours"}
