# Guide de déploiement NAS — Innled QR

Ce document couvre le déploiement initial et les mises à jour sur le NAS Synology
avec Docker Compose. À lire avant toute opération en production.

---

## Prérequis

### Sur la machine de développement

- Accès SSH au NAS configuré (clé SSH recommandée, pas de mot de passe)
- `git` disponible
- `.env.deploy` créé à partir de `.env.deploy.example` (gitignore, jamais commité)

```bash
cp .env.deploy.example .env.deploy
# Éditer : NAS host, user, chemin de déploiement
```

### Sur le NAS

- Docker et Docker Compose installés (Container Manager Synology)
- Repo cloné dans le chemin de déploiement (ex. `/volume1/docker/apsys-qr`)
- Fichiers `.env`, `.env.db`, `.env.backup`, `.env.migrate`, `.env.archive` créés
  (cf. section [Fichiers d'environnement](#fichiers-denvironnement) ci-dessous)

---

## Fichiers d'environnement sur le NAS

Ces fichiers ne sont **jamais** dans le dépôt git. Les créer une seule fois sur le NAS.

| Fichier | Modèle | Service(s) |
|---------|--------|-----------|
| `.env` | `.env.production.example` | `apsys-qr`, `admin-cli`, `mirror-migrate`, `archive-setup/restore` |
| `.env.db` | `.env.db.example` | `db` (MariaDB) |
| `.env.backup` | `.env.backup.example` | `apsys-backup` (compte SELECT-only) |
| `.env.migrate` | `.env.migrate.example` | `migrate` (compte DDL dédié) |
| `.env.archive` | `.env.archive.example` | `archive-setup`, `archive-restore` |
| `.env.public` | `.env.public.production.example` | `apsys-qr-public` (fiche publique, si exposée) |

> **Sécurité LOT 1** : `MYSQL_ROOT_PASSWORD` figure **uniquement** dans `.env.db`.
> Le service applicatif (`apsys-qr`) ne le voit jamais.

---

## Premier déploiement

### 1. Cloner le repo

```bash
ssh admin@<NAS_IP>
mkdir -p /volume1/docker/apsys-qr
cd /volume1/docker/apsys-qr
git clone https://github.com/Nyulga/Python-QR-Code.git .
```

### 2. Créer les fichiers d'environnement

```bash
cp .env.production.example .env           && nano .env
cp .env.db.example         .env.db        && nano .env.db
cp .env.backup.example     .env.backup    && nano .env.backup
cp .env.migrate.example    .env.migrate   && nano .env.migrate
cp .env.archive.example    .env.archive   && nano .env.archive
```

Points d'attention :
- `APSYS_SECRET_KEY` : générer aléatoirement (`python -c "import secrets; print(secrets.token_hex(32))"`)
- `MYSQL_ROOT_PASSWORD` / `APSYS_DB_PASS` : mots de passe forts, différents
- `APSYS_BACKUP_OFFSITE_PATH` : chemin Hyper Backup ou NFS distant

### 3. Démarrer MariaDB

```bash
docker compose up -d db
```

### 4. Provisionner les comptes SQL puis migrer

Ordre important : les comptes SQL (dont `apsys_qr_migrator`) doivent exister
**avant** `migrate upgrade`. Procédure de référence détaillée :
`docs/PRODUCTION_FRESH_INSTALL.md`.

```bash
# Comptes SQL séparés (app, migrateur, miroir, public, archive, backup) :
# exécuter une copie REMPLIE (hors dépôt, à supprimer ensuite) du modèle
# database/provisioning/01_create_accounts.sql.example
docker compose exec -T db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" \
  < /volume1/docker/secrets/01_create_accounts.sql

# Migrations de la base principale (compte apsys_qr_migrator via .env.migrate)
docker compose run --rm migrate upgrade

# Archive append-only (compte dédié via .env.archive)
docker compose run --rm archive-setup
```

### 5. Créer le superadmin

```bash
docker compose run --rm admin-cli
```

### 6. Démarrer tous les services

```bash
docker compose up -d --build
docker compose ps
```

### 7. Vérifier

```bash
docker compose logs --tail 40 apsys-qr
curl -sf http://127.0.0.1:8000/health && echo "OK"
```

---

## Mise à jour (déploiement courant)

### Depuis la machine de développement

```bash
# Vérifier que tout est prêt (pre-flight)
python scripts/deploy_release.py
```

Le script affiche les commandes à exécuter sur le NAS. Les copier-coller.

### Séquence type sur le NAS

```bash
ssh admin@<NAS_IP>
cd /volume1/docker/apsys-qr

git pull origin main
docker compose down
docker compose up -d --build

# Si la fiche publique est déployée, la reconstruire aussi :
docker compose -f docker-compose.yml -f docker-compose.public.yml up -d --build apsys-qr-public

# Si alembic/versions/ a changé dans le commit :
docker compose run --rm migrate upgrade
docker compose run --rm archive-setup

docker compose ps
docker compose logs --tail 40 apsys-qr
curl -sf http://127.0.0.1:8000/health && echo "OK"
```

### Comment savoir si une migration est requise ?

```bash
# Avant git pull, noter le commit actuel :
git log --oneline -1

# Après git pull, vérifier si alembic/versions/ a changé :
git diff <ancien_commit>..HEAD -- alembic/versions/
# Si output non vide → lancer migrate upgrade + archive-setup
```

---

## Rollback

### Rollback rapide (commit précédent)

```bash
ssh admin@<NAS_IP>
cd /volume1/docker/apsys-qr

# Revenir au commit précédent
git log --oneline -5          # identifier le commit cible
git checkout <commit_cible>   # checkout en detached HEAD

docker compose down
docker compose up -d --build
```

> ⚠️ Si la mise à jour contenait une migration Alembic, un rollback nécessite
> aussi de downgrader la migration :
> ```bash
> docker compose run --rm migrate downgrade -1
> ```
> Vérifier d'abord que la migration de downgrade est définie.

### Restauration depuis dump SQL (sinistre)

```bash
# Identifier le dump à restaurer
ls /path/to/backups/main-*.sql.gz
sha256sum -c /path/to/backups/manifest-YYYYMMDD-HHMM.sha256

# Restaurer dans une base neuve
docker compose exec db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" \
  -e "CREATE DATABASE apsys_qr_restore CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
zcat /path/to/backups/main-YYYYMMDD-HHMM.sql.gz \
  | docker compose exec -T db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" apsys_qr_restore

# Valider la base restaurée, puis promouvoir manuellement (jamais automatique)
```

---

## Vérifications post-déploiement

```bash
# État des services
docker compose ps

# Logs récents (app + backup)
docker compose logs --tail 40 apsys-qr
docker compose logs --tail 20 apsys-backup

# Health-check HTTP
curl -sf http://127.0.0.1:8000/health && echo "OK"

# Version déployée (visible dans le pied de page ou via API)
curl -sf http://127.0.0.1:8000/health | python -m json.tool

# Connexion MariaDB (vérifier que le compte applicatif fonctionne)
docker compose exec db mariadb -u "$APSYS_DB_USER" -p"$APSYS_DB_PASS" \
  -e "SELECT 1;" "$MYSQL_DATABASE"
```

---

## Troubleshooting

### Le service `apsys-qr` ne démarre pas

```bash
docker compose logs apsys-qr
# Chercher : "alembic check failed", "APSYS_SECRET_KEY", connexion DB refusée
```

Causes courantes :
- `.env` manquant ou incomplet
- `migrate upgrade` non lancé (schéma en retard)
- MariaDB pas encore `healthy` (attendre le `start_period` de 60 s)

### `migrate upgrade` échoue

```bash
docker compose run --rm migrate history   # voir l'historique
docker compose run --rm migrate current   # voir la révision actuelle
```

Si conflit de révision : vérifier que le repo est sur la bonne branche/tag.

### Backup ne génère pas de fichiers

```bash
docker compose ps apsys-backup
# « Restarting » en boucle = /backups non inscriptible (sonde fail-fast) :
# le conteneur refuse de tourner pour rien au lieu d'échouer en silence.
docker compose logs apsys-backup
# Vérifier MYSQL_USER / MYSQL_PASSWORD dans .env.backup
# Vérifier que le compte apsys_qr_backup existe dans MariaDB :
docker compose exec db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" \
  -e "SELECT User, Host FROM mysql.user WHERE User='apsys_qr_backup';"
```

Cas « Permission denied » (incident NAS 2026-07-22) : corrigé en v1.24.0 par
`cap_add: [DAC_OVERRIDE]` sur le seul service `apsys-backup` (voir le
commentaire du compose). Si le symptôme réapparaît sur une version ≥ 1.24.0,
vérifier que le `docker-compose.yml` déployé contient bien ce `cap_add` et
que `APSYS_BACKUP_OFFSITE_PATH` pointe vers un chemin réellement monté. Un
dump principal absent ou plus vieux que 26 h remonte aussi automatiquement
dans le Journal des bugs de l'intranet (événement système catégorie
`backup`).

### Commandes Docker hardening (LOT 7)

Depuis v2.25.3, les conteneurs sont `read_only` avec `cap_drop: ALL`.
Si un service échoue avec permission denied :

```bash
docker compose logs <service>
# Vérifier si le problème est lié au filesystem read-only
# Solutions : ajouter un tmpfs supplémentaire ou un volume dédié
```

---

## Référence rapide — commandes fréquentes

```bash
# Voir l'état de tous les services
docker compose ps

# Logs en temps réel
docker compose logs -f apsys-qr

# Rebuild sans downtime (si 0 migration)
docker compose up -d --build apsys-qr

# Appliquer une migration
docker compose run --rm migrate upgrade

# Réconcilier l'archive après migration
docker compose run --rm archive-setup

# Créer/réinitialiser le superadmin
docker compose run --rm admin-cli --reset-existing

# Migrer le SCHÉMA de la base miroir (la synchronisation des DONNÉES se fait
# dans l'app : Réglages → synchronisation SQL, ou boucle automatique 24 h)
docker compose run --rm mirror-migrate upgrade
```
