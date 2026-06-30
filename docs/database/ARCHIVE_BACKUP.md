# Base d'ARCHIVE append-only — backup total de la base principale

Sauvegarde **complète et sans perte** de la base principale, **inaccessible
depuis l'application**, dans laquelle **rien n'est jamais effacé** — même une
ligne supprimée de la principale y est conservée.

```
App (compte apsys_qr_app — AUCUN droit sur l'archive)
   │ INSERT / UPDATE / DELETE
   ▼
BASE PRINCIPALE (apsys_qr) ──triggers AFTER (definer privilégié)──▶ apsys_qr_archive
       │                                                            (append-only)
       └── sync filtrée ──▶ MIROIR PUBLIC (apsys_qr_mirror, partiel, séparé)
```

À ne pas confondre avec le **miroir public** (`apsys_qr_mirror`) qui est une copie
**partielle et filtrée** pour le site public. L'archive est une copie **totale**
destinée à la **restauration**.

## Comment ça marche

Pour chaque table de la principale, le provisionnement crée :

- une table `apsys_qr_archive.<table>_archive` : toutes les colonnes d'origine
  (sans contrainte), plus `_archive_id` (PK auto), `_archive_op`
  (`INSERT`/`UPDATE`/`DELETE`) et `_archive_at` (horodatage microseconde) ;
- 3 triggers `AFTER INSERT / UPDATE / DELETE` sur la table principale qui
  **insèrent** dans l'archive la ligne concernée (valeurs `NEW` pour
  insert/update, `OLD` pour delete).

Append-only : les triggers ne font que des `INSERT`. Aucune mise à jour ni
suppression dans l'archive → l'historique complet de chaque ligne est conservé,
y compris sa dernière valeur avant suppression.

**Snapshot initial** : à la première installation (archive d'une table vide), le
provisionnement copie l'état courant de la principale dans l'archive (op
`INSERT`). Le backup est donc total dès le départ, y compris pour les données
déjà présentes avant l'installation des triggers. Idempotent : sur une archive
déjà alimentée, aucun nouveau snapshot.

## Isolation vis-à-vis de l'application

Les triggers s'exécutent avec les privilèges de leur **DEFINER** (le compte
privilégié qui lance le provisionnement), pas ceux de l'application. Le compte
applicatif (`apsys_qr_app`) n'a **aucun droit** sur `apsys_qr_archive` : il écrit
dans la principale, les triggers archivent, mais l'app ne peut ni lire ni écrire
l'archive. Vérifié : une lecture de l'archive par le compte applicatif est
**refusée**.

## Provisionnement / mise à jour

```bash
# Compte privilégié dédié via .env.archive (apsys_qr_archive_admin), jamais root en prod.
docker compose run --rm archive-setup
```

Idempotent : tables d'archive créées si absentes (colonnes manquantes ajoutées),
triggers recréés. **À relancer après chaque migration de schéma** (`migrate
upgrade`) pour archiver les nouvelles tables/colonnes.

> Ordre recommandé en exploitation : `migrate upgrade` → `archive-setup` →
> démarrage de l'app.

## Compatibilité avec les migrations Alembic

L'archive est **compatible** avec Alembic, sous une règle d'exploitation simple.

- Alembic ne « voit » pas l'archive (base séparée, hors `Base.metadata`) : aucune
  interférence avec `alembic check` / `autogenerate` / les migrations elles-mêmes.
- Après une migration qui change le schéma de la principale (table/colonne),
  l'archive et les triggers doivent être **réconciliés** : relancer
  `archive-setup`. Prouvé : après un `ADD COLUMN`, l'archive ignore la colonne
  jusqu'au re-run, qui l'ajoute à la table d'archive et régénère les triggers ;
  la nouvelle colonne est alors archivée.
