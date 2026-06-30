"""Jeton opaque des bundles : création + résolution (LOT 4b, anti-énumération).

``create_bundle`` utilise l'ORM (pas le dialecte MySQL) → testable en SQLite
(fixture ``db_session``). Vérifie l'attribution du jeton à la création et les
deux résolutions (serial → jeton pour l'étiquette, jeton → serial).
"""

from __future__ import annotations

from types import SimpleNamespace

from app.domain.repositories.bundle import BundleRepository
from app.domain.services.public_token import is_valid_public_token


def _user() -> SimpleNamespace:
    return SimpleNamespace(id=1, username="tester")


def test_create_bundle_assigns_opaque_token(db_session):
    bundle = BundleRepository(db_session).create_bundle(["AA0001"], "CMD-1", _user())
    assert bundle is not None
    assert is_valid_public_token(bundle.public_token or "")


def test_public_token_for_resolves(db_session):
    repo = BundleRepository(db_session)
    bundle = repo.create_bundle(["AA0001"], "CMD-1", _user())

    assert repo.public_token_for(bundle.serial) == bundle.public_token
    assert repo.public_token_for("BDL999999") == ""


def test_serial_for_public_token_resolves(db_session):
    repo = BundleRepository(db_session)
    bundle = repo.create_bundle(["AA0001"], "CMD-1", _user())

    assert repo.serial_for_public_token(bundle.public_token) == bundle.serial
    assert repo.serial_for_public_token("INCONNU00000") is None


def test_each_bundle_gets_a_distinct_token(db_session):
    repo = BundleRepository(db_session)
    b1 = repo.create_bundle(["AA0001"], "C1", _user())
    b2 = repo.create_bundle(["AA0002"], "C2", _user())

    assert b1.public_token != b2.public_token
