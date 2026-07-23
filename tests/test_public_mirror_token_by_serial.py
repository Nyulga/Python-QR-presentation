"""Lecteur miroir série → jeton opaque (lot R1) sur MariaDB réelle.

Vérifie ``read_public_token_by_serial`` (chemin interne de la recherche publique
série+code, appelé UNIQUEMENT après vérif HMAC réussie) : requête paramétrée par
série normalisée, renvoie le ``public_token`` ou ``None`` (série absente / sans
jeton). Testcontainers MariaDB, auto-skip sans Docker.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytest_plugins = ["conftest_mariadb"]

from app.domain import public_mirror  # noqa: E402
from app.domain.public_mirror import read_public_token_by_serial  # noqa: E402

_DDL = """
    CREATE TABLE mirror_public_product_sheets (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      public_token VARCHAR(32) NULL,
      product_family_id INT NULL,
      payload_json LONGTEXT NULL,
      visible_fields_json LONGTEXT NOT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_mirror_public_product_sheets_serial (serial)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""


def _insert(conn, product_id, serial, public_token):
    conn.execute(
        text(
            "INSERT INTO mirror_public_product_sheets "
            "(id, serial, public_token, payload_json, visible_fields_json) "
            "VALUES (:id, :serial, :token, '[]', '[]')"
        ),
        {"id": product_id, "serial": serial, "token": public_token},
    )


@pytest.fixture()
def mirror_products(mariadb_engine, monkeypatch):
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_product_sheets"))
        conn.execute(text(_DDL))
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: mariadb_engine)
    yield mariadb_engine
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_product_sheets"))


def test_serie_connue_retourne_le_jeton(mirror_products):
    with mirror_products.begin() as conn:
        _insert(conn, 1, "AA0042", "Xk7Qm2Lp9Rt4")

    assert read_public_token_by_serial("AA0042") == "Xk7Qm2Lp9Rt4"


def test_serie_inconnue_retourne_none(mirror_products):
    with mirror_products.begin() as conn:
        _insert(conn, 1, "AA0042", "Xk7Qm2Lp9Rt4")

    assert read_public_token_by_serial("ZZ9999") is None


def test_serie_sans_jeton_retourne_none(mirror_products):
    # Ligne héritée non backfillée (jeton NULL) : pas de redirection possible.
    with mirror_products.begin() as conn:
        _insert(conn, 1, "BB0007", None)

    assert read_public_token_by_serial("BB0007") is None


def test_serie_vide_retourne_none(mirror_products):
    assert read_public_token_by_serial("") is None
    assert read_public_token_by_serial("   ") is None
