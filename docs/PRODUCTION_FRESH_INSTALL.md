# Installation production NEUVE — Innled QR

Procédure de mise en place d'une production qui **repart d'une base MariaDB
vierge** (aucune reprise des données historiques). Le schéma est posé
exclusivement par Alembic via un **service de migration explicite** ;
l'application ne migre jamais au démarrage et refuse de démarrer si le schéma
n'est pas à jour.

> Archiver l'ancienne base (dump hors production) AVANT toute bascule. L'ancien
> volume n'est ni réutilisé ni importé. Sa suppression est une décision manuelle
> et tardive, hors de cette procédure.

## Pré-requis

- Un **nouveau volume / projet** MariaDB distinct (ne pas réutiliser un volume existant).
- Fichiers `.env` préparés depuis les modèles :
  - `.env` ← `.env.production.example` (intranet + migrations)
  - `.env.public` ← `.env.public.production.example` (app publique)

## Procédure

```bash
# 1. Nouveau volume / projet MariaDB production (volume neuf, distinct du NAS de test).

# 2. Préparer les .env depuis les modèles, puis renseigner secrets & mots de passe.
cp .env.production.example .env                 # app intranet (apsys_qr_app, sans DDL)
cp .env.migrate.example .env.migrate            # compte migrateur (apsys_qr_migrator, DDL)
cp .env.archive.example .env.archive            # compte archive (apsys_qr_archive_admin, jamais root)
cp .env.public.production.example .env.public

# 3. Vérifier la configuration (refuse les valeurs d'exemple / non sécurisées).
python scripts/validate_production_config.py

# 4. Démarrer MariaDB seul.
docker compose up -d db

# 5. Provisionner les comptes SQL séparés (modèle docs/database/SQL_PRIVILEGES_MODEL.md).
#    (remplacer les mots de passe dans une copie du template avant exécution)
#    mariadb -u root -p < database/provisioning/01_create_accounts.sql

# 6. Migrations de la base principale (création explicite du schéma).
docker compose run --rm migrate upgrade

# 7. Valider le schéma principal (lecture seule).
docker compose run --rm migrate validate-schema

# 8. Seed des données de référence (idempotent, UTF-8).
docker compose run --rm migrate seed-reference-data

# 9. Créer le premier superadmin (service dédié admin-cli — suit les invites).
docker compose run --rm admin-cli   # ou : docker compose run --rm admin-cli --username admin

# 10. Archive append-only (backup total). Compte dédié apsys_qr_archive_admin via
#     `.env.archive` (jamais root) : crée apsys_qr_archive + triggers + snapshot
#     initial. Lancé AVANT le démarrage de l'app pour archiver dès la 1re écriture.
docker compose run --rm archive-setup

# 11. Migrations + validation de la base miroir (si vitrine publique).
docker compose run --rm mirror-migrate upgrade
docker compose run --rm mirror-migrate validate-schema

# 12. Démarrer l'intranet (et le public si activé).
docker compose up -d apsys-qr
docker compose -f docker-compose.yml -f docker-compose.public.yml up -d apsys-qr-public

# 13. Smoke tests.
curl -fsS http://<host>:8000/health        # {"status":"ok","database":"ok"}
#   + connexion superadmin, scan d'un produit, génération d'une étiquette PDF
#   + (public) ouverture d'une fiche QR miroir

# 14. Première sauvegarde et vérification.
#   Le service apsys-backup fait un dump quotidien (intégrité gzip -t) + copie vers
#   APSYS_BACKUP_OFFSITE_PATH (hors-hôte). Contrôler le 1er dump et sa copie offsite ;
#   vérifier les logs (un échec est remonté en stderr).
docker compose logs apsys-backup | tail        # attendu : "Backup+offsite OK ..."
docker compose exec db sh -lc 'mariadb-dump --single-transaction --skip-triggers -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"' \
  | gzip > backups/install-$(date +%F).sql.gz
```

> Étape 5 (comptes SQL) : le template `database/provisioning/01_create_accounts.sql.example`
> crée désormais les **cinq** comptes, dont **`apsys_qr_archive_admin`** (droits selon
> `docs/database/SQL_PRIVILEGES_MODEL.md`) et pré-crée la base `apsys_qr_archive` —
> remplacer les mots de passe `<...>` avant exécution. Le compte applicatif n'a
> **aucun** droit sur `apsys_qr_archive`.

## Points de contrôle

- L'app **refuse de démarrer** tant que `migrate upgrade` n'a pas été lancé
  (validateur read-only) → exécuter les étapes 6-8 avant 12.
- `apsys_qr_app` n'a **aucun droit DDL** : toute évolution future de schéma passe
  par `migrate upgrade` (compte `apsys_qr_migrator`).
- Le compte public est en **lecture seule** sur le miroir, sans accès au principal.
- Le compte applicatif n'a **aucun accès** à l'archive (`apsys_qr_archive`) ;
  seuls les triggers (definer `apsys_qr_archive_admin`) y écrivent.
- **Réseau (F8)** : les ports `8000` (intranet) et `8081` (public) sont liés à
  `127.0.0.1` par défaut (`APSYS_BIND_HOST` / `APSYS_PUBLIC_BIND_HOST`) — le reverse
  proxy du même hôte les joint en local. **NE JAMAIS** router/NAT le port `8000`
  depuis Internet : l'intranet reste strictement LAN/VPN. Le port MariaDB n'est
  jamais publié. Pour un accès LAN direct sans proxy, mettre l'IP LAN du NAS dans
  la variable de bind (pare-feu DSM limité au LAN/VPN en complément).

## Évolution ultérieure du schéma (séquence d'exploitation)

App **arrêtée** pendant l'opération (évite qu'un trigger d'archive obsolète
bloque une écriture entre la migration et la réconciliation) :

1. Modifier `app/domain/models.py`.
2. `alembic revision --autogenerate -m "..."` puis **relire** le fichier généré.
3. `docker compose stop apsys-qr`
4. `docker compose run --rm migrate upgrade` puis `... validate-schema`
5. `docker compose run --rm archive-setup`  ← réconcilie l'archive (tables /
   colonnes / triggers) avec le nouveau schéma. **Indispensable après chaque migration.**
6. `docker compose up -d apsys-qr`

## Restauration (superadmin)

Opération **privilégiée**, jamais exposée à l'app. Reconstruit l'état depuis
l'archive dans une base **neuve** (ne touche jamais la principale) :

```bash
docker compose run --rm archive-restore --target-db apsys_qr_restored
#   --at "YYYY-MM-DD HH:MM:SS"  : retour arrière à une date
#   --tables Serial_Number,bundles : sous-ensemble
```

Vérifier la base restaurée, puis la **promouvoir** manuellement si besoin.
Détails : `docs/database/ARCHIVE_BACKUP.md`.

Voir aussi `docs/DEPLOY_MIGRATIONS.md`, `docs/database/ARCHIVE_BACKUP.md` et
`docs/audit/ALEMBIC_CORRECTION_AUDIT.md`.
