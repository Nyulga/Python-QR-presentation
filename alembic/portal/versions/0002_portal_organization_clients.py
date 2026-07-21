"""Rattachement entreprise portail ↔ noms de fiches client (mission « rattachement »).

Ajoute la table ``portal_organization_clients`` à la base PORTAIL
``apsys_qr_portal`` (chaîne ``alembic/portal``) : une entreprise portail
référence un ou plusieurs NOMS de fiches client du registre intranet
(``clients``). Aucune FK inter-bases (le registre vit dans la base principale) :
le lien est fait par nom normalisé.

Cette table est écrite/lue par l'INTRANET uniquement (écran « Accès clients » +
auto-grant post-synchro, compte ``apsys_portal_admin``). Le compte PUBLIC
``apsys_portal_public`` ne la lit PAS et NE DOIT PAS recevoir de droit dessus :
elle est donc VOLONTAIREMENT absente de ``REQUIRED_PORTAL_TABLES``
(``app/core/schema_validation.py``) — l'exiger côté public recréerait l'angle
mort de la leçon 2026-07-21 (une table sans GRANT public est masquée dans
``information_schema`` et ferait échouer la validation de schéma au boot public).

Décisions structurantes (fiche mission §2/§4) :
- UNIQUE ``(organization_id, client_name_normalized)`` : un nom donné n'est
  rattaché qu'une fois par entreprise (base de l'idempotence de l'``add``) ;
- ``client_name`` conserve la saisie d'origine (affichage) ;
  ``client_name_normalized`` (indexée) porte la correspondance de l'auto-grant ;
- FK ``organization_id`` → ``portal_organizations(id)`` ON DELETE CASCADE : un
  rattachement ne survit pas à la suppression de son entreprise.

Impact / retour arrière :
- Table NEUVE : aucun impact sur les données existantes (comptes/sessions/droits
  portail intacts). ``downgrade()`` = DROP de la seule table ajoutée.

Revision ID: 0002_portal_organization_clients
Revises: 0001_portal_initial_schema
Create Date: 2026-07-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_portal_organization_clients"
down_revision: str | None = "0001_portal_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE portal_organization_clients (
          id INT NOT NULL AUTO_INCREMENT,
          organization_id INT NOT NULL,
          client_name VARCHAR(150) NOT NULL,
          client_name_normalized VARCHAR(150) NOT NULL,
          is_active TINYINT(1) NOT NULL DEFAULT 1,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
            ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_portal_organization_clients_org_norm
            (organization_id, client_name_normalized),
          KEY idx_portal_organization_clients_normalized (client_name_normalized),
          CONSTRAINT fk_portal_organization_clients_organization
            FOREIGN KEY (organization_id) REFERENCES portal_organizations (id)
            ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS portal_organization_clients")
