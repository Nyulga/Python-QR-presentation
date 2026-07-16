"""Schéma initial de la base LEGACY (mission « import/export », Lot 4B).

Crée les 3 tables de la base dédiée ``apsys_qr_legacy`` — séparée de la base
principale, du miroir public ET du portail (aucune FK inter-bases, aucun accès
croisé) :

- ``legacy_imports`` : un JEU DE DONNÉES importé = un classeur Excel historique
  (nom saisi par le superadmin, fichier d'origine, date, auteur, nombre TOTAL de
  lignes, ``headers`` JSON = entêtes ordonnées PAR FEUILLE ``{feuille: [entêtes]}``).
  C'est l'unité de gestion : le superadmin liste, remplace ou supprime UN import
  sans toucher aux autres.
- ``legacy_rows`` : les lignes des feuilles retenues. ``sheet`` (feuille d'origine)
  / ``serial`` (NORMALISÉ) / ``reference`` / ``designation`` / ``client`` sont
  extraits et **indexés** pour la recherche ; ``data`` (JSON) contient LA ligne
  complète de la feuille, toutes colonnes telles quelles (valeurs originales).
  FK ``import_id`` ON DELETE CASCADE : supprimer un jeu de données efface ses
  lignes, et lui seul (P2).
- ``legacy_upload_staging`` : fichier uploadé EN ATTENTE de validation (flux
  d'import 2 temps — analyse des feuilles puis sélection avant import). Le
  contenu binaire est gardé côté serveur (base dédiée, pas de système de
  fichiers : compatible conteneur ``read_only``), keyé par ``token`` et purgé par
  TTL. Aucune donnée définitive : c'est un tampon jetable.

Décisions structurantes (fiche mission v4, décisions P1/P2 ; annexe
ANNEXE_FICHIERS_LEGACY_REELS.md — fichiers réels du PO) :
- Base MySQL PHYSIQUEMENT séparée (pattern portail client) : chaîne Alembic
  dédiée ``alembic/legacy``, service compose dédié, envs dédiées.
- Imports gérés PAR FICHIER, MULTI-FEUILLES (une feuille = un modèle produit) ;
  les entêtes et colonnes varient par feuille (stockage ``headers`` par feuille).
- ``serial`` normalisé (``normalize_serial`` : trim + majuscules) et ``client``
  extrait+indexé dès cette révision (clé du futur rattachement au portail client,
  préparation Mission E). Les valeurs ORIGINALES restent dans ``data`` (JSON).
- AUCUN lien avec la production : ni FK, ni jointure, ni écran commun.

Impact / retour arrière :
- Base NEUVE dédiée : aucun impact sur les données existantes (principale,
  miroir, portail, archive). Compatibilité totale avec l'existant.
- ``downgrade()`` = DROP des 3 tables (⚠️ perte de l'historique importé —
  ré-importable depuis les fichiers Excel d'origine). SAUVEGARDE PRÉALABLE
  OBLIGATOIRE (procédure : docs/database/, finalisée au Lot 5).

Revision ID: 0001_legacy_initial_schema
Revises:
Create Date: 2026-07-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_legacy_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Jeux de données importés. `headers` = entêtes ORDONNÉES par feuille
    # (JSON `{feuille: [entêtes]}`), pour reconstruire les colonnes dynamiques
    # à la consultation (Lot 4C). `imported_by_username` = référence PUREMENT
    # informative (pas de FK : la base principale est une autre base).
    op.execute(
        """
        CREATE TABLE legacy_imports (
          id INT NOT NULL AUTO_INCREMENT,
          name VARCHAR(150) NOT NULL,
          filename VARCHAR(255) NOT NULL,
          imported_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          imported_by_username VARCHAR(150) NULL,
          row_count INT NOT NULL DEFAULT 0,
          headers JSON NOT NULL,
          PRIMARY KEY (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Lignes des feuilles retenues. `sheet` (feuille d'origine) / `serial`
    # (NORMALISÉ : trim + majuscules) / `reference` / `designation` / `client`
    # extraits et INDEXÉS pour la recherche (Lot 4C + rattachement portail futur) ;
    # `data` (JSON) = la ligne complète, toutes colonnes de la feuille telles
    # quelles (valeurs ORIGINALES, dont n° de série secondaires SN/Cell1..3).
    # BIGINT sur l'id : un historique cumule beaucoup de lignes sur plusieurs
    # imports et feuilles.
    op.execute(
        """
        CREATE TABLE legacy_rows (
          id BIGINT NOT NULL AUTO_INCREMENT,
          import_id INT NOT NULL,
          sheet VARCHAR(190) NULL,
          serial VARCHAR(190) NULL,
          reference VARCHAR(190) NULL,
          designation VARCHAR(255) NULL,
          client VARCHAR(190) NULL,
          data JSON NOT NULL,
          PRIMARY KEY (id),
          KEY ix_legacy_rows_import_id (import_id),
          KEY ix_legacy_rows_sheet (sheet),
          KEY ix_legacy_rows_serial (serial),
          KEY ix_legacy_rows_reference (reference),
          KEY ix_legacy_rows_client (client),
          CONSTRAINT fk_legacy_rows_import
            FOREIGN KEY (import_id) REFERENCES legacy_imports (id)
            ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Fichier uploadé en ATTENTE de validation (flux 2 temps). Tampon jetable :
    # contenu binaire (LONGBLOB, jusqu'à la limite d'upload Legacy) keyé par un
    # token opaque, purgé par TTL. `uploaded_at` indexé pour la purge.
    op.execute(
        """
        CREATE TABLE legacy_upload_staging (
          id BIGINT NOT NULL AUTO_INCREMENT,
          token CHAR(36) NOT NULL,
          name VARCHAR(150) NOT NULL,
          filename VARCHAR(255) NOT NULL,
          content LONGBLOB NOT NULL,
          uploaded_by_username VARCHAR(150) NULL,
          uploaded_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_legacy_upload_staging_token (token),
          KEY ix_legacy_upload_staging_uploaded_at (uploaded_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # Ordre inverse des dépendances (legacy_rows référence legacy_imports).
    op.execute("DROP TABLE IF EXISTS legacy_upload_staging")
    op.execute("DROP TABLE IF EXISTS legacy_rows")
    op.execute("DROP TABLE IF EXISTS legacy_imports")
