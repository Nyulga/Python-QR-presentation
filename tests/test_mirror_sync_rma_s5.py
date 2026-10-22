"""Projection des dossiers SAV au miroir public — lot S5, sur MariaDB réelle.

C'est ICI que se joue le lot : la projection décide de ce qui SORT de
l'entreprise. Un gabarit qui « n'affiche pas » un champ déjà copié au miroir
n'est pas une protection — donc tout se vérifie sur le CONTENU des tables
miroir, jamais sur un rendu.

Ce module verrouille les 8 invariants du §4 du brief qui dépendent de la
projection :

1. rien ne sort qui ne soit dans la liste blanche ET coché (champ par champ) ;
2. interrupteur éteint = tables miroir PURGÉES (pas « page masquée ») ;
3. jeton révoqué = dossier ABSENT du miroir à la synchro suivante ;
4. aucun commentaire ``internal`` ne franchit la cloison ;
5. aucune pièce jointe, aucun événement de journal, jamais ;
8. aucun nom d'utilisateur interne dans ce qui est projeté.

(Les invariants 6 — gardes ``None``/``""`` — et 7 — anti-énumération de la route
— sont couverts sans conteneur dans ``test_rma_public_view_s5.py``.)

Les assertions cherchent les CHAÎNES interdites dans le contenu projeté, pas
seulement l'absence de clés : une valeur peut fuiter dans un payload sous une
clé inattendue.

Auto-skip si Docker est absent (cf. conftest_mariadb.py).
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from conftest import commercial_ref_id

pytest_plugins = ["conftest_mariadb"]


def _settings(mirror_url: str) -> SimpleNamespace:
    return SimpleNamespace(
        mirror_database_url=mirror_url,
        db_connect_timeout_seconds=10,
        base_url="https://intra.example",
        mirror_base_url="https://public.example",
    )


# Tables source vidées entre chaque test (ordre = enfants avant parents).
_SOURCE_TABLES = (
    "rma_attachments",
    "rma_events",
    "rma_comments",
    "rma_items",
    "rma_cases",
    "document_counters",
    "bundle_items",
    "bundles",
    "controles_qualite",
    "delivery_notes",
    "Serial_Number",
    "product_references",
    "clients",
    "sous_ensemble_produit",
    "product_families",
    "app_settings",
)

_MIRROR_TABLES = (
    "mirror_public_rma_comments",
    "mirror_public_rma_cases",
    "mirror_public_delivery_note_lines",
    "mirror_public_delivery_notes",
    "mirror_public_bundles",
    "mirror_public_product_sheets",
)

# DDL miroir = celui des migrations (0001 pour les fiches/bundles, 0004 pour les
# BL, 0005 pour le SAV). Le service ne crée plus aucune table au runtime.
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
      UNIQUE KEY uq_sheets_serial (serial),
      UNIQUE KEY uq_sheets_token (public_token)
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
      UNIQUE KEY uq_bundles_serial (serial),
      UNIQUE KEY uq_bundles_token (public_token)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
    """
    CREATE TABLE mirror_public_delivery_notes (
      id INT NOT NULL PRIMARY KEY,
      serial VARCHAR(100) NOT NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_notes_serial (serial)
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
    # Migration miroir 0005 (lot S5).
    """
    CREATE TABLE mirror_public_rma_cases (
      id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
      public_token VARCHAR(64) NOT NULL,
      rma_number VARCHAR(20) NOT NULL,
      status VARCHAR(100) NULL,
      opened_at DATETIME NULL,
      payload_json LONGTEXT NULL,
      synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE KEY uq_rma_cases_token (public_token)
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
      KEY idx_rma_comments_token (public_token)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """,
)


