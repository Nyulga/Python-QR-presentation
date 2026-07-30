"""Validation de schéma en LECTURE SEULE (mission prod).

Remplace l'ancien DDL au démarrage (``ensure_quality_control_schema``) : au lieu
de *corriger* le schéma au boot, l'application **vérifie** que la base est dans
l'état attendu et **refuse de démarrer** sinon. Aucune écriture, aucun DDL.

La source de vérité des révisions est l'historique Alembic lui-même : on compare
la révision enregistrée en base (``alembic_version``) au *head* du dossier de
révisions. Ainsi le validateur reste correct quand de nouvelles migrations sont
ajoutées (pas de numéro de révision figé dans le code).

Utilisé :
- au démarrage de l'app (``app.main`` lifespan) → ``validate_main_schema()`` ;
- au démarrage de l'app publique (``app.public_main``) → ``validate_mirror_schema()``
  et, si le portail client est configuré, ``validate_portal_schema()`` ;
- par les commandes d'exploitation ``db_migrate.py`` / ``mirror_migrate.py`` /
  ``portal_migrate.py`` (action ``validate-schema``).
"""

from __future__ import annotations

import pathlib

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from alembic.config import Config
from alembic.script import ScriptDirectory

_PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
_ALEMBIC_INI = _PROJECT_ROOT / "alembic.ini"

# Tables que le schéma principal DOIT contenir (29 tables ORM).
REQUIRED_MAIN_TABLES: frozenset[str] = frozenset(
    {
        "users",
        "roles",
        "role_permissions",
        "document_counters",
        "idempotency_keys",
        "product_families",
        "sous_ensemble_produit",
        "app_settings",
        "user_dashboard_layouts",
        "Serial_Number",
        "product_alerts",
        "product_custom_fields",
        "product_custom_field_values",
        "logs_produits",
        "controles_qualite",
        "controles_qualite_historique",
        "quality_control_rules",
        "demandes_sav",
        "serial_generations",
        "serial_generation_items",
        "bundles",
        "bundle_items",
        "manufacturing_sheets",
        "delivery_notes",
        "clients",
        "error_logs",
        "error_log_occurrences",
        "security_events",
        "user_bug_reports",
    }
)
# Tables retirées (CMS) : leur présence signale une base non migrée.
FORBIDDEN_MAIN_TABLES: frozenset[str] = frozenset({"cms_contents", "cms_media"})

# Tables que le schéma MIROIR public DOIT contenir.
#
# ``mirror_public_delivery_notes`` / ``mirror_public_delivery_note_lines``
# (migration miroir 0004, mission « rattachement » Lot 3) SONT exigées : le
# compte public a un ``GRANT SELECT ON apsys_qr_mirror.*`` au niveau BASE — pas
# d'angle mort ``information_schema`` (contrairement à la table portail 0002).
#
# ``mirror_public_rma_cases`` / ``mirror_public_rma_comments`` (migration miroir
# 0005, mission SAV/RMA lot S5) : même raisonnement — GRANT au niveau BASE, donc
# exigées. Elles sont créées VIDES et le restent tant que l'interrupteur
# ``rma_public_enabled`` est éteint : leur PRÉSENCE est requise, jamais leur
# contenu.
REQUIRED_MIRROR_TABLES: frozenset[str] = frozenset(
    {
        "mirror_public_product_sheets",
        "mirror_public_bundles",
        "mirror_public_family_assets",
        "mirror_public_delivery_notes",
        "mirror_public_delivery_note_lines",
        "mirror_public_rma_cases",
        "mirror_public_rma_comments",
    }
)

