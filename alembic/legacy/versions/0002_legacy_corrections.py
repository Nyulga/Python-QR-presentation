"""Signalements et corrections des lignes Legacy (base ``apsys_qr_legacy``).

⚠️ Cette révision appartient à la chaîne **LEGACY** (``alembic/legacy``), pas à la
chaîne principale, ni au miroir, ni au portail. Elle se joue avec le runner dédié
``scripts/legacy_migrate.py`` (service Compose ``legacy-migrate``, compte DDL
``apsys_legacy_migrator`` — le compte applicatif n'a aucun droit DDL).

⚠️ ORDRE DE DÉPLOIEMENT OBLIGATOIRE : ``build`` → ``legacy-migrate upgrade`` →
``up -d``. ``app/main.py`` valide au démarrage que la base Legacy configurée est à
HEAD et **refuse de démarrer** sinon : migrer après ``up -d`` laisserait
l'intranet mort entre les deux.

Ce que cette révision ajoute
----------------------------
1. ``legacy_error_reports`` — la file des signalements. Jusqu'ici, signaler une
   erreur écrivait dans le journal des bugs de la base PRINCIPALE : la ligne
   fausse restait affichée, indiscernable d'une ligne juste, et le signalement ne
   changeait rien pour le lecteur suivant. C'était le vrai défaut.
2. ``legacy_row_corrections`` — l'archive des valeurs d'ORIGINE. La valeur
   corrigée est écrite dans ``legacy_rows`` (colonne indexée et/ou ``data``) pour
   que la recherche existante fonctionne sans modification ; la valeur du classeur
   est conservée ici et n'est jamais perdue (décision D5).
3. ``legacy_rows.original_fingerprint`` — empreinte du contenu du classeur, posée
   à l'insertion et jamais recalculée. C'est le seul moyen de retrouver une ligne
   **sans numéro de série** après une réimportation (``replace_import`` fait
   ``DELETE FROM legacy_rows`` puis réinsère : ``import_id`` survit,
   ``legacy_rows.id`` NON). Formule et périmètre exact :
   ``app/domain/legacy/corrections.py::row_fingerprint``.

Colonne NULLABLE, aucun changement de TYPE
------------------------------------------
``original_fingerprint`` est ajoutée **NULL**, et AUCUN type de colonne existante
n'est modifié (leçon de l'incident du 2026-07-25 : changer un type désynchronise
la base d'archive et bloque les écritures en production). Les lignes déjà
importées gardent ``NULL`` : elles n'ont, par construction, aucune correction (ce
lot les introduit), donc leur ``data`` courant EST le contenu du classeur.
L'empreinte est alors calculée et figée à la première correction — pas de
migration de données lourde sur les dizaines de milliers de lignes en production.

Impact / retour arrière
-----------------------
- Aucune donnée existante n'est modifiée ni relue en écriture par cette révision.
- ``downgrade()`` supprime les deux tables (⚠️ perte des signalements ET des
  valeurs d'origine archivées : les lignes ``legacy_rows`` gardent leurs valeurs
  CORRIGÉES, mais on ne saurait plus ce que disait le classeur) et retire la
  colonne d'empreinte. SAUVEGARDE PRÉALABLE OBLIGATOIRE (cf.
  ``docs/database/LEGACY_DB_OPERATIONS.md``).
- ⚠️ Aucune reprise de l'historique : les signalements déjà déposés restent dans
  le journal des bugs et n'apparaîtront pas dans la nouvelle file. Volontaire.

Revision ID: 0002_legacy_corrections
Revises: 0001_legacy_initial_schema
Create Date: 2026-07-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_legacy_corrections"
down_revision: str | None = "0001_legacy_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ── 1) La file des signalements ─────────────────────────────────────────
    # Créée AVANT `legacy_row_corrections`, qui la référence.
    #
    # `row_id` est PUREMENT INDICATIF (lien de confort vers la ligne au moment du
    # dépôt) : `legacy_rows.id` ne survit pas à une réimportation, donc il n'est
    # JAMAIS une clé de rattachement — d'où l'absence de FK. Le contexte durable
    # est (`import_id`, `sheet`, `serial`), relu en base au dépôt.
    #
    # FK sur `import_id` ON DELETE CASCADE, comme `legacy_rows` : supprimer un jeu
    # de données (acte explicite, gardé par `legacy.administrer`) emporte ses
    # signalements, qui n'auraient plus de sens. Ce n'est pas une suppression
    # silencieuse.
    op.execute(
        """
        CREATE TABLE legacy_error_reports (
          id BIGINT NOT NULL AUTO_INCREMENT,
          import_id INT NOT NULL,
          sheet VARCHAR(190) NULL,
          serial VARCHAR(190) NULL,
          row_id BIGINT NULL,
          description TEXT NOT NULL,
          reported_by_username VARCHAR(150) NULL,
          reported_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          status VARCHAR(20) NOT NULL DEFAULT 'pending',
          treated_by_username VARCHAR(150) NULL,
          treated_at DATETIME NULL,
          resolution_note TEXT NULL,
          PRIMARY KEY (id),
          KEY ix_legacy_error_reports_status (status),
          KEY ix_legacy_error_reports_import (import_id),
          CONSTRAINT fk_legacy_error_reports_import
            FOREIGN KEY (import_id) REFERENCES legacy_imports (id)
            ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # ── 2) Les corrections ──────────────────────────────────────────────────
    # Une ligne = UNE colonne corrigée d'UNE ligne, à un instant donné. On corrige
    # une correction en ajoutant une entrée (la précédente passe `superseded`) :
    # aucun mécanisme de suppression d'historique n'existe, comme pour le journal
    # d'un dossier SAV.
    #
    # Clés de rattachement, dans cet ORDRE :
    #   1. `match_serial` — n° de série DU CLASSEUR (normalisé), avec `import_id` +
    #      `sheet` + `column_name`. Clé lisible par un humain et la plus robuste :
    #      elle survit à la modification d'une colonne sans rapport.
    #   2. `row_fingerprint` — pour les lignes SANS n° de série ; rapprochée de
    #      `legacy_rows.original_fingerprint`.
    #
    # `original_value` est TOUJOURS la valeur du classeur (héritée lorsqu'on
    # corrige une correction), sinon la réapplication se comparerait à une valeur
    # intermédiaire jamais présente dans le fichier.
    #
    # `column_name` VARCHAR(255) : les entêtes de feuille sont libres et peuvent
    # être longues (entêtes multi-lignes aplaties par le parseur).
    #
    # Longueurs d'index volontairement courtes : (import_id, match_serial) = 4 +
    # 190*4 = 764 octets, (import_id, row_fingerprint) = 4 + 64*4 = 260 — tous
    # deux sous la limite de 767 octets des formats de ligne InnoDB les plus
    # contraints, sans dépendre de `innodb_large_prefix`.
    op.execute(
        """
        CREATE TABLE legacy_row_corrections (
          id BIGINT NOT NULL AUTO_INCREMENT,
          import_id INT NOT NULL,
          sheet VARCHAR(190) NULL,
          match_serial VARCHAR(190) NULL,
          row_fingerprint CHAR(64) NOT NULL,
          column_name VARCHAR(255) NOT NULL,
          original_value TEXT NOT NULL,
          corrected_value TEXT NOT NULL,
          status VARCHAR(20) NOT NULL DEFAULT 'applied',
          orphan_reason VARCHAR(40) NULL,
          corrected_by_username VARCHAR(150) NULL,
          corrected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          report_id BIGINT NULL,
          PRIMARY KEY (id),
          KEY ix_legacy_row_corrections_import_status (import_id, status),
          KEY ix_legacy_row_corrections_serial (import_id, match_serial),
          KEY ix_legacy_row_corrections_fingerprint (import_id, row_fingerprint),
          KEY ix_legacy_row_corrections_report (report_id),
          CONSTRAINT fk_legacy_row_corrections_import
            FOREIGN KEY (import_id) REFERENCES legacy_imports (id)
            ON DELETE CASCADE,
          CONSTRAINT fk_legacy_row_corrections_report
            FOREIGN KEY (report_id) REFERENCES legacy_error_reports (id)
            ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # ── 3) L'empreinte d'origine sur les lignes ─────────────────────────────
    # AJOUT d'une colonne NULLABLE : aucun type existant n'est touché.
    op.execute(
        "ALTER TABLE legacy_rows ADD COLUMN original_fingerprint CHAR(64) NULL AFTER data"
    )
    op.execute(
        "ALTER TABLE legacy_rows "
        "ADD KEY ix_legacy_rows_fingerprint (import_id, original_fingerprint)"
    )


def downgrade() -> None:
    # Ordre inverse des dépendances : l'index et la colonne d'abord (indépendants),
    # puis les corrections (qui référencent les signalements), puis les signalements.
    op.execute("ALTER TABLE legacy_rows DROP INDEX ix_legacy_rows_fingerprint")
    op.execute("ALTER TABLE legacy_rows DROP COLUMN original_fingerprint")
    op.execute("DROP TABLE IF EXISTS legacy_row_corrections")
    op.execute("DROP TABLE IF EXISTS legacy_error_reports")
