"""Registre des clients (Fiche Client, v2.63.0) : repository.

Couvre CRUD (nom unique, adresse, email SAV facultatif), résolution SAV par nom
(insensible casse/espaces, actif + email requis) et l'index de synchro miroir.
"""

from __future__ import annotations

import pytest


@pytest.fixture()
def db_factory():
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
    from app.domain.repositories import ClientRepository

    return ClientRepository(db)


def test_create_with_address_and_optional_email(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        c = repo.create({"nom": "ACME", "adresse": "1 rue des Tests", "email_sav": "sav@acme.example"})
        repo.create({"nom": "Dupont"})  # email/adresse facultatifs
        db.commit()

        assert c.adresse == "1 rue des Tests"
        assert [x.nom for x in repo.all()] == ["ACME", "Dupont"]
        assert repo.names() == ["ACME", "Dupont"]
    finally:
        db.close()


def test_name_is_unique_case_insensitive(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        assert repo.create({"nom": "ACME"}) is not None
        assert repo.create({"nom": "  acme "}) is None  # doublon (normalisé)
        db.commit()
        assert len(repo.all()) == 1
    finally:
        db.close()


def test_resolve_and_sav_index(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        repo.create({"nom": "ACME Corp", "email_sav": "sav@acme.example"})
        repo.create({"nom": "SansEmail"})  # actif mais pas d'email SAV
        repo.create({"nom": "Inactif", "email_sav": "x@y.fr", "actif": False})
        db.commit()

        assert repo.resolve_for_client("  acme corp ").email_sav == "sav@acme.example"
        assert repo.resolve_for_client("SansEmail") is None  # pas d'email
        assert repo.resolve_for_client("Inactif") is None  # inactif
        assert repo.resolve_for_client("Inconnu") is None

        index = repo.sav_index()
        assert set(index.keys()) == {"acme corp"}
    finally:
        db.close()


def test_names_only_active(db_factory):
    db = db_factory()
    try:
        repo = _repo(db)
        repo.create({"nom": "Actif A"})
        repo.create({"nom": "Inactif B", "actif": False})
        db.commit()
        assert repo.names() == ["Actif A"]
    finally:
        db.close()
