"""Tests purs (SQLite) de l'export produit par lots — audit A02.

Vérifient que `export_rows_iter` lit toutes les lignes malgré le découpage en
lots (LIMIT/OFFSET) et que `export_rows` reste une vue matérialisée équivalente.
"""

from datetime import datetime

from app.domain.models import Product
from app.domain.repositories import ProductRepository


def _seed(db_session, count: int) -> None:
    db_session.add_all(
        Product(serial=f"EXP{i:05d}", produit="Capteur", statut="Stock")
        for i in range(1, count + 1)
    )
    db_session.commit()


def test_export_rows_iter_returns_all_rows_across_batches(db_session):
    _seed(db_session, 5)
    repo = ProductRepository(db_session)
    serials = [row["serial"] for row in repo.export_rows_iter(batch_size=2)]
    # Complétude + ordre stable malgré une taille de lot inférieure au total.
    assert serials == [f"EXP{i:05d}" for i in range(1, 6)]


def test_export_rows_matches_iter(db_session):
    _seed(db_session, 3)
    repo = ProductRepository(db_session)
    materialized = [row["serial"] for row in repo.export_rows()]
    streamed = [row["serial"] for row in repo.export_rows_iter()]
    assert materialized == streamed == ["EXP00001", "EXP00002", "EXP00003"]


def test_export_rows_iter_excludes_soft_deleted_by_default(db_session):
    db_session.add_all(
        [
            Product(serial="EXP00001", produit="Actif", statut="Stock"),
            Product(
                serial="EXP00002",
                produit="Supprime",
                statut="Stock",
                deleted_at=datetime(2026, 1, 1, 12, 0, 0),
            ),
        ]
    )
    db_session.commit()
    repo = ProductRepository(db_session)
    assert [row["serial"] for row in repo.export_rows_iter()] == ["EXP00001"]
    # include_trash=True ne renvoie que les supprimés.
    assert [row["serial"] for row in repo.export_rows_iter(include_trash=True)] == ["EXP00002"]
