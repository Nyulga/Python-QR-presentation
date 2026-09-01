"""Politique de publication par référence : table + reprise depuis la config globale.

Objectif :
  Poser le SOCLE de la mission « gouvernance des données publiques par
  référence » (lot P1) : chaque référence du catalogue porte désormais SA
  liste explicite de champs publiés, par surface (``product_sheet`` = fiche
  publique/QR, ``bundle``). Une ligne = un champ publié ; l'ABSENCE de ligne =
  champ interne (un champ futur ne devient jamais public automatiquement).
  Socle DORMANT : aucun consommateur ne lit cette table dans ce lot — la
  synchronisation miroir, la plaque et les bundles continuent de lire la
  configuration globale ``public_product_sheet_settings`` exactement comme
  avant (bascule aux lots P2/P3). Zéro changement visible côté clients.

Tables ou données concernées :
  - ``reference_publication_fields`` (NOUVELLE) : id, reference_id (FK
    ``product_references`` ON DELETE CASCADE, indexée), surface (30),
    field_key (120), created_at ; UNIQUE (reference_id, surface, field_key).
  - REPRISE DE DONNÉES dans la même révision (§16 du spec) : pour CHAQUE ligne
    de ``product_references`` (actives ET archivées), la politique ÉQUIVALENTE
    à la publication effective actuelle est générée depuis la config globale :
      * surface ``product_sheet`` : les clés de ``fields`` filtrées comme la
        sync le fait réellement (liste blanche produit, clés ``sensitive``
        exclues, ``serial`` toujours forcé — copie FIGÉE de
        ``MirrorSyncService.clean_public_fields``) ; + ``reference_code`` et
        ``reference_designation`` si ``publish_reference`` ; + ``sav_contact``
        si ``publish_sav_contact`` ; + ``custom:<id>`` pour chaque champ
        personnalisé sélectionné ENCORE existant et actif (copie figée de
        ``clean_custom_field_ids``) ; + ``nameplate_specs`` si le gabarit de
        plaque signalétique est activé (clé ``nameplate_template``, champ
        ``enabled`` — avec le repli legacy ``nameplate_identity`` de
        ``NameplateRepository.template``).
      * surface ``bundle`` : les clés de ``bundle_fields`` filtrées de même
        (copie figée de ``clean_public_fields`` côté bundle, ``product_serial``
        toujours forcé).
  - ⚠️ DUPLICATION VOLONTAIRE ET FIGÉE : la lecture de ``app_settings`` ici
    réplique les DÉFAUTS de ``public_product_sheet_settings()`` (clé absente,
    JSON partiel ou illisible, install neuve → ``fields`` par défaut,
    ``publish_*`` = True, ``custom_field_ids`` = [], ``bundle_fields`` = les
    7 clés par défaut) ainsi que le filtrage effectif de la sync. Une migration
    doit reproduire un état FIGÉ, jamais suivre le code vivant — même règle que
    le seed de 0024. La cohérence avec le code vivant est verrouillée par
    ``tests/test_reference_publication_p1.py`` (comparaison des copies figées
    aux listes canoniques) et ``tests/test_reference_publication_migration.py``.

Impact fonctionnel :
  AUCUN comportement visible : la table est écrite mais n'est lue par personne.
  Après upgrade, TOUTE référence existante a sa politique explicite en base
  (invariant du lot : aucune référence sans politique) ; les références créées
  ensuite reçoivent la leur via ``ReferencePublicationRepository`` (défauts
  centralisés, branchés sur ``ReferenceRepository.add``).

Compatibilité avec l'existant :
  Additive (nouvelle table + données dérivées). Les autres chaînes Alembic
  (mirror / portal / legacy) sont intouchées ; le schéma miroir ne bouge pas.

Sauvegarde nécessaire :
  Oui (toute migration de schéma) — dumps quotidiens apsys-backup + archive.

Procédure de test :
  ``migrate upgrade`` sur MariaDB 11.4 (testcontainers,
  tests/test_reference_publication_migration.py) : reprise conforme (config par
  défaut, config personnalisée, ``publish_reference`` décoché, champs
  personnalisés actifs/inactifs, plaque activée/désactivée), cycle complet
  upgrade → downgrade → upgrade, ``alembic check`` sans dérive.

Procédure de retour arrière :
  ``downgrade`` supprime la table (index et contraintes emportés par le DROP,
  cf. leçon MariaDB de 0024). Perte assumée : les politiques éditées à la main
  disparaissent — acceptable tant qu'aucun consommateur ne les lit (ce lot) ;
  après P2/P3 un downgrade devra s'accompagner du retour du code lecteur.

Risques restants :
  Une config globale contenant des clés inconnues ou ``sensitive`` (impossible
  via l'UI, possible par écriture SQL directe) est NETTOYÉE à la reprise — la
  politique générée est la publication EFFECTIVE d'aujourd'hui, pas la config
  brute. C'est le comportement voulu (la deny-list serveur est infranchissable).

Revision ID: 0025_reference_publication
Revises: 0024_rma_module
Create Date: 2026-09-01
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "0025_reference_publication"
down_revision: str | None = "0024_rma_module"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# --- Copies FIGÉES de la configuration effective au moment de cette migration -
# NE PAS importer depuis ``app.domain`` : une migration reproduit un état figé
# (même règle que le seed de permissions de 0024). Cohérence avec le code vivant
# verrouillée par tests/test_reference_publication_p1.py.

# Défauts de ``public_product_sheet_settings()`` (app_setting_public_sheet.py).
_DEFAULT_FIELDS: tuple[str, ...] = ("serial", "product_family", "sous_ensemble", "statut")
_DEFAULT_BUNDLE_FIELDS: tuple[str, ...] = (
    "product_serial",
    "product_family",
    "sous_ensemble",
    "ordre_fabrication",
    "statut",
    "emplacement",
    "date_fab",
)

# Listes blanches serveur SANS les clés ``sensitive`` (aujourd'hui
# ``commentaire`` sur les deux surfaces) — copie figée de
# ``MirrorSyncService.PUBLIC_FIELDS`` / ``PUBLIC_BUNDLE_FIELDS``.
_SHEET_ALLOWED: tuple[str, ...] = (
    "serial",
    "product_family",
    "sous_ensemble",
    "statut",
    "client",
    "date_fab",
    "created_at",
    "updated_at",
    "quality_resultat",
    "quality_progress",
    "quality_updated_at",
)
_BUNDLE_ALLOWED: tuple[str, ...] = (
    "product_serial",
    "product_family",
    "sous_ensemble",
    "ordre_fabrication",
    "statut",
    "emplacement",
    "client",
    "date_fab",
    "quality_resultat",
    "quality_progress",
    "quality_updated_at",
)


def _load_json_setting(bind, key: str) -> dict[str, Any]:
    """Valeur JSON d'une clé ``app_settings`` — {} si absente/illisible/non-dict."""
    value = bind.execute(
        sa.text("SELECT setting_value FROM app_settings WHERE setting_key = :key"),
        {"key": key},
    ).scalar()
    if not value:
        return {}
    try:
        parsed = json.loads(value)
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _clean_selected(raw: Any, allowed: tuple[str, ...], forced: str, default: tuple[str, ...]) -> list[str]:
    """Filtrage effectif de la sync (copie figée de ``clean_public_fields``).

    ``raw`` non-liste (clé absente ou JSON invalide) → défaut. Puis : liste
    blanche ``allowed`` (les ``sensitive`` n'y figurent pas), dédoublonnage en
    conservant l'ordre, ``forced`` (serial / product_serial) toujours en tête.
    """
    values = raw if isinstance(raw, list) else list(default)
    clean: list[str] = []
    for value in values:
        field = str(value or "").strip()
        if field in allowed and field not in clean:
            clean.append(field)
    if forced not in clean:
        clean.insert(0, forced)
    return clean


