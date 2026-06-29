# AUDIT DE CORRECTION ALEMBIC — Phase 1

**Date :** 2026-06-28
**Branche :** `audit-lot5-refactor`
**Version en cours :** 2.23.0 (non commité, non déployé)
**Mission :** « Finaliser Alembic et préparer APSYS QR pour une production neuve »
**Phase couverte :** Phase 1 (audit + retrait auto-migration au boot + services `migrate`/`mirror-migrate`)

> ⚠️ **Mode d'exécution retenu (validé) : « adapter selon le code réel ».**
> La mission est traitée comme intention directrice. Là où elle diverge du code
> réel, l'audit le signale explicitement (section 9) et le code fait foi.

---

## 1. Fichiers réellement modifiés dans le chantier en cours

### Chantier initial (v2.23.0, avant correction)
| Fichier | Nature |
|---|---|
| `pyproject.toml` | `alembic` → dépendance runtime ; version 2.23.0 |
| `app/core/config.py` | défauts de config fermés (sécurité) |
| `app/core/database.py` | docstring de dépréciation sur `ensure_quality_control_schema()` |
| `app/__init__.py`, `CHANGELOG.md` | version 2.23.0 |
| `docker-compose.yml` | retrait du mount `schema_mysql_v32.sql` |
| `alembic/versions/0007_seed_reference_data.py` *(nouveau)* | seed UTF-8 |
| `.env.production` *(nouveau, gitignored)* | modèle config prod |
| `deploy-v2.22.1-nas.sh` *(gitignored)* | retrait ALTER manuel |

