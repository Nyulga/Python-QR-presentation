"""Résolution jeton opaque <-> numéro de série au niveau repository (LOT 4).

Couvre les deux accès ajoutés à ``ProductQueryMixin`` :
- ``public_tokens_for`` : map serial → jeton pour la génération d'étiquettes ;
- ``serial_for_public_token`` : jeton → serial pour l'endpoint mobile resolve.

Base SQLite en mémoire (fixture ``db_session``) : insertion ORM directe, aucune
dépendance MariaDB requise pour ces lectures simples.
"""

from __future__ import annotations

from app.domain.models import Product, utc_now
from app.domain.repositories import ProductRepository


def _add_product(session, serial: str, token: str | None, *, deleted: bool = False) -> Product:
    product = Product(
        serial=serial,
        public_token=token,
        produit="Caisson",
        statut="Stock",
        deleted_at=utc_now() if deleted else None,
    )
    session.add(product)
    session.flush()
    return product


def test_public_tokens_for_returns_batch_map(db_session):
    _add_product(db_session, "AA0001", "TOK1aaaaaaaa")
    _add_product(db_session, "AA0002", "TOK2bbbbbbbb")
    repo = ProductRepository(db_session)

    mapping = repo.public_tokens_for(["AA0001", "AA0002", "AABSENT0"])

    assert mapping == {"AA0001": "TOK1aaaaaaaa", "AA0002": "TOK2bbbbbbbb"}


def test_public_tokens_for_skips_products_without_token(db_session):
    _add_product(db_session, "AA0001", None)  # hérité non backfillé
    repo = ProductRepository(db_session)

    assert repo.public_tokens_for(["AA0001"]) == {}


def test_serial_for_public_token_resolves(db_session):
    _add_product(db_session, "AA0001", "TOK1aaaaaaaa")
    repo = ProductRepository(db_session)

    assert repo.serial_for_public_token("TOK1aaaaaaaa") == "AA0001"


def test_serial_for_public_token_unknown_returns_none(db_session):
    repo = ProductRepository(db_session)

    assert repo.serial_for_public_token("INCONNU00000") is None


def test_serial_for_public_token_ignores_trashed(db_session):
    # Un produit en corbeille ne doit pas être résolu publiquement.
    _add_product(db_session, "AA0001", "TOK1aaaaaaaa", deleted=True)
    repo = ProductRepository(db_session)

    assert repo.serial_for_public_token("TOK1aaaaaaaa") is None
