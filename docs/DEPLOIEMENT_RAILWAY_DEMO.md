# Déploiement de démonstration sur Railway

Objectif : mettre l'intranet en ligne sur Railway pour une **démo**, sans modifier le code.
Ce n'est pas un déploiement de production : pas de miroir public, pas de portail client,
pas de sauvegarde, et l'accès n'est protégé que par le login.

## Ce qu'on déploie

| Service Railway | Contenu | Pourquoi |
|---|---|---|
| `mariadb` | image Docker `mariadb:11.4.12` + un volume | L'app est écrite pour MariaDB. Le modèle « MySQL » de Railway est MySQL, pas MariaDB : on ne l'utilise pas. |
| `app` | ce dépôt, construit avec le `Dockerfile` | La dernière étape du `Dockerfile` est `intranet` : c'est elle qui est construite par défaut. |

Seule la base **principale** est utilisée. Les bases miroir, portail, legacy et archive
restent désactivées (variables absentes = fonctionnalité éteinte, l'app démarre normalement).
Les photos et pièces jointes sont stockées en base : l'app n'a pas besoin de volume.

## Avant de commencer

1. Créer un compte sur railway.com et relier le compte GitHub.
2. Autoriser Railway à lire le dépôt privé `Python-QR-presentation`.
3. Préparer **trois mots de passe** différents, à garder dans un gestionnaire de mots de passe :
   - mot de passe root MariaDB ;
   - mot de passe du compte SQL de l'app ;
   - mot de passe du compte `admin` de l'app : **12 caractères minimum, une majuscule,
     une minuscule, un chiffre et un symbole** (sinon la création du compte est refusée).
4. Générer une clé secrète de 64 caractères, par exemple dans PowerShell :

   ```powershell
   -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 64 | ForEach-Object {[char]$_})
   ```

Ces valeurs se collent **uniquement dans Railway**, jamais dans un fichier du dépôt.

## Étape 1 — Créer le projet et la base

1. Railway → **New Project** → **Empty Project**.
2. **+ Create** → **Docker Image** → `mariadb:11.4.12`. Renommer le service en `mariadb`.
3. Onglet **Variables** du service `mariadb` :

   | Variable | Valeur |
   |---|---|
   | `MARIADB_ROOT_PASSWORD` | le mot de passe root |
   | `MARIADB_DATABASE` | `apsys_qr` |
   | `MARIADB_USER` | `apsys_qr` |
   | `MARIADB_PASSWORD` | le mot de passe du compte SQL de l'app |
   | `TZ` | `UTC` |

4. Onglet **Settings** → **Custom Start Command** :

   ```
   mariadbd --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --bind-address=::
   ```

   `--bind-address=::` fait écouter MariaDB aussi en IPv6 : le réseau privé de Railway peut
   passer par IPv6. Les deux premières options sont celles du `docker-compose.yml`.
5. Clic droit sur le service → **Attach Volume** → point de montage `/var/lib/mysql`.
6. **Deploy**. Attendre que le journal affiche `ready for connections`.
7. **Ne pas** générer de domaine public pour la base : elle reste sur le réseau privé.

## Étape 2 — Créer le service de l'app

1. **+ Create** → **GitHub Repo** → `Python-QR-presentation`, branche `main`. Renommer le service en `app`.
2. Railway détecte le `Dockerfile` et le construit. Le premier build peut échouer faute de
   variables : c'est normal, on les ajoute ci-dessous.
3. Onglet **Settings** → **Networking** → **Generate Domain**, port cible **8000**.
   Noter le domaine obtenu (de la forme `xxxx.up.railway.app`).

## Étape 3 — Variables de l'app

Onglet **Variables** du service `app`. Remplacer `<domaine>` par le domaine noté à l'étape 2.

| Variable | Valeur | Rôle |
|---|---|---|
| `APSYS_ENV` | `demo` | Tout sauf `production` : voir « Pourquoi pas `production` » plus bas. |
| `APSYS_SECRET_KEY` | la clé de 64 caractères | Signe les sessions. |
| `APSYS_APP_BASE_URL` | `https://<domaine>` | URL de l'app, utilisée dans les liens et les QR. |
| `APSYS_ALLOWED_HOSTS` | `<domaine>` | Sans ça, l'app refuse les requêtes (hôte non autorisé). |
| `APSYS_ALLOWED_NETWORKS` | `0.0.0.0/0,::/0` | Ouvre le filtre par IP, prévu pour un réseau local. |
| `APSYS_SECURE_COOKIES` | `true` | Cookie de session envoyé en HTTPS seulement. |
| `APSYS_DB_HOST` | `mariadb.railway.internal` | Nom privé du service base (= nom du service + `.railway.internal`). |
| `APSYS_DB_PORT` | `3306` | |
| `APSYS_DB_NAME` | `apsys_qr` | |
| `APSYS_DB_USER` | `apsys_qr` | |
| `APSYS_DB_PASS` | le mot de passe du compte SQL de l'app | Le même que `MARIADB_PASSWORD`. |
| `APSYS_LOG_TO_FILE` | `false` | Les journaux vont dans la console Railway. |
| `APSYS_BACKUP_WATCHDOG_MAX_AGE_HOURS` | `0` | Pas de service de sauvegarde en démo : on coupe sa surveillance. |
| `APSYS_PORTAL_SAV_INTAKE_INTERVAL_MINUTES` | `0` | Pas de portail client en démo : on coupe sa relève. |
| `APSYS_DEMO_ADMIN_PASSWORD` | le mot de passe du compte `admin` | Lu une fois par la création du compte (étape 4). |

Astuce : pour `APSYS_DB_PASS`, Railway accepte une référence `${{mariadb.MARIADB_PASSWORD}}`,
ce qui évite de recopier le mot de passe.

## Étape 4 — Migrations, données de référence et compte admin

L'app ne crée jamais son schéma au démarrage : il faut lancer les migrations avant.
Onglet **Settings** du service `app` → **Pre-Deploy Command** :

```
python scripts/db_migrate.py upgrade && python scripts/db_migrate.py seed-reference-data && python scripts/create_admin.py --username admin --password-env APSYS_DEMO_ADMIN_PASSWORD --reset-existing
```

Cette commande tourne avant chaque déploiement et peut être relancée sans dommage :
- `upgrade` applique les migrations Alembic manquantes (aucune si la base est à jour) ;
- `seed-reference-data` crée les familles, sous-ensembles et références de base, sans doublon ;
- `create_admin.py --reset-existing` crée le compte `admin` en superadmin, ou remet son mot de passe.

Puis **Deploy**. Dans le journal du déploiement, vérifier :
- la fin des migrations sans erreur ;
- `Compte superadmin 'admin' cree` (ou `mis a jour`) ;
- le démarrage d'uvicorn sur le port 8000.

Si l'interface Railway n'affiche pas de champ **Pre-Deploy Command**, mettre la même chaîne
dans **Custom Start Command**, suivie de :

```
 && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --timeout-keep-alive 10 --proxy-headers
```

## Étape 5 — Vérifier

1. Ouvrir `https://<domaine>` → page de connexion.
2. Se connecter avec `admin` et le mot de passe choisi.
3. Créer un produit : la liste des références doit être proposée (preuve que le seed est passé).

Ensuite seulement : données de démo (script à part, séries préfixées `DEMO-`).

## Pourquoi pas `production`

En `production`, l'app refuse de démarrer si `APSYS_ALLOWED_NETWORKS` est ouvert à tout
Internet : elle est faite pour un réseau local. Sur Railway, les visiteurs arrivent d'Internet,
il faut donc l'ouvrir, et rester hors `production`. Conséquences, acceptables pour une démo :
- la protection repose sur le login seul — **aucune donnée réelle sur cette instance** ;
- la documentation d'API automatique (`/docs`, `/redoc`) est visible ;
- le schéma n'est pas revérifié au démarrage (les migrations de l'étape 4 le mettent à jour).

Le limiteur de tentatives de connexion voit l'adresse du proxy Railway, pas celle de chaque
visiteur : tous les visiteurs partagent donc le même compteur (20 tentatives par 5 minutes).
Sans gravité pour une démo.

## Offre gratuite : à quoi s'attendre

- **Veille** : les services s'endorment sans visite. La première ouverture peut prendre
  plusieurs dizaines de secondes. Ouvrir l'app quelques minutes avant de présenter.
- **Mémoire** : 0,5 Go par service. Suffisant pour quelques utilisateurs simultanés (non mesuré).
- **Stockage** : volume de 0,5 Go pour la base. Pas de vidéos lourdes ni d'import massif.
- **Crédit** : 5 $ d'usage par mois ; au-delà, les services s'arrêtent.

## Points non vérifiés

Ce guide est tiré du code ; il n'a pas encore été joué sur Railway. À confirmer au premier essai :
- le nom exact des menus Railway (ils évoluent) ;
- que MariaDB démarre bien avec un volume Railway (si le journal parle de permissions sur
  `/var/lib/mysql`, ajouter la variable `RAILWAY_RUN_UID=0` au service `mariadb`) ;
- la connexion de l'app à `mariadb.railway.internal` (si elle échoue, vérifier `--bind-address=::`).
