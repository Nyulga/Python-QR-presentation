"""Module SAV / RMA : 5 tables ``rma_*`` + seed des permissions ``rma.*``.

Objectif :
  Poser le SOCLE de stockage de la mission SAV (lot S1) : le dossier SAV
  (``rma_cases``), les produits qu'il prend en charge (``rma_items``), son
  journal append-only (``rma_events``), ses commentaires (``rma_comments``) et
  ses pieces jointes (``rma_attachments``) — plus l'attribution par defaut des
  15 permissions ``rma.*`` aux roles systeme. Socle DORMANT : aucune route,
  aucune API, aucun cas d'usage ne s'en sert encore (lots S2 et suivants).

Tables ou donnees concernees :
  - ``rma_cases`` (NOUVELLE) : numero ``RMA-AAAA-XXXXXX`` UNIQUE, client (FK
    ``clients`` ON DELETE RESTRICT) + nom en snapshot, statut / priorite /
    origine / resolution (valeurs techniques ANGLAISES, cf.
    ``app/domain/rma/constants.py``), affectation, dates du cycle de vie, jeton
    public opaque UNIQUE, lien optionnel vers la demande ``demandes_sav``
    d'origine, tracabilite de creation. Index : ``status``, ``client_id``,
    ``assignee_user_id``, ``opened_at`` (les 4 axes de la future liste filtrable).
  - ``rma_items`` (NOUVELLE) : un produit par ligne (FK ``Serial_Number`` SET
    NULL + serie normalisee recopiee), defaut declare, diagnostic, intervention,
    etat esthetique, accessoires, dates, technicien, statut produit anterieur
    (restauration a la cloture). UNIQUE ``(rma_case_id, serial_normalized)`` :
    pas deux fois la meme serie dans un dossier. Index sur ``serial_normalized``.
  - ``rma_events`` (NOUVELLE) : journal APPEND-ONLY (aucune mise a jour, aucune
    suppression), diffs JSON en TEXT, auteur denormalise.
  - ``rma_comments`` (NOUVELLE) : visibilite ``internal``/``customer``,
    suppression LOGIQUE (``deleted_at``, decision PO D7).
  - ``rma_attachments`` (NOUVELLE) : contenu binaire en base, **LONGBLOB**
    explicite cote MariaDB (piege connu : ``LargeBinary`` seul = BLOB 64 Ko,
    corrige jadis par la migration 0020 sur le PDF de procedure QC), suppression
    LOGIQUE elle aussi.
  - ``role_permissions`` (EXISTANTE — donnees uniquement, aucune modification de
    schema) : attribution des permissions ``rma.*`` aux roles ``admin`` et
    ``operateur``.

Aucune table existante n'est MODIFIEE : toutes les FK partent des nouvelles
tables. ``demandes_sav``, ``Serial_Number``, ``clients``, ``bundles``, ``users``
sont intouchees, tout comme les chaines Alembic portal / mirror / legacy.

Seed FIGE des permissions (copie litterale, jamais importee depuis
``app.domain`` : une migration doit reproduire le meme etat quelle que soit
l'evolution future du code — meme regle qu'en 0021) :
  - ``operateur`` : ``rma.view``, ``rma.receive``, ``rma.diagnose``,
    ``rma.add_comments`` (l'atelier consulte, receptionne, diagnostique,
    commente) ;
  - ``admin`` : les 14 permissions du domaine SAUF ``rma.reopen`` — rouvrir un
    dossier cloture defait une cloture signee, decision reservee au superadmin
    (qui detient tout par code) et delegable depuis l'UI des roles ;
  - ``superadmin`` : AUCUNE ligne (invariant : toutes permissions par code).
Les INSERT sont IDEMPOTENTS (``NOT EXISTS``) : rejouer la migration sur une base
ou l'administrateur aurait deja accorde ces droits ne cree pas de doublon.

Impact fonctionnel :
  AUCUN comportement visible. Les 5 tables sont vides et inexploitees ; les
  permissions ``rma.*`` ne gardent encore aucune surface (les guards arrivent en
  S2/S3). L'UI d'administration des roles affichera simplement un nouveau bloc
  « SAV / RMA » (rendu automatique du registre, aucun code UI a toucher).

Compatibilite avec l'existant :
  Le statut produit ``"SAV"`` et le flux mobile ``mobile_batch`` sont INTOUCHES
  (decision PO D4 : on reutilise le statut existant, aucun nouveau statut
  produit). Le formulaire public ``/sav`` et la table ``demandes_sav`` sont
  CONSERVES (decision PO D2) ; ``rma_cases.demande_sav_id`` est pose des
  maintenant pour eviter une seconde migration quand la conversion demande →
  dossier arrivera en S2.

Sauvegarde necessaire :
  Oui (toute migration de schema) — dumps quotidiens apsys-backup + archive.
  Deploiement : rebuild de TOUTES les images Docker AVANT ``migrate upgrade``.

Procedure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers,
  tests/test_rma_migration.py) : 5 tables + index + FK + contrainte d'unicite
  creees, seed exact par role, ``alembic check`` sans derive, cycle complet
  upgrade → downgrade → upgrade.

Procedure de retour arriere :
  ``downgrade`` supprime les lignes ``role_permissions`` du domaine ``rma.*``
  puis les 5 tables (dans l'ordre inverse des dependances). ⚠️ PERTE DE DONNEES
  ASSUMEE : les dossiers SAV eventuellement saisis disparaissent — c'est le prix
  d'un retour arriere sur un module de stockage, et la raison pour laquelle la
  sauvegarde prealable n'est pas optionnelle. Si un role PERSONNALISE s'etait vu
  accorder des permissions ``rma.*`` via l'UI, ces lignes sont elles aussi
  retirees (les permissions n'existent plus apres downgrade).

Risques restants :
  Aucun connu. La numerotation ``RMA-AAAA-XXXXXX`` ne seme AUCUN compteur ici :
  les lignes ``document_counters`` annualisees (``rma_2026``, ``rma_2027``...)
  sont creees a froid a la premiere reservation de chaque annee — une annee
  future n'existe pas au moment du deploiement, il n'y a donc rien a semer.

Revision ID: 0024_rma_module
Revises: 0023_idempotency_keys
Create Date: 2026-07-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import mysql

from alembic import op

revision: str = "0024_rma_module"
down_revision: str | None = "0023_idempotency_keys"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- Seed FROZEN des permissions du domaine SAV / RMA -----------------------
# Copie litterale des cles du registre ``app/domain/permissions.py`` au moment
# de cette migration. NE PAS importer depuis ``app.domain`` : une migration doit
# reproduire un etat FIGE, pas suivre le code. La coherence entre les deux est
# verrouillee par un test.

_OPERATEUR_RMA_PERMISSIONS: tuple[str, ...] = (
    "rma.view",
    "rma.receive",
    "rma.diagnose",
    "rma.add_comments",
)

# Accordees a admin EN PLUS de celles de l'operateur (soit tout le domaine sauf
# ``rma.reopen``).
_ADMIN_ONLY_RMA_PERMISSIONS: tuple[str, ...] = (
    "rma.create",
    "rma.edit",
    "rma.assign",
    "rma.transition",
    "rma.close",
    "rma.cancel",
    "rma.view_internal_comments",
    "rma.manage_attachments",
    "rma.print_label",
    "rma.export",
)

# Le domaine COMPLET (15 cles) : sert au nettoyage du downgrade. ``rma.reopen``
# n'est accordee a personne par defaut mais existe bel et bien au registre.
_ALL_RMA_PERMISSIONS: tuple[str, ...] = (
    *_OPERATEUR_RMA_PERMISSIONS,
    *_ADMIN_ONLY_RMA_PERMISSIONS,
    "rma.reopen",
)

# role systeme → permissions a semer.
_SEED_BY_ROLE: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("operateur", _OPERATEUR_RMA_PERMISSIONS),
    ("admin", _OPERATEUR_RMA_PERMISSIONS + _ADMIN_ONLY_RMA_PERMISSIONS),
)


def upgrade() -> None:
    op.create_table(
        "rma_cases",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rma_number", sa.String(length=20), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("client_name", sa.String(length=150), nullable=False),
        sa.Column("contact", sa.String(length=200), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("priority", sa.String(length=10), nullable=False),
        sa.Column("origin", sa.String(length=20), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("assignee_user_id", sa.Integer(), nullable=True),
        sa.Column("assignee_username", sa.String(length=100), nullable=True),
        sa.Column("opened_at", sa.DateTime(), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
        sa.Column("resolution", sa.String(length=30), nullable=True),
        sa.Column("public_token", sa.String(length=32), nullable=True),
        sa.Column("demande_sav_id", sa.Integer(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=True),
        sa.Column("created_by_username", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["assignee_user_id"], ["users.id"], ondelete="SET NULL"),
        # RESTRICT : un client avec un historique SAV ne se supprime pas.
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["demande_sav_id"], ["demandes_sav.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("public_token"),
        sa.UniqueConstraint("rma_number"),
    )
    op.create_index(
        op.f("ix_rma_cases_assignee_user_id"), "rma_cases", ["assignee_user_id"], unique=False
    )
    op.create_index(op.f("ix_rma_cases_client_id"), "rma_cases", ["client_id"], unique=False)
    op.create_index(op.f("ix_rma_cases_opened_at"), "rma_cases", ["opened_at"], unique=False)
    op.create_index(op.f("ix_rma_cases_status"), "rma_cases", ["status"], unique=False)

    op.create_table(
        "rma_comments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rma_case_id", sa.Integer(), nullable=False),
        sa.Column("author_user_id", sa.Integer(), nullable=True),
        sa.Column("author_username", sa.String(length=100), nullable=True),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("visibility", sa.String(length=10), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["author_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["rma_case_id"], ["rma_cases.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_rma_comments_rma_case_id"), "rma_comments", ["rma_case_id"], unique=False
    )

    op.create_table(
        "rma_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rma_case_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=True),
        sa.Column("serial_normalized", sa.String(length=100), nullable=True),
        sa.Column("bundle_id", sa.Integer(), nullable=True),
        sa.Column("declared_fault", sa.Text(), nullable=True),
        sa.Column("diagnosis", sa.Text(), nullable=True),
        sa.Column("action_taken", sa.Text(), nullable=True),
        sa.Column("result", sa.String(length=200), nullable=True),
        sa.Column("cosmetic_state", sa.String(length=200), nullable=True),
        sa.Column("accessories", sa.Text(), nullable=True),
        sa.Column("received_at", sa.DateTime(), nullable=True),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.Column("technician_user_id", sa.Integer(), nullable=True),
        sa.Column("technician_username", sa.String(length=100), nullable=True),
        sa.Column("previous_product_status", sa.String(length=100), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["bundle_id"], ["bundles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["Serial_Number.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["rma_case_id"], ["rma_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["technician_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        # Doublon de serie refuse DANS un dossier. MariaDB autorise plusieurs
        # NULL dans un UNIQUE composite : les produits sans serie coexistent.
        sa.UniqueConstraint("rma_case_id", "serial_normalized", name="uq_rma_items_case_serial"),
    )
    op.create_index(op.f("ix_rma_items_rma_case_id"), "rma_items", ["rma_case_id"], unique=False)
    op.create_index(
        op.f("ix_rma_items_serial_normalized"), "rma_items", ["serial_normalized"], unique=False
    )

    op.create_table(
        "rma_attachments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rma_case_id", sa.Integer(), nullable=False),
        sa.Column("rma_item_id", sa.Integer(), nullable=True),
        # LONGBLOB explicite : BLOB (64 Ko) serait trop petit pour une photo.
        sa.Column(
            "content",
            sa.LargeBinary().with_variant(mysql.LONGBLOB(), "mysql"),
            nullable=False,
        ),
        sa.Column("content_type", sa.String(length=100), nullable=True),
        sa.Column("filename", sa.String(length=200), nullable=True),
        sa.Column("size_bytes", sa.Integer(), nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("visibility", sa.String(length=10), nullable=False),
        sa.Column("uploaded_by_user_id", sa.Integer(), nullable=True),
        sa.Column("uploaded_by_username", sa.String(length=100), nullable=True),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["rma_case_id"], ["rma_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["rma_item_id"], ["rma_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["uploaded_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_rma_attachments_rma_case_id"), "rma_attachments", ["rma_case_id"], unique=False
    )

    op.create_table(
        "rma_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("rma_case_id", sa.Integer(), nullable=False),
        sa.Column("rma_item_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=50), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("username", sa.String(length=100), nullable=True),
        sa.Column("role", sa.String(length=50), nullable=True),
        sa.Column("description", sa.String(length=500), nullable=True),
        sa.Column("old_values", sa.Text(), nullable=True),
        sa.Column("new_values", sa.Text(), nullable=True),
        sa.Column("event_metadata", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["rma_case_id"], ["rma_cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["rma_item_id"], ["rma_items.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_rma_events_rma_case_id"), "rma_events", ["rma_case_id"], unique=False)

    _seed_rma_permissions()


def _seed_rma_permissions() -> None:
    """Accorde les permissions ``rma.*`` aux roles systeme, sans doublon.

    Contrairement au seed de la migration 0021 (qui creait les tables), les
    roles existent deja ici et un administrateur a pu, en theorie, creer
    manuellement une ligne homonyme : les INSERT sont donc gardes par un
    ``NOT EXISTS``. Un role systeme absent (base exotique) n'insere simplement
    rien — la sous-requete ne ramene aucune ligne, sans erreur.
    """

    bind = op.get_bind()
    for role_name, permissions in _SEED_BY_ROLE:
        for permission in permissions:
            bind.execute(
                sa.text(
                    """
                    INSERT INTO role_permissions (role_id, permission)
                    SELECT r.id, :permission
                    FROM roles r
                    WHERE r.name = :name
                      AND NOT EXISTS (
                          SELECT 1 FROM role_permissions rp
                          WHERE rp.role_id = r.id AND rp.permission = :permission
                      )
                    """
                ),
                {"permission": permission, "name": role_name},
            )


def downgrade() -> None:
    # 1) Les permissions d'abord : le domaine ``rma.*`` disparaissant du
    #    registre, aucune ligne ne doit y survivre — y compris celles accordees
    #    a un role PERSONNALISE depuis l'UI d'administration.
    op.get_bind().execute(
        sa.text("DELETE FROM role_permissions WHERE permission IN :permissions").bindparams(
            sa.bindparam("permissions", value=list(_ALL_RMA_PERMISSIONS), expanding=True)
        )
    )

    # 2) Puis les tables, dans l'ordre inverse des dependances (les tables qui
    #    referencent ``rma_items`` avant ``rma_items`` lui-meme, etc.).
    #
    #    ⚠️ PAS de ``drop_index`` explicite avant les ``drop_table`` (ce que
    #    produit pourtant l'autogenerate d'Alembic) : sur MariaDB, un index qui
    #    porte une cle etrangere ne peut PAS etre supprime tant que la
    #    contrainte existe — « Cannot drop index ... : needed in a foreign key
    #    constraint » (erreur 1553), constatee au test du cycle complet. Or ici
    #    presque tous ces index sont exactement ceux des colonnes ``rma_case_id``
    #    / ``rma_item_id``. ``DROP TABLE`` emporte de toute facon ses index et
    #    ses contraintes : le downgrade est donc plus simple ET correct.
    op.drop_table("rma_events")
    op.drop_table("rma_attachments")
    op.drop_table("rma_items")
    op.drop_table("rma_comments")
    op.drop_table("rma_cases")
