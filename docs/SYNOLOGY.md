# Deploiement Synology NAS

> **DOCUMENT HISTORIQUE (epoque v1.5.0) — NE PLUS SUIVRE.**
> Ce guide decrit l'ancien flux : import SQL manuel, tables creees/ajustees
> automatiquement au demarrage, variables MYSQL_* dans `.env`, mise a jour par
> archive tar.gz. Tout cela contredit le fonctionnement actuel (migrations
> Alembic explicites via le service `migrate`, fichiers d'environnement separes
> par service, deploiement par git). Procedures actuelles :
> `docs/PROD_CHECKLIST.md`, `docs/PRODUCTION_FRESH_INSTALL.md`,
> `docs/OPS_DEPLOY.md`. Conserve uniquement comme trace historique.

Guide pour APSYS QR v1.5.0 sur un NAS Synology avec Container Manager.

Adresse intranet utilisee dans les exemples :

```text
http://192.168.X.X:8000
```

Chemin projet sur le NAS :

```text
/volume1/docker/apsys-qr-code
```

## Preparer les fichiers

Copier le projet complet dans `/volume1/docker/apsys-qr-code`. Le dossier doit
contenir au minimum :

```text
app/
database/
docs/
mobile-android/
scripts/
Dockerfile
docker-compose.yml
pyproject.toml
README.md
.env.example
```

Copier ensuite `.env.example` vers `.env` et remplacer toutes les valeurs
`change-me-*`.

Valeurs importantes pour le NAS actuel :

```env
APSYS_ENV=production
APSYS_APP_BASE_URL=http://192.168.X.X:8000
APSYS_PUBLIC_BASE_URL=http://192.168.X.X:8000
APSYS_DB_HOST=db
APSYS_ALLOWED_HOSTS=192.168.X.X,Nas-Apsys2,nas-apsys2,localhost,127.0.0.1
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.1.0/24,172.16.0.0/12,10.0.0.0/8
APSYS_REQUIRE_AUTHENTICATION=true
APSYS_PUBLIC_QR_ENABLED=false
APSYS_PUBLIC_SAV_ENABLED=false
APSYS_SECURE_COOKIES=false
APSYS_ENABLE_HSTS=false
APSYS_DB_POOL_SIZE=5
APSYS_DB_MAX_OVERFLOW=5
APSYS_DB_POOL_TIMEOUT_SECONDS=30
APSYS_DB_POOL_RECYCLE_SECONDS=1800
APSYS_DB_CONNECT_TIMEOUT_SECONDS=10
```

`APSYS_DB_PASS` et `MYSQL_PASSWORD` doivent avoir la meme valeur lors de la
creation d'une base neuve. Sur une base MariaDB deja initialisee, changer
`MYSQL_PASSWORD` dans `.env` ne change pas le mot de passe deja stocke dans le
volume Docker.

## Lancer ou reconstruire

En SSH :

```bash
cd /volume1/docker/apsys-qr-code
sudo docker compose build --no-cache
sudo docker compose up -d
```

Voir l'etat :

```bash
sudo docker compose ps
sudo docker ps
```

Les conteneurs attendus sont :

```text
apsys-qr-app
apsys-qr-db
```

Verifier depuis un navigateur :

```text
http://192.168.X.X:8000/health
http://192.168.X.X:8000
```

## Mettre a jour depuis une archive APSYS

Depuis Git Bash sur le PC, envoyer l'archive vers le NAS :

```bash
scp -O apsys-update-v1.5.0.tar.gz Steph@192.168.X.X:/volume1/docker/apsys-qr-code/
```

Puis en SSH sur le NAS :

```bash
cd /volume1/docker/apsys-qr-code
sudo tar -xzf apsys-update-v1.5.0.tar.gz
sudo docker compose build --no-cache apsys-qr
sudo docker compose up -d --force-recreate apsys-qr
curl -i http://127.0.0.1:8000/health
```

Les mises a jour creent ou ajustent automatiquement les tables et colonnes au
demarrage. La v1.4.13 ajoute aussi des indexes de performance si absents.
En cas de besoin, les SQL manuels historiques sont dans :

```text
database/upgrade_quality_workflow_v1_2.sql
database/upgrade_dashboard_layouts_v1_3.sql
database/upgrade_quality_steps_v1_4.sql
database/upgrade_nas_performance_v1_4_13.sql
database/upgrade_rename_sous_ensemble_v1_4_15.sql
database/upgrade_rename_serial_number_v1_4_16.sql
```

