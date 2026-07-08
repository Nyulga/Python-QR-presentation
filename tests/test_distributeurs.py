"""Distributeurs SAV (v2.60.0) : référentiel + correspondance client → distributeur.

Couvre le repository (CRUD distributeurs, correspondance normalisée, résolution
avec repli quand inactif/absent). Base SQLite en mémoire.
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def db_factory(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from app.domain.models import Base

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


def _repo(db):
    from app.domain.repositories import DistributeurRepository

    return DistributeurRepository(db)


def test_create_and_list_distributeurs(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        repo.create({"nom": "TopBox", "email_sav": "sav@topbox.example"})
        repo.create({"nom": "Avery", "email_sav": "sav@avery.example", "actif": False})
        db.commit()

        assert [d.nom for d in repo.all()] == ["Avery", "TopBox"]
        assert [d.nom for d in repo.active()] == ["TopBox"]
    finally:
        db.close()


def test_mapping_is_case_and_space_insensitive(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        dist = repo.create({"nom": "TopBox", "email_sav": "sav@topbox.example"})
        db.flush()
        repo.set_mapping("  ACME  Corp ", dist.id)
        db.commit()

        resolved = repo.resolve_for_client("acme corp")
        assert resolved is not None
        assert resolved.email_sav == "sav@topbox.example"
    finally:
        db.close()


def test_set_mapping_is_idempotent_and_updates_target(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        d1 = repo.create({"nom": "TopBox", "email_sav": "sav@topbox.example"})
        d2 = repo.create({"nom": "Avery", "email_sav": "sav@avery.example"})
        db.flush()
        repo.set_mapping("ACME", d1.id)
        repo.set_mapping("ACME", d2.id)  # ré-association
        db.commit()

        assert len(repo.mappings()) == 1
        assert repo.resolve_for_client("ACME").email_sav == "sav@avery.example"
    finally:
        db.close()


def test_resolve_returns_none_for_unknown_or_inactive(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        dist = repo.create({"nom": "TopBox", "email_sav": "sav@topbox.example", "actif": False})
        db.flush()
        repo.set_mapping("ACME", dist.id)
        db.commit()

        assert repo.resolve_for_client("ACME") is None  # distributeur inactif
        assert repo.resolve_for_client("Inconnu") is None  # aucune correspondance
        assert repo.resolve_for_client("") is None
    finally:
        db.close()


def test_delete_distributeur_cascades_mappings(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        dist = repo.create({"nom": "TopBox", "email_sav": "sav@topbox.example"})
        db.flush()
        repo.set_mapping("ACME", dist.id)
        db.commit()

        repo.delete(dist.id)
        db.commit()

        assert repo.all() == []
        assert repo.resolve_for_client("ACME") is None
    finally:
        db.close()
