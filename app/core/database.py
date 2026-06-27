"""Session MySQL et moteur SQLAlchemy.

Le site conserve la base MySQL existante. SQLAlchemy apporte les requetes
parametrees, le pooling et une separation propre entre routes et stockage.
"""

import logging
from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_size=max(1, int(settings.db_pool_size or 5)),
    max_overflow=max(0, int(settings.db_max_overflow or 0)),
    pool_timeout=max(5, int(settings.db_pool_timeout_seconds or 30)),
    pool_recycle=max(60, int(settings.db_pool_recycle_seconds or 1800)),
    connect_args={"connect_timeout": max(3, int(settings.db_connect_timeout_seconds or 10))},
    future=True,
)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)


def _table_exists(connection, table_name: str) -> bool:
    return bool(
        connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM INFORMATION_SCHEMA.TABLES
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = :table_name
                """
            ),
            {"table_name": table_name},
        ).scalar()
    )


def _rename_table_if_needed(connection, old_name: str, new_name: str) -> None:
    if _table_exists(connection, old_name) and not _table_exists(connection, new_name):
        connection.execute(text(f"RENAME TABLE {old_name} TO {new_name}"))


def _column_exists(connection, table_name: str, column_name: str) -> bool:
    return bool(
        connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = :table_name
                  AND COLUMN_NAME = :column_name
                """
            ),
            {"table_name": table_name, "column_name": column_name},
        ).scalar()
    )


def _index_exists(connection, table_name: str, index_name: str) -> bool:
    return bool(
        connection.execute(
            text(
                """
                SELECT COUNT(*)
                FROM INFORMATION_SCHEMA.STATISTICS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = :table_name
                  AND INDEX_NAME = :index_name
                """
            ),
            {"table_name": table_name, "index_name": index_name},
        ).scalar()
    )


def _add_column_if_missing(connection, table_name: str, column_name: str, definition: str) -> None:
    if not _column_exists(connection, table_name, column_name):
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {definition}"))


def _add_index_if_missing(connection, table_name: str, index_name: str, definition: str) -> None:
    if _table_exists(connection, table_name) and not _index_exists(connection, table_name, index_name):
        connection.execute(text(f"ALTER TABLE {table_name} ADD INDEX {index_name} {definition}"))


