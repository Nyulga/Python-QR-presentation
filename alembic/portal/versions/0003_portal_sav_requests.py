"""Boîte aux lettres SAV du portail client (mission SAV/RMA, lot S8).

Ajoute à la base PORTAIL ``apsys_qr_portal`` (chaîne ``alembic/portal``) les deux
tables du canal d'entrée client : un compte portail AUTHENTIFIÉ dépose une
demande de SAV sur un produit de SON entreprise, l'intranet la RELÈVE plus tard
et la recopie dans ``demandes_sav`` (base principale). Aucune API du public vers
l'intranet : la base portail sert de boîte aux lettres.

⛔ DÉCISION PO **D9** — le dépôt ne crée JAMAIS un dossier RMA ni un numéro RMA.
Ces tables ne portent donc AUCUNE notion de dossier, de numéro, ni de statut
d'avancement : la conversion reste un geste humain (écran ``/sav/demandes``,
lot S3b).

- ``portal_sav_requests``       : la demande (émetteur, organisation, série
  concernée, description, état de RELÈVE ``pending``/``collected``, référence
  de la ligne créée côté intranet) ;
- ``portal_sav_request_photos`` : les photos jointes, contenu binaire en base
  (``LONGBLOB``, même choix que ``rma_attachments``), type MIME **constaté sur
  le contenu réel** et nom d'origine ASSAINI.

⚠️⚠️ GRANTS OBLIGATOIRES — À EXÉCUTER PAR LE PO APRÈS ``portal-migrate upgrade``
Ces deux tables sont ÉCRITES par l'application PUBLIQUE (compte
``apsys_portal_public``, droits posés TABLE PAR TABLE) et sont exigées par
``REQUIRED_PORTAL_TABLES`` (``app/core/schema_validation.py``). Les deux vont
ensemble : une table exigée SANS ``GRANT`` public est MASQUÉE dans
``information_schema`` pour ce compte (leçon de l'incident du 2026-07-21), et
**l'application publique REFUSERA DE DÉMARRER**.

    GRANT SELECT, INSERT ON apsys_qr_portal.portal_sav_requests
      TO 'apsys_portal_public'@'%';
    GRANT INSERT ON apsys_qr_portal.portal_sav_request_photos
      TO 'apsys_portal_public'@'%';
    FLUSH PRIVILEGES;

(Cf. ``database/provisioning/01_create_accounts.sql.example`` §7b, mis à jour.)
Le compte ``apsys_portal_admin`` a déjà tous les droits DML au niveau BASE : la
relève intranet n'exige aucun grant supplémentaire.

Décisions structurantes :
- ``public_key`` (UUID4) : identifiant opaque de la demande, jamais séquentiel —
  il ne sort pas du serveur aujourd'hui, mais reste la clé de corrélation stable
  entre les deux bases si un lot ultérieur en a besoin ;
- ``collect_state`` est un VARCHAR, pas un ENUM : le dépôt a déjà coûté un
  incident de production sur un CHANGEMENT DE TYPE (2026-07-25) — un vocabulaire
  applicatif dans une colonne texte s'étend sans ALTER ;
- ``submitted_at`` est écrit PAR L'APPLICATION (UTC naïf, ``rules.utc_now``) et
  recopié tel quel dans ``demandes_sav.created_at`` : c'est la clé naturelle
  ``(serial, email, created_at)`` qui rend la relève idempotente sans colonne
  supplémentaire dans la base principale (aucune migration hors chaîne portail) ;
- ``collected_demande_id`` référence ``demandes_sav.id`` (base PRINCIPALE) :
  AUCUNE FK inter-bases, comme partout ailleurs dans ce dépôt ;
- ``transferred_at`` sur les photos : marque leur recopie en pièce jointe du
  dossier RMA À LA CONVERSION (les photos ne peuvent pas rejoindre la base
  principale avant, faute de dossier — cf. note de livraison §écarts). Rend la
  recopie idempotente photo par photo.

Impact / retour arrière :
- Tables NEUVES : aucun impact sur les données existantes (comptes, sessions,
  droits, audit, rattachements portail intacts).
- ``downgrade()`` = DROP des deux tables ajoutées (enfant avant parent). ⚠️ Perte
  des demandes NON ENCORE RELEVÉES et de toutes les photos non transférées —
  sauvegarde préalable obligatoire (docs/PROD_CHECKLIST.md).

Revision ID: 0003_portal_sav_requests
Revises: 0002_portal_organization_clients
Create Date: 2026-07-29
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_portal_sav_requests"
down_revision: str | None = "0002_portal_organization_clients"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # La demande déposée par un compte portail authentifié. Les colonnes de
    # contact reprennent EXACTEMENT les largeurs de ``demandes_sav`` (nom 150,
    # email 190, téléphone 50) : la recopie à la relève ne doit jamais tronquer.
    op.execute(
        """
        CREATE TABLE portal_sav_requests (
          id BIGINT NOT NULL AUTO_INCREMENT,
          public_key CHAR(36) NOT NULL,
          organization_id INT NOT NULL,
          account_id INT NOT NULL,
          portal_asset_id CHAR(36) NOT NULL,
          normalized_serial VARCHAR(100) NOT NULL,
          contact_name VARCHAR(150) NOT NULL,
          contact_email VARCHAR(190) NOT NULL,
          contact_phone VARCHAR(50) NULL,
          problem_description TEXT NOT NULL,
          photo_count INT NOT NULL DEFAULT 0,
          collect_state VARCHAR(20) NOT NULL DEFAULT 'pending',
          submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          collected_at DATETIME NULL,
          collected_demande_id INT NULL,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_sav_requests_public_key (public_key),
          KEY idx_portal_sav_requests_state (collect_state, id),
          KEY idx_portal_sav_requests_account_submitted (account_id, submitted_at),
          CONSTRAINT fk_portal_sav_requests_organization
            FOREIGN KEY (organization_id) REFERENCES portal_organizations (id),
          CONSTRAINT fk_portal_sav_requests_account
            FOREIGN KEY (account_id) REFERENCES portal_accounts (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Photos de la demande. ⚠️ LONGBLOB EXPLICITE : un ``BLOB`` MariaDB plafonne
    # à 64 Ko (piège déjà payé sur le PDF de procédure QC, migration 0020) —
    # très en-deçà du plafond de 8 Mo par photo de ce lot.
    # ``content_type`` est le type CONSTATÉ par signature (magic bytes), jamais
    # celui annoncé par le client ; ``original_filename`` est déjà assaini à
    # l'écriture (aucun chemin, jeu de caractères borné).
    op.execute(
        """
        CREATE TABLE portal_sav_request_photos (
          id BIGINT NOT NULL AUTO_INCREMENT,
          request_id BIGINT NOT NULL,
          content LONGBLOB NOT NULL,
          content_type VARCHAR(100) NOT NULL,
          size_bytes INT NOT NULL,
          original_filename VARCHAR(200) NULL,
          transferred_at DATETIME NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY idx_portal_sav_request_photos_request (request_id, id),
          CONSTRAINT fk_portal_sav_request_photos_request
            FOREIGN KEY (request_id) REFERENCES portal_sav_requests (id)
            ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # Ordre inverse des FK : enfant (photos) avant parent (demandes).
    op.execute("DROP TABLE IF EXISTS portal_sav_request_photos")
    op.execute("DROP TABLE IF EXISTS portal_sav_requests")