### Correction Phase 1 (cette passe)
| Fichier | Nature |
|---|---|
| `Dockerfile` | **retrait de l'`ENTRYPOINT`** d'auto-migration ; garde `alembic`/`alembic.ini`/`scripts` pour le service `migrate` |
| `docker-entrypoint.sh` | **supprimé** (l'app ne migre plus au boot) |
| `docker-compose.yml` | **ajout des services `migrate` et `mirror-migrate`** (profile `tools`, jamais auto-démarrés) |
| `docs/DEPLOY_MIGRATIONS.md` | réécrit : migrations explicites via service dédié (et non plus entrypoint) |
| `CHANGELOG.md` | entrée 2.23.0 corrigée (migrations explicites) |
| `docs/audit/ALEMBIC_CORRECTION_AUDIT.md` *(ce fichier)* | audit |
| `docs/ai/PROJECT_MEMORY.md` | mise à jour |

---

## 2. Modifications CONSERVÉES (confirmées dans les fichiers réels)

- ✅ `alembic` en dépendance **runtime** (`pyproject.toml`).
- ✅ Mount `database/schema_mysql_v32.sql` **retiré** du `docker-compose.yml`.
- ✅ ALTER `category_id` manuel **retiré** du script de déploiement.
- ✅ Seed UTF-8 sans doublon mojibake (logique reprise ; voir §9.3 pour son futur déplacement hors migration).
- ✅ Défauts de config **fermés** (`require_authentication=True`, `public_qr_enabled=False`, `public_sav_enabled=False`).
- ✅ Version `2.23.0`.

## 3. Modifications ANNULÉES ou REMPLACÉES

| Élément du chantier initial | Statut | Remplacé par |
|---|---|---|
| `docker-entrypoint.sh` → `alembic upgrade head` au boot | **annulé** | Service `migrate` explicite |
| `ENTRYPOINT` sur l'étage intranet du Dockerfile | **annulé** | CMD uvicorn seul |
| Doc « migrations auto via entrypoint » | **remplacé** | Doc « migrations explicites » |

---

## 4. Migrations Alembic actives

### Base principale — `alembic/versions/` (script_location `alembic/`)
| Révision | Rôle |
|---|---|
| `baseline_v32` | ancre historique (no-op) |
| `0002_current_schema` | `Base.metadata.create_all` (⚠️ à remplacer par baseline explicite — Phase 2) |
| `0003_add_emplacement_index` | index `Serial_Number.emplacement` |
| `0004_quality_control_history` | table `controles_qualite_historique` |
| `0005_drop_cms_tables` | suppression tables CMS |
| `0006_custom_field_category_scope` | colonne `product_custom_fields.category_id` |
| `0007_seed_reference_data` | seed familles/sous-ensembles (UTF-8) |

`head` actuel validé en base : **`0007_seed_reference_data`**.

### Base miroir — `alembic/mirror/versions/` (runner `scripts/mirror_migrate.py`)
| Révision | Rôle |
|---|---|
| `0001_mirror_baseline` | tables publiques miroir |

> **Important (écart mission)** : l'infra de migration miroir **existe déjà**
> (`alembic/mirror/` + `scripts/mirror_migrate.py`). La mission demandait de créer
> `mirror_alembic/` + `mirror_alembic.ini` + `scripts/mirror_migrate.py` : ce
> serait une **duplication**. On réutilise l'existant.

---

## 5. Anciens fichiers SQL / migrations à ne plus exécuter

| Élément | Décision |
|---|---|
| `database/schema_mysql_v32.sql` | **plus monté** dans MariaDB. Conservé à titre documentaire. Ne doit jamais être réinjecté dans la prod neuve. |
| ALTER manuels des scripts `deploy-*-nas.sh` | **supprimés**. Couverts par les révisions Alembic. |
| Chaîne `0001→0007` actuelle | reste active **pour l'instant** ; sera remplacée par une baseline explicite propre en Phase 2 (base vierge → réécriture autorisée). Voir §8. |

---

## 6. Endroits où le projet exécute du DDL / seed AUTOMATIQUEMENT (inventaire runtime)

| Emplacement | Type | Déclenchement | Statut |
|---|---|---|---|
| `app/core/database.py` → `ensure_quality_control_schema()` | `CREATE TABLE`, `ALTER`, `RENAME`, `ADD INDEX`, `INSERT IGNORE`, `UPDATE` | **Boot applicatif** (`app/main.py:56`, lifespan) | ⛔ **ENCORE ACTIF** — à neutraliser Phase 2 |
| `app/domain/mirror_sync.py` + `app/domain/public_assets.py` | `CREATE TABLE IF NOT EXISTS`, `ADD COLUMN` (miroir) | Pendant la synchro miroir (runtime) | ⛔ encore actif — à retirer après validation `mirror-migrate` |
| Mount `docker-entrypoint-initdb.d` (schema_mysql_v32.sql) | DDL init | Création volume MariaDB | ✅ **retiré** |
| `docker-entrypoint.sh` → `alembic upgrade head` | migration | Boot conteneur | ✅ **retiré** (Phase 1) |

> **Conclusion §6 :** Alembic **ne peut pas encore** être déclaré source unique :
> `ensure_quality_control_schema()` et le DDL inline miroir font toujours du DDL
> au runtime. C'est le cœur de la Phase 2.

---

## 7. Risques de compatibilité encore présents

1. **Boot DDL toujours actif** : tant que `ensure_quality_control_schema()` tourne au boot, une base partiellement migrée serait « réparée » silencieusement par l'app → masque les erreurs de migration. (Phase 2 : validateur read-only.)
2. **`0002_current_schema` via `create_all`** : ne produit pas d'index/contraintes nommés stables, et ne reflète pas un DDL explicite auditable. (Phase 2 : baseline explicite.)
3. **DDL inline miroir** : double source pour le schéma miroir (migration + sync). (Phase 2.)
4. **Fichiers Docker gitignored** : `deploy-*-nas.sh` est gitignored (modifs hors Git). `docker-entrypoint.sh` supprimé — plus de risque de ce côté. À surveiller : ne pas réintroduire de fichier requis-image dans `.gitignore`.

---

## 8. Plan exact de bascule vers la nouvelle chaîne de migration (Phase 2+)

1. **Neutraliser le boot DDL** : `ensure_quality_control_schema()` → validateur read-only (`app/core/schema_validation.py` : `validate_main_schema()` / `validate_mirror_schema()`), l'app refuse de démarrer si schéma invalide, sans corriger.
2. **Baseline explicite** : générer `0001_initial_production_schema.py` par `alembic revision --autogenerate` (produit du `op.create_table` explicite, **pas** `create_all`) à partir de `Base.metadata` (**20 tables réelles**, voir §9.1), archiver `0001→0007` dans `docs/archive/alembic-legacy/`.
3. **Seed hors migration** : `scripts/seed_initial_reference_data.py` (idempotent, UTF-8, sans `INSERT IGNORE` masquant) lancé via `migrate seed-reference-data`.
4. **Validate-schema** : ajouter l'action `validate-schema` aux runners `db_migrate.py` / `mirror_migrate.py`.
5. **DDL inline miroir** : retirer de `mirror_sync.py`/`public_assets.py` une fois `mirror-migrate` validé.
6. **Comptes SQL** séparés (app / migrator / mirror_writer / public_reader) + doc privilèges.
7. **Validateur de config prod** + modèles `.env.*.example` versionnés.
8. **Tests** base vierge isolée (`COMPOSE_PROJECT_NAME=apsys_qr_clean_test`) + clone propre.

---

## 9. Écarts mission ↔ code réel (à adapter, NE PAS suivre à la lettre)

### 9.1 Liste des tables de la baseline (§5.2 mission) — incomplète et inexacte
- ❌ **Oublie 3 tables réelles** : `manufacturing_sheets`, `serial_generations`, `serial_generation_items`. Les omettre **casserait** la génération de NS et les fiches fin de fabrication.
- ❌ **Invente** « raccourcis utilisateur » comme table : **inexistante**. Les raccourcis réutilisent `user_dashboard_layouts` (namespace `page_name`) — vérifié dans `app/domain/repositories/shortcuts.py`.
- ✅ Référence : **20 tables** déclarées dans `app/domain/models.py`. Toute baseline doit partir de `Base.metadata`.

### 9.2 Infra miroir (§5.3 mission) — déjà existante
- La mission demande `mirror_alembic/`, `mirror_alembic.ini`, `scripts/mirror_migrate.py`. **Tout existe** sous `alembic/mirror/` + `scripts/mirror_migrate.py`. → réutiliser, ne pas dupliquer.

### 9.3 Seed (§5.4 mission) — tension « idempotent » vs « éviter INSERT IGNORE »
- Faisable via check-then-insert sur contrainte d'unicité (UTF-8 explicite), mais ce n'est pas l'`INSERT IGNORE` actuel. À implémenter en Phase 2 dans `scripts/seed_initial_reference_data.py`.

---

## 10. Validation Phase 1 (preuves)

| Contrôle | Résultat |
|---|---|
| `docker compose run --rm migrate current` | ✅ `Rev: 0007_seed_reference_data (head)` |
| `docker compose run --rm migrate upgrade` | ✅ idempotent (« Migrations appliquées jusqu'à : head ») |
| `docker compose up` ne démarre PAS `migrate`/`mirror-migrate` | ✅ (profile `tools`) — seuls `db`, `apsys-qr`, `apsys-backup` |
| App démarre sans entrypoint de migration | ✅ logs sans `alembic upgrade` / `Running upgrade` |
| `/health` | ✅ 200 |

---

## 11. Critères de fin de mission — état après Phase 1

| Critère | État |
|---|---|
| Alembic disponible dans le service de migration | ✅ |
| Alembic ne s'exécute jamais auto au boot FastAPI | ✅ (entrypoint retiré) |
| Base principale neuve via migration initiale **explicite** | ⛔ Phase 2 (encore `create_all`) |
| Base miroir neuve via migration indépendante | ⚠️ existe (`0001_mirror_baseline`), à finaliser |
| Vieux fichier SQL plus monté | ✅ |
| DDL runtime retiré du démarrage | ⛔ Phase 2 (`ensure_quality_control_schema` + DDL miroir inline) |
| `ensure_quality_control_schema()` ne modifie plus la base | ⛔ Phase 2 |
| Seed explicite hors migration | ⛔ Phase 2 |
| Défauts prod fermés + `.env.*.example` versionnés | ⚠️ défauts OK ; modèles `.example` Phase 2 |
| Comptes SQL séparés | ⛔ Phase 2 |
| Clone propre construit une install neuve | ⛔ Phase 2 (tests) |
| Tests verts | ⚠️ inchangé (test PDF fragile + intégration MariaDB à brancher) |

**Conclusion : l'application n'est PAS encore « production ready ».** Phase 1 a
posé la séparation migration/runtime côté Docker ; le DDL runtime résiduel et la
baseline explicite restent à traiter (Phase 2).

---

## 12. Mise à jour — Phase 2 (réalisée et validée)

| Item | État |
|---|---|
| Baseline explicite `0001_initial_production_schema` (op.create_table, pas create_all) | ✅ — `alembic check` propre, 20 tables |
| Ancienne chaîne `baseline_v32 → 0007` archivée (`docs/archive/alembic-legacy/`) | ✅ |
| DDL au boot supprimé : `ensure_quality_control_schema()` + helpers retirés de `database.py` | ✅ |
| Validateur read-only `app/core/schema_validation.py` (`validate_main_schema`/`validate_mirror_schema`) | ✅ |
| App refuse de démarrer si schéma non à jour (lifespan) | ✅ — validate exit 1 sur base vide |
| Seed hors migration `scripts/seed_initial_reference_data.py` (idempotent, UTF-8, sans INSERT IGNORE masquant) | ✅ |
| Actions runner `validate-schema` / `seed-reference-data` (+ miroir `validate-schema`) | ✅ |
| Validateur config prod `scripts/validate_production_config.py` | ✅ |
| Modèles versionnés `.env.production.example` / `.env.public.production.example` | ✅ |
| Modèle comptes SQL séparés + provisioning template | ✅ (doc + `.sql.example`) |
| Runbook `docs/PRODUCTION_FRESH_INSTALL.md` | ✅ |

### Retrait du DDL inline miroir — ✅ fait

- `mirror_sync.py` : `CREATE TABLE` inline (product_sheets, bundles) + méthode
  `_ensure_public_product_sheet_columns` (ALTER) **supprimés**.
- `public_assets.py` : `_ensure_table` + `_add_column_if_missing` **supprimés**,
  appels retirés de `statuses()` / `save()`.
- Le schéma miroir est désormais posé uniquement par `mirror-migrate upgrade`
  (`alembic/mirror/0001_mirror_baseline`, parité vérifiée). Validé : sur base
  miroir vierge, `mirror-migrate upgrade` crée les 3 tables, `validate-schema`
  VALIDE. Tests d'intégration adaptés (fixtures posent le schéma) : 15
  `test_public_assets` + 4 `test_mirror_sync_run_integration` verts.

### Reste après Phase 2

| Item | État |
|---|---|
| Commits atomiques (§10 mission) | ✅ branche `hardening/alembic-production` (pas de merge main, pas de push) |
| Validation depuis un clone propre (§9.3 mission) | ✅ fait — voir ci-dessous |
| CI lint + tests (`.github/workflows/ci.yml`) | ✅ ajoutée (ruff + compile + pytest, testcontainers sur le runner) |
| Couverture du code de durcissement | ✅ tests ajoutés : `test_config_validation` (12), `test_schema_validation` (4), `test_seed_reference_data` (1) |
| Modèle de comptes SQL — cloisonnement | ✅ template validé sur base jetable (app sans DDL, public_reader read-only, isolé du principal) |
| Création effective des comptes SQL sur l'instance | ⛔ au provisionnement (template prêt et vérifié) |
| Déploiement NAS | ⛔ action sortante — sur décision explicite |

### Validation clone propre (§9.3) — ✅ concluante

Clone de la branche dans un répertoire isolé (fichiers **versionnés uniquement**),
`.env` régénéré depuis le modèle, projet Docker isolé `apsys_qr_clean_test` :

- Clone **sans** `.env` ni `docker-entrypoint.sh` (confirme qu'aucun fichier
  gitignored n'est requis pour build/run).
- `docker compose build` OK (image construite depuis le seul versionné).
- `migrate upgrade` → `0001_initial_production_schema` · `validate-schema` VALIDE
  · `seed-reference-data` 4/8/7.
- `apsys-qr` démarre, valide le schéma (aucun DDL au boot), `/health` = 200.
- Environnement de test détruit (`down -v`) après coup ; aucun impact sur le bench.

> Test fragile `test_full_sheet_renders_pdf` : ✅ réparé (assertions fiables :
> structure PDF + volume vs planche vide). Stub `FakeProduct` (test_services) :
> ✅ réaligné sur le modèle (`emplacement`, `ordre_fabrication`).

**Validé end-to-end (clean-slate, base principale)** : `migrate upgrade` → `0001`,
`validate-schema` VALIDE, `seed-reference-data` 4/8/7 puis 0/0/0, app *healthy*
sans DDL au boot, refus sur base vide (exit 1), 62 tests unitaires + ruff OK.
