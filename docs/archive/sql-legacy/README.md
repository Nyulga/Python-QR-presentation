# SQL legacy — NE JAMAIS EXÉCUTER

Scripts SQL **historiques** (schéma v3.2 + upgrades manuels v1.x → v2.6) qui
décrivaient l'ancienne évolution du schéma, **avant** qu'Alembic devienne la
source de vérité unique.

> ⚠️ **Ne jamais les exécuter** sur une base de production ou de développement.

Le schéma est désormais posé **exclusivement par Alembic** (`alembic/versions/`,
baseline `0001_initial_production_schema`) via le service `migrate`
(cf. `docs/DEPLOY_MIGRATIONS.md` et `docs/PRODUCTION_FRESH_INSTALL.md`). Rejouer
l'un de ces scripts entrerait en conflit avec l'état géré par Alembic.

Conservés uniquement pour **référence historique** (comprendre une décision de
schéma passée). Voir aussi `docs/archive/alembic-legacy/` (ancienne chaîne Alembic
`baseline_v32 → 0007`, elle aussi archivée).

## Toujours actifs (NON archivés, dans `database/`)

- `backfill_statuts_v2_23_0.sql` — backfill des libellés de statut (déploiement
  v2.23.0, référencé par `app/domain/constants.py`) ;
- `provisioning/01_create_accounts.sql.example` — création des comptes SQL de
  production (moindre privilège).