# Tables que le schéma PORTAIL client DOIT contenir (base apsys_qr_portal,
# chaîne alembic/portal — mission « espace client »).
#
# ⚠️ ``portal_organization_clients`` (migration 0002, mission « rattachement »)
# est VOLONTAIREMENT absente : cette table est lue/écrite par le SEUL intranet
# (apsys_portal_admin) ; le compte PUBLIC apsys_portal_public n'a aucun droit
# dessus. L'exiger ici recréerait l'angle mort de la leçon 2026-07-21 — une
# table sans GRANT public est masquée dans information_schema, ce qui ferait
# échouer à tort la validation de schéma au démarrage de l'app publique. Le
# contrôle de révision (alembic_version, désormais SELECT-able par le public)
# suffit à garantir que la migration 0002 est bien appliquée.
#
# ``portal_sav_requests`` / ``portal_sav_request_photos`` (migration 0003,
# mission SAV/RMA lot S8) SONT exigées, à l'inverse : elles sont ÉCRITES par
# l'application publique (dépôt d'une demande de SAV depuis l'espace client) et
# reçoivent donc un GRANT explicite pour ``apsys_portal_public``
# (``SELECT, INSERT`` sur la demande — le SELECT sert le quota par compte —,
# ``INSERT`` seul sur les photos, même patron append-only que
# ``portal_audit_logs``). Les deux vont ENSEMBLE : exiger l'une sans son GRANT
# recréerait l'angle mort du 2026-07-21 et bloquerait le démarrage public. Cf.
# ``database/provisioning/01_create_accounts.sql.example`` §7b.
REQUIRED_PORTAL_TABLES: frozenset[str] = frozenset(
    {
        "portal_organizations",
        "portal_accounts",
        "portal_sessions",
        "portal_asset_access",
        "portal_audit_logs",
        "portal_sav_requests",
        "portal_sav_request_photos",
    }
)

# Tables que le schéma LEGACY DOIT contenir (base apsys_qr_legacy, chaîne
# alembic/legacy — mission « import/export », Lot 4B).
#
# ``legacy_error_reports`` / ``legacy_row_corrections`` (révision Legacy 0002, lot
# « signaler et corriger une ligne Legacy ») : exigées comme les autres. Démarrer
# sans elles laisserait la consultation Legacy en place mais ferait échouer tout
# signalement — un opérateur croirait signaler dans le vide.
#
# ⚠️ Séquence de déploiement OBLIGATOIRE : build -> `legacy-migrate upgrade` ->
# `up -d`. La validation ci-dessous contrôle aussi que la base est à HEAD :
# migrer après `up -d` laisserait l'intranet refuser de démarrer entre les deux.
REQUIRED_LEGACY_TABLES: frozenset[str] = frozenset(
    {
        "legacy_imports",
        "legacy_rows",
        "legacy_upload_staging",
        "legacy_error_reports",
        "legacy_row_corrections",
    }
)


class SchemaValidationError(RuntimeError):
    """Le schéma de la base ne correspond pas à l'état attendu (read-only)."""


def _script_head(script_dir: pathlib.Path) -> str | None:
    cfg = Config(str(_ALEMBIC_INI))
    cfg.set_main_option("script_location", str(script_dir))
    return ScriptDirectory.from_config(cfg).get_current_head()


def _db_revision(connection: Connection) -> str | None:
    has_table = connection.execute(
        text(
            """
            SELECT COUNT(*) FROM information_schema.tables
            WHERE table_schema = DATABASE() AND table_name = 'alembic_version'
            """
        )
    ).scalar()
    if not has_table:
        return None
    return connection.execute(text("SELECT version_num FROM alembic_version")).scalar()


def _existing_tables(connection: Connection) -> set[str]:
    rows = connection.execute(
        text(
            """
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = DATABASE()
            """
        )
    ).scalars()
    return set(rows)


