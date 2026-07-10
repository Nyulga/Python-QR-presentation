"""Schéma initial de la base PORTAIL client (mission « espace client », Lot 1).

Crée les 5 tables de la base dédiée ``apsys_qr_portal`` — séparée de la base
principale ET du miroir public (aucune FK inter-bases, aucun accès croisé) :

- ``portal_organizations`` : entreprises clientes (identifiant public UUID4
  non séquentiel, stable entre bases et synchronisations futures) ;
- ``portal_accounts``      : comptes de connexion (hash Argon2id UNIQUEMENT,
  verrouillage, ``session_version`` pour invalidation globale des sessions) ;
- ``portal_sessions``      : sessions serveur (HASH SHA-256 du token, jamais le
  token en clair — le cookie navigateur est le seul porteur du token) ;
- ``portal_asset_access``  : droits d'accès explicites produit/bundle par
  entreprise (refus par défaut : aucun accès sans ligne active ici) ;
- ``portal_audit_logs``    : journal d'audit du portail (connexions, recherches,
  refus). Volontairement SANS FK : l'audit doit survivre à tout cycle de vie
  de compte/organisation. Jamais de secret ni de série en clair non nécessaire.

Décisions structurantes (fiche mission, arbitrages A8/A11/A12) :
- ``UNIQUE (organization_id, asset_type, normalized_serial)`` sur les droits :
  l'unicité GLOBALE d'un asset actif (une seule entreprise à la fois) est
  garantie par le cas d'usage d'attribution, pas par la base, pour permettre
  l'historique « révoqué chez A puis attribué à B » ;
- ``username_normalized`` unique GLOBALEMENT (lowercase + trim) ;
- ``portal_asset_id`` / ``public_key`` : UUID4 (CHAR(36)), jamais la série ni
  un identifiant séquentiel devinable.

Impact / retour arrière :
- Base NEUVE dédiée : aucun impact sur les données existantes (principale,
  miroir, archive). Compatibilité totale avec l'existant.
- ``downgrade()`` = DROP des 5 tables (⚠️ perte des comptes/sessions/droits
  portail — recréables par l'administration). SAUVEGARDE PRÉALABLE OBLIGATOIRE
  (procédure : docs/PROD_CHECKLIST.md).

Revision ID: 0001_portal_initial_schema
Revises:
Create Date: 2026-07-10
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001_portal_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Entreprises clientes. `public_key` = identifiant stable non séquentiel
    # (échanges inter-bases / synchronisations futures). `created_by_user_id` =
    # référence PUREMENT informative vers l'utilisateur intranet créateur
    # (pas de FK : la base principale est une autre base, jamais jointe ici).
    op.execute(
        """
        CREATE TABLE portal_organizations (
          id INT NOT NULL AUTO_INCREMENT,
          public_key CHAR(36) NOT NULL,
          display_name VARCHAR(150) NOT NULL,
          status VARCHAR(20) NOT NULL DEFAULT 'active',
          created_by_user_id INT NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_organizations_public_key (public_key)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Comptes clients. Un compte appartient à UNE entreprise ; le modèle admet
    # déjà plusieurs comptes par entreprise (V1 : un seul créé par l'admin).
    # `password_hash` : Argon2id uniquement (primitives app/core/security.py).
    # `session_version` : incrémenté à chaque changement/réinitialisation de mot
    # de passe ou désactivation → invalide TOUTES les sessions du compte.
    op.execute(
        """
        CREATE TABLE portal_accounts (
          id INT NOT NULL AUTO_INCREMENT,
          organization_id INT NOT NULL,
          username_normalized VARCHAR(100) NOT NULL,
          password_hash VARCHAR(255) NOT NULL,
          status VARCHAR(20) NOT NULL DEFAULT 'active',
          force_password_change TINYINT(1) NOT NULL DEFAULT 1,
          failed_login_count INT NOT NULL DEFAULT 0,
          locked_until DATETIME NULL,
          password_changed_at DATETIME NULL,
          session_version INT NOT NULL DEFAULT 1,
          last_login_at DATETIME NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_accounts_username (username_normalized),
          KEY idx_portal_accounts_organization (organization_id),
          CONSTRAINT fk_portal_accounts_organization
            FOREIGN KEY (organization_id) REFERENCES portal_organizations (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Sessions serveur. `token_hash` = SHA-256 hex du token aléatoire porté par
    # le cookie : le token en clair n'est JAMAIS stocké côté serveur (un dump de
    # la base ne permet pas de rejouer une session). `expires_at` = borne absolue
    # (8 h) ; l'inactivité (30 min) est contrôlée par `last_seen_at` côté service.
    # `ip_hash` / `user_agent_hash` : empreintes (jamais les valeurs brutes).
    op.execute(
        """
        CREATE TABLE portal_sessions (
          id INT NOT NULL AUTO_INCREMENT,
          account_id INT NOT NULL,
          token_hash CHAR(64) NOT NULL,
          session_version INT NOT NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          expires_at DATETIME NOT NULL,
          revoked_at DATETIME NULL,
          user_agent_hash CHAR(64) NULL,
          ip_hash CHAR(64) NULL,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_sessions_token_hash (token_hash),
          KEY idx_portal_sessions_account (account_id),
          KEY idx_portal_sessions_expires (expires_at),
          CONSTRAINT fk_portal_sessions_account
            FOREIGN KEY (account_id) REFERENCES portal_accounts (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Droits d'accès explicites (refus par défaut). `portal_asset_id` = UUID4
    # opaque exposé dans les URL du portail (JAMAIS la série). La recherche
    # client résout (organization_id, normalized_serial) → droit actif ; l'index
    # `idx_portal_asset_access_serial` sert cette résolution exacte.
    # `source_sync_reference` : réservé à la future synchronisation automatique
    # (bon de livraison / expédition) — hors périmètre de cette mission.
    op.execute(
        """
        CREATE TABLE portal_asset_access (
          id INT NOT NULL AUTO_INCREMENT,
          portal_asset_id CHAR(36) NOT NULL,
          organization_id INT NOT NULL,
          asset_type VARCHAR(10) NOT NULL,
          source_asset_reference VARCHAR(150) NULL,
          normalized_serial VARCHAR(100) NOT NULL,
          is_active TINYINT(1) NOT NULL DEFAULT 1,
          granted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          revoked_at DATETIME NULL,
          source_sync_reference VARCHAR(150) NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_asset_access_asset_id (portal_asset_id),
          UNIQUE KEY uq_portal_asset_access_org_serial
            (organization_id, asset_type, normalized_serial),
          KEY idx_portal_asset_access_serial (normalized_serial),
          CONSTRAINT fk_portal_asset_access_organization
            FOREIGN KEY (organization_id) REFERENCES portal_organizations (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )
    # Journal d'audit du portail (append-only applicativement : le compte SQL
    # public n'a que INSERT dessus). Sans FK, volontairement : une ligne d'audit
    # ne doit jamais bloquer ni disparaître avec le cycle de vie d'un compte.
    # Interdits ici (spec §6.1) : mot de passe, hash, token, cookie, token QR,
    # série en clair non nécessaire (utiliser une empreinte dans metadata_json).
    op.execute(
        """
        CREATE TABLE portal_audit_logs (
          id BIGINT NOT NULL AUTO_INCREMENT,
          account_id INT NULL,
          organization_id INT NULL,
          event_type VARCHAR(50) NOT NULL,
          outcome VARCHAR(20) NOT NULL,
          asset_type VARCHAR(10) NULL,
          portal_asset_id CHAR(36) NULL,
          request_id VARCHAR(64) NULL,
          ip_hash CHAR(64) NULL,
          user_agent_hash CHAR(64) NULL,
          metadata_json LONGTEXT NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY idx_portal_audit_logs_org_created (organization_id, created_at),
          KEY idx_portal_audit_logs_event_created (event_type, created_at),
          KEY idx_portal_audit_logs_account (account_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    # ⚠️ Retour arrière = suppression des comptes/sessions/droits/audit portail
    # (arbitrage A11 : données recréables par l'administration, sauvegarde
    # préalable obligatoire). Ordre inverse des FK : enfants avant parents.
    op.execute("DROP TABLE IF EXISTS portal_audit_logs")
    op.execute("DROP TABLE IF EXISTS portal_asset_access")
    op.execute("DROP TABLE IF EXISTS portal_sessions")
    op.execute("DROP TABLE IF EXISTS portal_accounts")
    op.execute("DROP TABLE IF EXISTS portal_organizations")