@pytest.fixture()
def rma_env(mariadb_engine, mariadb_session):
    """Base source+miroir vierge + service prêt à synchroniser."""
    from app.domain.mirror_sync import MirrorSyncService

    mirror_url = mariadb_engine.url.render_as_string(hide_password=False)
    with mariadb_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in _SOURCE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))  # nosec B608 — constantes internes
        for table in _MIRROR_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))  # nosec B608 — idem
        for ddl in _MIRROR_DDL:
            conn.execute(text(ddl))
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))

    service = MirrorSyncService(mariadb_session, _settings(mirror_url))
    yield service, mariadb_session, mariadb_engine

    with mariadb_engine.begin() as conn:
        conn.execute(text("SET FOREIGN_KEY_CHECKS=0"))
        for table in _SOURCE_TABLES:
            conn.execute(text(f"DELETE FROM {table}"))  # nosec B608 — constantes internes
        for table in _MIRROR_TABLES:
            conn.execute(text(f"DROP TABLE IF EXISTS {table}"))  # nosec B608 — idem
        conn.execute(text("SET FOREIGN_KEY_CHECKS=1"))


# ---------------------------------------------------------------------------
# Aides de seed
# ---------------------------------------------------------------------------


def _configure(session, *, enabled: bool, fields: list[str] | None = None):
    """Pose l'interrupteur SAV + les champs cochés dans les réglages RÉELS."""
    from app.domain.repositories import AppSettingRepository

    AppSettingRepository(session).set_mirror_sync_settings(
        False,
        ["public_product_sheet"],
        None,
        rma_public_enabled=enabled,
        rma_public_fields=fields or [],
    )
    session.commit()


def _seed_case(
    session,
    *,
    status="IN_REPAIR",
    resolution=None,
    client_name="Kaiser",
    with_secrets=True,
):
    """Un dossier COMPLET : produit, diagnostic, technicien, commentaires des deux
    visibilités, pièce jointe et journal — tout ce qui NE DOIT PAS sortir est donc
    réellement présent en base."""
    from app.domain.models import (
        Category,
        Client,
        Product,
        ProductFamily,
        Reference,
        utc_now,
    )
    from app.domain.repositories.rma import RmaRepository

    family = ProductFamily(name="Muza")
    session.add(family)
    session.flush()
    category = Category(nom="Caisson Muza", family_id=family.id)
    session.add(category)
    session.flush()
    reference = Reference(
        sous_ensemble_id=category.id,
        family_id=family.id,
        code="REF-1",
        designation="Tete T4 CCT",
        # v1.2.0 : la désignation RMA publique vient de la COMMERCIALE.
        commercial_reference_id=commercial_ref_id(session, "REF-1", "Tete T4 CCT"),
    )
    session.add(reference)
    session.flush()
    product = Product(
        serial="AA0001",
        public_token="Prod7Qm2Lp9R",
        product_family_id=family.id,
        sous_ensemble_id=category.id,
        reference_id=reference.id,
        produit="Caisson Muza",
        statut="Expédié",
    )
    client = Client(nom=client_name)
    session.add_all([product, client])
    session.flush()

    repo = RmaRepository(session)
    case = repo.create_case(
        year=2026,
        client_id=client.id,
        client_name=client_name,
        status=status,
        contact="0102030405",
        description="DESCRIPTION-INTERNE",
        opened_at=utc_now(),
        created_by_username="operateur.interne",
    )
    case.received_at = utc_now()
    case.resolution = resolution
    if resolution:
        case.closed_at = utc_now()
    item = repo.add_item(
        case,
        product_id=product.id,
        serial_normalized="AA0001",
        declared_fault="Ne s'allume plus",
    )
    if with_secrets:
        item.diagnosis = "DIAGNOSTIC-SECRET"
        item.action_taken = "ACTION-SECRETE"
        item.result = "RESULTAT-SECRET"
        item.cosmetic_state = "ETAT-SECRET"
        item.accessories = "ACCESSOIRES-SECRETS"
        item.technician_username = "technicien.interne"
        repo.add_comment(
            case,
            content="COMMENTAIRE-INTERNE-SECRET",
            visibility="internal",
            author_username="technicien.interne",
        )
        repo.add_attachment(
            case,
            content=b"PIECE-JOINTE-SECRETE",
            kind="document",
            filename="RAPPORT-SECRET.pdf",
        )
        repo.add_event(
            case,
            event_type="status.changed",
            username="operateur.interne",
            description="EVENEMENT-SECRET",
        )
    repo.add_comment(
        case,
        content="Colis bien reçu, diagnostic en cours.",
        visibility="customer",
        author_username="operateur.interne",
    )
    session.commit()
    return case


# ---------------------------------------------------------------------------
# Lectures du miroir
# ---------------------------------------------------------------------------