def get_db() -> Generator[Session, None, None]:
    """Dependency FastAPI fournissant une session par requete."""

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_quality_control_schema() -> None:
    """Cree la table QC sur les installations existantes sans migration manuelle."""

    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS product_families (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      name VARCHAR(120) NOT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_product_families_name (name)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _rename_table_if_needed(connection, "categories_produits", "sous_ensemble_produit")
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS sous_ensemble_produit (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      nom VARCHAR(150) NOT NULL,
                      family_id INT UNSIGNED NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_sous_ensemble_nom (nom),
                      KEY idx_sous_ensemble_family_id (family_id),
                      CONSTRAINT fk_sous_ensemble_family_id
                        FOREIGN KEY (family_id) REFERENCES product_families(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_column_if_missing(
                connection,
                "sous_ensemble_produit",
                "family_id",
                "family_id INT UNSIGNED NULL DEFAULT NULL AFTER nom",
            )
            connection.execute(text("INSERT IGNORE INTO product_families (name) VALUES ('Muza'), ('Technopar 4'), ('Eve'), ('Article non cree')"))
            connection.execute(
                text(
                    """
                    INSERT IGNORE INTO sous_ensemble_produit (nom) VALUES
                      ('Numéro de série non affecté'),
                      ('Tête T4'),
                      ('Rallonge T4'),
                      ('Embase T4'),
                      ('Tête Muza'),
                      ('Caisson Muza'),
                      ('Muza Touch'),
                      ('Article non créer')
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE sous_ensemble_produit c
                    JOIN product_families f ON f.name = 'Muza'
                    SET c.family_id = f.id
                    WHERE c.family_id IS NULL
                      AND c.nom LIKE '%Muza%'
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE sous_ensemble_produit c
                    JOIN product_families f ON f.name = 'Technopar 4'
                    SET c.family_id = f.id
                    WHERE c.family_id IS NULL
                      AND (c.nom LIKE '%T4%' OR c.nom LIKE '%Technopar%')
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE sous_ensemble_produit c
                    JOIN product_families f ON f.name = 'Article non cree'
                    SET c.family_id = f.id
                    WHERE c.family_id IS NULL
                      AND (
                        c.nom LIKE 'Article non cr%'
                        OR c.nom LIKE 'Sous-ensemble non cr%'
                      )
                    """
                )
            )
            _rename_table_if_needed(connection, "produits_qr", "Serial_Number")
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS Serial_Number (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      product_family_id INT UNSIGNED NULL DEFAULT NULL,
                      sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL,
                      produit VARCHAR(150) NOT NULL DEFAULT 'Numero de serie non affecte',
                      statut VARCHAR(100) NOT NULL DEFAULT 'Stock',
                      client VARCHAR(150) NULL DEFAULT NULL,
                      date_fab VARCHAR(50) NULL DEFAULT NULL,
                      commentaire TEXT NULL DEFAULT NULL,
                      updated_by VARCHAR(100) NULL DEFAULT NULL,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      deleted_at DATETIME NULL DEFAULT NULL,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_serial_number_serial (serial),
                      KEY idx_serial_number_produit (produit),
                      KEY idx_serial_number_statut (statut),
                      KEY idx_serial_number_deleted_at (deleted_at),
                      KEY idx_serial_number_created_at (created_at),
                      KEY idx_serial_number_product_family_id (product_family_id),
                      KEY idx_serial_number_sous_ensemble_id (sous_ensemble_id),
                      KEY idx_serial_number_created_by_user_id (created_by_user_id),
                      KEY idx_serial_number_updated_by_user_id (updated_by_user_id),
                      CONSTRAINT fk_serial_number_product_family_id
                        FOREIGN KEY (product_family_id) REFERENCES product_families(id)
                        ON DELETE SET NULL,
                      CONSTRAINT fk_serial_number_sous_ensemble_id
                        FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
                        ON DELETE SET NULL,
                      CONSTRAINT fk_serial_number_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL,
                      CONSTRAINT fk_serial_number_updated_by_user_id
                        FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_column_if_missing(
                connection,
                "Serial_Number",
                "product_family_id",
                "product_family_id INT UNSIGNED NULL DEFAULT NULL AFTER serial",
            )
            _add_column_if_missing(
                connection,
                "Serial_Number",
                "sous_ensemble_id",
                "sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL AFTER product_family_id",
            )
            _add_column_if_missing(
                connection,
                "Serial_Number",
                "emplacement",
                "emplacement VARCHAR(100) NULL DEFAULT NULL AFTER statut",
            )
            _add_column_if_missing(
                connection,
                "Serial_Number",
                "ordre_fabrication",
                "ordre_fabrication VARCHAR(150) NULL DEFAULT NULL AFTER date_fab",
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS bundles (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      label VARCHAR(150) NULL DEFAULT NULL,
                      commentaire TEXT NULL DEFAULT NULL,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_by_username VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_bundles_serial (serial),
                      KEY idx_bundles_created_by_user_id (created_by_user_id),
                      CONSTRAINT fk_bundles_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS bundle_items (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      bundle_id INT UNSIGNED NOT NULL,
                      product_serial VARCHAR(100) NOT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      KEY idx_bundle_items_bundle_id (bundle_id),
                      KEY idx_bundle_items_product_serial (product_serial),
                      CONSTRAINT fk_bundle_items_bundle_id
                        FOREIGN KEY (bundle_id) REFERENCES bundles(id)
                        ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS error_logs (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      request_id VARCHAR(20) NULL DEFAULT NULL,
                      level VARCHAR(20) NOT NULL DEFAULT 'ERROR',
                      source VARCHAR(20) NOT NULL DEFAULT 'intranet',
                      method VARCHAR(10) NULL DEFAULT NULL,
                      path VARCHAR(255) NULL DEFAULT NULL,
                      status_code INT NOT NULL DEFAULT 500,
                      exc_type VARCHAR(150) NULL DEFAULT NULL,
                      message TEXT NULL DEFAULT NULL,
                      traceback TEXT NULL DEFAULT NULL,
                      username VARCHAR(150) NULL DEFAULT NULL,
                      client_ip VARCHAR(64) NULL DEFAULT NULL,
                      resolved TINYINT(1) NOT NULL DEFAULT 0,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      KEY idx_error_logs_created_at (created_at),
                      KEY idx_error_logs_resolved (resolved)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS manufacturing_sheets (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      ordre_fabrication VARCHAR(255) NULL DEFAULT NULL,
                      date_fab VARCHAR(50) NULL DEFAULT NULL,
                      product_count INT NOT NULL DEFAULT 0,
                      rows_json LONGTEXT NULL DEFAULT NULL,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_by_username VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_manufacturing_sheets_serial (serial),
                      KEY idx_manufacturing_sheets_created_at (created_at),
                      KEY idx_manufacturing_sheets_ordre (ordre_fabrication),
                      CONSTRAINT fk_manufacturing_sheets_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_serial_number_product_family_id",
                "(product_family_id)",
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_serial_number_sous_ensemble_id",
                "(sous_ensemble_id)",
            )
            connection.execute(
                text(
                    """
                    UPDATE Serial_Number p
                    LEFT JOIN sous_ensemble_produit c ON c.nom = p.produit
                    SET
                      p.sous_ensemble_id = COALESCE(p.sous_ensemble_id, c.id),
                      p.product_family_id = COALESCE(p.product_family_id, c.family_id)
                    WHERE p.sous_ensemble_id IS NULL
                       OR p.product_family_id IS NULL
                    """
                )
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_produits_deleted_id",
                "(deleted_at, id)",
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_produits_produit_deleted",
                "(produit, deleted_at)",
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_produits_statut_deleted",
                "(statut, deleted_at)",
            )
            _add_index_if_missing(
                connection,
                "Serial_Number",
                "idx_produits_updated_at",
                "(updated_at)",
            )
            _add_index_if_missing(
                connection,
                "logs_produits",
                "idx_logs_produits_serial_created",
                "(serial, created_at)",
            )
            _add_index_if_missing(
                connection,
                "logs_produits",
                "idx_logs_produits_action_serial",
                "(action, serial)",
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS app_settings (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      setting_key VARCHAR(100) NOT NULL,
                      setting_value TEXT NULL DEFAULT NULL,
                      updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      updated_by_username VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_app_settings_key (setting_key),
                      KEY idx_app_settings_updated_by_user_id (updated_by_user_id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS product_custom_fields (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      field_key VARCHAR(80) NOT NULL,
                      label VARCHAR(100) NOT NULL,
                      is_active TINYINT(1) NOT NULL DEFAULT 1,
                      sort_order INT NOT NULL DEFAULT 0,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_product_custom_fields_key (field_key),
                      KEY idx_product_custom_fields_active_order (is_active, sort_order),
                      KEY idx_product_custom_fields_created_by_user_id (created_by_user_id),
                      CONSTRAINT fk_product_custom_fields_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_column_if_missing(
                connection,
                "product_custom_fields",
                "field_type",
                "field_type VARCHAR(20) NOT NULL DEFAULT 'text' AFTER label",
            )
            _add_column_if_missing(
                connection,
                "product_custom_fields",
                "field_options",
                "field_options TEXT NULL DEFAULT NULL AFTER field_type",
            )
            _add_column_if_missing(
                connection,
                "product_custom_fields",
                "show_in_table",
                "show_in_table TINYINT(1) NOT NULL DEFAULT 1 AFTER is_active",
            )
            _add_column_if_missing(
                connection,
                "product_custom_fields",
                "entry_stage",
                "entry_stage VARCHAR(30) NOT NULL DEFAULT 'general' AFTER show_in_table",
            )
            # v2.2.0 : la visibilité sur la fiche interne (is_active) redevient un choix
            # par champ (bascule afficher/masquer). On NE force donc PLUS is_active au
            # démarrage, sinon un champ masqué volontairement réapparaîtrait à chaque
            # redémarrage. Seul show_in_table reste normalisé à 1 : l'affichage réel des
            # colonnes est piloté dans l'onglet Produits, pas par cette colonne.
            connection.execute(
                text(
                    "UPDATE product_custom_fields SET show_in_table = 1 "
                    "WHERE show_in_table = 0"
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS user_dashboard_layouts (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      user_id INT UNSIGNED NOT NULL,
                      page_name VARCHAR(80) NOT NULL,
                      layout_json TEXT NOT NULL,
                      updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_user_dashboard_layouts_user_page (user_id, page_name),
                      KEY idx_user_dashboard_layouts_user_id (user_id),
                      CONSTRAINT fk_user_dashboard_layouts_user_id
                        FOREIGN KEY (user_id) REFERENCES users(id)
                        ON DELETE CASCADE
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS product_alerts (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      alert_type VARCHAR(80) NOT NULL,
                      requested_value VARCHAR(150) NULL DEFAULT NULL,
                      message TEXT NULL DEFAULT NULL,
                      status VARCHAR(30) NOT NULL DEFAULT 'open',
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_by_username VARCHAR(100) NULL DEFAULT NULL,
                      resolved_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      resolved_at DATETIME NULL DEFAULT NULL,
                      PRIMARY KEY (id),
                      KEY idx_product_alerts_status_type (status, alert_type, created_at),
                      KEY idx_product_alerts_serial (serial),
                      KEY idx_product_alerts_created_by_user_id (created_by_user_id),
                      KEY idx_product_alerts_resolved_by_user_id (resolved_by_user_id),
                      CONSTRAINT fk_product_alerts_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL,
                      CONSTRAINT fk_product_alerts_resolved_by_user_id
                        FOREIGN KEY (resolved_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS controles_qualite (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      resultat VARCHAR(20) NOT NULL DEFAULT 'en_attente',
                      controle_visuel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
                      controle_fonctionnel VARCHAR(20) NOT NULL DEFAULT 'en_attente',
                      controle_etiquette VARCHAR(20) NOT NULL DEFAULT 'en_attente',
                      commentaire TEXT NULL DEFAULT NULL,
                      updated_by VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_controles_qualite_serial (serial),
                      KEY idx_controles_qualite_resultat (resultat),
                      KEY idx_controles_qualite_updated_at (updated_at)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_column_if_missing(
                connection,
                "controles_qualite",
                "details_json",
                "details_json TEXT NULL DEFAULT NULL AFTER controle_etiquette",
            )
            _add_column_if_missing(
                connection,
                "controles_qualite",
                "current_step",
                "current_step INT NOT NULL DEFAULT 1 AFTER details_json",
            )
            _add_column_if_missing(
                connection,
                "controles_qualite",
                "total_steps",
                "total_steps INT NOT NULL DEFAULT 1 AFTER current_step",
            )
            _add_column_if_missing(
                connection,
                "controles_qualite",
                "completed_steps",
                "completed_steps INT NOT NULL DEFAULT 0 AFTER total_steps",
            )
            _add_index_if_missing(
                connection,
                "controles_qualite",
                "idx_controles_resultat_serial",
                "(resultat, serial)",
            )
            # A27 : historique append-only des controles qualite (un instantane par
            # enregistrement / reinitialisation), car controles_qualite n'en garde qu'un.
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS controles_qualite_historique (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      serial VARCHAR(100) NOT NULL,
                      event VARCHAR(20) NOT NULL DEFAULT 'saved',
                      resultat VARCHAR(20) NOT NULL,
                      controle_visuel VARCHAR(20) NOT NULL,
                      controle_fonctionnel VARCHAR(20) NOT NULL,
                      controle_etiquette VARCHAR(20) NOT NULL,
                      details_json TEXT NULL DEFAULT NULL,
                      current_step INT NOT NULL DEFAULT 1,
                      total_steps INT NOT NULL DEFAULT 1,
                      completed_steps INT NOT NULL DEFAULT 0,
                      commentaire TEXT NULL DEFAULT NULL,
                      updated_by VARCHAR(100) NULL DEFAULT NULL,
                      recorded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      KEY idx_cq_hist_serial (serial),
                      KEY idx_cq_hist_recorded_at (recorded_at)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS quality_control_rules (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      product_family_id INT UNSIGNED NULL DEFAULT NULL,
                      sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL,
                      product_name VARCHAR(150) NOT NULL,
                      label VARCHAR(120) NOT NULL,
                      step_order INT NOT NULL DEFAULT 1,
                      step_name VARCHAR(120) NOT NULL DEFAULT 'Etape 1',
                      is_blocking TINYINT(1) NOT NULL DEFAULT 1,
                      is_active TINYINT(1) NOT NULL DEFAULT 1,
                      sort_order INT NOT NULL DEFAULT 0,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      KEY idx_quality_control_rules_family_order (product_family_id, is_active, step_order, sort_order),
                      KEY idx_quality_control_rules_subset_order (sous_ensemble_id, is_active, step_order, sort_order),
                      KEY idx_quality_control_rules_product_order (product_name, is_active, step_order, sort_order),
                      KEY idx_quality_control_rules_created_by_user_id (created_by_user_id),
                      CONSTRAINT fk_quality_control_rules_family_id
                        FOREIGN KEY (product_family_id) REFERENCES product_families(id)
                        ON DELETE CASCADE,
                      CONSTRAINT fk_quality_control_rules_sous_ensemble_id
                        FOREIGN KEY (sous_ensemble_id) REFERENCES sous_ensemble_produit(id)
                        ON DELETE CASCADE,
                      CONSTRAINT fk_quality_control_rules_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            _add_column_if_missing(
                connection,
                "quality_control_rules",
                "product_family_id",
                "product_family_id INT UNSIGNED NULL DEFAULT NULL AFTER id",
            )
            _add_column_if_missing(
                connection,
                "quality_control_rules",
                "sous_ensemble_id",
                "sous_ensemble_id INT UNSIGNED NULL DEFAULT NULL AFTER product_family_id",
            )
            _add_index_if_missing(
                connection,
                "quality_control_rules",
                "idx_quality_control_rules_family_order",
                "(product_family_id, is_active, step_order, sort_order)",
            )
            _add_index_if_missing(
                connection,
                "quality_control_rules",
                "idx_quality_control_rules_subset_order",
                "(sous_ensemble_id, is_active, step_order, sort_order)",
            )
            _add_column_if_missing(
                connection,
                "quality_control_rules",
                "step_order",
                "step_order INT NOT NULL DEFAULT 1 AFTER label",
            )
            _add_column_if_missing(
                connection,
                "quality_control_rules",
                "step_name",
                "step_name VARCHAR(120) NOT NULL DEFAULT 'Etape 1' AFTER step_order",
            )
            _add_column_if_missing(
                connection,
                "quality_control_rules",
                "is_blocking",
                "is_blocking TINYINT(1) NOT NULL DEFAULT 1 AFTER step_name",
            )
            connection.execute(
                text(
                    """
                    UPDATE quality_control_rules q
                    LEFT JOIN product_families f
                      ON f.name = REPLACE(q.product_name, '__product__:', '')
                    SET q.product_family_id = f.id
                    WHERE q.product_family_id IS NULL
                      AND q.product_name LIKE '__product__:%'
                    """
                )
            )
            connection.execute(
                text(
                    """
                    UPDATE quality_control_rules q
                    LEFT JOIN sous_ensemble_produit c ON c.nom = q.product_name
                    SET
                      q.sous_ensemble_id = COALESCE(q.sous_ensemble_id, c.id),
                      q.product_family_id = COALESCE(q.product_family_id, c.family_id)
                    WHERE q.sous_ensemble_id IS NULL
                      AND q.product_name NOT LIKE '__product__:%'
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS product_custom_field_values (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      product_id INT UNSIGNED NOT NULL,
                      field_id INT UNSIGNED NOT NULL,
                      value TEXT NULL DEFAULT NULL,
                      updated_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_product_custom_field_values_product_field (product_id, field_id),
                      KEY idx_product_custom_field_values_field_id (field_id),
                      KEY idx_product_custom_field_values_updated_by_user_id (updated_by_user_id),
                      CONSTRAINT fk_product_custom_field_values_product_id
                        FOREIGN KEY (product_id) REFERENCES Serial_Number(id)
                        ON DELETE CASCADE,
                      CONSTRAINT fk_product_custom_field_values_field_id
                        FOREIGN KEY (field_id) REFERENCES product_custom_fields(id)
                        ON DELETE CASCADE,
                      CONSTRAINT fk_product_custom_field_values_updated_by_user_id
                        FOREIGN KEY (updated_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS cms_contents (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      title VARCHAR(200) NOT NULL,
                      slug VARCHAR(200) NOT NULL,
                      content_type VARCHAR(20) NOT NULL DEFAULT 'page',
                      status VARCHAR(20) NOT NULL DEFAULT 'draft',
                      body MEDIUMTEXT NULL DEFAULT NULL,
                      created_by_user_id INT UNSIGNED NULL DEFAULT NULL,
                      updated_by VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      updated_at DATETIME NULL DEFAULT NULL,
                      PRIMARY KEY (id),
                      UNIQUE KEY uq_cms_contents_slug (slug),
                      KEY idx_cms_contents_status (status),
                      CONSTRAINT fk_cms_contents_created_by_user_id
                        FOREIGN KEY (created_by_user_id) REFERENCES users(id)
                        ON DELETE SET NULL
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS cms_media (
                      id INT UNSIGNED NOT NULL AUTO_INCREMENT,
                      filename VARCHAR(200) NOT NULL,
                      content_type VARCHAR(120) NOT NULL DEFAULT 'application/octet-stream',
                      size_bytes INT UNSIGNED NOT NULL DEFAULT 0,
                      content LONGBLOB NULL DEFAULT NULL,
                      uploaded_by VARCHAR(100) NULL DEFAULT NULL,
                      created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                      PRIMARY KEY (id)
                    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                    """
                )
            )
    except OperationalError as error:
        logger.error(
            "Connexion MariaDB impossible pour APSYS QR. "
            "Verifie APSYS_DB_HOST=%s, APSYS_DB_PORT=%s, APSYS_DB_NAME=%s, "
            "APSYS_DB_USER=%s, APSYS_DB_PASS et les volumes Docker. "
            "Sur une base MariaDB deja initialisee, changer MYSQL_PASSWORD dans .env "
            "ne modifie pas automatiquement le mot de passe stocke dans le volume.",
            settings.db_host,
            settings.db_port,
            settings.db_name,
            settings.db_user,
        )
        raise RuntimeError("Base MariaDB inaccessible pour APSYS QR.") from error
    except SQLAlchemyError as error:
        logger.error("Initialisation du schema qualite impossible: %s", error.__class__.__name__)
        raise RuntimeError("Initialisation du schema qualite impossible.") from error
