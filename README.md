# APSYS QR Intranet Python

Application FastAPI/MySQL pour la recherche QR, l'administration produit, le
controle qualite, la generation de numeros de serie, la corbeille, les
utilisateurs, le changement de mot de passe et le formulaire SAV public.

La partie web "scan en serie" a ete retiree. Le scan QR simple de recherche et
les endpoints mobiles de scan restent disponibles.

## Configuration

Copier l'exemple d'environnement :

```powershell
Copy-Item .env.example .env
```

Variables a verifier :

```env
APSYS_SECRET_KEY=...
APSYS_DB_USER=apsys_qr
APSYS_DB_PASS=...
MYSQL_PASSWORD=...
MYSQL_ROOT_PASSWORD=...
APSYS_ALLOWED_HOSTS=192.168.0.10,Nas-Apsys2,nas-apsys2,localhost,127.0.0.1
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.1.0/24,172.16.0.0/12,10.0.0.0/8
APSYS_SECURE_COOKIES=false
APSYS_ENABLE_HSTS=false
APSYS_ENV=production
APSYS_PUBLIC_BASE_URL=http://192.168.0.10:8000
```

Pour generer une cle secrete forte :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

En intranet, remplacer `APSYS_ALLOWED_NETWORKS` par le vrai reseau autorise,
par exemple `192.168.1.0/24`. Ne pas utiliser `0.0.0.0/0` ou `::/0` en
production.

## Mode v1.0 authentifie

Pour un deploiement NAS ou toute l'application interne demande une connexion,
mettre dans `.env` :

```env
APSYS_REQUIRE_AUTHENTICATION=true
APSYS_PUBLIC_QR_ENABLED=false
APSYS_PUBLIC_SAV_ENABLED=false
```

Avec cette configuration :

- la recherche et les fiches QR ne sont pas accessibles sans login ;
- `/api/product` demande aussi une session authentifiee ;
- `/sav` demande une session authentifiee ;
- les routes admin, controle qualite, generation et exports restent protegees
  par les roles.

Si tu veux conserver les QR publics pour des clients, garde :

```env
APSYS_PUBLIC_QR_ENABLED=true
APSYS_PUBLIC_SAV_ENABLED=true
```

## Base de donnees

Pour une base vide, importer :

```text
database/schema_mysql_v32.sql
```

Pour une base existante, executer apres sauvegarde :

```text
database/upgrade_security_traceability_serials.sql
```

Cette migration ajoute notamment :

- `users.session_version`
- `Serial_Number.created_by_user_id`, `updated_by_user_id`
- `logs_produits.product_id`, `ip_address`, `user_agent`
- le default SQL `logs_produits.created_at NOT NULL DEFAULT CURRENT_TIMESTAMP`
- `serial_generations` et `serial_generation_items`

## Premier administrateur

Le schema SQL ne cree plus de compte admin connu. Creer le premier superadmin :

```powershell
python scripts/create_admin.py --username admin
```

Le script demande le mot de passe sans l'afficher, exige une confirmation et
utilise Argon2id. Il n'affiche jamais le hash.

Sur Docker/NAS, creation ou rotation non interactive avec une variable
d'environnement temporaire :

```bash
sudo docker exec -e APSYS_ADMIN_PASSWORD="<mot-de-passe-fort>" apsys-qr-app python scripts/create_admin.py --username admin --password-env APSYS_ADMIN_PASSWORD --reset-existing
```

Le mot de passe ne doit pas etre stocke dans `.env`, le README ou un fichier
versionne.

## Demarrage local

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -U pip
python -m pip install -e .[dev]
Copy-Item .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Le rate-limit est en memoire. Tant qu'il n'y a pas de backend Redis, utiliser
un seul worker :

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

## Docker

```powershell
docker compose up --build
```

L'image n'embarque pas `.env` et lance l'application avec un utilisateur non
root.

Verifier ensuite l'etat minimal :

```text
http://192.168.0.10:8000/health
```

## Android

Le build debug peut utiliser une URL HTTP locale. Le build release doit utiliser
une URL HTTPS configuree avec :

```powershell
.\gradlew.bat assembleRelease -PAPSYS_RELEASE_API_BASE_URL=https://votre-domaine.example/
```

Ne versionner ni keystore, ni mots de passe de signature, ni `local.properties`.
Le release est non debuggable, interdit le HTTP clair et active R8.

## Verification developpeur

```powershell
python -m ruff check .
python -m compileall app tests scripts
python -m pytest
```