def _mirror_cases(engine) -> list[dict]:
    with engine.connect() as conn:
        return [
            dict(row)
            for row in conn.execute(
                text(
                    "SELECT public_token, rma_number, status, opened_at, payload_json "
                    "FROM mirror_public_rma_cases ORDER BY id"
                )
            ).mappings()
        ]


def _mirror_comments(engine) -> list[dict]:
    with engine.connect() as conn:
        return [
            dict(row)
            for row in conn.execute(
                text(
                    "SELECT public_token, author_label, content "
                    "FROM mirror_public_rma_comments ORDER BY id"
                )
            ).mappings()
        ]


def _mirror_dump(engine) -> str:
    """TOUT le contenu textuel projeté, en une chaîne : sert aux assertions
    « cette valeur n'existe nulle part au miroir »."""
    return json.dumps(
        {"cases": _mirror_cases(engine), "comments": _mirror_comments(engine)},
        ensure_ascii=False,
        default=str,
    )


# ---------------------------------------------------------------------------
# Invariant 2 — interrupteur éteint = miroir VIDE, et l'éteindre PURGE
# ---------------------------------------------------------------------------


def test_interrupteur_eteint_par_defaut_rien_ne_sort(rma_env):
    """Défaut du lot (production INACTIVE) : aucune ligne, aucun compteur > 0."""
    service, session, engine = rma_env
    _seed_case(session)

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_rma_cases"] == 0
    assert _mirror_cases(engine) == []
    assert _mirror_comments(engine) == []


def test_cycle_off_on_revocation_off(rma_env):
    """Le cycle complet du §5 — c'est LE test des invariants 2 et 3.

    OFF → aucune ligne ; ON → le dossier apparaît ; révocation → il DISPARAÎT à
    la synchro suivante ; OFF de nouveau → PURGE.
    """
    service, session, engine = rma_env
    case = _seed_case(session)
    token = case.public_token
    assert token, "le lot S4 pose un jeton dès la création"

    # 1) OFF : rien.
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_cases(engine) == []

    # 2) ON : le dossier apparaît, avec ses commentaires client.
    _configure(session, enabled=True, fields=["comments"])
    result = service.run(["public_product_sheet"])
    assert result["counts"]["mirror_public_rma_cases"] == 1
    cases = _mirror_cases(engine)
    assert [row["public_token"] for row in cases] == [token]
    assert len(_mirror_comments(engine)) == 1

    # 3) RÉVOCATION (lot S4 : jeton → NULL) : le dossier disparaît du miroir, et
    #    ses commentaires avec lui. La révocation n'aurait aucun sens sinon.
    session.refresh(case)
    case.public_token = None
    session.commit()
    result = service.run(["public_product_sheet"])
    assert result["counts"]["mirror_public_rma_cases"] == 0
    assert _mirror_cases(engine) == []
    assert _mirror_comments(engine) == []

    # 4) Retour d'un jeton + OFF : PURGE (l'interrupteur gouverne la COPIE).
    session.refresh(case)
    case.public_token = "Retour7Qm2Lp9"
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert len(_mirror_cases(engine)) == 1

    _configure(session, enabled=False, fields=["comments"])
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert _mirror_cases(engine) == [], "éteindre doit PURGER, pas seulement masquer"
    assert _mirror_comments(engine) == []


def test_miroir_non_migre_en_0005_ne_casse_pas_la_synchro(rma_env):
    """Déploiement du code 1.40.0 SANS ``mirror-migrate upgrade``.

    Sans garde, le premier ``DELETE FROM mirror_public_rma_cases`` ferait échouer
    la synchro ENTIÈRE sur un ``ProgrammingError`` : fiches produit, bundles et
    bons de livraison cesseraient d'être publiés à cause d'une fonctionnalité
    justement censée être INACTIVE. L'étape SAV doit être un no-op tant que les
    tables n'existent pas.

    Le rappel de la migration reste porté là où il compte : ces tables sont dans
    ``REQUIRED_MIRROR_TABLES``, donc l'app PUBLIQUE (qui les lit) refuse de
    démarrer sans elles.
    """
    service, session, engine = rma_env
    _seed_case(session)
    # Même avec l'interrupteur ALLUMÉ : rien à écrire, nulle part où écrire.
    _configure(session, enabled=True, fields=["comments", "client_name"])
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_rma_comments"))
        conn.execute(text("DROP TABLE IF EXISTS mirror_public_rma_cases"))

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    assert result["counts"]["mirror_public_rma_cases"] == 0
    # Les projections historiques, elles, ont bien tourné.
    assert result["counts"]["mirror_public_product_sheets"] == 1


