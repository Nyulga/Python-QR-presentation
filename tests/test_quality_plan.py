"""Tests du module pur de calcul de plan QC (app/domain/quality_plan.py).

Logique pure : aucun acces base. Verifie l'ordre/nom d'etape, le regroupement,
la construction du plan (complétion / echec / en attente) et le resultat global.
"""

from __future__ import annotations

from app.domain import quality_plan as qp
from app.domain.constants import QUALITY_KO, QUALITY_OK, QUALITY_PENDING


def test_step_order_borne_et_invalide():
    assert qp.step_order(0) == 1
    assert qp.step_order(99) == 20
    assert qp.step_order("abc") == 1
    assert qp.step_order("3") == 3


def test_step_name_defaut():
    assert qp.step_name("", 2) == "Etape 2"
    assert qp.step_name("Visuel", 1) == "Visuel"


def test_step_groups_regroupe_par_etape():
    rules = [
        {"label": "A", "step_order": 1},
        {"label": "B", "step_order": 2},
        {"label": "C", "step_order": 1},
    ]
    groups = qp.step_groups(rules)
    assert [g["step_order"] for g in groups] == [1, 2]
    assert len(groups[0]["rules"]) == 2


def test_build_plan_all_ok():
    rules = [{"id": 1, "label": "A", "step_order": 1, "is_blocking": True}]
    plan = qp.build_plan(rules, {"checks": [{"rule_id": "1", "value": QUALITY_OK, "step_order": 1}]})
    assert plan["all_ok"] is True
    assert plan["has_failed"] is False
    assert qp.result_from_plan(plan) == QUALITY_OK


def test_build_plan_has_failed_sur_ko_bloquant():
    rules = [{"id": 1, "label": "A", "step_order": 1, "is_blocking": True}]
    plan = qp.build_plan(rules, {"checks": [{"rule_id": "1", "value": QUALITY_KO, "step_order": 1}]})
    assert plan["has_failed"] is True
    assert qp.result_from_plan(plan) == QUALITY_KO


def test_build_plan_en_attente_si_incomplet():
    rules = [
        {"id": 1, "label": "A", "step_order": 1, "is_blocking": True},
        {"id": 2, "label": "B", "step_order": 2, "is_blocking": True},
    ]
    plan = qp.build_plan(rules, {"checks": [{"rule_id": "1", "value": QUALITY_OK, "step_order": 1}]})
    assert plan["all_ok"] is False
    assert plan["current_step"] == 2
    assert qp.result_from_plan(plan) == QUALITY_PENDING


def test_build_plan_sans_regle():
    """v2.64.0 : aucun contrôle QC configuré = QC OK (le produit passe sans contrôle)."""
    plan = qp.build_plan([], None)
    assert plan["total_steps"] == 0
    assert plan["all_ok"] is True
    assert qp.result_from_plan(plan) == QUALITY_OK


def test_merge_step_details_remplace_l_etape_ciblee():
    existing = [
        {"rule_id": "1", "value": QUALITY_OK, "step_order": 1},
        {"rule_id": "2", "value": QUALITY_OK, "step_order": 2},
    ]
    submitted = [{"rule_id": "2", "value": QUALITY_KO, "step_order": 2}]
    merged = qp.merge_step_details(existing, submitted, 2)
    assert {d["step_order"] for d in merged} == {1, 2}
    step2 = [d for d in merged if d["step_order"] == 2]
    assert len(step2) == 1 and step2[0]["value"] == QUALITY_KO
