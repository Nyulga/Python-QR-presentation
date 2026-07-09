# Migrations de base de données (Alembic) — procédure de déploiement

> **Migrations EXPLICITES, jamais au démarrage de l'application.** Le conteneur
> applicatif démarre une base **déjà migrée** : il ne lance aucune migration.
> Les migrations passent par un **service d'exploitation dédié** (`migrate` pour
> la base principale, `mirror-migrate` pour la base miroir), invoqué à la
> demande. Plus aucun DDL manuel dans les scripts de déploiement.

## Flux de migration (service explicite)

```
docker compose run --rm migrate upgrade            # crée/migre le schéma
docker compose run --rm migrate validate-schema    # vérifie (lecture seule)
docker compose run --rm migrate seed-reference-data # données de référence (idempotent)
docker compose up -d apsys-qr                       # l'app démarre sur une base déjà migrée
```

- Les services `migrate` / `mirror-migrate` portent le profil Compose `tools` :
  ils ne sont **jamais** démarrés par `docker compose up`, seulement par
  `docker compose run`.
- Ils réutilisent l'image intranet (qui embarque `alembic`, `alembic.ini`,
  `scripts/` et les modèles) ; `alembic` est une **dépendance runtime**
  (`pyproject.toml`).
- **Compte de migration (F1)** : le service `migrate` lit `env_file: [.env, .env.migrate]`.
  `.env.migrate` (modèle `.env.migrate.example`) surcharge `APSYS_DB_USER/PASS` avec le
  compte **`apsys_qr_migrator`** (DDL). Le compte applicatif (`.env`, `apsys_qr_app`) n'a
  aucun droit DDL et ne reçoit pas le mot de passe migrateur. La **création du premier
  superadmin** passe par le service dédié **`admin-cli`**
  (`docker compose run --rm admin-cli`), pas par `migrate` (entrypoint `db_migrate.py`).
- L'application (`apsys-qr`) n'a **pas** d'entrypoint de migration et **ne fait
  plus aucun DDL au démarrage** : elle **valide** le schéma en lecture seule
  (`app/core/schema_validation.py`) et **refuse de démarrer** s'il n'est pas à
  jour. Le conteneur **public** lit la base miroir et ne migre jamais.
- L'ancien mount `schema_mysql_v32.sql` (`docker-entrypoint-initdb.d`) a été
  **retiré** du `docker-compose.yml` (source concurrente, à l'origine des
  doublons mojibake de seed).

## Modèle de révisions (base principale)

Chaîne repartie de zéro pour la production neuve (l'ancienne chaîne
`baseline_v32 → 0007` est archivée dans `docs/archive/alembic-legacy/`).

| Révision | Rôle |
|---|---|
| `0001_initial_production_schema` | Baseline explicite (`op.create_table`) — schéma complet (20 tables), généré depuis `Base.metadata` puis revu. |

Le **seed** n'est plus une migration : il vit dans
`scripts/seed_initial_reference_data.py` (commande `migrate seed-reference-data`).

La source de vérité du schéma reste `app/domain/models.py` (`Base.metadata`).
`alembic check` doit toujours rapporter « No new upgrade operations detected ».

## Commandes (base principale)

```bash
docker compose run --rm migrate current             # révision appliquée
docker compose run --rm migrate history             # historique
docker compose run --rm migrate upgrade             # applique jusqu'à head
docker compose run --rm migrate validate-schema     # validation lecture seule
docker compose run --rm migrate seed-reference-data # seed idempotent UTF-8
docker compose run --rm migrate stamp               # marque head (adoption base existante)
```

## Déploiement d'une nouvelle révision

1. **Sauvegarde MariaDB** (service `apsys-backup` ou `mariadb-dump` manuel).
2. `docker compose run --rm migrate upgrade` (+ `validate-schema`).
3. `docker compose up -d apsys-qr`.
4. **Smoke tests** : connexion, scan produit, page logistique, génération PDF.

## Créer une nouvelle migration

```bash
# Modifier les modèles dans app/domain/models.py, puis :
alembic revision --autogenerate -m "description courte"
# Relire le fichier généré dans alembic/versions/ AVANT de committer
# (l'autogenerate ne capture pas toujours les index/charset/FK bas niveau).
```

## Commandes utiles (manuel / diagnostic)

| Commande | Effet |
|---|---|
| `python scripts/db_migrate.py current` | Révision actuellement appliquée |
| `python scripts/db_migrate.py history` | Historique des révisions |
| `python scripts/db_migrate.py upgrade` | Applique jusqu'à `head` (équivalent local du service `migrate`) |
| `python scripts/db_migrate.py stamp` | Marque `head` sans exécuter (adoption d'une base existante) |

---

## Base miroir publique (audit A15)

La **base miroir** (publique, `mirror_database_url`) est une base **distincte** de
l'intranet. Son schéma a son **propre environnement Alembic** (`alembic/mirror/`) et
son **propre runner** (`scripts/mirror_migrate.py`) — historique jamais mélangé avec
l'intranet. Décision de coordination : voir `docs/ai/CODEX_TO_CLAUDE.md`.

| Révision miroir | Rôle |
|---|---|
| `0001_mirror_baseline` | Crée `mirror_public_product_sheets`, `mirror_public_bundles`, `mirror_public_family_assets` (DDL repris à l'identique de l'ancien DDL inline, `IF NOT EXISTS`). |

### Adoption initiale (une seule fois)

- **Base miroir déjà alimentée** (créée historiquement par le DDL inline) :
  ```bash
  python scripts/mirror_migrate.py stamp        # marque head, n'exécute rien
  python scripts/mirror_migrate.py current      # doit afficher 0001_mirror_baseline
  ```
- **Base miroir vierge** :
  ```bash
  python scripts/mirror_migrate.py upgrade
  ```

### Déploiement d'une nouvelle révision miroir

1. **Sauvegarde** de la base miroir.
2. `python scripts/mirror_migrate.py upgrade`
3. **Smoke tests** : une synchro miroir + ouverture d'une fiche publique.

### Transition

Le DDL inline (`CREATE TABLE IF NOT EXISTS` / `ALTER`) reste pour l'instant dans le code
de synchronisation (`mirror_sync.py`, `public_assets.py`) comme **filet de compatibilité**.
Il sera retiré dans un lot ultérieur, une fois la migration miroir validée sur staging.

> Si la base miroir n'est pas configurée, `mirror_migrate.py` (hors `history`) échoue
> avec un message clair **sans impacter le démarrage de l'application**.

## Commandes utiles — base miroir

| Commande | Effet |
|---|---|
| `python scripts/mirror_migrate.py current` | Révision miroir appliquée |
| `python scripts/mirror_migrate.py history` | Historique des révisions miroir |
| `python scripts/mirror_migrate.py upgrade` | Applique jusqu'à `head` |
| `python scripts/mirror_migrate.py stamp` | Marque `head` sans exécuter (adoption) |
