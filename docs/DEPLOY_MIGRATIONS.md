# Migrations de base de données (Alembic) — procédure de déploiement

> **Audit A11.** Les migrations Alembic sont une **étape manuelle et explicite**
> du déploiement. Elles ne sont **jamais** exécutées automatiquement au démarrage
> de l'application (pas dans `app.main` / lifespan). Décision de coordination —
> voir `docs/ai/CODEX_TO_CLAUDE.md`.

## Pourquoi pas d'auto-run au démarrage

- Le NAS fonctionne aujourd'hui avec `ensure_quality_control_schema()` idempotent
  au démarrage (conservé comme **filet de compatibilité**).
- Lancer une migration au boot change le contrat de déploiement et peut **bloquer
  l'application** si une migration échoue.
- Les conteneurs intranet et public démarrent dans des ordres différents : on
  évite ainsi toute migration concurrente ou surprise.
- Une étape de migration **visible** est plus simple à diagnostiquer et à rollback.

## Modèle de révisions

| Révision | Rôle |
|---|---|
| `baseline_v32` | Ancre historique = état `database/schema_mysql_v32.sql` (ne fait rien). |
| `0002_current_schema` | Aligne sur le schéma courant complet via `Base.metadata.create_all` (idempotent, `checkfirst=True`). |

La source de vérité du schéma reste `app/domain/models.py` (`Base.metadata`,
les 21 tables). Les futures évolutions passent par de **nouvelles révisions
Alembic incrémentales**, plus par l'ajout de `_add_column_if_missing` dans
`ensure_quality_control_schema()`.

## Adoption initiale (une seule fois)

### Base de production déjà à jour
Le schéma existe déjà (créé historiquement par les scripts SQL + le filet de
démarrage). On **marque** simplement la base comme à jour, sans rien exécuter :

```bash
python scripts/db_migrate.py stamp        # = alembic stamp head
python scripts/db_migrate.py current      # vérifie : doit afficher 0002_current_schema
```

### Base vierge (dev / nouveau déploiement)
```bash
python scripts/db_migrate.py upgrade      # crée toutes les tables
```
Le filet `ensure_quality_control_schema()` réconcilie ensuite au démarrage les
détails bas niveau (index nommés, charset utf8mb4, colonnes historiques).

## Procédure de déploiement avec migration

Quand une nouvelle révision Alembic est livrée :

1. **Sauvegarde MariaDB** (cf. service `apsys-backup` du `docker-compose.yml`, ou
   `mariadb-dump` manuel).
2. **Mise en maintenance / arrêt** du service intranet.
3. **Migration** :
   ```bash
   python scripts/db_migrate.py upgrade
   ```
4. **Redémarrage / rebuild** applicatif (cf. `docs/ai/` déploiement NAS).
5. **Smoke tests** : connexion, scan produit, page logistique, génération PDF.

## Créer une nouvelle migration

```bash
# Modifier les modèles dans app/domain/models.py, puis :
alembic revision --autogenerate -m "description courte"
# Relire le fichier généré dans alembic/versions/ AVANT de committer
# (l'autogenerate ne capture pas toujours les index/charset/FK bas niveau).
```

## Commandes utiles

| Commande | Effet |
|---|---|
| `python scripts/db_migrate.py current` | Révision actuellement appliquée |
| `python scripts/db_migrate.py history` | Historique des révisions |
| `python scripts/db_migrate.py upgrade` | Applique jusqu'à `head` |
| `python scripts/db_migrate.py stamp` | Marque `head` sans exécuter (adoption) |

> Évolution possible plus tard (hors scope actuel) : un entrypoint Docker
> contrôlé exécutant la migration avant le démarrage applicatif, une fois les
> migrations stabilisées et testées sur staging.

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
