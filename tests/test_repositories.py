"""Tests des repositories : contrat des ABCs (avec doubles) et lectures SQLite.

Les ABCs permettent de substituer des doubles aux repositories concrets sans
base de donnees (DIP). Quelques lectures simples sont aussi verifiees sur une
base SQLite en memoire ; les ecritures (upsert) utilisent une syntaxe MySQL et
ne sont donc pas testees ici.
"""

from __future__ import annotations

import pytest

from app.domain.repositories import (
    AbstractCategoryRepository,
    AbstractProductRepository,
    AbstractUserRepository,
    CategoryRepository,
    ProductRepository,
    UserRepository,
)


# --- Contrat des ABCs : les concretes les implementent --------------------


def test_concrete_repositories_are_subclasses_of_their_abcs():
    assert issubclass(ProductRepository, AbstractProductRepository)
    assert issubclass(CategoryRepository, AbstractCategoryRepository)
    assert issubclass(UserRepository, AbstractUserRepository)


def test_abstract_repository_cannot_be_instantiated_directly():
    with pytest.raises(TypeError):
        AbstractProductRepository()


def test_incomplete_implementation_is_rejected():
    class PartialProductRepository(AbstractProductRepository):
        def find_active_by_serial(self, serial):
            return None

        # methodes manquantes -> instanciation impossible

    with pytest.raises(TypeError):
        PartialProductRepository()


def test_fake_repository_satisfies_the_abc_without_database():
    class FakeProductRepository(AbstractProductRepository):
        def __init__(self, serials):
            self._serials = serials

        def find_active_by_serial(self, serial):
            return serial if serial in self._serials else None

        def find_any_by_serial(self, serial):
            return serial if serial in self._serials else None

        def serials_by_prefix(self, prefix):
            return [s for s in self._serials if s.startswith(prefix)]

        def upsert_admin(self, data):  # pragma: no cover - non utilise ici
            pass

        def upsert_operator(self, data):  # pragma: no cover - non utilise ici
            pass

    repo = FakeProductRepository(["GLA001", "GLA002", "XYZ001"])
    assert isinstance(repo, AbstractProductRepository)
    assert repo.serials_by_prefix("GLA") == ["GLA001", "GLA002"]
    assert repo.find_active_by_serial("GLA001") == "GLA001"
    assert repo.find_active_by_serial("ZZZ999") is None


# --- Lectures simples sur SQLite ------------------------------------------


def test_product_repository_find_by_serial_on_sqlite(db_session):
    from app.domain.constants import UNASSIGNED_STATUS
    from app.domain.models import Product

    db_session.add(Product(serial="GLA00001", produit="Capteur", statut=UNASSIGNED_STATUS))
    db_session.commit()

    repo = ProductRepository(db_session)
    found = repo.find_active_by_serial("GLA00001")
    assert found is not None
    assert found.produit == "Capteur"
    assert repo.find_active_by_serial("UNKNOWN") is None


def test_product_repository_serials_by_prefix_on_sqlite(db_session):
    from app.domain.constants import UNASSIGNED_STATUS
    from app.domain.models import Product

    db_session.add_all(
        [
            Product(serial="GLA00001", produit="A", statut=UNASSIGNED_STATUS),
            Product(serial="GLA00002", produit="B", statut=UNASSIGNED_STATUS),
            Product(serial="ZZZ00001", produit="C", statut=UNASSIGNED_STATUS),
        ]
    )
    db_session.commit()

    repo = ProductRepository(db_session)
    serials = repo.serials_by_prefix("GLA")
    assert sorted(serials) == ["GLA00001", "GLA00002"]


def test_user_repository_lookup_on_sqlite(db_session):
    from app.domain.models import User

    db_session.add(User(username="alice", password_hash="x", role="admin"))
    db_session.commit()

    repo = UserRepository(db_session)
    user = repo.find_by_username("alice")
    assert user is not None
    assert repo.find_by_id(user.id).username == "alice"
    assert repo.find_by_username("ghost") is None
