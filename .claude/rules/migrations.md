---
paths:
  - "**/alembic/**"
---
# Migrations — Alembic, source de vérité du schéma

- Quatre arbres indépendants, chacun son runner : `alembic/versions/` (principale, `scripts/db_migrate.py`), `alembic/mirror/` (miroir, SQL seul), `alembic/portal/` (portail), `alembic/legacy/` (Legacy). Ne jamais mélanger.
- Fichier `NNNN_slug.py` avec `revision = "NNNN_slug"` et `down_revision` = l'identifiant complet de la précédente.
- **Additif uniquement** : ajouter tables, colonnes nullables, index. Jamais de changement de type ni de suppression de colonne existante — un changement de type désynchronise la base archive (triggers) et a déjà bloqué les écritures en production.
- `downgrade()` supprime seulement ce que la migration a créé.
- Les migrations ne tournent jamais au démarrage de l'app : elles sont une étape de déploiement (`docs/deployment.md`). `tests/test_alembic_no_drift.py` vérifie que modèles et migrations concordent.

Anchor: alembic/versions/0026_commercial_references.py
