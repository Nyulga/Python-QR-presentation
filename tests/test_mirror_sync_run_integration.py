"""Filet d'intégration de MirrorSyncService.run (audit A04, phase 2).

Le cœur de synchronisation (`run` → `_sync_public_product_sheets` /
`_sync_public_bundles`) frappe la base et n'avait **aucune couverture**. Ce
module verrouille son comportement de bout en bout AVANT toute décomposition
ultérieure du god class.

Stratégie : un unique conteneur MariaDB (testcontainers) sert à la fois de base
**source** (tables intranet seedées via l'ORM) et de base **miroir** (les tables
``mirror_*`` y sont créées à la demande par `run`). Les paramètres par défaut de
``AppSettingRepository`` suffisent (aucune ligne ``app_settings`` requise).

Auto-skip si Docker est absent (cf. conftest_mariadb.py).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import text

pytest_plugins = ["conftest_mariadb"]


def _settings(mirror_url: str) -> SimpleNamespace:
    return SimpleNamespace(
        mirror_database_url=mirror_url,
        db_connect_timeout_seconds=10,
        base_url="https://intra.example",
        mirror_base_url="https://public.example",
    )


# Tables nettoyées entre chaque test : source (intranet) + miroir.
_SOURCE_TABLES = (
    "bundle_items",
    "bundles",
    "controles_qualite",
    "Serial_Number",
    "sous_ensemble_produit",
    "product_families",
    "app_settings",
)
_MIRROR_TABLES = (
    "mirror_public_product_sheets",
    "mirror_public_bundles",
)

# Schéma miroir = baseline Alembic miroir (alembic/mirror/versions/0001). Depuis
# la mission prod, `run` ne crée plus les tables miroir (plus de DDL au runtime) :
# la migration les pose. La fixture reproduit ce DDL pour simuler une base migrée.
_MIRROR_DDL = (
    """
    CREATE TABLE mirror_public_product_sheets (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      public_token VARCHAR(32) NULL,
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
      UNIQUE KEY uq_mirror_public_product_sheets_serial (serial),
      UNIQUE KEY uq_mirror_public_product_sheets_public_token (public_token),
      KEY idx_mirror_public_product_sheets_statut (statut)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE mirror_public_bundles (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      public_token VARCHAR(32) NULL,
      label VARCHAR(150) NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_mirror_public_bundles_serial (serial),
      UNIQUE KEY uq_mirror_public_bundles_public_token (public_token)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
)


def _reset_mirror_schema(conn) -> None:
    for table in _MIRROR_TABLES:
        conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
    for ddl in _MIRROR_DDL:
        conn.execute(text(ddl))


@pytest.fixture()
def sync_env(mariadb_engine, mariadb_session):
    """Base source+miroir vierge + service prêt à synchroniser.

    Repart d'un état propre : vide les tables source et (re)pose les tables
    miroir via leur DDL de baseline (le service ne les crée plus).
    """
    from app.domain.mirror_sync import MirrorSyncService

    mirror_url = mariadb_engine.url.render_as_string(hide_password=False)
    with mariadb_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in _SOURCE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))
        _reset_mirror_schema(conn)
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))

    service = MirrorSyncService(mariadb_session, _settings(mirror_url))
    yield service, mariadb_session, mariadb_engine

    with mariadb_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in _SOURCE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))
        for table in _MIRROR_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


def _seed_family_and_product(
    session, *, serial: str, statut: str = "Stock", deleted: bool = False, public_token: str = ""
):
    from app.domain.models import Category, Product, ProductFamily, utc_now

    family = ProductFamily(name="Muza")
    session.add(family)
    session.flush()
    category = Category(nom="Caisson Muza", family_id=family.id)
    session.add(category)
    session.flush()
    product = Product(
        serial=serial,
        # LOT 4 : la construction ORM directe ne pose pas de jeton (c'est le rôle
        # du repository) ; on le fournit explicitement quand le test en a besoin.
        public_token=public_token or None,
        product_family_id=family.id,
        sous_ensemble_id=category.id,
        produit="Caisson Muza",
        statut=statut,
        deleted_at=utc_now() if deleted else None,
    )
    session.add(product)
    session.flush()
    return family, category, product


