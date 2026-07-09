"""Facturation des produits (#4) : n° de commande + statut facturé sur le produit.

Objectif :
  Permettre de regrouper/filtrer les produits par NUMÉRO DE COMMANDE et de leur
  attribuer en masse l'état « Facturé » (vue Facturation dédiée). Le n° de
  commande était jusqu'ici uniquement porté par le Bon de livraison ; il est
  désormais recopié sur le produit à l'expédition (``ProductRepository.ship``).

Tables ou données concernées :
  ``Serial_Number`` (produits) — ajout de 3 colonnes :
    - ``order_number`` VARCHAR(150) NULL — numéro de commande (stampé à l'expédition) ;
    - ``facture`` BOOLEAN NOT NULL DEFAULT 0 — statut de facturation INDÉPENDANT
      du parcours physique (emplacement) ;
    - ``date_facturation`` VARCHAR(50) NULL — date où le produit a été marqué facturé.

Impact fonctionnel :
  Aucun tant qu'aucune expédition ni facturation n'a lieu (défauts NULL / 0).

Compatibilité avec l'existant :
  ``facture`` NOT NULL avec ``server_default`` 0 → ajout non bloquant ; les lignes
  existantes prennent « non facturé ». ``order_number`` / ``date_facturation``
  NULL sur les lignes antérieures (rempli au fil de l'eau).

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de retour arrière :
  ``downgrade`` supprime les 3 colonnes (réversible).

Revision ID: 0013_product_invoicing
Revises: 0012_clients_registry
Create Date: 2026-07-09
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_product_invoicing"
down_revision: str | None = "0012_clients_registry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("Serial_Number", sa.Column("order_number", sa.String(length=150), nullable=True))
    op.add_column(
        "Serial_Number",
        sa.Column("facture", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "Serial_Number", sa.Column("date_facturation", sa.String(length=50), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("Serial_Number", "date_facturation")
    op.drop_column("Serial_Number", "facture")
    op.drop_column("Serial_Number", "order_number")
