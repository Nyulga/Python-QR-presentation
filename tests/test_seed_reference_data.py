"""Tests du seed de référence explicite (scripts/seed_initial_reference_data).

Intégration MariaDB (testcontainers, auto-skip sans Docker) : prouve
l'idempotence (check-then-insert), l'UTF-8 et le rattachement aux familles.
"""

from __future__ import annotations

from sqlalchemy import text

from scripts.seed_initial_reference_data import seed_reference_data

pytest_plugins = ["conftest_mariadb"]


def _clear(session):
    session.execute(text("SET FOREIGN_KEY_CHECKS=0"))
    session.execute(text("DELETE FROM sous_ensemble_produit"))
    session.execute(text("DELETE FROM product_families"))
    session.execute(text("SET FOREIGN_KEY_CHECKS=1"))
    session.commit()


def test_seed_is_idempotent_and_utf8(mariadb_session):
    _clear(mariadb_session)
    try:
        first = seed_reference_data(mariadb_session)
        assert first["families_created"] == 4
        assert first["sous_ensembles_created"] == 8
        assert first["links_set"] == 7

        # Deuxième passage : rien de neuf (idempotent, sans INSERT IGNORE masquant).
        second = seed_reference_data(mariadb_session)
        assert second == {"families_created": 0, "sous_ensembles_created": 0, "links_set": 0}

        # UTF-8 correct (pas de mojibake) + rattachement.
        rows = dict(
            mariadb_session.execute(
                text(
                    """
                    SELECT se.nom, f.name
                    FROM sous_ensemble_produit se
                    LEFT JOIN product_families f ON f.id = se.family_id
                    """
                )
            ).all()
        )
        assert rows["Tête T4"] == "Technopar 4"
        assert rows["Tête Muza"] == "Muza"
        assert rows["Numéro de série non affecté"] is None
    finally:
        _clear(mariadb_session)