def test_projection_idempotente(rma_env):
    """Deux synchros = aucun doublon (DELETE+INSERT)."""
    service, session, engine = rma_env
    _seed_case(session)
    _configure(session, enabled=True, fields=["comments"])

    assert service.run(["public_product_sheet"])["status"] == "ok"
    result = service.run(["public_product_sheet"])

    assert result["counts"]["mirror_public_rma_cases"] == 1
    assert len(_mirror_cases(engine)) == 1
    assert len(_mirror_comments(engine)) == 1


# ---------------------------------------------------------------------------
# Invariant 1 — liste blanche : coché → présent, décoché → ABSENT
# ---------------------------------------------------------------------------

# (champ coché, chaîne qui doit apparaître dans le contenu projeté)
_CHAMPS_OPTIONNELS = [
    ("client_name", "Kaiser"),
    ("resolution", "Réparé"),
    ("product_serials", "AA0001"),
    ("product_designations", "Tete T4 CCT"),
    ("declared_fault", "Ne s'allume plus"),
    ("comments", "Colis bien reçu"),
]


@pytest.mark.parametrize(("champ", "valeur"), _CHAMPS_OPTIONNELS)
def test_champ_coche_est_projete(rma_env, champ, valeur):
    service, session, engine = rma_env
    _seed_case(session, status="CLOSED", resolution="REPAIRED")
    _configure(session, enabled=True, fields=[champ])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    assert valeur in _mirror_dump(engine), f"champ coché non projeté : {champ}"


@pytest.mark.parametrize(("champ", "valeur"), _CHAMPS_OPTIONNELS)
def test_champ_decoche_est_absent(rma_env, champ, valeur):
    """Tous les AUTRES champs sont cochés : seul celui-ci ne l'est pas. Prouve que
    l'absence vient bien de SA case, pas d'un défaut global."""
    service, session, engine = rma_env
    _seed_case(session, status="CLOSED", resolution="REPAIRED")
    autres = [key for key, _ in _CHAMPS_OPTIONNELS if key != champ]
    _configure(session, enabled=True, fields=autres)

    assert service.run(["public_product_sheet"])["status"] == "ok"

    assert valeur not in _mirror_dump(engine), f"champ décoché projeté quand même : {champ}"


def test_structure_toujours_projetee_en_libelle_francais(rma_env):
    """Numéro, statut et date d'ouverture sortent SANS être cochables — et le
    statut sous son libellé FR, jamais sous sa clé technique."""
    service, session, engine = rma_env
    case = _seed_case(session, status="IN_REPAIR")
    _configure(session, enabled=True, fields=[])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    row = _mirror_cases(engine)[0]
    assert row["rma_number"] == case.rma_number
    assert row["status"] == "En réparation"
    assert row["opened_at"] is not None
    assert "IN_REPAIR" not in _mirror_dump(engine)


def test_resolution_projetee_en_libelle_francais(rma_env):
    service, session, engine = rma_env
    _seed_case(session, status="CLOSED", resolution="REPAIRED")
    _configure(session, enabled=True, fields=["resolution"])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    dump = _mirror_dump(engine)
    assert "Réparé" in dump
    assert "REPAIRED" not in dump


def test_aucun_champ_coche_projette_la_seule_structure(rma_env):
    """Interrupteur allumé mais rien de coché : le payload ne contient AUCUN champ
    ni AUCUN produit — pas même une coquille vide qui divulguerait leur nombre."""
    service, session, engine = rma_env
    _seed_case(session)
    _configure(session, enabled=True, fields=[])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    payload = json.loads(_mirror_cases(engine)[0]["payload_json"])
    assert payload["fields"] == []
    assert payload["items"] == []
    assert _mirror_comments(engine) == []


