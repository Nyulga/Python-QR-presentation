"""Tests de la portée RÉFÉRENCE des règles qualité (v2.31.0).

Vérifie que ``QualityControlRuleRepository`` résout les contrôles au 3e niveau
(référence en plus de famille/sous-ensemble) et préserve le comportement
historique quand aucune référence n'est en jeu. Base SQLite (``create_all``).
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def rule_env(sqlite_session_factory):
    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories.quality import QualityControlRuleRepository
    from app.domain.repositories.reference import ReferenceRepository

    db = sqlite_session_factory()
    user = User(username="qc_admin", password_hash="x", role="admin")
    family = ProductFamily(name="Muza")
    db.add_all([user, family])
    db.flush()
    cat = Category(nom="Caisson Muza", family_id=family.id)
    db.add(cat)
    db.flush()
    refs = ReferenceRepository(db)
    r1 = refs.add(cat.id, "TPN52", "Tête T4 CCT")
    r2 = refs.add(cat.id, "TPN53", "Tête T4 sans HF")
    try:
        yield db, QualityControlRuleRepository(db), user, family, cat, r1, r2
    finally:
        db.close()


def _labels(rows):
    return sorted(r["label"] for r in rows)


def test_reference_rules_add_to_subset(rule_env):
    db, rules, user, family, cat, r1, r2 = rule_env
    rules.add_rule(rules.subset_target_key(cat.id), "Contrôle base", 1, user)
    rules.add_rule(rules.reference_target_key(r1["id"]), "Contrôle carte HF", 1, user)
    db.flush()

    # Sans référence : seulement la règle de sous-ensemble.
    base = _labels(rules.active_for_product_ids(cat.id, family.id, "Caisson Muza"))
    assert "Contrôle base" in base
    assert "Contrôle carte HF" not in base

    # Avec R1 : sous-ensemble + règle de R1.
    with_r1 = _labels(
        rules.active_for_product_ids(cat.id, family.id, "Caisson Muza", reference_id=r1["id"])
    )
    assert "Contrôle base" in with_r1
    assert "Contrôle carte HF" in with_r1

    # Avec R2 : la règle de R1 est exclue.
    with_r2 = _labels(
        rules.active_for_product_ids(cat.id, family.id, "Caisson Muza", reference_id=r2["id"])
    )
    assert "Contrôle base" in with_r2
    assert "Contrôle carte HF" not in with_r2


def test_empty_subset_has_no_default_and_passes(rule_env):
    """v2.64.0 : un sous-ensemble sans règle n'injecte PLUS de contrôles par
    défaut, et un produit sans QC est considéré prêt (QC OK, il passe)."""
    db, rules, user, family, cat, r1, r2 = rule_env
    resolved = rules.active_for_product_ids(cat.id, family.id, "Caisson Muza")
    assert resolved == []  # aucun contrôle « par défaut » fantôme
    assert rules.product_ready_for_stock_ids(cat.id, family.id, None, "Caisson Muza") is True


def test_reference_rule_carries_parent_and_target_key(rule_env):
    db, rules, user, family, cat, r1, r2 = rule_env
    created = rules.add_rule(rules.reference_target_key(r1["id"]), "Contrôle HF", 1, user)
    db.flush()
    assert created is not None
    # La règle porte le sous-ensemble parent ET la référence.
    assert created.sous_ensemble_id == cat.id
    assert created.reference_id == r1["id"]
    payload = rules._rule_dict(created)
    assert payload["reference_id"] == r1["id"]
    assert payload["target_key"] == rules.reference_target_key(r1["id"])


def test_reference_delete_blocked_by_scoped_rule(rule_env):
    db, rules, user, family, cat, r1, r2 = rule_env
    from app.domain.repositories.reference import ReferenceRepository

    rules.add_rule(rules.reference_target_key(r1["id"]), "Contrôle HF", 1, user)
    db.flush()
    refs = ReferenceRepository(db)
    ok, code, blockers = refs.delete_unused(r1["id"])
    assert ok is False and code == "TPN52" and blockers == 1
    ok2, _, _ = refs.delete_unused(r2["id"])
    assert ok2 is True
