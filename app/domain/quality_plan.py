"""Calcul du plan de controle qualite (domaine pur).

Role du fichier :
    Logique PURE de construction et d'evaluation d'un plan QC a partir de regles
    et de details de controle : ordre/nom d'etape, regroupement par etape, plan
    courant (etape en cours, complétion, echec) et resultat global.

Couche : domaine — AUCUNE dependance ORM/HTTP/Jinja (testable sans base, cf.
    tests/test_quality_plan.py). La persistance des regles vit dans
    ``app/domain/repositories/quality.py`` (QualityControlRuleRepository), qui
    delegue ces calculs ici tout en conservant son API publique.
"""

from __future__ import annotations

from typing import Any

from app.domain.constants import QUALITY_KO, QUALITY_OK, QUALITY_PENDING

# Valeurs par defaut partagees avec le repository des regles.
DEFAULT_STEP_NAME = "Etape 1"
MAX_STEP_NAME_LENGTH = 120


def step_order(value: object) -> int:
    """Normalise un ordre d'etape dans [1, 20] ; toute valeur invalide -> 1."""
    try:
        return max(1, min(int(str(value or "1").strip()), 20))
    except ValueError:
        return 1


def step_name(value: object, order: int = 1) -> str:
    """Nom d'etape nettoye ; vide -> « Etape <ordre> »."""
    clean = str(value or "").strip()[:MAX_STEP_NAME_LENGTH]
    return clean or f"Etape {order}"


def step_groups(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Regroupe les regles par etape (ordre croissant), etapes vides exclues."""
    grouped: dict[int, dict[str, Any]] = {}
    for rule in rules:
        order = step_order(rule.get("step_order"))
        name = step_name(rule.get("step_name"), order)
        grouped.setdefault(
            order,
            {"step_order": order, "step_name": name, "rules": []},
        )
        grouped[order]["step_name"] = name
        grouped[order]["rules"].append(rule)
    return [
        grouped[key]
        for key in sorted(grouped)
        if grouped[key]["rules"]
    ]


def build_plan(
    rules: list[dict[str, Any]],
    quality: dict[str, Any] | None,
) -> dict[str, Any]:
    """Construit le plan QC : etapes, progression, etape courante et statut global.

    Regle metier : on avance etape par etape ; un KO bloquant arrete sur l'etape
    fautive (`has_failed`) ; une etape est « complétée » si toutes ses valeurs
    sont renseignees, non « en attente » et sans KO bloquant ; `all_ok` quand
    toutes les etapes sont complétées sans echec.
    """
    groups = step_groups(rules)
    if not groups:
        # v2.64.0 : aucun contrôle QC configuré = QC OK (le produit passe sans
        # contrôle requis). all_ok=True → pas de « contrôle nécessaire », résultat OK.
        return {
            "steps": [],
            "total_steps": 0,
            "completed_steps": 0,
            "current_step": 0,
            "current_step_name": "",
            "current_rules": [],
            "all_ok": True,
            "has_failed": False,
        }
    checks = quality.get("checks", []) if quality else []
    if not isinstance(checks, list):
        checks = []
    result_by_step: dict[int, list[dict[str, Any]]] = {}
    for group in groups:
        group_order = int(group["step_order"])
        result_by_step[group_order] = []
        for rule in group["rules"]:
            rule_id = str(rule.get("id") or "")
            label = str(rule.get("label") or "")
            value = QUALITY_PENDING
            for detail in checks:
                if not isinstance(detail, dict):
                    continue
                detail_step = step_order(detail.get("step_order") or group_order)
                if detail_step != group_order:
                    continue
                if (
                    (rule_id and str(detail.get("rule_id") or "") == rule_id)
                    or str(detail.get("label") or "") == label
                ):
                    value = str(detail.get("value") or QUALITY_PENDING)
                    break
            result_by_step[group_order].append(
                {
                    "value": value,
                    "is_blocking": bool(rule.get("is_blocking", True)),
                }
            )

    completed = 0
    has_failed = False
    current_group = groups[0] if groups else {"step_order": 1, "step_name": DEFAULT_STEP_NAME, "rules": []}
    for group in groups:
        results = result_by_step.get(int(group["step_order"]), [])
        values = [str(result.get("value") or QUALITY_PENDING) for result in results]
        blocking_values = [
            str(result.get("value") or QUALITY_PENDING)
            for result in results
            if result.get("is_blocking", True)
        ]
        if blocking_values and QUALITY_KO in blocking_values:
            has_failed = True
            current_group = group
            break
        if values and QUALITY_PENDING not in values and QUALITY_KO not in blocking_values:
            completed += 1
            continue
        current_group = group
        break
    else:
        if groups:
            current_group = groups[-1]

    all_ok = bool(groups) and completed == len(groups) and not has_failed
    return {
        "steps": groups,
        "total_steps": len(groups) or 1,
        "completed_steps": completed,
        "current_step": int(current_group.get("step_order") or 1),
        "current_step_name": str(current_group.get("step_name") or DEFAULT_STEP_NAME),
        "current_rules": list(current_group.get("rules") or []),
        "all_ok": all_ok,
        "has_failed": has_failed,
    }


def merge_step_details(
    existing_checks: list[dict[str, Any]] | None,
    submitted_checks: list[dict[str, Any]],
    order: int,
) -> list[dict[str, Any]]:
    """Fusionne les details : remplace ceux de l'etape `order` par les soumis,
    conserve les autres etapes intactes."""
    clean_step_order = step_order(order)
    merged = [
        detail
        for detail in (existing_checks or [])
        if isinstance(detail, dict)
        and step_order(detail.get("step_order")) != clean_step_order
    ]
    merged.extend(submitted_checks)
    return merged


def result_from_plan(plan: dict[str, Any]) -> str:
    """Resultat global a partir d'un plan : KO si echec, OK si tout bon, sinon en attente."""
    if plan.get("has_failed"):
        return QUALITY_KO
    if plan.get("all_ok"):
        return QUALITY_OK
    return QUALITY_PENDING