# ---------------------------------------------------------------------------
# Invariants 4, 5, 8 — exclusions STRUCTURELLES (aucune case, aucune option)
# ---------------------------------------------------------------------------


_VALEURS_INTERDITES = (
    "DIAGNOSTIC-SECRET",
    "ACTION-SECRETE",
    "RESULTAT-SECRET",
    "ETAT-SECRET",
    "ACCESSOIRES-SECRETS",
    "COMMENTAIRE-INTERNE-SECRET",
    "RAPPORT-SECRET.pdf",
    "PIECE-JOINTE-SECRETE",
    "EVENEMENT-SECRET",
    "DESCRIPTION-INTERNE",
    "technicien.interne",
    "operateur.interne",
    "0102030405",
)


def test_exclusions_structurelles_tous_champs_coches(rma_env):
    """Le pire cas : interrupteur allumé et TOUTES les cases cochées. Aucune des
    valeurs structurellement exclues ne se retrouve dans le miroir — diagnostic,
    intervention, technicien, commentaire interne, pièce jointe, journal,
    contact, description, ni aucun nom d'utilisateur interne (invariant 8).
    """
    service, session, engine = rma_env
    from app.domain.repositories.app_setting_mirror_sync import RMA_PUBLIC_FIELDS

    _seed_case(session, status="CLOSED", resolution="REPAIRED")
    _configure(session, enabled=True, fields=list(RMA_PUBLIC_FIELDS))

    assert service.run(["public_product_sheet"])["status"] == "ok"

    dump = _mirror_dump(engine)
    assert len(_mirror_cases(engine)) == 1, "le dossier doit bien être publié"
    for interdit in _VALEURS_INTERDITES:
        assert interdit not in dump, f"valeur structurellement exclue projetée : {interdit}"


def test_commentaire_interne_jamais_projete_meme_case_cochee(rma_env):
    """Invariant 4 : la case « commentaires » ne fait sortir QUE les commentaires
    à visibilité ``customer``. Deux conditions cumulatives, jamais une seule."""
    service, session, engine = rma_env
    _seed_case(session)
    _configure(session, enabled=True, fields=["comments"])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    comments = _mirror_comments(engine)
    assert len(comments) == 1
    assert "Colis bien reçu" in comments[0]["content"]
    assert "COMMENTAIRE-INTERNE-SECRET" not in _mirror_dump(engine)


def test_auteur_remplace_par_un_libelle_neutre(rma_env):
    """Invariant 8 : l'auteur projeté est un libellé neutre, jamais le compte."""
    service, session, engine = rma_env
    from app.domain.repositories.app_setting_mirror_sync import (
        RMA_PUBLIC_COMMENT_AUTHOR_LABEL,
    )

    _seed_case(session)
    _configure(session, enabled=True, fields=["comments"])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    comment = _mirror_comments(engine)[0]
    assert comment["author_label"] == RMA_PUBLIC_COMMENT_AUTHOR_LABEL
    assert "operateur.interne" not in _mirror_dump(engine)


def test_commentaire_supprime_logiquement_non_projete(rma_env):
    """Un commentaire client supprimé (D7 : suppression LOGIQUE) ne doit plus
    être visible du client — sinon « supprimer » ne voudrait rien dire dehors."""
    service, session, engine = rma_env
    from app.domain.models import RmaComment
    from app.domain.repositories.rma import RmaRepository

    case = _seed_case(session)
    comment = (
        session.query(RmaComment)
        .filter(RmaComment.rma_case_id == case.id, RmaComment.visibility == "customer")
        .one()
    )
    RmaRepository(session).soft_delete_comment(comment)
    session.commit()
    _configure(session, enabled=True, fields=["comments"])

    assert service.run(["public_product_sheet"])["status"] == "ok"

    assert _mirror_comments(engine) == []


# ---------------------------------------------------------------------------
# §3.3 condition 4 — AUCUN filtre de statut
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["DRAFT", "OPEN", "IN_REPAIR", "SHIPPED", "CLOSED", "CANCELLED"])
def test_aucun_filtre_de_statut(rma_env, status):
    """Un dossier clôturé ou annulé DOIT rester consultable : c'est même le moment
    où le client regarde. Différence assumée avec ``PUBLIC_MIRROR_STATUSES``
    (produits), qui répond à un autre besoin."""
    service, session, engine = rma_env
    _seed_case(session, status=status, resolution="REPAIRED" if status == "CLOSED" else None)
    _configure(session, enabled=True, fields=[])

    result = service.run(["public_product_sheet"])

    assert result["counts"]["mirror_public_rma_cases"] == 1, f"statut exclu à tort : {status}"