## Mise a jour de la version active sur le port 8000

Pour mettre a jour le site actif sans changer les mots de passe ni repartir sur
une base neuve, conserver le fichier `.env` deja present sur le NAS et ne pas
executer `docker compose down -v`.

```bash
cd /volume1/docker/apsys-qr-code
sudo cp .env .env.bak-$(date +%Y%m%d-%H%M)
sudo tar -xzf apsys-update-v1.5.0.tar.gz
sudo docker compose build --no-cache apsys-qr
sudo docker compose up -d --force-recreate apsys-qr
curl -i http://127.0.0.1:8000/health
```

La commande `up -d --force-recreate apsys-qr` remplace uniquement le conteneur
applicatif. Le volume MariaDB existant reste conserve.

## Reglages NAS multi-utilisateurs

La version NAS lance volontairement `uvicorn` avec un seul worker. C'est le
mode recommande tant que le rate-limit reste en memoire et que l'application
tourne sur un seul conteneur.

Le pool MariaDB est configurable dans `.env` :

```env
APSYS_DB_POOL_SIZE=5
APSYS_DB_MAX_OVERFLOW=5
APSYS_DB_POOL_TIMEOUT_SECONDS=30
APSYS_DB_POOL_RECYCLE_SECONDS=1800
APSYS_DB_CONNECT_TIMEOUT_SECONDS=10
```

Pour un petit NAS et quelques postes simultanes, garder ces valeurs. Si les
logs montrent des attentes de connexion SQL, augmenter prudemment
`APSYS_DB_POOL_SIZE` a `8` et verifier que MariaDB reste stable.

Le conteneur MariaDB est limite par Docker Compose a `--max-connections=80`.
Eviter de multiplier les workers Python sans remplacer le rate-limit memoire
par Redis et sans augmenter la base en consequence.

## Creer ou reinitialiser l'admin

Mode interactif dans le conteneur :

```bash
sudo docker compose exec apsys-qr python scripts/create_admin.py --username admin
```

Mode non interactif avec rotation du mot de passe :

```bash
sudo docker exec -e APSYS_ADMIN_PASSWORD="<mot-de-passe-fort>" apsys-qr-app python scripts/create_admin.py --username admin --password-env APSYS_ADMIN_PASSWORD --reset-existing
```

Ne pas mettre le mot de passe admin dans le code, le README ou un fichier
versionne.

## Commandes utiles

Aller dans le projet :

```bash
cd /volume1/docker/apsys-qr-code
```

Redemarrer :

```bash
sudo docker compose restart
```

Relancer :

```bash
sudo docker compose up -d
```

Rebuild complet :

```bash
sudo docker compose build --no-cache
sudo docker compose up -d
```

Voir les logs :

```bash
sudo docker compose logs -f
sudo docker compose logs -f apsys-qr
sudo docker compose logs -f db
sudo docker logs -f apsys-qr-app
sudo docker logs -f apsys-qr-db
```

Repartir sur une base neuve, uniquement si les donnees peuvent etre effacees :

```bash
sudo docker compose down -v --remove-orphans
sudo docker compose build --no-cache
sudo docker compose up -d
```

## Depannage

### Conflit de conteneur

Si Docker indique que `/apsys-qr-db` ou `/apsys-qr-app` existe deja :

```bash
sudo docker rm -f apsys-qr-app apsys-qr-db
sudo docker compose up -d
```

### Acces reserve a l'intranet

Le message indique maintenant l'IP vue par l'application. Sur Synology/Docker,
garder dans `.env` :

```env
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.1.0/24,172.16.0.0/12,10.0.0.0/8
```

Adapter `192.168.1.0/24` au vrai reseau local si l'adresse du NAS change.

### MariaDB Access denied

Cause frequente : un ancien volume MariaDB conserve un ancien mot de passe.

Solutions :

- remettre dans `.env` le mot de passe correspondant au volume existant ;
- ou repartir sur une base neuve avec `sudo docker compose down -v --remove-orphans`.

La deuxieme solution supprime les donnees de la base.

### Logs app

```bash
sudo docker compose logs -f apsys-qr
```

Les erreurs MariaDB sont journalisees sans afficher le mot de passe.