def _validate(
    connection: Connection,
    *,
    label: str,
    script_dir: pathlib.Path,
    required: frozenset[str],
    forbidden: frozenset[str] = frozenset(),
) -> None:
    head = _script_head(script_dir)
    current = _db_revision(connection)
    if current is None:
        raise SchemaValidationError(
            f"[{label}] Base non migrée : table 'alembic_version' absente. "
            f"Lancer la migration explicite (service 'migrate'/'mirror-migrate'/"
            f"'portal-migrate') avant l'application."
        )
    if head is not None and current != head:
        raise SchemaValidationError(
            f"[{label}] Révision en base ({current}) différente du head attendu ({head}). "
            f"Migrations en attente : lancer 'migrate upgrade'. L'application ne corrige pas le schéma."
        )
    tables = _existing_tables(connection)
    missing = sorted(required - tables)
    if missing:
        raise SchemaValidationError(
            f"[{label}] Tables manquantes : {', '.join(missing)}. Schéma incomplet (migration requise)."
        )
    present_forbidden = sorted(forbidden & tables)
    if present_forbidden:
        raise SchemaValidationError(
            f"[{label}] Tables interdites encore présentes : {', '.join(present_forbidden)}. "
            f"Base non migrée à l'état attendu."
        )


def validate_main_schema(bind: Engine | Connection | None = None) -> None:
    """Vérifie le schéma de la base PRINCIPALE. Lève ``SchemaValidationError`` sinon."""
    from app.core.database import engine as default_engine

    source = bind if bind is not None else default_engine
    if isinstance(source, Engine):
        with source.connect() as connection:
            _validate(
                connection,
                label="principal",
                script_dir=_PROJECT_ROOT / "alembic",
                required=REQUIRED_MAIN_TABLES,
                forbidden=FORBIDDEN_MAIN_TABLES,
            )
    else:
        _validate(
            source,
            label="principal",
            script_dir=_PROJECT_ROOT / "alembic",
            required=REQUIRED_MAIN_TABLES,
            forbidden=FORBIDDEN_MAIN_TABLES,
        )


def validate_mirror_schema(bind: Engine | Connection) -> None:
    """Vérifie le schéma de la base MIROIR. Lève ``SchemaValidationError`` sinon.

    À n'appeler que si la base miroir est configurée (``mirror_database_url``).
    """
    if isinstance(bind, Engine):
        with bind.connect() as connection:
            _validate(
                connection,
                label="miroir",
                script_dir=_PROJECT_ROOT / "alembic" / "mirror",
                required=REQUIRED_MIRROR_TABLES,
            )
    else:
        _validate(
            bind,
            label="miroir",
            script_dir=_PROJECT_ROOT / "alembic" / "mirror",
            required=REQUIRED_MIRROR_TABLES,
        )


def validate_portal_schema(bind: Engine | Connection) -> None:
    """Vérifie le schéma de la base PORTAIL client. Lève ``SchemaValidationError`` sinon.

    À n'appeler que si la base portail est configurée (``portal_database_url``) :
    portail non configuré = fonctionnalité désactivée, pas une erreur.
    """
    if isinstance(bind, Engine):
        with bind.connect() as connection:
            _validate(
                connection,
                label="portail",
                script_dir=_PROJECT_ROOT / "alembic" / "portal",
                required=REQUIRED_PORTAL_TABLES,
            )
    else:
        _validate(
            bind,
            label="portail",
            script_dir=_PROJECT_ROOT / "alembic" / "portal",
            required=REQUIRED_PORTAL_TABLES,
        )


def validate_legacy_schema(bind: Engine | Connection) -> None:
    """Vérifie le schéma de la base LEGACY. Lève ``SchemaValidationError`` sinon.

    À n'appeler que si la base Legacy est configurée (``legacy_database_url``) :
    Legacy non configurée = fonctionnalité désactivée, pas une erreur.
    """
    if isinstance(bind, Engine):
        with bind.connect() as connection:
            _validate(
                connection,
                label="legacy",
                script_dir=_PROJECT_ROOT / "alembic" / "legacy",
                required=REQUIRED_LEGACY_TABLES,
            )
    else:
        _validate(
            bind,
            label="legacy",
            script_dir=_PROJECT_ROOT / "alembic" / "legacy",
            required=REQUIRED_LEGACY_TABLES,
        )
