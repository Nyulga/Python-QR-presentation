# Installation production NEUVE — APSYS QR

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
cp .env.production.example .env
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

# 9. Créer le premier superadmin (commande explicite).
docker compose run --rm migrate python scripts/create_admin.py   # suit les invites

# 10. Migrations + validation de la base miroir (si vitrine publique).
docker compose run --rm mirror-migrate upgrade
docker compose run --rm mirror-migrate validate-schema

# 11. Démarrer l'intranet (et le public si activé).
docker compose up -d apsys-qr
docker compose -f docker-compose.yml -f docker-compose.public.yml up -d apsys-qr-public

# 12. Smoke tests.
curl -fsS http://<host>:8000/health        # {"status":"ok","database":"ok"}
#   + connexion superadmin, scan d'un produit, génération d'une étiquette PDF
#   + (public) ouverture d'une fiche QR miroir

# 13. Première sauvegarde et vérification.
#   Le service apsys-backup réalise un dump quotidien ; déclencher/contrôler le premier.
docker compose exec db sh -lc 'mariadb-dump -u"$MYSQL_USER" -p"$MYSQL_PASSWORD" "$MYSQL_DATABASE"' \
  | gzip > backups/install-$(date +%F).sql.gz
```

## Points de contrôle

- L'app **refuse de démarrer** tant que `migrate upgrade` n'a pas été lancé
  (validateur read-only) → exécuter les étapes 6-8 avant 11.
- `apsys_qr_app` n'a **aucun droit DDL** : toute évolution future de schéma passe
  par `migrate upgrade` (compte `apsys_qr_migrator`).
- Le compte public est en **lecture seule** sur le miroir, sans accès au principal.

## Évolution ultérieure du schéma

1. Modifier `app/domain/models.py`.
2. `alembic revision --autogenerate -m "..."` puis **relire** le fichier généré.
3. Déployer : `docker compose run --rm migrate upgrade` (étape d'exploitation),
   puis redémarrer l'app.

Voir aussi `docs/DEPLOY_MIGRATIONS.md` et `docs/audit/ALEMBIC_CORRECTION_AUDIT.md`.
