"""Tests du Unit of Work (app/core/uow.py)."""

from __future__ import annotations

import pytest

from app.core.uow import transaction


class StubSession:
    """Double minimal d'une Session SQLAlchemy (DIP : aucun moteur requis)."""

    def __init__(self):
        self.committed = 0
        self.rolled_back = 0

    def commit(self):
        self.committed += 1

    def rollback(self):
        self.rolled_back += 1


def test_transaction_commits_on_success():
    db = StubSession()

    with transaction(db):
        pass

    assert db.committed == 1
    assert db.rolled_back == 0


def test_transaction_rolls_back_and_reraises_on_error():
    db = StubSession()

    with pytest.raises(ValueError, match="boom"):
        with transaction(db):
            raise ValueError("boom")

    assert db.committed == 0
    assert db.rolled_back == 1


def test_transaction_yields_the_same_session():
    db = StubSession()

    with transaction(db) as yielded:
        assert yielded is db


def test_transaction_rolls_back_even_on_base_exception_subclasses():
    db = StubSession()

    class CustomError(Exception):
        pass

    with pytest.raises(CustomError):
        with transaction(db):
            raise CustomError()

    assert db.rolled_back == 1
