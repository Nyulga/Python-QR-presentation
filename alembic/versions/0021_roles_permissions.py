"""Rôles personnalisables (RBAC) : tables ``roles`` / ``role_permissions`` + seed.

Objectif :
  Remplacer l'Enum figé ``users.role`` (superadmin/admin/operateur) par des rôles
  DONNÉES, modifiables et extensibles. Introduit ``roles`` et ``role_permissions``,
  passe ``users.role`` en VARCHAR(50) référençant ``roles.name`` (FK ON UPDATE
  CASCADE) et **sème les 3 rôles système à iso-comportement de l'existant**.

Tables ou données concernées :
  - ``roles`` (NOUVELLE) : id, name (UNIQUE), description, is_system, created_at,
    updated_at ;
  - ``role_permissions`` (NOUVELLE) : id, role_id (FK CASCADE), permission,
    UNIQUE(role_id, permission) ;
  - ``users.role`` : Enum → VARCHAR(50) + FK vers ``roles.name``.

Seed (iso-comportement — cf. cartographie de la fiche mission §2) :
  - ``superadmin`` : is_system, AUCUNE ligne de permission (il est « toutes
    permissions » par code — invariant du résolveur, anti-verrouillage) ;
  - ``operateur`` : is_system, les 6 permissions de niveau « tout utilisateur
    connecté » (ex-``SCAN_ROLES``) ;
  - ``admin`` : is_system, les 6 de l'opérateur + les 13 permissions
    d'administration courante (ex-``ADMIN_ROLES`` ; SANS ``produits.importer`` —
    l'import de fichiers est superadmin-only depuis la mission import/export, D5).
  Ainsi aucun utilisateur existant ne change de droits au déploiement.

Impact fonctionnel :
  Aucun tant que les guards ne sont pas basculés (Lot R2) : le code lit toujours
  ``user.role`` comme une chaîne, et les 3 valeurs historiques restent valides.

Compatibilité avec l'existant :
  Les 3 rôles système sont semés AVANT la pose de la FK, donc tous les
  utilisateurs existants (role ∈ {superadmin, admin, operateur}) satisfont la
  contrainte. Charset identique (défaut de la base) entre ``users.role`` et
  ``roles.name``.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.
  Déploiement : rebuild de TOUTES les images avant ``migrate upgrade``.

Procédure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers, cf.
  tests/test_roles_migration.py) : tables créées, seed exact par rôle × permission,
  ``users.role`` en VARCHAR, ``alembic check`` sans dérive, downgrade réversible.

Procédure de retour arrière :
  ``downgrade`` retire la FK, repasse ``users.role`` en Enum (⚠️ un utilisateur à
  rôle custom serait rejeté/tronqué — perte assumée en retour arrière) puis
  supprime les 2 tables.

Risques restants :
  Le retour Enum en downgrade suppose l'absence de rôle custom en base ; en prod,
  supprimer/rétrograder les comptes custom avant un downgrade.

Revision ID: 0021_roles_permissions
Revises: 0020_qc_procedure_pdf_longblob
Create Date: 2026-07-16
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_roles_permissions"
down_revision: str | None = "0020_qc_procedure_pdf_longblob"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- Seed FROZEN (instantané de la cartographie actuelle — ne PAS importer depuis
# app.domain : une migration doit reproduire le même état, indépendamment de
# l'évolution future du code). Le test de non-régression vérifie ce seed.

# Permissions « tout utilisateur connecté » (ex-SCAN_ROLES) → opérateur + admin.
_OPERATEUR_PERMISSIONS: tuple[str, ...] = (
    "scan.utiliser",
    "produits.consulter",
    "qc.effectuer",
    "logistique.expedier",
    "mobile.acces",
    "legacy.consulter",
)

# Permissions d'administration courante (ex-ADMIN_ROLES) → admin uniquement,
# en plus de celles de l'opérateur.
# NB : ``produits.importer`` N'EST PAS accordée à admin — depuis la mission
# import/export (D5 + retrait de l'import production), TOUTES les surfaces
# d'import de fichiers (catalogue, Legacy) sont superadmin uniquement. La
# permission existe au registre pour pouvoir être déléguée plus tard via l'UI.
_ADMIN_ONLY_PERMISSIONS: tuple[str, ...] = (
    "produits.creer",
    "produits.modifier",
    "produits.corbeille",
    "produits.exporter",
    "series.generer",
    "series.exporter",
    "qc.administrer",
    "fabrication.valider",
    "logistique.administrer",
    "facturation.gerer",
    "referentiel.gerer",
    "reglages.modifier",
    "libelles.editer",
)

# Rôles système à semer : (nom, description, permissions accordées).
# superadmin : aucune permission listée (toutes par code).
_SYSTEM_ROLES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("superadmin", "Accès total, non modifiable et non supprimable.", ()),
    (
        "admin",
        "Administration courante (produits, séries, qualité, logistique, réglages).",
        _OPERATEUR_PERMISSIONS + _ADMIN_ONLY_PERMISSIONS,
    ),
    (
        "operateur",
        "Opérations d'atelier (scan, consultation, qualité, expédition).",
        _OPERATEUR_PERMISSIONS,
    ),
)


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("role_id", sa.Integer(), nullable=False),
        sa.Column("permission", sa.String(length=80), nullable=False),
        sa.ForeignKeyConstraint(["role_id"], ["roles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "role_id", "permission", name="uq_role_permissions_role_permission"
        ),
    )
    op.create_index(
        op.f("ix_role_permissions_role_id"),
        "role_permissions",
        ["role_id"],
        unique=False,
    )

    _seed_system_roles()

    # ``users.role`` : Enum → VARCHAR(50), puis FK vers ``roles.name``. Les rôles
    # système sont déjà semés → toutes les lignes existantes satisfont la FK.
    op.alter_column(
        "users",
        "role",
        existing_type=sa.Enum("superadmin", "admin", "operateur"),
        type_=sa.String(length=50),
        existing_nullable=False,
    )
    op.create_foreign_key(
        "fk_users_role_roles_name",
        "users",
        "roles",
        ["role"],
        ["name"],
        onupdate="CASCADE",
    )


def _seed_system_roles() -> None:
    """Insère les 3 rôles système et leurs permissions (idempotence non requise :
    la table vient d'être créée). Utilise une sous-requête pour rattacher chaque
    permission à l'id du rôle sans dépendre d'un identifiant auto-incrément deviné.
    """

    bind = op.get_bind()
    for name, description, permissions in _SYSTEM_ROLES:
        # ``created_at`` est rempli par le server_default (CURRENT_TIMESTAMP) : on
        # ne le passe donc pas en paramètre (un ``func.now()`` en bind serait
        # sérialisé comme la chaîne littérale 'now()' et rejeté par MariaDB).
        bind.execute(
            sa.text(
                "INSERT INTO roles (name, description, is_system) "
                "VALUES (:name, :description, 1)"
            ),
            {"name": name, "description": description},
        )
        for permission in permissions:
            bind.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission) "
                    "SELECT id, :permission FROM roles WHERE name = :name"
                ),
                {"permission": permission, "name": name},
            )


def downgrade() -> None:
    op.drop_constraint("fk_users_role_roles_name", "users", type_="foreignkey")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=50),
        type_=sa.Enum("superadmin", "admin", "operateur"),
        existing_nullable=False,
    )
    op.drop_index(op.f("ix_role_permissions_role_id"), table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_table("roles")