def _selected_custom_ids(bind, raw: Any) -> list[int]:
    """Ids de champs personnalisés sélectionnés, ENCORE existants et actifs.

    Copie figée de ``MirrorSyncService.clean_custom_field_ids`` : ordre de la
    config conservé, doublons/ids invalides/inactifs écartés.
    """
    if not isinstance(raw, list):
        return []
    active = {
        int(row[0])
        for row in bind.execute(
            sa.text("SELECT id FROM product_custom_fields WHERE is_active = 1")
        )
    }
    clean: list[int] = []
    for value in raw:
        try:
            field_id = int(str(value or "0").strip() or "0")
        except (ValueError, TypeError):
            field_id = 0
        if field_id in active and field_id not in clean:
            clean.append(field_id)
    return clean


def _nameplate_enabled(bind) -> bool:
    """Le gabarit de plaque signalétique est-il activé ?

    Copie figée de la lecture de ``NameplateRepository.template`` : le gabarit
    ``nameplate_template`` porte ``enabled`` ; s'il est ABSENT (ou vide), repli
    sur l'ancien format ``nameplate_identity`` ; sinon False (défaut).
    """
    template = _load_json_setting(bind, "nameplate_template")
    if template:
        return bool(template.get("enabled", False))
    legacy = _load_json_setting(bind, "nameplate_identity")
    return bool(legacy.get("enabled", False))


