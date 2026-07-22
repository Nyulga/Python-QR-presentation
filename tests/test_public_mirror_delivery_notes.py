"""Lecture multi-tenant des bons de livraison miroir (mission « rattachement »,
Lot 3).

Vérifie sur MariaDB réelle (testcontainers, auto-skip sans Docker) le filtrage
DÉRIVÉ à la lecture : un bon n'est visible que si ≥1 de ses lignes porte une
série accessible à l'entreprise ; le détail ne renvoie QUE les lignes accessibles
et QUE les bundles ayant ≥1 produit accessible ; réponse générique (None) pour un
bon inaccessible ou inexistant (anti-énumération). Les fonctions résolvent la
base via ``mirror_public_engine`` — monkeypatché ici vers le conteneur de test.
"""

from __future__ import annotations

import json

import pytest
from sqlalchemy import text

pytest_plugins = ["conftest_mariadb"]

from app.domain import public_mirror  # noqa: E402
from app.domain.public_mirror import (  # noqa: E402
    read_public_delivery_note_detail,
    read_public_delivery_notes_for_serials,
)

_DDL = (
    """
    CREATE TABLE mirror_public_delivery_notes (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_mirror_public_delivery_notes_serial (serial)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE mirror_public_delivery_note_lines (
      id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
      delivery_note_id INT NOT NULL,
      normalized_serial VARCHAR(100) NOT NULL,
      bundle_serial VARCHAR(100) NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      KEY idx_lines_note (delivery_note_id),
      KEY idx_lines_serial (normalized_serial)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
)


def _insert_note(conn, note_id, serial, *, header_fields=None, line_columns=None, bundles=None):
    payload = {
        "header_fields": header_fields or [],
        "line_columns": line_columns or [],
        "bundles": bundles or [],
    }
    conn.execute(
        text(
            "INSERT INTO mirror_public_delivery_notes (id, serial, payload_json) "
            "VALUES (:id, :serial, :payload)"
        ),
        {"id": note_id, "serial": serial, "payload": json.dumps(payload)},
    )


def _insert_line(conn, note_id, normalized_serial, *, bundle_serial=None, values=None):
    conn.execute(
        text(
            "INSERT INTO mirror_public_delivery_note_lines "
            "(delivery_note_id, normalized_serial, bundle_serial, payload_json) "
            "VALUES (:note, :serial, :bundle, :payload)"
        ),
        {
            "note": note_id,
            "serial": normalized_serial,
            "bundle": bundle_serial,
            "payload": json.dumps({"values": values or {}}),
        },
    )


@pytest.fixture()
def mirror_bl(mariadb_engine, monkeypatch):
    """Tables BL miroir vierges + ``mirror_public_engine`` pointé sur le conteneur."""
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_delivery_note_lines"))
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_delivery_notes"))
        for ddl in _DDL:
            conn.execute(text(ddl))
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: mariadb_engine)
    yield mariadb_engine
    with mariadb_engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_delivery_note_lines"))
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_delivery_notes"))


def test_list_visible_only_if_one_line_accessible(mirror_bl):
    with mirror_bl.begin() as conn:
        _insert_note(conn, 1, "BL-1")
        _insert_line(conn, 1, "AA0001")
        _insert_note(conn, 2, "BL-2")
        _insert_line(conn, 2, "BB0002")  # série d'un autre client

    visible = read_public_delivery_notes_for_serials({"AA0001"})

    assert [n["serial"] for n in visible] == ["BL-1"]
    assert visible[0]["accessible_line_count"] == 1


def test_list_counts_only_accessible_lines(mirror_bl):
    with mirror_bl.begin() as conn:
        _insert_note(conn, 1, "BL-1")
        _insert_line(conn, 1, "AA0001")
        _insert_line(conn, 1, "AA0002")
        _insert_line(conn, 1, "ZZ9999")  # inaccessible

    visible = read_public_delivery_notes_for_serials({"AA0001", "AA0002"})

    assert len(visible) == 1
    # Le compteur ne tient compte QUE des lignes accessibles.
    assert visible[0]["accessible_line_count"] == 2


def test_list_empty_when_no_accessible_serials(mirror_bl):
    with mirror_bl.begin() as conn:
        _insert_note(conn, 1, "BL-1")
        _insert_line(conn, 1, "AA0001")

    assert read_public_delivery_notes_for_serials(set()) == []
    assert read_public_delivery_notes_for_serials({"NOPE"}) == []


def test_detail_returns_only_accessible_lines(mirror_bl):
    with mirror_bl.begin() as conn:
        _insert_note(
            conn,
            1,
            "BL-1",
            header_fields=[{"key": "order_number", "label": "N° commande", "value": "CMD-1"}],
            line_columns=[{"key": "product_family", "label": "Produit"}],
        )
        _insert_line(conn, 1, "AA0001", values={"product_family": "Muza"})
        _insert_line(conn, 1, "ZZ0009", values={"product_family": "SECRET"})

    detail = read_public_delivery_note_detail("BL-1", {"AA0001"})

    assert detail is not None
    assert detail["serial"] == "BL-1"
    assert len(detail["lines"]) == 1
    assert detail["lines"][0]["values"] == {"product_family": "Muza"}
    # La ligne inaccessible (et sa valeur) n'apparaît nulle part.
    assert all("SECRET" not in json.dumps(line) for line in detail["lines"])
    assert detail["header_fields"][0]["value"] == "CMD-1"


def test_detail_none_when_fully_inaccessible(mirror_bl):
    """Bon existant mais aucune ligne accessible → None (indistinguable d'absent)."""
    with mirror_bl.begin() as conn:
        _insert_note(conn, 1, "BL-1")
        _insert_line(conn, 1, "ZZ0009")

    assert read_public_delivery_note_detail("BL-1", {"AA0001"}) is None


def test_detail_none_when_note_absent(mirror_bl):
    assert read_public_delivery_note_detail("BL-INCONNU", {"AA0001"}) is None


def test_detail_none_when_no_accessible_serials(mirror_bl):
    with mirror_bl.begin() as conn:
        _insert_note(conn, 1, "BL-1")
        _insert_line(conn, 1, "AA0001")

    assert read_public_delivery_note_detail("BL-1", set()) is None


def test_detail_filters_bundles_by_accessible_lines(mirror_bl):
    """Bon mixte bundle+solo : seuls les bundles avec ≥1 produit accessible restent."""
    with mirror_bl.begin() as conn:
        _insert_note(
            conn,
            1,
            "BL-1",
            bundles=[
                {"serial": "BND-1", "label": "L1", "count": 1},
                {"serial": "BND-2", "label": "L2", "count": 1},
            ],
        )
        # Ligne bundle accessible + ligne solo accessible + ligne bundle inaccessible.
        _insert_line(conn, 1, "AA0001", bundle_serial="BND-1")
        _insert_line(conn, 1, "AA0002")  # produit seul accessible
        _insert_line(conn, 1, "CC0003", bundle_serial="BND-2")  # inaccessible

    detail = read_public_delivery_note_detail("BL-1", {"AA0001", "AA0002"})

    assert detail is not None
    assert len(detail["lines"]) == 2
    # BND-2 (aucun produit accessible) est retiré ; BND-1 conservé.
    assert [b["serial"] for b in detail["bundles"]] == ["BND-1"]