# ---------------------------------------------------------------------------
# Bout-en-bout : le LECTEUR public relit ce que la projection a écrit
# ---------------------------------------------------------------------------


def test_lecteur_public_relit_le_dossier_projete(rma_env, monkeypatch):
    """``read_public_rma_by_token`` sur le miroir RÉEL : le jeton résout, un jeton
    inconnu ne résout pas, et un dossier révoqué cesse de résoudre."""
    from app.domain import public_mirror

    service, session, engine = rma_env
    monkeypatch.setattr(public_mirror, "mirror_public_engine", lambda: engine)

    case = _seed_case(session)
    token = case.public_token
    _configure(session, enabled=True, fields=["comments", "product_serials"])
    assert service.run(["public_product_sheet"])["status"] == "ok"

    lu = public_mirror.read_public_rma_by_token(token)
    assert lu is not None
    assert lu["rma_number"] == case.rma_number
    assert lu["status"] == "En réparation"
    assert public_mirror.read_public_rma_comments(token)[0]["author_label"] == "Service SAV"

    # Jeton bien formé mais inconnu : indistinguable d'un jeton révoqué.
    assert public_mirror.read_public_rma_by_token("Inconnu7Qm2Lp") is None

    # Révocation puis re-synchro : le jeton ne résout plus rien.
    session.refresh(case)
    case.public_token = None
    session.commit()
    assert service.run(["public_product_sheet"])["status"] == "ok"
    assert public_mirror.read_public_rma_by_token(token) is None
    assert public_mirror.read_public_rma_comments(token) == []


# ---------------------------------------------------------------------------
# Non-régression : les autres jeux de données ne bougent pas
# ---------------------------------------------------------------------------


def test_les_autres_projections_restent_intactes(rma_env):
    """La fiche produit continue d'être publiée normalement en présence de
    dossiers SAV, et le compteur SAV s'ajoute sans remplacer les autres."""
    from app.domain import public_mirror

    service, session, engine = rma_env
    _seed_case(session)
    _configure(session, enabled=True, fields=["product_serials"])

    result = service.run(["public_product_sheet"])

    assert result["status"] == "ok", result
    # Les trois compteurs historiques sont toujours là, celui du SAV en plus.
    assert result["counts"]["mirror_public_product_sheets"] == 1
    assert result["counts"]["mirror_public_bundles"] == 0
    assert result["counts"]["mirror_public_delivery_notes"] == 0
    assert result["counts"]["mirror_public_rma_cases"] == 1

    # Et /p/{token} continue de résoudre (chemin public produit inchangé).
    with engine.connect() as conn:
        token = conn.execute(
            text("SELECT public_token FROM mirror_public_product_sheets")
        ).scalar()
    assert token == "Prod7Qm2Lp9R"
    assert public_mirror.read_public_product_by_token  # symbole toujours exporté


# ---------------------------------------------------------------------------
# Réglages : aller-retour RÉEL en base (le stub SQLite ne couvre pas l'écriture)
# ---------------------------------------------------------------------------


def test_reglages_aller_retour_filtre_par_la_liste_blanche(rma_env):
    """Écriture puis relecture via ``AppSettingRepository`` sur MariaDB : le champ
    interdit n'est ni écrit ni relu."""
    service, session, engine = rma_env
    from app.domain.repositories import AppSettingRepository

    repo = AppSettingRepository(session)
    repo.set_mirror_sync_settings(
        False,
        ["public_product_sheet"],
        None,
        rma_public_enabled=True,
        rma_public_fields=["client_name", "diagnosis", "champ_invente"],
    )
    session.commit()

    relu = AppSettingRepository(session).mirror_sync_settings()
    assert relu["rma_public_enabled"] is True
    assert relu["rma_public_fields"] == ["client_name"]
    assert "diagnosis" not in repo.get(repo.MIRROR_SYNC_SETTINGS, "")
