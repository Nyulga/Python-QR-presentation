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

import json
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
    "delivery_notes",
    # Valeurs AVANT champs et produits (lots P2/P3 : les tests de politique en
    # créent ; FK CASCADE neutralisées par ``FOREIGN_KEY_CHECKS=0`` au nettoyage).
    "product_custom_field_values",
    "product_custom_fields",
    "Serial_Number",
    # Mission Sync SQL gouvernance publication (Lot 1) : nettoyées elles aussi
    # pour ne pas polluer les tests réf/SAV/plaque suivants. Lot P3 : les
    # politiques par référence AVANT ``product_references`` (FK CASCADE — mais
    # ``FOREIGN_KEY_CHECKS=0`` pendant le nettoyage : la cascade ne joue pas,
    # sans le DELETE explicite les politiques fuiteraient d'un test à l'autre).
    "reference_publication_fields",
    "reference_nameplate_specs",
    # Politiques de publication par référence (lot P1/P2) : purgées AVANT les
    # références (FOREIGN_KEY_CHECKS=0 désactive aussi le CASCADE côté MySQL).
    "reference_publication_fields",
    # v1.2.0 : satellites commerciaux + catalogue commercial (après les
    # articles qui le référencent — FK RESTRICT, neutralisée au nettoyage).
    "commercial_reference_publication_fields",
    "commercial_reference_nameplate_specs",
    "product_references",
    "commercial_references",
    "clients",
    "sous_ensemble_produit",
    "product_families",
    "app_settings",
)
_MIRROR_TABLES = (
    "mirror_public_product_sheets",
    "mirror_public_bundles",
    "mirror_public_delivery_note_lines",
    "mirror_public_delivery_notes",
    # Migration miroir 0005 (mission SAV/RMA, lot S5).
    "mirror_public_rma_comments",
    "mirror_public_rma_cases",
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
    # Bons de livraison publics (migration miroir 0004, Lot 3).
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
      KEY idx_mirror_public_delivery_note_lines_note (delivery_note_id),
      KEY idx_mirror_public_delivery_note_lines_serial (normalized_serial)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    # Dossiers SAV consultables par jeton (migration miroir 0005, lot S5). Ces
    # deux tables sont posées ici bien que ce fichier ne teste PAS le SAV : la
    # synchro les touche à chaque passage (purge), et le schéma reproduit doit
    # rester celui d'une base réellement migrée à head — c'est ce que vérifie
    # ``test_recette_migration_c8``.
    """
    CREATE TABLE mirror_public_rma_cases (
      id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
      public_token VARCHAR(64) NOT NULL,
      rma_number VARCHAR(20) NOT NULL,
      status VARCHAR(100) NULL,
      opened_at DATETIME NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_mirror_public_rma_cases_token (public_token)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE mirror_public_rma_comments (
      id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
      public_token VARCHAR(64) NOT NULL,
      created_at DATETIME NULL,
      author_label VARCHAR(100) NULL,
      content TEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      KEY idx_mirror_public_rma_comments_token (public_token)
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
    session, *, serial: str, statut: str = "Expédié", deleted: bool = False, public_token: str = ""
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
        session, serial="AA0001", statut="Expédié", public_token="Xk7Qm2Lp9Rt4"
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
    # Lot P2 (évolution consciente) : produit SANS référence → publication
    # minimale sûre §18 (serial/produit/sous-ensemble/réf/désignation). Le
    # statut n'en fait pas partie : colonne miroir vide (avant le lot, la
    # sélection GLOBALE par défaut publiait "statut").
    assert row["statut"] is None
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
    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    product.client = "Kaiser"
    session.commit()

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["published_products"] == [{"serial": "AA0001", "client": "Kaiser"}]


def test_run_excludes_soft_deleted_products(sync_env):
    service, session, engine = sync_env
    # Un produit actif + un produit en corbeille (deleted_at) sur la même famille.
    from app.domain.models import Product, utc_now

    family, category, _ = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    session.add(
        Product(
            serial="AA0002",
            product_family_id=family.id,
            sous_ensemble_id=category.id,
            produit="Caisson Muza",
            statut="Expédié",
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
        session, serial="AA0001", statut="Expédié", public_token="Xk7Qm2Lp9Rt4"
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


# ---------------------------------------------------------------------------
# Bons de livraison publics (Lot 3) — publication au miroir + liste blanche
# ---------------------------------------------------------------------------


def _set_delivery_note_whitelist(session, *, fields, custom_ids=None):
    """Configure la liste blanche BL (opt-in). ``user=None`` accepté par set().

    Lot P5 : passe par le setter des DOCUMENTS publics (l'ex-setter 9 clés a
    disparu avec la sélection globale obsolète)."""
    from app.domain.repositories import AppSettingRepository

    AppSettingRepository(session).set_public_document_settings(
        None,
        delivery_note_fields=fields,
        delivery_note_custom_field_ids=custom_ids or [],
    )


def _seed_delivery_note(session, *, serial, order_number, rows, bundles=None, fields=None):
    from app.domain.models import DeliveryNote

    snapshot = {"fields": fields or [], "rows": rows, "bundles": bundles or []}
    note = DeliveryNote(
        serial=serial,
        order_number=order_number or None,
        product_count=len(rows),
        bundle_count=len(bundles or []),
        rows_json=json.dumps(snapshot, ensure_ascii=False),
        created_by_user_id=None,
        created_by_username="tester",
    )
    session.add(note)
    session.flush()
    return note


def _line(serial, *, family="Muza", sous_ensemble="Caisson", ref_code="", ref_designation="",
          bundle_serial="", values=None):
    return {
        "serial": serial,
        "product_family": family,
        "sous_ensemble": sous_ensemble,
        "reference_code": ref_code,
        "reference_designation": ref_designation,
        "bundle_serial": bundle_serial,
        "values": values or {},
    }


def test_run_publishes_delivery_notes_with_whitelist(sync_env):
    service, session, engine = sync_env
    _set_delivery_note_whitelist(
        session, fields=["order_number", "date", "product_family", "reference_code"]
    )
    _seed_delivery_note(
        session,
        serial="BL-000001",
        order_number="CMD-42",
        rows=[
            _line("AA0001", ref_code="REF-1", ref_designation="Designation 1"),
            _line("aa0002", ref_code="REF-2", bundle_serial="BND-1"),
        ],
        bundles=[{"serial": "BND-1", "label": "CMD-42", "count": 1}],
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_delivery_notes"] == 1

    with engine.connect() as conn:
        header = conn.execute(
            text("SELECT serial, payload_json FROM mirror_public_delivery_notes")
        ).mappings().first()
        lines = conn.execute(
            text(
                "SELECT normalized_serial, bundle_serial, payload_json "
                "FROM mirror_public_delivery_note_lines ORDER BY normalized_serial"
            )
        ).mappings().all()

    assert header["serial"] == "BL-000001"
    payload = json.loads(header["payload_json"])
    header_values = {f["key"]: f["value"] for f in payload["header_fields"]}
    assert header_values["order_number"] == "CMD-42"
    assert header_values["date"]  # date renseignée (created_at)
    # Seules les colonnes de LIGNE cochées figurent dans les descripteurs.
    assert {c["key"] for c in payload["line_columns"]} == {"product_family", "reference_code"}
    # Bundle : n° + nombre publiés ; PAS le label (= n° commande, gouverné par la
    # fiche bundle). "CMD-42" ici = order_number du BON (coché), pas celui du bundle.
    assert payload["bundles"] == [{"serial": "BND-1", "count": 1}]
    # 2 lignes ; série NORMALISÉE (aa0002 → AA0002), jamais la valeur brute.
    assert [line["normalized_serial"] for line in lines] == ["AA0001", "AA0002"]
    assert lines[0]["bundle_serial"] is None
    assert lines[1]["bundle_serial"] == "BND-1"
    values0 = json.loads(lines[0]["payload_json"])["values"]
    assert values0 == {"product_family": "Muza", "reference_code": "REF-1"}


def test_run_delivery_note_unchecked_column_and_author_absent(sync_env):
    """Colonne non cochée ABSENTE des tables miroir ; auteur jamais publié."""
    service, session, engine = sync_env
    _set_delivery_note_whitelist(session, fields=["order_number"])  # aucun champ de ligne
    _seed_delivery_note(
        session,
        serial="BL-000002",
        order_number="CMD-9",
        rows=[_line("AA0001", family="SECRET-FAMILY", ref_code="R", ref_designation="D")],
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    with engine.connect() as conn:
        header = conn.execute(
            text("SELECT payload_json FROM mirror_public_delivery_notes")
        ).mappings().first()
        line = conn.execute(
            text("SELECT payload_json FROM mirror_public_delivery_note_lines")
        ).mappings().first()

    # product_family non coché : absent des colonnes ET des valeurs de ligne.
    assert "SECRET-FAMILY" not in header["payload_json"]
    assert "SECRET-FAMILY" not in line["payload_json"]
    assert json.loads(header["payload_json"])["line_columns"] == []
    assert json.loads(line["payload_json"])["values"] == {}
    # created_by_username n'est JAMAIS recopié au miroir.
    assert "tester" not in header["payload_json"]
    assert "tester" not in line["payload_json"]


def test_run_delivery_note_custom_logistic_column(sync_env):
    """Colonne logistique dynamique : cochée publiée, non cochée jamais publiée."""
    service, session, engine = sync_env
    from app.domain.models import ProductCustomField

    field = ProductCustomField(field_key="lot", label="Numero de lot")
    other = ProductCustomField(field_key="interne", label="Champ interne")
    session.add_all([field, other])
    session.flush()
    _set_delivery_note_whitelist(session, fields=[], custom_ids=[field.id])
    _seed_delivery_note(
        session,
        serial="BL-000003",
        order_number="",
        rows=[
            _line(
                "AA0001",
                values={str(field.id): "LOT-777", str(other.id): "LEAK-ME"},
            )
        ],
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_delivery_notes"] == 1
    with engine.connect() as conn:
        header = conn.execute(
            text("SELECT payload_json FROM mirror_public_delivery_notes")
        ).mappings().first()
        line = conn.execute(
            text("SELECT payload_json FROM mirror_public_delivery_note_lines")
        ).mappings().first()

    values = json.loads(line["payload_json"])["values"]
    assert values[f"custom_{field.id}"] == "LOT-777"
    # Le champ NON coché ne fuit pas, même présent dans le snapshot source.
    assert "LEAK-ME" not in line["payload_json"]
    assert f"custom_{other.id}" not in line["payload_json"]
    line_columns = {c["key"]: c["label"] for c in json.loads(header["payload_json"])["line_columns"]}
    assert line_columns[f"custom_{field.id}"] == "Numero de lot"


def test_run_delivery_notes_empty_whitelist_publishes_nothing(sync_env):
    """Liste blanche vide (défaut) → zéro publication BL (tables vides, compteur 0)."""
    service, session, engine = sync_env
    _seed_delivery_note(
        session,
        serial="BL-000004",
        order_number="CMD",
        rows=[_line("AA0001")],
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_delivery_notes"] == 0
    with engine.connect() as conn:
        n_headers = conn.execute(
            text("SELECT COUNT(*) FROM mirror_public_delivery_notes")
        ).scalar()
        n_lines = conn.execute(
            text("SELECT COUNT(*) FROM mirror_public_delivery_note_lines")
        ).scalar()
    assert n_headers == 0
    assert n_lines == 0


def test_run_delivery_notes_idempotent(sync_env):
    """Deux synchros = aucun doublon (DELETE+INSERT)."""
    service, session, engine = sync_env
    _set_delivery_note_whitelist(session, fields=["order_number", "product_family"])
    _seed_delivery_note(
        session,
        serial="BL-000005",
        order_number="CMD",
        rows=[_line("AA0001"), _line("AA0002")],
    )
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    result2 = service.run(["public_product_sheet"])
    assert result2["status"] == "ok"
    assert result2["counts"]["mirror_public_delivery_notes"] == 1
    with engine.connect() as conn:
        n_headers = conn.execute(
            text("SELECT COUNT(*) FROM mirror_public_delivery_notes")
        ).scalar()
        n_lines = conn.execute(
            text("SELECT COUNT(*) FROM mirror_public_delivery_note_lines")
        ).scalar()
    assert n_headers == 1
    assert n_lines == 2


# ---------------------------------------------------------------------------
# Gouvernance de publication PAR RÉFÉRENCE (lot P2) — réf/désignation, contact
# SAV et plaque signalétique gouvernés par la politique ``product_sheet`` de la
# référence du produit (chemin miroir réel). Évolution CONSCIENTE des anciens
# tests ``publish_reference``/``publish_sav_contact`` : ces réglages globaux ne
# font plus autorité pour les produits (brief P2) — la couverture équivalente
# est reprise ci-dessous, clé par clé, au niveau de la politique.
# ---------------------------------------------------------------------------


def _set_sheet_policy(session, reference_id, keys):
    """Pose la politique ``product_sheet`` de la COMMERCIALE de l'article donné.

    v1.2.0 : les surfaces publiques suivent la politique de la référence
    COMMERCIALE (produit → article → commerciale) — l'aide prend toujours l'id
    ARTICLE (les scénarios raisonnent par produit) et résout la commerciale liée.
    """
    from app.domain.models import Reference
    from app.domain.repositories import CommercialReferencePublicationRepository

    article = session.get(Reference, int(reference_id))
    CommercialReferencePublicationRepository(session).replace_surface(
        article.commercial_reference_id, "product_sheet", list(keys), None
    )


def _seed_reference(session, sous_ensemble_id, family_id, *, code, designation):
    """Article + sa COMMERCIALE copie au même code (comportement migration 0026)."""
    from app.domain.models import Reference
    from conftest import commercial_ref_id

    ref = Reference(
        sous_ensemble_id=sous_ensemble_id,
        family_id=family_id,
        code=code,
        designation=designation,
        commercial_reference_id=commercial_ref_id(session, code, designation),
    )
    session.add(ref)
    session.flush()
    return ref


def _payload_of(engine):
    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT payload_json FROM mirror_public_product_sheets")
        ).scalar()
    return json.loads(raw), raw


def test_default_reference_policy_publishes_identity_without_sav(sync_env):
    """Caractérisation post-P2 : une référence créée par le REPOSITORY (politique
    par défaut §17) publie l'identité (serial/produit/sous-ensemble/réf/
    désignation) mais PAS le contact SAV (``sav_contact`` n'est pas dans le jeu
    par défaut — tout le reste est interne tant qu'un admin ne coche pas).

    Remplace consciemment l'ancienne caractérisation « défauts globaux ⇒
    comportement legacy » : depuis le lot P2 la config globale ne gouverne plus
    les produits ; l'équivalence de reprise legacy est verrouillée par la
    migration 0025 (MIG-1, lot P1), pas par la sync."""
    service, session, engine = sync_env
    from app.domain.repositories import ClientRepository, ReferenceRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = ReferenceRepository(session).add(category.id, "REF-1", "Designation Un")
    product.reference_id = ref["id"]
    product.client = "Kaiser"
    ClientRepository(session).create({"nom": "Kaiser", "email_sav": "sav@kaiser.example"})
    session.commit()  # aucune ligne app_settings : seule la politique par défaut joue

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    payload, raw = _payload_of(engine)
    keys = {item["key"] for item in payload}
    assert {"serial", "product_family", "sous_ensemble", "reference_code", "reference_designation"} <= keys
    assert next(i for i in payload if i["key"] == "reference_code")["value"] == "REF-1"
    assert next(i for i in payload if i["key"] == "reference_designation")["value"] == "Designation Un"
    # ``sav_contact`` hors du défaut §17 → contact réellement absent du miroir.
    assert "_sav_email" not in keys
    assert "sav@kaiser.example" not in raw


def test_policy_without_reference_keys_removes_reference_from_payload(sync_env):
    """La politique de la référence ne porte pas ``reference_code``/
    ``reference_designation`` → identité de la référence ABSENTE du payload
    (remplace l'ancien test ``publish_reference=False``, réglage global qui ne
    gouverne plus)."""
    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-1", designation="Designation Un")
    product.reference_id = ref.id
    session.commit()
    _set_sheet_policy(session, ref.id, ["serial"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    payload, raw = _payload_of(engine)
    keys = {item["key"] for item in payload}
    assert "reference_code" not in keys
    assert "reference_designation" not in keys
    assert "REF-1" not in raw
    assert "Designation Un" not in raw


def test_policy_with_reference_keys_keeps_reference_in_payload(sync_env):
    """Symétrique : les 2 clés posées explicitement dans la politique → présentes."""
    service, session, engine = sync_env
    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-2", designation="Designation Deux")
    product.reference_id = ref.id
    session.commit()
    _set_sheet_policy(session, ref.id, ["serial", "reference_code", "reference_designation"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    payload, _ = _payload_of(engine)
    keys = {item["key"] for item in payload}
    assert {"reference_code", "reference_designation"} <= keys


def test_policy_without_sav_contact_removes_sav_from_payload(sync_env):
    """R4 — ``sav_contact`` absent de la politique → ``_sav_email``/``_sav_title``
    RÉELLEMENT retirés du payload miroir (pas seulement masqués côté lecture).
    Remplace l'ancien test ``publish_sav_contact=False`` (réglage global)."""
    service, session, engine = sync_env
    from app.domain.repositories import ClientRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-1", designation="Designation Un")
    product.reference_id = ref.id
    product.client = "Kaiser"
    ClientRepository(session).create({"nom": "Kaiser", "email_sav": "sav@kaiser.example"})
    session.commit()
    _set_sheet_policy(session, ref.id, ["serial", "client"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    payload, raw = _payload_of(engine)
    keys = {item["key"] for item in payload}
    assert "_sav_email" not in keys
    assert "_sav_title" not in keys
    assert "sav@kaiser.example" not in raw


def test_policy_with_sav_contact_keeps_sav_in_payload(sync_env):
    service, session, engine = sync_env
    from app.domain.repositories import ClientRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-1", designation="Designation Un")
    product.reference_id = ref.id
    product.client = "Kaiser"
    ClientRepository(session).create({"nom": "Kaiser", "email_sav": "sav@kaiser.example"})
    session.commit()
    _set_sheet_policy(session, ref.id, ["serial", "sav_contact"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    payload, _ = _payload_of(engine)
    keys = {item["key"] for item in payload}
    assert {"_sav_email", "_sav_title"} <= keys


_NAMEPLATE_SERIAL_CLIENT_TEMPLATE = {
    "enabled": True,
    "made_in_france": True,
    "sections": [
        {
            "title": "Identification",
            "rows": [
                {"label": "N° série", "kind": "field", "value": "serial"},
                {"label": "Client", "kind": "field", "value": "client"},
            ],
        },
    ],
}


def test_nameplate_field_line_dropped_when_policy_forbids_it(sync_env):
    """Plaque contrainte à la politique de la référence (lot P2) : ligne
    ``field=client`` NON publiée au miroir si ``client`` n'est pas dans la
    politique ``product_sheet`` de la référence du produit (remplace l'ancienne
    contrainte par les champs cochés de la Sync SQL)."""
    service, session, engine = sync_env
    from app.domain.repositories import NameplateRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-1", designation="Designation Un")
    product.reference_id = ref.id
    product.client = "Kaiser"
    session.commit()
    NameplateRepository(session).set_template(_NAMEPLATE_SERIAL_CLIENT_TEMPLATE, None)
    _set_sheet_policy(session, ref.id, ["serial"])  # "client" absent → interdit
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    payload, _ = _payload_of(engine)
    nameplate_item = next(i for i in payload if i["key"] == "_nameplate")
    nameplate = json.loads(nameplate_item["value"])
    labels = [row["label"] for sec in nameplate["sections"] for row in sec["rows"]]
    assert "N° série" in labels  # "serial" structurel, toujours publié
    assert "Client" not in labels  # "client" hors politique → ligne absente
    assert "Kaiser" not in nameplate_item["value"]


def test_nameplate_field_line_emitted_when_policy_publishes_it(sync_env):
    """Symétrique : ``client`` dans la politique de la référence → la ligne apparaît."""
    service, session, engine = sync_env
    from app.domain.repositories import NameplateRepository

    family, category, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    ref = _seed_reference(session, category.id, family.id, code="REF-1", designation="Designation Un")
    product.reference_id = ref.id
    product.client = "Kaiser"
    session.commit()
    NameplateRepository(session).set_template(_NAMEPLATE_SERIAL_CLIENT_TEMPLATE, None)
    _set_sheet_policy(session, ref.id, ["serial", "client"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    payload, _ = _payload_of(engine)
    nameplate_item = next(i for i in payload if i["key"] == "_nameplate")
    nameplate = json.loads(nameplate_item["value"])
    labels = [row["label"] for sec in nameplate["sections"] for row in sec["rows"]]
    assert "Client" in labels


# ---------------------------------------------------------------------------
# Filtre d'éligibilité statut (v1.32.0) — le miroir ne publie que « Expédié et
# aval » ; les séries amont ne fuient par AUCUN canal public (invariant §3).
# ---------------------------------------------------------------------------


def _mirror_serials(engine) -> list[str]:
    with engine.connect() as conn:
        return [
            r["serial"]
            for r in conn.execute(
                text("SELECT serial FROM mirror_public_product_sheets ORDER BY serial")
            ).mappings()
        ]


def test_run_excludes_upstream_status_and_keeps_shipped(sync_env):
    """Produit amont (Contrôle qualité en cours) ABSENT ; produit Expédié PRÉSENT."""
    service, session, engine = sync_env
    family, category, _ = _seed_family_and_product(
        session, serial="SHIP01", statut="Expédié"
    )
    from app.domain.models import Product

    session.add(
        Product(
            serial="WIP001",
            product_family_id=family.id,
            sous_ensemble_id=category.id,
            produit="Caisson Muza",
            statut="Contrôle qualité en cours",
        )
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    # Seul le produit Expédié est publié ; la série amont ne part pas au miroir.
    assert result["counts"]["mirror_public_product_sheets"] == 1
    assert _mirror_serials(engine) == ["SHIP01"]


@pytest.mark.parametrize(
    "amont_statut",
    [
        "Non affecte",
        "Contrôle qualité en cours",
        "Fiche de fin de fab",
        "Produit fabriqué",
        "Non conforme",
        "Contrôle OK",
        "À vérifier",
        "Stock",
    ],
)
def test_run_excludes_every_upstream_status(sync_env, amont_statut):
    """Chaque statut amont d'« Expédié » est PRIVÉ : jamais copié au miroir."""
    service, session, engine = sync_env
    _seed_family_and_product(session, serial="AA0001", statut=amont_statut)
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_product_sheets"] == 0
    assert _mirror_serials(engine) == []


@pytest.mark.parametrize("aval_statut", ["Expédié", "Vendu", "Installé", "SAV", "Réparé", "Réformé"])
def test_run_includes_shipped_and_downstream_statuses(sync_env, aval_statut):
    """« Expédié » et tous ses statuts d'aval restent publiés (parc sorti d'usine)."""
    service, session, engine = sync_env
    _seed_family_and_product(session, serial="AA0001", statut=aval_statut)
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_product_sheets"] == 1
    assert _mirror_serials(engine) == ["AA0001"]


def test_transition_amont_to_shipped_then_resync_appears(sync_env):
    """Amont→Expédié puis re-sync : la fiche APPARAÎT (DELETE+INSERT complet)."""
    service, session, engine = sync_env
    _, _, product = _seed_family_and_product(
        session, serial="AA0001", statut="Produit fabriqué"
    )
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_serials(engine) == []  # amont : absent

    product.statut = "Expédié"
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_serials(engine) == ["AA0001"]  # apparaît après expédition


def test_transition_shipped_to_sav_stays_published(sync_env):
    """Expédié→SAV puis re-sync : la fiche RESTE (un produit sorti d'usine n'en
    sort plus jamais — le QR chez le client doit toujours répondre)."""
    service, session, engine = sync_env
    _, _, product = _seed_family_and_product(session, serial="AA0001", statut="Expédié")
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_serials(engine) == ["AA0001"]

    product.statut = "SAV"
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_serials(engine) == ["AA0001"]  # toujours présent


def test_published_products_only_contains_eligible(sync_env):
    """Auto-grant portail : ``published_products`` suit le filtre — un produit
    amont n'y figure pas (l'auto-grant ne voit que le parc expédié)."""
    service, session, engine = sync_env
    family, category, _ = _seed_family_and_product(session, serial="SHIP01", statut="Expédié")
    from app.domain.models import Product

    session.add(
        Product(
            serial="WIP001",
            product_family_id=family.id,
            sous_ensemble_id=category.id,
            produit="Caisson Muza",
            statut="Non affecte",
        )
    )
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    serials = {p["serial"] for p in result["published_products"]}
    assert serials == {"SHIP01"}


def test_surface_publique_serie_amont_absente_puis_presente(sync_env, monkeypatch):
    """Bout-en-bout via le lecteur public réel (``read_public_token_by_serial``) :
    une série amont n'est PAS résoluble (None → /lookup rendrait le message
    générique) ; après passage « Expédié » + re-sync, elle l'est (→ 303)."""
    from app.domain import public_mirror

    service, session, engine = sync_env
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: engine)

    _, _, product = _seed_family_and_product(
        session, serial="AA0042", statut="Contrôle qualité en cours",
        public_token="Xk7Qm2Lp9Rt4",
    )
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    # Série amont : introuvable au miroir → aucun jeton → pas de 303.
    assert public_mirror.read_public_token_by_serial("AA0042") is None

    product.statut = "Expédié"
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    # Après expédition : la série résout le jeton opaque → redirection possible.
    assert public_mirror.read_public_token_by_serial("AA0042") == "Xk7Qm2Lp9Rt4"


def test_run_bundle_drops_upstream_member_keeps_shipped(sync_env):
    """Canal bundle (§5) : un membre amont ne voit PAS sa série publiée sur
    ``/b/{token}`` ; un membre expédié reste visible."""
    service, session, engine = sync_env
    from app.domain.models import Bundle, BundleItem, Product

    family, category, _ = _seed_family_and_product(
        session, serial="SHIP01", statut="Expédié", public_token="Ship7Qm2Lp9R"
    )
    session.add(
        Product(
            serial="WIP001",
            public_token="Wip7Qm2Lp9Rt",
            product_family_id=family.id,
            sous_ensemble_id=category.id,
            produit="Caisson Muza",
            statut="Fiche de fin de fab",
        )
    )
    session.flush()
    bundle = Bundle(serial="BND-0001", label="CMD-001", public_token="Bdl7Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="SHIP01"))
    session.add(BundleItem(bundle_id=bundle.id, product_serial="WIP001"))
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_bundles"] == 1
    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT payload_json FROM mirror_public_bundles")
        ).scalar()
    payload = json.loads(raw)
    item_serials = {item["product_serial"] for item in payload["items"]}
    # Le membre expédié figure ; le membre amont (et sa série) est absent.
    assert item_serials == {"SHIP01"}
    assert "WIP001" not in raw
    assert "Wip7Qm2Lp9Rt" not in raw  # ni la série ni le jeton du membre amont


def test_run_bundle_all_upstream_members_publishes_empty(sync_env):
    """Bundle dont TOUS les membres sont amont : le bundle est publié mais sans
    item — aucune série ne fuit (invariant respecté)."""
    service, session, engine = sync_env
    from app.domain.models import Bundle, BundleItem

    _seed_family_and_product(session, serial="WIP001", statut="Produit fabriqué")
    bundle = Bundle(serial="BND-0002", label="CMD-002", public_token="Bdl2Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="WIP001"))
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result
    with engine.connect() as conn:
        raw = conn.execute(
            text("SELECT payload_json FROM mirror_public_bundles")
        ).scalar()
    assert json.loads(raw)["items"] == []
    assert "WIP001" not in raw


# ---------------------------------------------------------------------------
# Gouvernance de publication PAR RÉFÉRENCE — canal bundle (lot P3)
# ---------------------------------------------------------------------------


def _make_reference(session, category_id: int, code: str) -> dict:
    from app.domain.repositories import ReferenceRepository

    ref = ReferenceRepository(session).add(category_id, code, f"Désignation {code}")
    assert ref is not None
    return ref


def _set_bundle_policy(session, reference_id: int, fields: list[str]) -> None:
    """Pose la politique ``bundle`` de la COMMERCIALE de l'article donné (v1.2.0)."""
    from app.domain.models import Reference
    from app.domain.repositories import CommercialReferencePublicationRepository

    article = session.get(Reference, int(reference_id))
    CommercialReferencePublicationRepository(session).replace_surface(
        article.commercial_reference_id, "bundle", fields, None
    )


def _seed_bundle_two_members(session):
    """Bundle de deux membres éligibles A+B, chacun rattaché à SA référence.

    B porte un statut et un emplacement DISTINCTIFS (« Installé », « Zone 51 »)
    pour que l'absence de leur VALEUR soit vérifiable sur le JSON brut.
    """
    from app.domain.models import Bundle, BundleItem, Product

    family, category, product_a = _seed_family_and_product(
        session, serial="AA0001", statut="Expédié", public_token="Aaa7Qm2Lp9Rt"
    )
    product_b = Product(
        serial="BB0001",
        public_token="Bbb7Qm2Lp9Rt",
        product_family_id=family.id,
        sous_ensemble_id=category.id,
        produit="Caisson Muza",
        statut="Installé",
        emplacement="Zone 51",
    )
    session.add(product_b)
    session.flush()
    ref_a = _make_reference(session, category.id, "REF-A")
    ref_b = _make_reference(session, category.id, "REF-B")
    product_a.reference_id = ref_a["id"]
    product_b.reference_id = ref_b["id"]
    bundle = Bundle(serial="BND-0001", label="CMD-001", public_token="Bdl7Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="AA0001"))
    session.add(BundleItem(bundle_id=bundle.id, product_serial="BB0001"))
    return product_a, product_b, ref_a, ref_b


def _bundle_payload(engine) -> tuple[str, dict]:
    with engine.connect() as conn:
        raw = conn.execute(text("SELECT payload_json FROM mirror_public_bundles")).scalar()
    return raw, json.loads(raw)


def test_bundle_item_suit_la_politique_de_sa_reference(sync_env):
    """BUNDLE-1 + BUNDLE-2 : A publie ``statut``, B non → la VALEUR de B est
    absente du ``payload_json`` en base miroir (JSON brut, pas le HTML) ;
    ``visible_fields`` = union ordonnée, sans les champs qu'aucune référence du
    bundle ne publie ; les clés côté source ne fuient jamais."""
    service, session, engine = sync_env
    _product_a, _product_b, ref_a, ref_b = _seed_bundle_two_members(session)
    _set_bundle_policy(session, ref_a["id"], ["product_serial", "statut"])
    _set_bundle_policy(session, ref_b["id"], ["product_serial"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    raw, payload = _bundle_payload(engine)
    item_a, item_b = payload["items"]
    assert item_a["product_serial"] == "AA0001"
    assert item_a["statut"] == "Expédié"
    assert item_b["product_serial"] == "BB0001"
    # BUNDLE-1 : la clé ET la valeur du statut de B sont absentes du JSON brut.
    assert "statut" not in item_b
    assert "Installé" not in raw
    # BUNDLE-2 : union ordonnée (ordre canonique PUBLIC_BUNDLE_FIELDS) ; un
    # champ publié par AUCUNE référence (emplacement) n'a NI colonne NI valeur.
    assert [field["key"] for field in payload["visible_fields"]] == [
        "product_serial",
        "statut",
    ]
    assert "Zone 51" not in raw
    # Les clés de résolution côté source ne fuient jamais dans le miroir.
    assert "reference_id" not in raw
    assert "product_id" not in raw
    # Le jeton opaque du membre reste structurel (lien /p/{token} du gabarit).
    assert item_b["public_token"] == "Bbb7Qm2Lp9Rt"


def test_bundle_cles_reference_suivent_la_politique_de_sa_reference(sync_env):
    """P3b-1 : A publie ``reference_code`` + ``reference_designation`` en
    bundle, B non → l'item A porte code + désignation, l'item B AUCUNE des deux
    clés dans le JSON brut (ni leurs valeurs) ; ``visible_fields`` porte les
    deux colonnes (union), insérées à l'ordre canonique (après le serial)."""
    service, session, engine = sync_env
    _product_a, _product_b, ref_a, ref_b = _seed_bundle_two_members(session)
    _set_bundle_policy(
        session,
        ref_a["id"],
        ["product_serial", "reference_code", "reference_designation"],
    )
    _set_bundle_policy(session, ref_b["id"], ["product_serial"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    raw, payload = _bundle_payload(engine)
    item_a, item_b = payload["items"]
    assert item_a["reference_code"] == "REF-A"
    assert item_a["reference_designation"] == "Désignation REF-A"
    assert "reference_code" not in item_b
    assert "reference_designation" not in item_b
    # La valeur de B (code ET désignation, « REF-B » couvre les deux) est
    # absente du JSON brut, pas seulement masquée à l'affichage.
    assert "REF-B" not in raw
    assert [field["key"] for field in payload["visible_fields"]] == [
        "product_serial",
        "reference_code",
        "reference_designation",
    ]


def test_bundle_sans_publication_reference_aucune_colonne(sync_env):
    """P3b-2 : bundle dont AUCUNE référence ne publie les clés référence →
    ni colonne dans ``visible_fields``, ni clé/valeur dans le JSON brut."""
    service, session, engine = sync_env
    _product_a, _product_b, ref_a, ref_b = _seed_bundle_two_members(session)
    _set_bundle_policy(session, ref_a["id"], ["product_serial"])
    _set_bundle_policy(session, ref_b["id"], ["product_serial"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    raw, payload = _bundle_payload(engine)
    assert [field["key"] for field in payload["visible_fields"]] == ["product_serial"]
    assert "reference_code" not in raw
    assert "reference_designation" not in raw
    assert "REF-A" not in raw
    assert "REF-B" not in raw


def test_bundle_membre_sans_reference_mode_sur_et_journal(sync_env, monkeypatch):
    """BUNDLE-3 (§18) : membre sans référence valide → item minimal sûr (jeu
    ``DEFAULT_REFERENCE_PUBLICATION['bundle']`` + jeton structurel), jamais le
    réglage global, et UN événement système journalisé."""
    from app.domain.models import Bundle, BundleItem
    from app.domain.repositories import DEFAULT_REFERENCE_PUBLICATION
    from app.domain.repositories import reference_publication as rp_module

    events: list[tuple[tuple, dict]] = []
    monkeypatch.setattr(
        rp_module, "record_system_event", lambda *a, **k: events.append((a, k))
    )
    service, session, engine = sync_env
    # Produit volontairement SANS reference_id (le seed historique n'en pose pas).
    _seed_family_and_product(
        session, serial="AA0001", statut="Expédié", public_token="Aaa7Qm2Lp9Rt"
    )
    bundle = Bundle(serial="BND-0001", label="CMD-001", public_token="Bdl7Qm2Lp9Rt")
    session.add(bundle)
    session.flush()
    session.add(BundleItem(bundle_id=bundle.id, product_serial="AA0001"))
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    _raw, payload = _bundle_payload(engine)
    (item,) = payload["items"]
    assert set(item) == set(DEFAULT_REFERENCE_PUBLICATION["bundle"]) | {"public_token"}
    assert item["product_serial"] == "AA0001"
    assert [field["key"] for field in payload["visible_fields"]] == list(
        DEFAULT_REFERENCE_PUBLICATION["bundle"]
    )
    assert any(
        kwargs.get("dedup_key") == "commercial_reference_publication_unknown|bundle"
        for _args, kwargs in events
    )


def test_bundle_champ_personnalise_par_reference(sync_env):
    """§12 (capacité nouvelle) : ``custom:<id>`` publié en bundle par A, pas
    par B → valeur présente pour A seulement (clé ``custom_<id>``, libellé en
    colonne) ; surfaces indépendantes (B le publie en FICHE, pas en bundle)."""
    from app.domain.models import ProductCustomField, ProductCustomFieldValue

    service, session, engine = sync_env
    product_a, product_b, ref_a, ref_b = _seed_bundle_two_members(session)
    field = ProductCustomField(field_key="voltage", label="Tension", sort_order=1)
    session.add(field)
    session.flush()
    session.add(ProductCustomFieldValue(product_id=product_a.id, field_id=field.id, value="230V"))
    session.add(ProductCustomFieldValue(product_id=product_b.id, field_id=field.id, value="115V"))
    _set_bundle_policy(session, ref_a["id"], ["product_serial", f"custom:{field.id}"])
    _set_bundle_policy(session, ref_b["id"], ["product_serial"])
    # Indépendance des surfaces : B publie ce champ sur sa FICHE publique —
    # cela ne doit rien publier côté bundle.
    _set_sheet_policy(session, ref_b["id"], ["serial", f"custom:{field.id}"])
    session.commit()

    result = service.run(["public_product_sheet"])
    assert result["status"] == "ok", result

    raw, payload = _bundle_payload(engine)
    item_a, item_b = payload["items"]
    assert item_a[f"custom_{field.id}"] == "230V"
    assert f"custom_{field.id}" not in item_b
    assert "115V" not in raw
    # La colonne custom porte son libellé et vient APRÈS les champs fixes.
    assert payload["visible_fields"][-1]["key"] == f"custom_{field.id}"
    assert payload["visible_fields"][-1]["label"] == "Tension"


def test_bundle_decocher_un_champ_purge_sa_valeur_au_resync(sync_env):
    """REF-2 (variante bundle) : décocher ``statut`` pour la référence → re-sync
    → la valeur a DISPARU du payload (purge structurelle DELETE+INSERT §19)."""
    service, session, engine = sync_env
    _product_a, _product_b, ref_a, ref_b = _seed_bundle_two_members(session)
    _set_bundle_policy(session, ref_a["id"], ["product_serial", "statut"])
    _set_bundle_policy(session, ref_b["id"], ["product_serial"])
    session.commit()

    assert service.run(["public_product_sheet"])["status"] == "ok"
    _raw, payload = _bundle_payload(engine)
    assert payload["items"][0]["statut"] == "Expédié"

    _set_bundle_policy(session, ref_a["id"], ["product_serial"])
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    raw, payload = _bundle_payload(engine)
    assert "statut" not in payload["items"][0]
    assert "Expédié" not in raw
    assert "statut" not in [field["key"] for field in payload["visible_fields"]]