- **Attention à l'ordre** : entre une migration qui supprime/renomme une colonne
  et le re-run d'`archive-setup`, un trigger devenu obsolète (référence une
  colonne disparue) ferait échouer les écritures sur la principale. Lancer donc
  les migrations **app arrêtée**, dans l'ordre `migrate upgrade` →
  `archive-setup` → démarrage de l'app. Une table supprimée par une migration
  voit ses triggers supprimés automatiquement par MariaDB ; sa table d'archive
  subsiste (append-only, on conserve l'historique).

## Validation (bench)

Scénario prouvé : écriture `INSERT` → `UPDATE` → `DELETE` d'un produit via le
compte applicatif. Résultat : la principale ne contient plus la ligne (0), mais
`Serial_Number_archive` conserve **3 lignes** (`INSERT` Stock, `UPDATE` Expedie,
`DELETE` Expedie). Lecture de l'archive par le compte applicatif : **refusée**.

## Restauration — réservée au SUPERADMIN

La restauration est une opération **privilégiée** : elle requiert les
identifiants de l'archive (`APSYS_ARCHIVE_ADMIN_*`) que **l'application ne
possède pas**. Elle n'est jamais exposée dans l'app (l'app n'a aucun accès à
l'archive) — c'est une commande d'exploitation, lancée par le superadmin.

Le script `scripts/restore_from_archive.py` reconstruit l'état (dernière version
de chaque ligne par `id`, hors `DELETE`) dans une base **neuve** et **refuse
d'écraser la principale** : le superadmin valide la base restaurée puis la
promeut manuellement.

```bash
# État courant -> nouvelle base apsys_qr_restored
docker compose run --rm archive-restore --target-db apsys_qr_restored

# Retour arrière à une date/heure (point-in-time)
docker compose run --rm archive-restore --at "2026-06-29 08:00:00"

# Sous-ensemble de tables seulement
docker compose run --rm archive-restore --tables Serial_Number,bundles
```

Validé : un produit supprimé est exclu de l'état restauré (mais conservé dans
l'archive) ; cibler la base principale est refusé (exit 2) ; la principale n'est
jamais modifiée par la restauration.

Pour **récupérer ponctuellement** une seule ligne / une valeur antérieure sans
tout reconstruire, requête directe dans la table d'archive concernée (filtrer
par `id` ou clé naturelle, trier par `_archive_at`).

## Dumps SQL quotidiens (service apsys-backup)

Complément à la base d'archive en temps réel : dump SQL compressé quotidien des
**trois bases** (principale, archive, miroir). Lancé par le service `apsys-backup`
(image MariaDB officielle, compte `apsys_qr_backup` SELECT-only).

### Contenu de chaque session de backup

| Fichier | Base dumpée | Notes |
|---------|-------------|-------|
| `main-YYYYMMDD-HHMM.sql.gz` | `apsys_qr` (principale) | `--single-transaction`, `--skip-triggers` |
| `archive-YYYYMMDD-HHMM.sql.gz` | `apsys_qr_archive` | conditionnel : si `MYSQL_ARCHIVE_USER` configuré |
| `mirror-YYYYMMDD-HHMM.sql.gz` | `apsys_qr_mirror` | conditionnel : si `MYSQL_MIRROR_HOST` configuré |
| `manifest-YYYYMMDD-HHMM.sha256` | — | SHA-256 des dumps de la session |

Rétention : 7 jours local (`app-backups`), 30 jours offsite (chemin `APSYS_BACKUP_OFFSITE_PATH`).

### Restauration rapide depuis un dump SQL

```bash
# Restaurer la base principale dans une base neuve apsys_qr_restore_20260630
mariadb -u root -p -e "CREATE DATABASE apsys_qr_restore_20260630 \
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
zcat /backups/main-20260630-0000.sql.gz \
  | mariadb -u root -p apsys_qr_restore_20260630

# Vérifier l'intégrité du dump avant restauration
sha256sum -c /backups/manifest-20260630-0000.sha256

# Restaurer l'archive (pour audit ou point-in-time via restore_from_archive.py)
zcat /backups/archive-20260630-0000.sql.gz \
  | mariadb -u root -p apsys_qr_archive
```

> ⚠️ Ne jamais écraser directement la base principale avec un dump. Restaurer
> dans une base **neuve**, valider, puis promouvoir manuellement.

### Compte dédié `apsys_qr_backup`

Ce compte dispose de `SELECT` uniquement sur les trois bases — aucun DDL,
aucune écriture. Voir `database/provisioning/01_create_accounts.sql.example` §6
et `docs/database/SQL_PRIVILEGES_MODEL.md`.

## Production

- Utiliser un compte **`apsys_qr_archive_admin`** dédié (et non `root`), fourni via
  **`.env.archive`** (cf. `.env.archive.example`) : `SELECT, TRIGGER` sur `apsys_qr`,
  `SELECT, INSERT, CREATE, ALTER, INDEX` sur `apsys_qr_archive`, et les droits de
  restauration sur `apsys_qr_restored`. Le compte applicatif ne reçoit **jamais** de
  droit sur l'archive (cf. `SQL_PRIVILEGES_MODEL.md`).
- Pour résister aussi à une panne matérielle (et pas seulement aux suppressions),
  placer idéalement le volume de l'archive sur un **support / hôte distinct**.
- Les dumps quotidiens (`apsys-backup`) complètent l'archive en temps réel : copier
  `APSYS_BACKUP_OFFSITE_PATH` vers un support externe (Hyper Backup → cloud/USB)
  pour une résilience hors-NAS.