def test_run_syncs_active_product_sheet(sync_env):
    service, session, engine = sync_env
    _seed_family_and_product(
        session, serial="AA0001", statut="Stock", public_token="Xk7Qm2Lp9Rt4"
    )
    session.commit()

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_product_sheets"] == 1
    # Point d'accroche auto-grant portail (mission « rattachement ») : le run
    # expose la série + le client RÉELS des produits publiés (ici client vide).
    assert result["published_products"] == [{"serial": "AA0001", "client": ""}]

    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT serial, public_token, product_family, statut, qr_url, payload_json "
                "FROM mirror_public_product_sheets"
            )
        ).mappings().first()
    assert row is not None
    assert row["serial"] == "AA0001"
    assert row["product_family"] == "Muza"
    assert row["statut"] == "Stock"
    # LOT 4 : le jeton opaque est publié et le lien QR l'encode — le numéro de
    # série n'apparaît PLUS dans l'URL (anti-énumération).
    assert row["public_token"] == "Xk7Qm2Lp9Rt4"
    assert "Xk7Qm2Lp9Rt4" in row["qr_url"]
    assert "/p/" in row["qr_url"]
    assert "AA0001" not in row["qr_url"]
    assert "Muza" in row["payload_json"]


def test_published_products_exposent_le_client_reel_meme_non_public(sync_env):
    """L'auto-grant doit rattacher sur le client RÉEL du produit, indépendamment
    des champs choisis pour l'affichage public (aucun champ public sélectionné
    ici) — sinon un client jamais publié en clair ne serait jamais rattaché."""
    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Stock")
    product.client = "Kaiser"
    session.commit()

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["published_products"] == [{"serial": "AA0001", "client": "Kaiser"}]


def test_run_excludes_soft_deleted_products(sync_env):
    service, session, engine = sync_env
    # Un produit actif + un produit en corbeille (deleted_at) sur la même famille.
    from app.domain.models import Product, utc_now

    family, category, _ = _seed_family_and_product(session, serial="AA0001", statut="Stock")
    session.add(
        Product(
            serial="AA0002",
            product_family_id=family.id,
            sous_ensemble_id=category.id,
            produit="Caisson Muza",
            statut="Stock",
            deleted_at=utc_now(),
        )
    )
    session.commit()

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    # Seul AA0001 est publié : AA0002 (deleted_at non nul) est exclu.
    assert result["counts"]["mirror_public_product_sheets"] == 1
    with engine.connect() as conn:
        serials = [
            r["serial"]
            for r in conn.execute(text("SELECT serial FROM mirror_public_product_sheets")).mappings()
        ]
    assert serials == ["AA0001"]


def test_run_syncs_bundle(sync_env):
    service, session, engine = sync_env
    from app.domain.models import Bundle, BundleItem

    # Jeton posé sur le PRODUIT membre (pas seulement sur le bundle) : verrouille
    # le lien cliquable /p/{token} de la fiche bundle publique vers ses membres.
    _seed_family_and_product(
        session, serial="AA0001", statut="Stock", public_token="Xk7Qm2Lp9Rt4"
    )
    # LOT 4b : la construction ORM directe ne pose pas de jeton ; on le fournit.
    bundle = Bundle(serial="BND-0001", label="CMD-001", public_token="Bdl7Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="AA0001"))
    session.commit()

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_bundles"] == 1
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT serial, public_token, label, payload_json FROM mirror_public_bundles")
        ).mappings().first()
    assert row is not None
    assert row["serial"] == "BND-0001"
    assert row["label"] == "CMD-001"
    # LOT 4b : le jeton opaque du bundle est publié dans le miroir.
    assert row["public_token"] == "Bdl7Qm2Lp9Rt"
    # Le payload du bundle contient le produit rattaché.
    assert "AA0001" in row["payload_json"]
    # Le jeton opaque du PRODUIT membre est aussi publié dans l'item du payload
    # (indépendamment des colonnes affichées) : c'est lui qui permet au gabarit
    # de lier vers /p/{public_token} au lieu de l'ancien /product?sn= (410 Gone).
    assert "Xk7Qm2Lp9Rt4" in row["payload_json"]


def test_run_errors_without_mirror_database():
    """Garde : pas de base miroir configurée → statut error, pas de crash."""
    from app.domain.mirror_sync import MirrorSyncService

    service = MirrorSyncService(None, _settings(""))
    result = service.run(["public_product_sheet"])
    assert result["status"] == "error"
