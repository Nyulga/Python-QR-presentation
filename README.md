# APSYS QR Intranet Python

Application FastAPI/MySQL pour la recherche QR, l'administration produit, le
controle qualite, la generation de numeros de serie, la corbeille, les
utilisateurs, le changement de mot de passe et le formulaire SAV public.

La partie web "scan en serie" a ete retiree. Le scan QR simple de recherche et
les endpoints mobiles de scan restent disponibles.

Mise en production : suivre `docs/PROD_CHECKLIST.md` (checklist complete —
intranet LAN, fiche publique HTTPS, migrations, sauvegardes, tests terrain).

## Parcours métier : de la fabrication à l'expédition

APSYS QR est une application de traçabilité industrielle qui accompagne les opérateurs tout au long du cycle de fabrication et d'expédition. Chaque produit est suivi grâce à un numéro de série unique et à son QR code.

1. **Génération** : un utilisateur habilité génère le nombre de numéros de série souhaité, initialement non affectés à un produit.
2. **Affectation** : les numéros de série sont associés aux références produit, ce qui déclenche le parcours de fabrication.
3. **Contrôle qualité** : les opérateurs suivent des étapes configurables selon le produit, avec des choix de validation, des consignes contextuelles et des documents PDF d'aide.
4. **Fin de fabrication** : après validation des contrôles, les produits sont associés à un ordre de fabrication issu de l'ERP de l'entreprise. La validation génère une fiche récapitulative des numéros de série du lot.
5. **Logistique et expédition** : les produits sont associés à un numéro de commande et à un client. Une packing list contenant les numéros de série et leurs codes-barres facilite la réception et les mouvements de stock chez le client. La validation fait passer les produits au statut expédié.

### Complémentarité web et mobile

L'application est conçue pour fonctionner conjointement avec une application mobile Android. Le scan des QR codes facilite le traitement par lots et guide les opérateurs au fil des étapes. La plateforme web assure notamment l'administration, la configuration et le suivi des opérations.

Pour la démonstration, certaines opérations peuvent être réalisées depuis l'interface web, mais le traitement par lots est principalement pensé pour le mobile. L'ERP de l'entreprise reste un système distinct : ses références servent à assurer la traçabilité des opérations, sans intégration directe dans le périmètre présenté.

## Configuration

L'environnement est decoupe en plusieurs fichiers, un par service Docker
(moindre privilege) :

- `.env.example` -> `.env` : application intranet ;
- `.env.db.example` -> `.env.db` : bootstrap MariaDB (seul a voir le mot de passe root) ;
- `.env.backup.example` -> `.env.backup` : service de sauvegarde quotidienne ;
- `.env.migrate.example`, `.env.archive.example`, `.env.public.example` : selon besoin.

Pour la production, partir de `.env.production.example` et
`.env.public.production.example`, puis suivre `docs/PROD_CHECKLIST.md`.

```powershell
Copy-Item .env.example .env
Copy-Item .env.db.example .env.db
Copy-Item .env.backup.example .env.backup
```

Variables a verifier dans `.env` — deux profils **non interchangeables**,
selon `APSYS_ENV` :

**Developpement local** (`APSYS_ENV=development`, valeur par defaut) :

```env
APSYS_SECRET_KEY=...
APSYS_DB_USER=apsys_qr
APSYS_DB_PASS=...
APSYS_ALLOWED_HOSTS=localhost,127.0.0.1
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128
APSYS_SECURE_COOKIES=false
APSYS_ENABLE_HSTS=false
APSYS_APP_BASE_URL=http://127.0.0.1:8000
```

**Production** (`APSYS_ENV=production`) — HTTPS et cookies securises
**obligatoires** (durcissement C3 : l'application **refuse de demarrer** en
production si l'une de ces variables est incoherente, cf.
`app/core/production_config_validation.py` et `docs/PROD_CHECKLIST.md`) :

```env
APSYS_SECRET_KEY=...
APSYS_DB_USER=apsys_qr
APSYS_DB_PASS=...
APSYS_ALLOWED_HOSTS=intranet.<nom-nas>.synology.me,localhost,127.0.0.1
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.1.0/24
APSYS_SECURE_COOKIES=true
APSYS_ENABLE_HSTS=true
APSYS_ENV=production
APSYS_APP_BASE_URL=https://intranet.<nom-nas>.synology.me
APSYS_PUBLIC_BASE_URL=https://<domaine-public>
```

`192.168.1.0/24` et `<nom-nas>`/`<domaine-public>` sont des exemples —
remplacer par le vrai reseau LAN et les vrais noms de domaine du deploiement.
Ne jamais utiliser `0.0.0.0/0` ou `::/0` dans `APSYS_ALLOWED_NETWORKS`, en
developpement comme en production.

Verifier une configuration de production avant tout demarrage (verification
manuelle, en plus du refus automatique au demarrage en production) :

```powershell
python scripts/validate_production_config.py
```

Pour generer une cle secrete forte :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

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

## Base de donnees (Alembic, procedure unique)

Le schema est cree et mis a jour EXCLUSIVEMENT par Alembic, via un service de
migration explicite. L'application ne migre jamais au demarrage : elle valide
le schema en lecture seule et refuse de demarrer s'il est en retard.

Base neuve ou base existante, la procedure est la meme :

```bash
docker compose run --rm migrate upgrade              # applique jusqu'a head
docker compose run --rm migrate validate-schema      # verification lecture seule
docker compose run --rm migrate seed-reference-data  # donnees de reference (idempotent)
```

En local sans Docker : `python scripts/db_migrate.py upgrade`. La base miroir
publique a son propre historique Alembic : `python scripts/mirror_migrate.py
upgrade`. Details et cas particuliers : `docs/DEPLOY_MIGRATIONS.md`.

Les anciens scripts SQL manuels (`schema_mysql_v32.sql`, `upgrade_*.sql`) sont
archives dans `docs/archive/sql-legacy/` a titre historique et ne doivent
JAMAIS etre rejoues sur une base geree par Alembic.

## Premier administrateur

Aucun compte admin n'est cree par defaut. Creer le premier superadmin, en
local :

```powershell
python scripts/create_admin.py --username admin
```

ou via le service Docker dedie :

```bash
docker compose run --rm admin-cli --username admin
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

Le port intranet 8000 est publie sur `127.0.0.1` par defaut (variable
`APSYS_BIND_HOST`) : pour un acces direct depuis le LAN, mettre
`APSYS_BIND_HOST=<IP-LAN-du-NAS>` dans `.env`. Ne JAMAIS exposer ce port a
Internet.

Verifier ensuite l'etat minimal depuis l'hote :

```text
http://127.0.0.1:8000/health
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

Boucle de dev rapide (avant commit, < 3 min) : `uv run pytest -m "unit and not slow"`.
`uv run pytest -m unit` (sans Docker) et `python -m pytest`/`uv run pytest`
(suite complete, ~1h15) restent necessaires avant livraison — grille complete
et chiffres mesures : [`docs/ai/MISSION_PERF_TESTS.md`](docs/ai/MISSION_PERF_TESTS.md).
