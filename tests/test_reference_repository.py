"""Tests du ``ReferenceRepository`` (références de sous-ensemble, 3e niveau catalogue).

Base SQLite en mémoire (schéma via ``create_all``) : le CRUD des références est en
SQL portable (pas d'upsert MySQL), donc entièrement testable sans MariaDB. La
migration réelle + la parité modèle sont couvertes par ``test_alembic_no_drift``.
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def repo_env(sqlite_session_factory):
    """Session SQLite + une famille (Muza) et un sous-ensemble (Caisson) semés."""
    from app.domain.models import Category, ProductFamily
    from app.domain.repositories.reference import ReferenceRepository

    db = sqlite_session_factory()
    family = ProductFamily(name="Muza")
    db.add(family)
    db.flush()
    cat = Category(nom="Caisson Muza", family_id=family.id)
    db.add(cat)
    db.flush()
    try:
        yield db, ReferenceRepository(db), family, cat
    finally:
        db.close()


def test_add_derives_family_and_lists(repo_env):
    db, repo, family, cat = repo_env
    ref = repo.add(cat.id, "TPN52", "Tête T4 CCT avec carte HF")
    assert ref is not None
    assert ref["code"] == "TPN52"
    assert ref["designation"] == "Tête T4 CCT avec carte HF"
    # family_id déduit du sous-ensemble (réf. liée à sous-ensemble ET produit).
    assert ref["family_id"] == family.id
    assert ref["is_active"] is True
    assert [r["code"] for r in repo.list_for_sous_ensemble(cat.id)] == ["TPN52"]


def test_add_rejects_duplicate_code(repo_env):
    db, repo, family, cat = repo_env
    assert repo.add(cat.id, "TPN52", "v1") is not None
    # Code déjà pris (unicité globale) → refus explicite (None), pas d'écrasement.
    assert repo.add(cat.id, "TPN52", "v2") is None


def test_add_rejects_blank_inputs(repo_env):
    db, repo, family, cat = repo_env
    assert repo.add(cat.id, "   ", "x") is None
    assert repo.add(0, "TPN52", "x") is None


def test_by_code_and_by_id(repo_env):
    db, repo, family, cat = repo_env
    created = repo.add(cat.id, "TPN52", "Désignation")
    assert repo.by_code("TPN52")["id"] == created["id"]
    assert repo.by_id(created["id"])["code"] == "TPN52"
    assert repo.by_code("INCONNU") is None
    assert repo.by_id(99999) is None


def test_update_renames_with_duplicate_guard(repo_env):
    db, repo, family, cat = repo_env
    a = repo.add(cat.id, "TPN52", "A")
    repo.add(cat.id, "TPN53", "B")  # occupe le code TPN53 pour tester la collision
    # Renommage code + désignation OK.
    assert repo.update(a["id"], "TPN52X", "A2") is True
    assert repo.by_id(a["id"])["code"] == "TPN52X"
    assert repo.by_id(a["id"])["designation"] == "A2"
    # Collision avec le code de b → refus, a inchangée.
    assert repo.update(a["id"], "TPN53", "A3") is False
    assert repo.by_id(a["id"])["code"] == "TPN52X"


def test_set_active_archives_from_default_list(repo_env):
    db, repo, family, cat = repo_env
    ref = repo.add(cat.id, "TPN52", "A")
    assert repo.set_active(ref["id"], False) is True
    # Archivée → absente de la liste par défaut, présente si include_inactive.
    assert repo.list_for_sous_ensemble(cat.id) == []
    inactive = repo.list_for_sous_ensemble(cat.id, include_inactive=True)
    assert [r["code"] for r in inactive] == ["TPN52"]


def test_delete_unused_ok_but_blocked_when_used(repo_env):
    db, repo, family, cat = repo_env
    from app.domain.models import Product

    used = repo.add(cat.id, "TPN52", "A")
    free = repo.add(cat.id, "TPN53", "B")

    # Référence sans produit → suppression autorisée.
    ok, code, count = repo.delete_unused(free["id"])
    assert (ok, code, count) == (True, "TPN53", 0)

    # Un produit porte la référence → suppression bloquée (aucune perte).
    db.add(
        Product(serial="MZ0001", produit="Caisson Muza", statut="Stock", reference_id=used["id"])
    )
    db.flush()
    assert repo.usage_count(used["id"]) == 1
    ok, code, count = repo.delete_unused(used["id"])
    assert (ok, code, count) == (False, "TPN52", 1)
    assert repo.by_id(used["id"]) is not None
