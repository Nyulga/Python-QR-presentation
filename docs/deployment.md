# Deployment — Python QR (intranet de traçabilité innled)

> Defined once by /ztp-architect (2026-11-30). Read by /ztp-ship after every merge. The commands
> quoted here are the ones in the "Project commands" block of AGENTS.local.md — here they are all
> manual (`—` there), because deployment runs on the NAS with `sudo`, typed by the PO.
>
> Procédure détaillée et historique des incidents : `docs/OPS_DEPLOY.md`,
> `docs/PROD_CHECKLIST.md` (§4, §4bis, §15). Ce fichier en est le contrat court.
> **Jamais d'IP ni de domaine réel dans ce fichier** : `<NAS>` désigne l'hôte, connu du PO.

## Environments

| Environment | URL / access point / registry | Deployed from | Configuration and secrets |
|---|---|---|---|
| production | NAS Synology, réseau local uniquement — projet `/volume1/docker/apsys-qr`, intranet sur le port 8000 de l'hôte, Docker Compose (`docker-compose.yml` + overlay `docker-compose.public.yml`) | `main` (archive `git archive` du commit mergé) | Fichiers `.env`, `.env.db`, `.env.backup`, `.env.migrate`, `.env.archive`, `.env.public`, `.env.portal-migrate`, `.env.legacy-migrate` créés **sur le NAS uniquement**, à partir des modèles `*.example` du dépôt. Jamais dans git, jamais dans l'archive. |
| local (vérification) | Poste de dev, Docker Desktop (`deploy-local.ps1`, `.env.local-docker`) | branche de la story | `.env.local-docker` local, gitignoré |

Pas de staging (décision PO 2026-11-30) : la vérification se fait en local, puis directement en production.

L'APK Android signée est construite et publiée par le propriétaire seul : hors de cette procédure.

## Deployment trigger

**Procédure manuelle, exécutée par le PO sur le NAS, guidée par l'IA** (décision PO 2026-11-30).
L'IA prépare l'archive et la liste exacte des commandes ; le PO les tape (le `sudo` lui est réservé).

1. **Avant** : noter la révision en production (`sudo docker compose run --rm migrate current`) et faire un dump manuel de la base principale (`docs/PROD_CHECKLIST.md` §15).
2. **Archive** (poste de dev) : `git archive --format=tar.gz -o D:\apsys-qr-v<X.Y.Z>.tar.gz <commit-mergé>` — l'archive ne contient aucun `.env`.
3. **Copie** : `scp -O D:\apsys-qr-v<X.Y.Z>.tar.gz <user>@<NAS>:/tmp/` (`-O` obligatoire depuis Windows).
4. **Extraction** (NAS, dans le dossier projet) : `sudo tar -xzf /tmp/apsys-qr-v<X.Y.Z>.tar.gz`.
5. **Build de TOUTES les images, outils compris** : `sudo docker compose --profile tools -f docker-compose.yml -f docker-compose.public.yml build` (sans `--profile tools`, `migrate` garde son ancienne image et n'applique rien, en silence). Un `DeadlineExceeded` au premier build → relancer la même commande.
6. **Migrations, seulement si `alembic/` a changé** depuis la révision notée à l'étape 1, une commande à la fois : `sudo docker compose run --rm migrate upgrade`, puis `migrate current` (doit afficher la révision attendue), puis `sudo docker compose run --rm archive-setup`. Idem `mirror-migrate`, `portal-migrate` et `legacy-migrate` si leur arbre a changé.
7. **Redémarrage** : `sudo docker compose -f docker-compose.yml -f docker-compose.public.yml up -d` (après une modification de `.env` : `up -d --force-recreate <service>`, `restart` ne relit pas les `.env`).

Pièges du shell NAS : pas de `$(...)`, `sudo` obligatoire pour docker, commandes lancées depuis le dossier projet, pas de `nano`.

## Smoke test

À lancer juste après l'étape 7, en quelques minutes :

1. `sudo docker compose ps` → tous les services applicatifs `healthy` (aucun `Restarting`, y compris `apsys-backup`).
2. Santé depuis l'intérieur du conteneur (depuis l'hôte, `/health` répond 403 par restriction réseau, c'est normal) :
   `sudo docker exec apsys-qr-app python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/health').read().decode())"` → statut OK et **version = celle du merge**.
3. `sudo docker compose run --rm migrate current` → la révision attendue (`head`).
4. Depuis un poste du réseau local : se connecter à l'intranet, ouvrir la fiche d'une série existante, puis le tableau de bord → pages affichées sans erreur.
5. Depuis l'application Android : se connecter et scanner une étiquette existante → la série est reconnue.

Un seul point rouge = la story n'est pas livrée : rollback ci-dessous, et le défaut part dans GitHub Issues.

## Rollback

Restaurer la version précédente (le PO, guidé par l'IA) :

1. Ré-extraire l'archive de la version précédente (`D:\apsys-qr-v<précédente>.tar.gz`, conservée sur le poste ; sinon la régénérer par `git archive` sur le commit précédent de `main`) dans le dossier projet du NAS, comme aux étapes 3-4.
2. Rebuild de toutes les images (étape 5), puis `up -d` (étape 7).
3. Relancer le smoke test.

What a rollback does NOT undo:
- **Migrations Alembic** : elles sont additives par règle, donc l'ancienne version tourne sur le schéma plus récent. On ne lance **jamais** `migrate downgrade` sans décision PO explicite (un changement de type de colonne a déjà bloqué la prod, cf. archive).
- **Données écrites** entre le déploiement et le rollback (séries, contrôles, expéditions, documents figés) : elles restent. En cas de données corrompues, restauration depuis le dump manuel de l'étape 1 dans une base neuve, promotion manuelle uniquement (`docs/OPS_DEPLOY.md`, « Restauration depuis dump SQL »).
- **Synchronisation du miroir public** déjà poussée : elle reste ; la prochaine synchronisation la réaligne.
- **APK Android** déjà installée sur les téléphones : non concernée par ce rollback.

## Open points

- **Aucun point bloquant** pour `/ztp-ship` : la procédure est manuelle et définie.
- Smoke test non automatisé (`Smoke test: —`) : il reste une liste de vérifications tapées par le PO.
- Le test de restauration périodique de la sauvegarde n'existe pas encore : c'est la story s09.
