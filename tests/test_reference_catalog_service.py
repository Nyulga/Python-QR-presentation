"""Tests du CRUD références côté service catalogue (référentiel admin, v2.31.0).

``ProductCatalogService.save_product_references`` / ``delete_product_reference`` /
``set_reference_active``, testés sur SQLite via un faux formulaire (pas de HTTP).
"""

from __future__ import annotations

import pytest


class FakeForm:
    """Imite ``starlette.datastructures.FormData`` : ``get`` + ``getlist``."""

    def __init__(self, data: dict, lists: dict | None = None) -> None:
        self._data = data
        self._lists = lists or {}

    def get(self, key, default=""):
        return self._data.get(key, default)

    def getlist(self, key):
        return self._lists.get(key, [])


@pytest.fixture()
def catalog_env(sqlite_session_factory):
    from app.domain.models import Category, ProductFamily, User
    from app.domain.repositories import (
        CategoryRepository,
        ProductFieldRepository,
        ProductLogger,
        ReferenceRepository,
    )
    from app.domain.services import ProductCatalogService

    db = sqlite_session_factory()
    user = User(username="cat_admin", password_hash="x", role="admin")
    fam = ProductFamily(name="Muza")
    db.add_all([user, fam])
    db.flush()
    cat = Category(nom="Caisson Muza", family_id=fam.id)
    db.add(cat)
    db.flush()
    service = ProductCatalogService(
        CategoryRepository(db),
        ProductFieldRepository(db),
        ProductLogger(db),
        ReferenceRepository(db),
    )
    try:
        yield db, service, ReferenceRepository(db), user, cat
    finally:
        db.close()


def test_add_reference_via_service(catalog_env):
    db, service, refs, user, cat = catalog_env
    result = service.save_product_references(
        FakeForm(
            {
                "reference_category_id": str(cat.id),
                "new_reference_code": "TPN52",
                "new_reference_designation": "Tête T4 CCT",
            }
        ),
        user,
    )
    db.flush()
    assert result["new_reference"] is True
    created = refs.by_code("TPN52")
    assert created is not None
    assert created["designation"] == "Tête T4 CCT"
    assert created["sous_ensemble_id"] == cat.id


def test_rename_reference_via_service(catalog_env):
    db, service, refs, user, cat = catalog_env
    ref = refs.add(cat.id, "TPN52", "old")
    db.flush()
    result = service.save_product_references(
        FakeForm(
            {
                f"reference_code_{ref['id']}": "TPN52B",
                f"reference_designation_{ref['id']}": "Tête T4 CCT + HF",
            },
            {"reference_id[]": [str(ref["id"])]},
        ),
        user,
    )
    db.flush()
    assert result["renamed"] == 1
    assert refs.by_id(ref["id"])["code"] == "TPN52B"
    assert refs.by_id(ref["id"])["designation"] == "Tête T4 CCT + HF"


def test_save_attribute_classes_creates_reference_scoped_field(catalog_env):
    """Deux niveaux (v2.33.0) : un champ ajouté avec ``new_field_reference_id`` est
    PROPRE à cette référence — visible avec elle, absent sans elle."""
    from app.domain.repositories import ProductFieldRepository

    db, service, refs, user, cat = catalog_env
    ref = refs.add(cat.id, "TPN52", "Tête T4 CCT")
    db.flush()

    changed = service.save_attribute_classes(
        FakeForm(
            {
                "new_field_label": "Fréquence HF",
                "new_field_category_id": str(cat.id),
                "new_field_reference_id": str(ref["id"]),
                "new_field_entry_stage": "general",
                "new_field_active": "1",
                "new_field_order": "0",
            }
        ),
        user,
    )
    db.flush()
    assert changed == 1

    field_repo = ProductFieldRepository(db)
    with_ref = [f["label"] for f in field_repo.active_specific_fields(cat.id, reference_id=ref["id"])]
    without_ref = [f["label"] for f in field_repo.active_specific_fields(cat.id)]
    assert "Fréquence HF" in with_ref
    assert "Fréquence HF" not in without_ref


def test_new_field_options_accepts_plus_valeur_list_and_comma_fallback(catalog_env):
    """BUG-3 (recette prod) : l'éditeur « + valeur » soumet ``new_field_options[]``
    (valeurs individuelles) ; l'ancienne saisie « séparées par des virgules »
    (``new_field_options``) reste acceptée. Les deux créent un menu multi-valeurs."""
    from app.domain.repositories import ProductFieldRepository

    db, service, refs, user, cat = catalog_env

    # Forme « + valeur » : valeurs individuelles (new_field_options[]).
    service.save_attribute_classes(
        FakeForm(
            {
                "new_field_label": "Couleur",
                "new_field_category_id": str(cat.id),
                "new_field_entry_stage": "production",
                "new_field_active": "1",
                "new_field_order": "0",
            },
            {"new_field_options[]": ["Rouge", "Bleu", "Vert"]},
        ),
        user,
    )
    db.flush()

    # Rétro-compatibilité : ancienne saisie « virgules » (new_field_options).
    service.save_attribute_classes(
        FakeForm(
            {
                "new_field_label": "Finition",
                "new_field_category_id": str(cat.id),
                "new_field_entry_stage": "production",
                "new_field_active": "1",
                "new_field_order": "0",
                "new_field_options": "Mat, Brillant",
            }
        ),
        user,
    )
    db.flush()

    fields = {f["label"]: f for f in ProductFieldRepository(db).active_specific_fields(cat.id)}
    assert fields["Couleur"]["options"] == ["Rouge", "Bleu", "Vert"]
    assert fields["Finition"]["options"] == ["Mat", "Brillant"]


def test_archive_then_delete_reference_via_service(catalog_env):
    db, service, refs, user, cat = catalog_env
    ref = refs.add(cat.id, "TPN52", "d")
    db.flush()
    assert service.set_reference_active(ref["id"], False, user) is True
    db.flush()
    assert refs.by_id(ref["id"])["is_active"] is False
    result = service.delete_product_reference(ref["id"], user)
    db.flush()
    assert result["deleted"] is True
    assert refs.by_id(ref["id"]) is None
