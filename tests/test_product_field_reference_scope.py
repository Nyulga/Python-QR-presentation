"""Tests de la portée RÉFÉRENCE des champs personnalisés (v2.31.0).

Vérifie que ``ProductFieldRepository`` résout les 3 niveaux de portée
(global / sous-ensemble / référence) et que le comportement historique est
préservé quand aucune référence n'est en jeu. Base SQLite (``create_all``).
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def field_env(sqlite_session_factory):
    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories.product_field import ProductFieldRepository
    from app.domain.repositories.reference import ReferenceRepository

    db = sqlite_session_factory()
    user = User(username="cfg_admin", password_hash="x", role="admin")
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
        yield db, ProductFieldRepository(db), user, cat, r1, r2
    finally:
        db.close()


def _labels(rows):
    return sorted(f["label"] for f in rows)


def test_three_scopes_resolution(field_env):
    db, fields, user, cat, r1, r2 = field_env
    fields.add("Global", 1, user)  # global : category_id NULL, reference_id NULL
    fields.add("Sous-ensemble", 2, user, category_id=cat.id)
    fields.add("Ref TPN52", 3, user, reference_id=r1["id"])
    db.flush()

    # Sans référence : global + sous-ensemble (PAS le champ de référence).
    assert _labels(fields.active_fields(category_id=cat.id)) == ["Global", "Sous-ensemble"]
    # Avec R1 : global + sous-ensemble + champ de R1.
    assert _labels(fields.active_fields(category_id=cat.id, reference_id=r1["id"])) == [
        "Global",
        "Ref TPN52",
        "Sous-ensemble",
    ]
    # Avec R2 : le champ de R1 est exclu.
    assert _labels(fields.active_fields(category_id=cat.id, reference_id=r2["id"])) == [
        "Global",
        "Sous-ensemble",
    ]


def test_reference_field_carries_parent_category(field_env):
    db, fields, user, cat, r1, r2 = field_env
    created = fields.add("Ref only", 1, user, reference_id=r1["id"])
    db.flush()
    # Invariant : le champ scopé référence porte AUSSI son sous-ensemble parent.
    assert created.category_id == cat.id
    assert created.reference_id == r1["id"]
    # Donc il n'apparaît PAS dans les vues globales (category_id IS NULL).
    assert "Ref only" not in [f["label"] for f in fields.global_fields()]
    assert "Ref only" not in [f["label"] for f in fields.table_fields()]


def test_specific_fields_reference_aware(field_env):
    db, fields, user, cat, r1, r2 = field_env
    fields.add("SE", 1, user, category_id=cat.id)
    fields.add("R1", 2, user, reference_id=r1["id"])
    db.flush()
    assert _labels(fields.active_specific_fields(cat.id)) == ["SE"]
    assert _labels(fields.active_specific_fields(cat.id, reference_id=r1["id"])) == ["R1", "SE"]


def test_manufacturing_sheet_fields_include_reference_scope(field_env):
    """Toggle PDF fin de fab au niveau référence (v2.48.0).

    Un champ PROPRE à une référence marqué ``show_in_manufacturing_sheet`` doit être
    collecté pour le PDF SEULEMENT quand on résout avec la ``reference_id`` du produit
    (l'ancienne collecte, sans référence, le manquait). Un champ commun du sous-ensemble
    reste toujours collecté.
    """
    db, fields, user, cat, r1, r2 = field_env
    fields.add("Commun PDF", 1, user, category_id=cat.id, entry_stage="production", show_in_manufacturing_sheet=True)
    fields.add("Ref PDF", 2, user, reference_id=r1["id"], entry_stage="production", show_in_manufacturing_sheet=True)
    fields.add("Ref non PDF", 3, user, reference_id=r1["id"], entry_stage="production", show_in_manufacturing_sheet=False)
    db.flush()

    def sheet(reference_id=None):
        return sorted(
            f["label"]
            for f in fields.active_specific_fields(cat.id, "production", reference_id=reference_id)
            if f.get("show_in_manufacturing_sheet")
        )

    # Sans référence (ancienne collecte) : seul le champ commun est marqué PDF.
    assert sheet() == ["Commun PDF"]
    # Avec la référence du produit : le champ propre à la référence s'ajoute,
    # mais pas celui non coché.
    assert sheet(reference_id=r1["id"]) == ["Commun PDF", "Ref PDF"]


def test_reference_delete_blocked_by_scoped_field(field_env):
    db, fields, user, cat, r1, r2 = field_env
    from app.domain.repositories.reference import ReferenceRepository

    fields.add("R1 field", 1, user, reference_id=r1["id"])
    db.flush()
    refs = ReferenceRepository(db)
    # R1 porte un champ → suppression bloquée (aucune perte silencieuse).
    ok, code, blockers = refs.delete_unused(r1["id"])
    assert ok is False and code == "TPN52" and blockers == 1
    # R2 ne porte rien → suppression OK.
    ok2, _, _ = refs.delete_unused(r2["id"])
    assert ok2 is True
