# Deploiement public miroir v1.6.0

> **DOCUMENT HISTORIQUE (v1.6.0).** L'architecture decrite (reverse proxy HTTPS
> -> `apsys-qr-public:8081` -> base miroir en lecture seule) reste valable, mais :
> les URL publiques par numero de serie (`/product?sn=...`) sont fermees depuis
> le cutover jetons opaques (reponse **410**) — l'acces public passe par
> `/p/{token}` et `/b/{token}` ; et les GRANT par table sont remplaces par le
> modele complet `database/provisioning/01_create_accounts.sql.example`.
> Procedure actuelle : `docs/PROD_CHECKLIST.md`.

Objectif : exposer uniquement les fiches QR publiques, sans exposer l'intranet.

## Architecture

```text
Internet
  -> FreePro TCP 443
  -> Synology Reverse Proxy HTTPS
  -> apsys-qr-public:8081
  -> base SQL miroir apsys_qr_mirror
```

L'intranet complet reste sur :

```text
http://192.168.X.X:8000
```

Le public doit utiliser :

```text
https://qr.votre-domaine.fr/product?sn=AA0001
```

## Regles a ne jamais faire

- Ne pas rediriger Internet vers `192.168.X.X:8000`.
- Ne pas exposer MariaDB `3306`.
- Ne pas exposer l'interface DSM sans besoin.
- Ne pas reutiliser l'utilisateur SQL principal pour le public.

## Fichiers ajoutes

- `app/public_main.py` : mini-app publique.
- `app/domain/public_mirror.py` : lecture miroir en lecture seule.
- `docker-compose.public.yml` : service public `apsys-qr-public`.
- `.env.public.example` : modele de configuration publique.

## Configuration SQL

Creer un utilisateur SQL public en lecture seule :

```sql
CREATE USER IF NOT EXISTS 'apsys_qr_public_reader'@'%'
  IDENTIFIED BY 'MOT_DE_PASSE_PUBLIC_LECTURE_SEULE';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_product_sheets
  TO 'apsys_qr_public_reader'@'%';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_assets
  TO 'apsys_qr_public_reader'@'%';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_family_assets
  TO 'apsys_qr_public_reader'@'%';

GRANT SELECT
  ON apsys_qr_mirror.mirror_public_bundles
  TO 'apsys_qr_public_reader'@'%';

FLUSH PRIVILEGES;
```

L'utilisateur public ne doit avoir aucun droit sur `apsys_qr`.

## Configuration `.env.public`

Copier le modele :

```bash
cd /volume1/docker/apsys-qr-code
sudo cp .env.public.example .env.public
```

Puis modifier :

```text
APSYS_PUBLIC_BASE_URL=https://qr.votre-domaine.fr
APSYS_MIRROR_DB_HOST=db
APSYS_MIRROR_DB_NAME=apsys_qr_mirror
APSYS_MIRROR_DB_USER=apsys_qr_public_reader
APSYS_MIRROR_DB_PASS=mot-de-passe-public-lecture-seule
APSYS_MIRROR_PUBLIC_BASE_URL=https://qr.votre-domaine.fr
APSYS_ALLOWED_HOSTS=qr.votre-domaine.fr,localhost,127.0.0.1,192.168.X.X
```

## Lancement du conteneur public

```bash
cd /volume1/docker/apsys-qr-code
sudo docker compose -f docker-compose.yml -f docker-compose.public.yml build --no-cache apsys-qr-public
sudo docker compose -f docker-compose.yml -f docker-compose.public.yml up -d apsys-qr-public
curl -i http://127.0.0.1:8081/health
```

Resultat attendu :

```json
{"status":"ok","database":"mirror_ok","version":"1.10.0"}
```

## Reverse proxy Synology

Dans DSM :

- Source : `HTTPS`
- Nom d'hote : `qr.votre-domaine.fr`
- Port : `443`
- Destination : `HTTP`
- Hote : `127.0.0.1`
- Port : `8081`

## Redirection FreePro

Garder uniquement :

```text
WAN TCP 443 -> 192.168.X.X TCP 443
```

Supprimer :

```text
WAN 10000 -> 192.168.X.X:8000
WAN -> 192.168.X.X:3306
```

## Tests

Depuis le NAS :

```bash
curl -i http://127.0.0.1:8081/health
curl -i "http://127.0.0.1:8081/product?sn=AA0001"
curl -i http://127.0.0.1:8081/admin
curl -i http://127.0.0.1:8081/users
```

Les routes `/admin` et `/users` doivent repondre `404 Not Found`.

Depuis Internet :

```text
https://qr.votre-domaine.fr/product?sn=AA0001
```

La page ne doit afficher que les champs coches dans `Sync SQL`.
