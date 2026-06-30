"""Seed des données de référence (familles + sous-ensembles par défaut).

Jusqu'ici ces valeurs étaient insérées au démarrage par
``ensure_quality_control_schema()`` ET par ``database/schema_mysql_v32.sql``
(double source → doublons mojibake observés en base : « Tête T4 » coexistait
avec « TÃªte T4 » selon le charset de chargement du fichier .sql).

En faisant d'Alembic la source unique du schéma, le seed déterministe vit
désormais ici, en UTF-8 garanti par l'encodage du fichier Python. Idempotent :
``INSERT IGNORE`` sur les colonnes UNIQUE (``product_families.name`` /
``sous_ensemble_produit.nom``) — relancer la migration ne crée pas de doublon.

Revision ID: 0007_seed_reference_data
Revises: 0006_custom_field_category_scope
Create Date: 2026-06-28
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "0007_seed_reference_data"
down_revision: str | None = "0006_custom_field_category_scope"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FAMILIES = ["Muza", "Technopar 4", "Eve", "Article non cree"]
_SOUS_ENSEMBLES = [
    "Numéro de série non affecté",
    "Tête T4",
    "Rallonge T4",
    "Embase T4",
    "Tête Muza",
    "Caisson Muza",
    "Muza Touch",
    "Article non créer",
]


def upgrade() -> None:
    bind = op.get_bind()
    for name in _FAMILIES:
        bind.execute(
            text("INSERT IGNORE INTO product_families (name) VALUES (:name)"),
            {"name": name},
        )
    for nom in _SOUS_ENSEMBLES:
        bind.execute(
            text("INSERT IGNORE INTO sous_ensemble_produit (nom) VALUES (:nom)"),
            {"nom": nom},
        )
    # Rattachement des sous-ensembles à leur famille (idempotent : seulement
    # quand family_id est encore NULL), repris du boot DDL historique.
    bind.execute(
        text(
            """
            UPDATE sous_ensemble_produit c
            JOIN product_families f ON f.name = 'Muza'
            SET c.family_id = f.id
            WHERE c.family_id IS NULL AND c.nom LIKE '%Muza%'
            """
        )
    )
    bind.execute(
        text(
            """
            UPDATE sous_ensemble_produit c
            JOIN product_families f ON f.name = 'Technopar 4'
            SET c.family_id = f.id
            WHERE c.family_id IS NULL AND (c.nom LIKE '%T4%' OR c.nom LIKE '%Technopar%')
            """
        )
    )
    bind.execute(
        text(
            """
            UPDATE sous_ensemble_produit c
            JOIN product_families f ON f.name = 'Article non cree'
            SET c.family_id = f.id
            WHERE c.family_id IS NULL
              AND (c.nom LIKE 'Article non cr%' OR c.nom LIKE 'Sous-ensemble non cr%')
            """
        )
    )


def downgrade() -> None:
    # Seed de référence : pas de suppression automatique (les lignes peuvent
    # être référencées par des produits). Retrait manuel si réellement voulu.
    pass