def upgrade() -> None:
    op.create_table(
        "reference_publication_fields",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reference_id", sa.Integer(), nullable=False),
        sa.Column("surface", sa.String(length=30), nullable=False),
        sa.Column("field_key", sa.String(length=120), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["reference_id"], ["product_references.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "reference_id", "surface", "field_key", name="uq_reference_publication_fields_key"
        ),
    )
    op.create_index(
        op.f("ix_reference_publication_fields_reference_id"),
        "reference_publication_fields",
        ["reference_id"],
        unique=False,
    )

    # --- Reprise de données (§16) : la publication EFFECTIVE d'aujourd'hui ----
    bind = op.get_bind()
    config = _load_json_setting(bind, "public_product_sheet_settings")

    sheet_keys = _clean_selected(
        config.get("fields"), _SHEET_ALLOWED, "serial", _DEFAULT_FIELDS
    )
    # Réglages cochables (mission Sync SQL gouvernance) : clé absente = True —
    # même défaut que ``public_product_sheet_settings()`` (R1/R2).
    if bool(config.get("publish_reference", True)):
        sheet_keys += ["reference_code", "reference_designation"]
    if bool(config.get("publish_sav_contact", True)):
        sheet_keys.append("sav_contact")
    sheet_keys += [
        f"custom:{field_id}"
        for field_id in _selected_custom_ids(bind, config.get("custom_field_ids"))
    ]
    if _nameplate_enabled(bind):
        sheet_keys.append("nameplate_specs")

    bundle_keys = _clean_selected(
        config.get("bundle_fields"), _BUNDLE_ALLOWED, "product_serial", _DEFAULT_BUNDLE_FIELDS
    )

    reference_ids = [
        int(row[0])
        for row in bind.execute(sa.text("SELECT id FROM product_references ORDER BY id"))
    ]
    rows = [
        {"rid": reference_id, "surface": surface, "key": key}
        for reference_id in reference_ids
        for surface, keys in (("product_sheet", sheet_keys), ("bundle", bundle_keys))
        for key in keys
    ]
    if rows:
        bind.execute(
            sa.text(
                """
                INSERT INTO reference_publication_fields (reference_id, surface, field_key)
                VALUES (:rid, :surface, :key)
                """
            ),
            rows,
        )


def downgrade() -> None:
    # DROP TABLE emporte index, contrainte d'unicité et FK (leçon MariaDB de
    # 0024 : ne pas dropper à la main un index porté par une FK).
    op.drop_table("reference_publication_fields")
