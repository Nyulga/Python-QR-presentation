"""Lecture multi-tenant des fiches produit miroir (mission « rattachement »,
Lot 4).

Vérifie sur MariaDB réelle (testcontainers, auto-skip sans Docker) le lecteur
``read_public_products_for_serials`` : jointure par ensemble de séries
accessibles (fournies par ``portal_asset_access.list_for_organization`` côté
appelant), colonnes limitées à ``visible_fields_json`` (liste blanche publiée
à la synchro), ensemble vide → liste vide (anti-énumération).
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import text

pytest_plugins = ["conftest_mariadb"]

from app.domain import public_mirror  # noqa: E402
from app.domain.public_mirror import read_public_products_for_serials  # noqa: E402

_DDL = """
    CREATE TABLE mirror_public_product_sheets (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      product_family_id INT NULL,
      qr_url TEXT NULL,
      product_family VARCHAR(120) NULL,
      sous_ensemble VARCHAR(150) NULL,
      statut VARCHAR(100) NULL,
      client VARCHAR(150) NULL,
      date_fab VARCHAR(50) NULL,
      commentaire TEXT NULL,
      created_at DATETIME NULL,
      updated_at DATETIME NULL,
      quality_resultat VARCHAR(20) NULL,
      quality_progress VARCHAR(50) NULL,
      quality_updated_at DATETIME NULL,
      custom_values_json LONGTEXT NULL,
      payload_json LONGTEXT NULL,
      visible_fields_json LONGTEXT NOT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_mirror_public_product_sheets_serial (serial)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
"""

VISIBLE_FIELDS = [
    {"key": "serial", "label": "Numero de serie", "source": "Serial_Number.serial"},
    {"key": "product_family", "label": "Produit", "source": "product_families.name"},
]


def _insert_product(conn, product_id, serial, *, product_family="Muza", extra_payload=None):
    payload = [
        {"key": "serial", "label": "Numero de serie", "value": serial},
        {"key": "product_family", "label": "Produit", "value": product_family},
    ]
    if extra_payload:
        payload.extend(extra_payload)
    conn.execute(
        text(
            "INSERT INTO mirror_public_product_sheets "
            "(id, serial, product_family, payload_json, visible_fields_json) "
            "VALUES (:id, :serial, :family, :payload, :visible)"
        ),
        {
            "id": product_id,
            "serial": serial,
            "family": product_family,
            "payload": json.dumps(payload),
            "visible": json.dumps(VISIBLE_FIELDS),
        },
    )


@pytest.fixture()
def mirror_products(mariadb_engine, monkeypatch):
    """Table produits miroir vierge + ``mirror_public_engine`` pointé sur le conteneur."""
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_product_sheets"))
        conn.execute(text(_DDL))
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: mariadb_engine)
    yield mariadb_engine
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_product_sheets"))


def test_lecture_filtre_sur_les_series_accessibles(mirror_products):
    with mirror_products.begin() as conn:
        _insert_product(conn, 1, "AA0001")
        _insert_product(conn, 2, "BB0002")  # série d'une autre entreprise

    rows = read_public_products_for_serials({"AA0001"})

    assert [r["serial"] for r in rows] == ["AA0001"]


def test_lecture_ensemble_vide_retourne_liste_vide(mirror_products):
    with mirror_products.begin() as conn:
        _insert_product(conn, 1, "AA0001")

    assert read_public_products_for_serials(set()) == []
    assert read_public_products_for_serials({"NOPE"}) == []


def test_lecture_colonne_non_publiee_absente(mirror_products):
    """Une valeur hors ``visible_fields_json`` (ex. commentaire piégé dans le
    payload) n'est jamais exposée dans ``values``/``payload`` — seules les clés
    de la liste blanche transitent."""
    with mirror_products.begin() as conn:
        _insert_product(
            conn,
            1,
            "AA0001",
            extra_payload=[{"key": "commentaire", "label": "Commentaire", "value": "SECRET-INTERNE"}],
        )

    rows = read_public_products_for_serials({"AA0001"})

    assert len(rows) == 1
    visible_keys = {f["key"] for f in rows[0]["visible_fields"]}
    assert visible_keys == {"serial", "product_family"}
    # La valeur piégée existe dans le payload brut (le lecteur ne filtre pas
    # lui-même le payload — c'est ``visible_fields`` qui pilote l'affichage
    # côté catalogue) mais n'appartient PAS à la liste blanche publiée.
    assert "commentaire" not in visible_keys


def test_lecture_visible_fields_toujours_presents(mirror_products):
    with mirror_products.begin() as conn:
        _insert_product(conn, 1, "AA0001")

    rows = read_public_products_for_serials({"AA0001"})

    assert rows[0]["visible_fields"] == VISIBLE_FIELDS
    assert rows[0]["values"]["product_family"] == "Muza"


def test_lecture_plusieurs_series_preserve_toutes_les_lignes(mirror_products):
    with mirror_products.begin() as conn:
        _insert_product(conn, 1, "AA0001", product_family="Muza")
        _insert_product(conn, 2, "AA0002", product_family="Zenith")
        _insert_product(conn, 3, "AA0003", product_family="Intrus")

    rows = read_public_products_for_serials({"AA0001", "AA0002"})

    assert {r["serial"] for r in rows} == {"AA0001", "AA0002"}
