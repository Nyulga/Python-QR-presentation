# Checklist de mise en production — Innled QR

> **Document opérationnel de référence** pour la mise en production contrôlée :
> intranet en production **interne** (LAN uniquement) + fiche publique QR/SAV
> exposée **seule** sur Internet via HTTPS.
>
> Les valeurs `<entre-chevrons>` (domaine, IP, mots de passe) se remplacent
> **uniquement sur le NAS**, dans les fichiers `.env` non versionnés. **Ne jamais
> committer une vraie valeur** (secret, domaine public réel, IP réelle) dans le
> dépôt — règle déjà appliquée partout ailleurs (`192.168.X.X`, `<domaine-public>`).

Documents détaillés associés (cette checklist les orchestre, elle ne les remplace pas) :

| Sujet | Document |
|---|---|
| Installation neuve pas-à-pas | `docs/PRODUCTION_FRESH_INSTALL.md` |
| Mises à jour courantes / rollback | `docs/OPS_DEPLOY.md` |
| Migrations Alembic (principale + miroir) | `docs/DEPLOY_MIGRATIONS.md` |
| Modèle de comptes SQL | `docs/database/SQL_PRIVILEGES_MODEL.md` |
| Archive append-only + restauration | `docs/database/ARCHIVE_BACKUP.md` |
| Portail client (espace client) : exploitation, sécurité, rollback | `docs/database/PORTAL_CLIENT_OPERATIONS.md` |
| Base Legacy (historique numéros de série) : exploitation, sécurité, rollback | `docs/database/LEGACY_DB_OPERATIONS.md` |
| Architecture publique miroir | `docs/ARCHITECTURE_BASE_MIROIR_PUBLIC_FREEPRO_GANDI.md` |
| Sécurité applicative | `docs/SECURITY.md` |

## Principes non négociables

- [ ] **Alembic est la seule source de vérité du schéma.** Aucun import SQL manuel :
      les anciens scripts (`schema_mysql_v32.sql`, `upgrade_*.sql`) sont archivés dans
      `docs/archive/sql-legacy/` et ne doivent **jamais** être rejoués.
- [ ] **L'application ne migre jamais au démarrage** : elle valide le schéma en lecture
      seule et **refuse de démarrer** s'il est en retard. Les migrations passent par les
      services explicites `migrate` / `mirror-migrate` (profil Compose `tools`).
- [ ] **Seul le service public (`apsys-qr-public`, port 8081) est joignable depuis
      Internet**, à travers le reverse proxy HTTPS du NAS. Jamais le 8000, jamais
      MariaDB, jamais DSM.
- [ ] **La fiche publique n'est accessible que par jeton opaque** (`/p/{token}`,
      `/b/{token}`). Tout accès par numéro de série (`?sn=`) répond **410 Gone**.
- [ ] **L'app publique lit uniquement la base miroir** (`apsys_qr_mirror`), avec un
      compte SQL **lecture seule** ; elle n'a aucun identifiant de la base principale.

---

## 1. Pré-requis

- [ ] NAS Synology avec Container Manager (Docker + Compose v2), accès SSH.
- [ ] Dépôt cloné sur le NAS, ex. `/volume1/docker/apsys-qr` (cf. `docs/OPS_DEPLOY.md`).
- [ ] Domaine public réservé + zone DNS pilotable (enregistrement `A` du
      `<domaine-public>` vers l'IP publique de la box).
- [ ] Accès admin au routeur/box (Freebox Pro ou équivalent) pour la redirection de
      ports : **TCP 443 uniquement** (et 80 temporairement si émission de certificat
      HTTP-01) vers l'IP LAN du NAS.
- [ ] Accès intranet en HTTPS : **décision PO 2026-07-09 = retenu** (de toute façon
      requis : le validateur de configuration refuse une URL de base intranet en
      HTTP). Mise en œuvre : §10.

## 2. Préparer les fichiers `.env` (7 fichiers, jamais versionnés)

Chaque service ne voit **que** les secrets dont il a besoin (moindre privilège).

| Fichier à créer | Modèle versionné | Lu par |
|---|---|---|
| `.env` | `.env.production.example` | `apsys-qr`, `admin-cli`, `mirror-migrate`, `archive-*` |
| `.env.db` | `.env.db.example` | `db` (seul à voir `MYSQL_ROOT_PASSWORD`) |
| `.env.migrate` | `.env.migrate.example` | `migrate` (compte DDL `apsys_qr_migrator`) |
| `.env.archive` | `.env.archive.example` | `archive-setup` / `archive-restore` |
| `.env.backup` | `.env.backup.example` | `apsys-backup` (compte SELECT-only) |
| `.env.public` | `.env.public.production.example` | `apsys-qr-public` |
| `.env.portal-migrate` | `.env.portal-migrate.example` | `portal-migrate` (compte DDL `apsys_portal_migrator`) |
| `.env.legacy-migrate` | `.env.legacy-migrate.example` | `legacy-migrate` (compte DDL `apsys_legacy_migrator`) |

```bash
cd /volume1/docker/apsys-qr
cp .env.production.example        .env         && nano .env
cp .env.db.example                .env.db      && nano .env.db
cp .env.migrate.example           .env.migrate && nano .env.migrate
cp .env.archive.example           .env.archive && nano .env.archive
cp .env.backup.example            .env.backup  && nano .env.backup
cp .env.public.production.example .env.public  && nano .env.public
cp .env.portal-migrate.example     .env.portal-migrate && nano .env.portal-migrate
cp .env.legacy-migrate.example     .env.legacy-migrate && nano .env.legacy-migrate
```

Points d'attention :

- [ ] `APSYS_SECRET_KEY` : clé distincte par app (intranet **et** publique) —
      `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- [ ] Mots de passe SQL **tous différents** (app, migrateur, mirror writer,
      public reader, archive, backup, root).
- [ ] `.env.db` : `MYSQL_PASSWORD` = `APSYS_DB_PASS` du `.env` (même compte `apsys_qr_app`).
- [ ] `.env` : `APSYS_MIRROR_DB_USER=apsys_qr_mirror_writer` (écriture miroir, jamais
      le compte public) ; `APSYS_MIRROR_PUBLIC_BASE_URL=https://<domaine-public>`
      (c'est cette URL qui est **encodée dans les QR imprimés**).
- [ ] `.env.public` : identifiants base principale **laissés vides** ;
      `APSYS_MIRROR_DB_USER=apsys_qr_public_reader` (lecture seule) ;
      `APSYS_ALLOWED_HOSTS=<domaine-public>`.
- [ ] Portail client (espace client, optionnel — laisser `APSYS_PORTAL_DB_*` vide
      pour rester désactivé) : `.env` reçoit le compte `apsys_portal_admin` (DML
      sans DDL), `.env.public` reçoit `apsys_portal_public` (droits par table,
      voir `docs/database/SQL_PRIVILEGES_MODEL.md`), `.env.portal-migrate` reçoit
      `apsys_portal_migrator` (DDL, service `portal-migrate` seul). Détails
      complets : `docs/database/PORTAL_CLIENT_OPERATIONS.md`.
- [ ] Base Legacy (historique numéros de série, optionnel — laisser
      `APSYS_LEGACY_DB_*` vide pour rester désactivée) : `.env` reçoit le compte
      `apsys_legacy_app` (DML sans DDL, intranet uniquement — rien côté
      `.env.public`) ; `.env.legacy-migrate` reçoit `apsys_legacy_migrator`
      (DDL, service `legacy-migrate` seul). ⚠️ Nouvelle dépendance `openpyxl` :
      **rebuild de TOUTES les images Docker avant toute migration**. Détails
      complets : `docs/database/LEGACY_DB_OPERATIONS.md`.
- [ ] `APSYS_ALLOWED_NETWORKS` restreint au vrai LAN (jamais `0.0.0.0/0`).
- [ ] Valider avant tout démarrage :

```bash
python scripts/validate_production_config.py
# Bloque : clé faible/exemple, mot de passe d'exemple, auth désactivée, URL non HTTPS,
# cookies non sécurisés, réseau ouvert 0.0.0.0/0, miroir partageant les identifiants
# de la principale, miroir incomplet alors qu'une surface publique est active.
```

## 3. Base principale (MariaDB + comptes SQL)

Procédure de référence : `docs/PRODUCTION_FRESH_INSTALL.md` (production **neuve**,
volume vierge — décision PO : aucune reprise de l'ancienne base).

```bash
docker compose up -d db                  # MariaDB seule (healthcheck ~60 s)
```

- [ ] Provisionner les **6 comptes SQL** et les bases `apsys_qr`, `apsys_qr_mirror`,
      `apsys_qr_archive` : copier `database/provisioning/01_create_accounts.sql.example`
      en fichier de travail **hors dépôt**, remplacer les `<mdp-...>`, puis l'exécuter
      en root, et **supprimer la copie remplie** :

```bash
docker compose exec -T db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" < /volume1/docker/secrets/01_create_accounts.sql
```

> Le modèle révoque aussi les privilèges auto-accordés par l'image MariaDB au compte
> applicatif (qui doit rester **sans DDL**). Ne pas sauter cette étape.

## 4. Migrations Alembic (base principale)

```bash
docker compose run --rm migrate upgrade              # pose le schéma (compte migrateur)
docker compose run --rm migrate validate-schema      # vérification lecture seule
docker compose run --rm migrate seed-reference-data  # données de référence (idempotent)
```

- [ ] `migrate current` affiche bien la révision `head` attendue.
- [ ] Rappel : après **chaque** migration future → `docker compose run --rm archive-setup`
      (réconciliation des triggers d'archive), app arrêtée pendant l'opération
      (séquence complète dans `docs/PRODUCTION_FRESH_INSTALL.md` §Évolution ultérieure).
- [ ] Migration `0021` (rôles personnalisables / RBAC — tables `roles` +
      `role_permissions`, `users.role` Enum → VARCHAR + FK) : seed des 3 rôles
      système (superadmin/admin/opérateur) à **iso-comportement** de l'existant,
      aucune action manuelle requise. ⚠️ Comme pour `openpyxl` ci-dessus :
      **rebuild de TOUTES les images Docker avant `migrate upgrade`** (une
      dépendance/un modèle Python non repris par une image non reconstruite
      fait échouer la migration ou, pire, la valide silencieusement en retard).
      Après déploiement, le superadmin gère les rôles depuis `/admin/roles`
      (aucune commande CLI dédiée pour cette mission).

## 4bis. Nouvelles variables — mission durcissement backend (C0→C7)

Toutes optionnelles (valeurs par défaut sûres, `.env` inchangé = comportement
identique à avant la mission) — à connaître pour ajuster si besoin, PAS un
prérequis de déploiement.

- [ ] **`APSYS_MOBILE_PRODUCTS_PAGE_SIZE`** (défaut `50`) : taille de page de
      la pagination curseur `GET /api/mobile/products` (durcissement C4,
      additif — sans paramètre de pagination côté client, réponse legacy
      inchangée, compat APK 1.1.2 garantie).
- [ ] **`APSYS_IDEMPOTENCY_RETENTION_DAYS`** (défaut `7`) : durée de vie d'une
      clé d'idempotence (`idempotency_keys`, migration `0023`) avant purge —
      rejeu d'une requête mobile batch au-delà de cette fenêtre = traitée
      comme une NOUVELLE requête, pas une relecture de la réponse d'origine.
- [ ] **`APSYS_MAX_REQUEST_BODY_BYTES`** / **`APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES`**
      (défauts 100 Mo / 1 Mo, durcissement C2) : détail complet + réglage du
      reverse proxy DSM en cohérence → **§10.1**.
- [ ] **`APSYS_PORTAL_ASSET_VIEW_SESSION_ATTEMPTS`** / **`_WINDOW_SECONDS`**
      (défauts `60` / `600`, durcissement C7) : limiteur PAR SESSION sur
      l'affichage de fiche portail (`GET /client/assets/{id}`), même patron
      que le limiteur de recherche existant — borne volontairement généreuse,
      une navigation cliente légitime ne doit jamais l'atteindre.
- [ ] **Validateur de configuration prod fail-closed** (durcissement C3,
      `app/core/production_config_validation.py`) : en mode production
      (`APSYS_ENV=production`), **les deux applications refusent de
      démarrer** si la configuration est dangereuse (clé secrète faible/
      exemple, mot de passe SQL d'exemple, authentification désactivée,
      partie publique en HTTP, cookies non sécurisés, réseau intranet ouvert
      à tout, bases miroir/portail partageant des identifiants avec la
      principale, surface publique activée sans miroir configuré). **Avant
      de déployer** : vérifier que TOUS les mots de passe/secrets `.env` sont
      RÉELS (pas des valeurs d'exemple type `change-me`/`your-...`) — sinon
      le conteneur ne devient jamais `healthy` et les logs (`docker compose
      logs apsys-qr`) affichent la liste précise des erreurs bloquantes
      (jamais la valeur du secret lui-même, seulement le nom de la variable
      en cause).

## 5. Premier superadmin

```bash
docker compose run --rm admin-cli --username admin      # invites interactives (Argon2id)
# rotation ultérieure : docker compose run --rm admin-cli --reset-existing --username admin
```

- [ ] Mot de passe fort, stocké dans le gestionnaire de mots de passe de l'équipe —
      **jamais** dans `.env`, le README ou un fichier versionné.

## 6. Archive append-only

```bash
docker compose run --rm archive-setup    # AVANT le 1er démarrage de l'app
```

- [ ] Compte `apsys_qr_archive_admin` (`.env.archive`), jamais root.
- [ ] L'app n'a **aucun droit** sur `apsys_qr_archive` (vérifié par le modèle de privilèges).

## 7. Base miroir publique

```bash
docker compose run --rm mirror-migrate upgrade          # schéma miroir (historique Alembic séparé)
docker compose run --rm mirror-migrate validate-schema
```

- [ ] La synchro **données** est faite par l'intranet (pas par `mirror-migrate`) :
      automatique ~60 s après le démarrage puis toutes les
      `APSYS_MIRROR_SYNC_INTERVAL_HOURS` (24 h par défaut), ou manuellement via
      Réglages → fiche publique / synchronisation SQL (« Synchroniser maintenant »).

## 7bis. Base portail client (espace client) — optionnel

Uniquement si `APSYS_PORTAL_DB_*` est renseigné (portail client activé).
Procédure complète, scénario de validation terrain et rollback :
**`docs/database/PORTAL_CLIENT_OPERATIONS.md`**.

```bash
docker compose run --rm portal-migrate upgrade          # schéma portail (historique Alembic séparé)
docker compose run --rm portal-migrate validate-schema
```

- [ ] Comptes SQL `apsys_portal_public` / `apsys_portal_admin` / `apsys_portal_migrator`
      provisionnés (§3 ci-dessus inclut déjà le modèle §7 de
      `01_create_accounts.sql.example`).
- [ ] `apsys-qr-public` refuse de démarrer si le schéma portail n'est pas à
      `head` (F6 étendue) — vérifier les logs après redéploiement si le
      conteneur ne devient pas `healthy`.
- [ ] Créer une entreprise + un compte de test + attribuer un produit de test,
      puis dérouler le scénario terrain complet avant d'ouvrir à un vrai client.

**Mission « rattachement automatique portail ↔ fiches client »** (migration
portail **0002**, incluse dans le `portal-migrate upgrade` ci-dessus dès que
le code de la mission est déployé) : ajoute le rattachement de fiches client
et l'auto-grant post-synchro (aucune étape de déploiement supplémentaire —
même commande `portal-migrate upgrade`, même compte SQL). Elle ajoute aussi la
publication des **bons de livraison au miroir** (migration **miroir 0004** —
voir §7 ci-dessus, `mirror-migrate upgrade` couvre déjà cette révision) et un
réglage opt-in (écran **Réglages Logistique** depuis le lot P5 — historiquement
sur Sync SQL) sans lequel rien n'est publié. Détail complet
(exploitation du rattachement, réglage BL, dépannage dédié) :
**`docs/database/PORTAL_CLIENT_OPERATIONS.md`** §3bis/§3ter/§6.

## 7ter. Base Legacy (historique numéros de série) — optionnel

Uniquement si `APSYS_LEGACY_DB_*` est renseigné (import/consultation Legacy
activés). Procédure complète, scénario de validation terrain et rollback :
**`docs/database/LEGACY_DB_OPERATIONS.md`**.

```bash
docker compose build                                    # ⚠️ TOUTES les images (openpyxl)
docker compose run --rm legacy-migrate upgrade           # schéma Legacy (historique Alembic séparé)
docker compose run --rm legacy-migrate validate-schema
```

- [ ] Comptes SQL `apsys_legacy_app` / `apsys_legacy_migrator` provisionnés
      (§3 ci-dessus inclut déjà le modèle §8 de `01_create_accounts.sql.example`).
- [ ] `apsys-qr` (intranet) refuse de démarrer si le schéma Legacy n'est pas à
      `head` (F6 étendue) — vérifier les logs après redéploiement si le
      conteneur ne devient pas `healthy`.
- [ ] Importer un premier classeur `.xlsx`/`.xlsm` de test (Import Legacy,
      superadmin), vérifier la consultation (tous rôles) et le signalement
      d'erreur, puis dérouler le scénario terrain complet avant d'importer les
      classeurs réels du PO.

## 8. Démarrage des services

```bash
docker compose up -d apsys-qr apsys-backup
docker compose -f docker-compose.yml -f docker-compose.public.yml up -d --build apsys-qr-public
docker compose ps        # tous "running (healthy)"
```

## 9. Vérifications `/health`

- [ ] Intranet (depuis le NAS — le port 8000 est lié à `127.0.0.1` par défaut) :

```bash
curl -fsS http://127.0.0.1:8000/health
# attendu : {"status":"ok","database":"ok"}
```

- [ ] Public (conteneur, port 8081 lié à `127.0.0.1` par défaut) :

```bash
curl -fsS http://127.0.0.1:8081/health
# attendu : {"status":"ok","database":"mirror_ok"}
```

- [ ] En cas d'échec : `docker compose logs --tail 40 apsys-qr` (ou `apsys-qr-public`).
      Un schéma en retard bloque le démarrage → rejouer §4 / §7.

## 10. Reverse proxy Synology + HTTPS

Chaîne cible (architecture validée, cf. `docs/ARCHITECTURE_BASE_MIROIR_PUBLIC_FREEPRO_GANDI.md`) :

```text
Internet → box (NAT TCP 443 seul) → DSM Reverse Proxy (HTTPS, certificat)
        → 127.0.0.1:8081 (apsys-qr-public) → base miroir (lecture seule)
```

- [ ] **Certificat** : DSM → Panneau de configuration → Sécurité → Certificat →
      Let's Encrypt pour `<domaine-public>` (renouvellement automatique).
- [ ] **Règle publique** : DSM → Panneau de configuration → Portail de connexion →
      Avancé → Proxy inversé : source `HTTPS <domaine-public>:443` → destination
      `http://localhost:8081`.
- [ ] `.env.public` : `FORWARDED_ALLOW_IPS=127.0.0.1` (le rate-limit voit la vraie IP
      visiteur via `X-Forwarded-For` posé par le proxy du même hôte — jamais `*`).
- [ ] **HTTPS intranet (décision PO 2026-07-09 : sous-domaine fourni par le NAS,
      via le DDNS Synology)** — l'intranet est servi en HTTPS par une seconde
      règle du reverse proxy DSM, sur `intranet.<nom-nas>.synology.me`
      (= `<host-intranet>` dans la suite du document). Le domaine public (zone
      Gandi) reste réservé à la fiche publique, rien n'y change.
      Pourquoi pas un nom 100 % local (`.lan`, `.local`) : aucun certificat
      public ne peut être émis pour un tel nom, et l'APK release ne fait
      confiance qu'aux CA système (`network_security_config` sans trust-anchors
      utilisateur) — une CA interne casserait le mobile.
      1. **DDNS Synology** : DSM → Panneau de configuration → Accès externe →
         DDNS → fournisseur `Synology` → enregistrer `<nom-nas>.synology.me`
         (compte Synology requis, gratuit).
      2. **Certificat wildcard** : DSM → Sécurité → Certificat → Ajouter →
         Let's Encrypt, en demandant le **wildcard** `*.<nom-nas>.synology.me`
         (proposé uniquement pour un DDNS Synology ; c'est lui qui couvre
         `intranet.<nom-nas>.synology.me` ; renouvellement automatique). Si
         l'option wildcard n'apparaît pas, mettre DSM à jour.
      3. **Résolution** : vérifier `nslookup intranet.<nom-nas>.synology.me`
         → doit répondre l'IP publique de la box. Depuis le LAN, l'accès passe
         alors par le NAT loopback de la box ; si ce loopback pose problème,
         installer le paquet **Synology DNS Server** et servir une zone locale
         `<nom-nas>.synology.me` avec `intranet` → IP LAN du NAS (déclarer alors
         le NAS comme DNS dans le DHCP de la box, avec un DNS secondaire public).
      4. **Règle proxy inversé** : source `HTTPS intranet.<nom-nas>.synology.me:443`
         → destination `http://localhost:8000`, avec **profil de contrôle d'accès
         DSM limité au LAN** ; `APSYS_ALLOWED_NETWORKS` reste la défense en
         profondeur applicative.
      5. **`.env`** : `APSYS_APP_BASE_URL` et `APSYS_PUBLIC_BASE_URL` en
         `https://intranet.<nom-nas>.synology.me`, ce nom ajouté à
         `APSYS_ALLOWED_HOSTS`, `APSYS_SECURE_COOKIES=true`,
         `APSYS_ENABLE_HSTS=true`. `APSYS_BIND_HOST` reste `127.0.0.1` : seul le
         proxy du NAS joint le port 8000.
      6. **Vérifier depuis le LAN** : `https://intranet.<nom-nas>.synology.me/health`
         → OK, cadenas valide (certificat wildcard).
      7. **Vérifier depuis l'extérieur (4G)** : même URL → accès refusé par le
         profil DSM (jamais l'application).
- [ ] Ports 80/443 : gérés par la box + DSM uniquement. Ne **jamais** créer de
      redirection box vers `8000`, `8081`, `3306`, `5000`, `5001`.

### 10.1 Plafond de taille de corps (durcissement C2)

L'application borne elle-même la taille des corps HTTP (middleware
`BodyLimitMiddleware`, `APSYS_MAX_REQUEST_BODY_BYTES` = **100 Mo** par défaut sur
l'intranet, `APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES` = **1 Mo** sur l'app publique).
Le reverse proxy DSM doit poser un plafond **cohérent** — sinon il coupe un
upload légitime AVANT l'application (erreur « 413 » côté proxy, sans message
métier), ou il laisse passer plus que l'application n'accepte.

- [ ] **Règle intranet** (`intranet.<nom-nas>.synology.me` → `localhost:8000`) :
      DSM → Proxy inversé → la règle → **Personnalisé (Custom Header)** ou fichier
      de conf nginx associé → `client_max_body_size 100m;` (= le plafond
      applicatif intranet, qui doit dépasser le plus gros upload légitime : vidéo
      d'asset public 80 Mo, import Legacy 30 Mo, PDF procédure 20 Mo, photo 8 Mo).
- [ ] **Règle publique** (`<domaine-public>` → `localhost:8081`) : depuis le lot
      SAV **S8**, l'app publique a **un seul upload** — le dépôt d'une demande de
      SAV depuis l'espace client (`POST /client/sav`, jusqu'à 4 photos de 8 Mo).
      → `client_max_body_size 40m;` (doit être ≥
      `APSYS_PORTAL_SAV_MAX_REQUEST_BODY_BYTES`, défaut **37 Mo**).
      ⚠️ Laisser `1m` ici FAIT ÉCHOUER le dépôt : le client reçoit un 413 **du
      proxy**, sans message métier, et la demande n'arrive jamais. L'application,
      elle, plafonne déjà par route : 1 Mo partout
      (`APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES`) **sauf** `/client/sav`.
- [ ] Après changement : rejouer un import Legacy réel (classeur de recette) et un
      upload de photo depuis l'APK → doivent **passer** ; un dépôt SAV portail avec
      4 photos réelles → doit **passer** ; un fichier volontairement trop gros →
      **413 propre** (JSON côté API, page côté web).

> Repère réseau (exemple, **jamais l'IP réelle du NAS**) : si un proxy amont
> ré-écrit vers le NAS, il pointe une adresse LAN du type `192.168.0.10` — valeur
> d'illustration uniquement ; l'IP réelle n'est jamais consignée dans le dépôt.

## 11. Vérifier que SEUL le public est exposé

Depuis l'**extérieur** du LAN (smartphone en 4G/5G, pas en Wi-Fi) :

- [ ] `https://<domaine-public>/health` → 200 `mirror_ok`.
- [ ] `https://<domaine-public>/p/<token-valide>` → fiche publique OK (HTTPS, cadenas).
- [ ] `https://<domaine-public>/product?sn=XXXXXXX` → **410** (« lien plus actif »).
- [ ] `https://<domaine-public>/login`, `/admin`, `/docs` → **404** (routes inexistantes
      dans l'app publique — elles ne sont même pas chargées).
- [ ] `http://<IP-publique>:8000` → timeout/refus (aucune redirection box).
- [ ] `http://<IP-publique>:3306`, `:5000`, `:5001`, `:8081` → timeout/refus.
- [ ] DSM (5000/5001) n'est **pas** l'application : il reste LAN-only, 2FA activée,
      pare-feu DSM actif.
- [ ] Aucun Adminer/phpMyAdmin exposé : aucun n'est défini dans les compose du projet ;
      si un conteneur de ce type existe par ailleurs sur le NAS, le supprimer ou le
      restreindre au LAN.
- [ ] Sur le NAS : `docker compose ps` → colonnes ports = `127.0.0.1:8000->8000` et
      `127.0.0.1:8081->8081` (ou IP LAN choisie), `db` **sans** port publié.

> Décision PO (2026-07-09) : **pas de réimpression des anciennes étiquettes `?sn=`**
> — leur réponse 410 est le comportement attendu et assumé.

## 12. Application mobile Android

- [ ] Build release avec l'URL HTTPS de l'intranet (le release **interdit le HTTP
      clair** et n'est pas debuggable) :

```powershell
.\gradlew.bat assembleRelease -PAPSYS_RELEASE_API_BASE_URL=https://<host-intranet>/
```

- [ ] En HTTPS, l'exception cleartext de
      `mobile-android/app/src/intranetRelease/res/xml/network_security_config.xml`
      (prévue pour un accès HTTP par IP LAN) devient inutile : laisser le
      placeholder tel quel, ne jamais y versionner d'adresse réelle.
- [ ] Installer sur un appareil réel connecté au **Wi-Fi du LAN**.
- [ ] Connexion utilisateur OK ; scan d'un QR produit (resolve-token) OK.
- [ ] Ne versionner ni keystore, ni mots de passe de signature, ni `local.properties`.

## 13. Scénario de validation terrain (bout en bout)

À dérouler intégralement sur l'environnement de production **avant** l'ouverture :

1. - [ ] **Créer des numéros de série** (web → Génération) : lot de test, étiquettes générées.
2. - [ ] **Affecter un produit** (référence/famille) à un numéro — au scan mobile ou au web.
3. - [ ] **Contrôle qualité** : dérouler les contrôles (mobile ou web `/quality`),
         y compris un échec + reprise pour vérifier le workflow.
4. - [ ] **Fin de fabrication** : compléter la fiche (champs globaux + spécifiques),
         valider → fiche `FAB-xxxxxx` persistée + PDF.
5. - [ ] **Mise en stock** : statut/emplacement mis à jour (« Produit fabriqué »).
6. - [ ] **Créer un bundle** (n° de commande) avec les produits en stock.
7. - [ ] **Expédition / bon de livraison** : créer le BL (produits + bundles), expédier →
         statut « Expédié ».
8. - [ ] **Synchronisation miroir** : Réglages → synchronisation SQL → « Synchroniser
         maintenant » ; vérifier le statut/compteurs affichés (dernière synchro OK).
9. - [ ] **Scanner le QR public** du produit de test depuis un téléphone **en 4G**.
10. - [ ] **Fiche publique** : contenu conforme aux champs cochés (et plaque
          signalétique si configurée) ; rien d'interne ne fuit.
11. - [ ] **Bouton SAV** : présent et pointant vers le contact SAV configuré
          (Réglages → fiche publique / référentiel famille) ; test d'un envoi réel.
12. - [ ] **Bundle public** : scanner le QR du bundle (`/b/{token}`) → liste conforme.
13. - [ ] **Mobile réel** : re-dérouler 2→7 entièrement depuis l'APK sur device.

## 14. Sauvegardes

Le service `apsys-backup` tourne en continu (dump quotidien) :

- jusqu'à 5 dumps compressés selon la configuration : principale + archive +
  miroir + portail + legacy, `--single-transaction` ;
- manifeste SHA-256 par session de dump ;
- rétention locale 7 j (volume `app-backups`), copie « offsite » 30 j vers
  `APSYS_BACKUP_OFFSITE_PATH` **uniquement si tous les dumps actifs sont OK** ;
- reprise après échec (ticket #96) : un cycle où au moins une base est en
  ECHEC est retenté après 5 min au lieu de 24 h (log `BACKUP RETRY n/11`),
  au plus 12 cycles en échec consécutifs (~1 h) ; ensuite retour à l'attente
  de 24 h (log `BACKUP RETRY ABANDON`). Couvre le redémarrage du NAS où le
  backup démarre avant MariaDB ;
- tout échec est visible en stderr (logs du conteneur) **et** dans le Journal
  des bugs (watchdog, ci-dessous).

**Écriture des dumps — incident NAS 2026-07-22.** Le durcissement
(`cap_drop: ALL`) privait root de `CAP_DAC_OVERRIDE` : impossible d'écrire
dans `/backups` (mountpoint du volume possédé 100:101) et `/offsite` (bind
mount créé sans bit d'écriture) → dumps en « Permission denied » silencieux
depuis l'activation. Depuis v1.24.0 :

- le compose réintroduit la **seule** capability `DAC_OVERRIDE` sur ce seul
  service (justification en commentaire du compose ; le reste du durcissement
  est inchangé) : **aucun chown/chmod manuel** n'est requis sur une
  installation neuve ;
- une sonde d'écriture fail-fast fait sortir le conteneur si `/backups` n'est
  pas inscriptible : un service en boucle **« Restarting »** dans
  `docker compose ps` signifie `/backups` non inscriptible (voir ses logs) ;
- watchdog applicatif : l'intranet contrôle toutes les heures (premier
  contrôle à +15 min) l'âge du dernier `main-*.sql.gz` du volume ; au-delà de
  `APSYS_BACKUP_WATCHDOG_MAX_AGE_HOURS` (défaut 26 h, 0 = désactivé), un
  événement système **catégorie `backup`** apparaît dans le Journal des bugs,
  groupé par empreinte (une entrée, compteur d'occurrences).

- [ ] Vérifier le premier cycle :

```bash
docker compose ps apsys-backup                  # attendu : Up — PAS « Restarting »
docker compose logs --tail 20 apsys-backup      # attendu : "Backup+offsite OK ..."
docker compose exec apsys-backup ls -lh /backups /offsite
```

- [ ] Pointer `APSYS_BACKUP_OFFSITE_PATH` vers un **vrai** support hors-hôte
      (partage NFS/CIFS monté, ou dossier repris par Hyper Backup vers support
      externe/cloud). Le défaut `./backups-offsite` reste sur le même disque.
- [ ] L'archive append-only (`apsys_qr_archive`) est le second filet : chaque écriture
      de la principale y est recopiée par trigger (cf. `docs/database/ARCHIVE_BACKUP.md`).

## 15. Test de restauration (à faire AVANT l'ouverture, puis périodiquement)

Toujours restaurer dans une base **neuve** — jamais d'écrasement direct de la principale.

```bash
# 1. Choisir un dump et vérifier son intégrité
docker compose exec apsys-backup sh -lc 'ls /backups/main-*.sql.gz && cd /backups && sha256sum -c manifest-<ts>.sha256'

# 2. Restaurer dans une base jetable
docker compose exec db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" \
  -e "CREATE DATABASE apsys_qr_restore CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
docker compose exec apsys-backup sh -lc 'gunzip -c /backups/main-<ts>.sql.gz' \
  | docker compose exec -T db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" apsys_qr_restore

# 3. Contrôler (comptes de lignes cohérents), puis supprimer la base de test
docker compose exec db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" \
  -e "SELECT COUNT(*) FROM apsys_qr_restore.Serial_Number;"
docker compose exec db mariadb -u root -p"$MYSQL_ROOT_PASSWORD" -e "DROP DATABASE apsys_qr_restore;"
```

- [ ] Variante « retour à une date » depuis l'archive append-only :
      `docker compose run --rm archive-restore --target-db apsys_qr_restored --at "YYYY-MM-DD HH:MM:SS"`
      (détails : `docs/database/ARCHIVE_BACKUP.md`). La promotion d'une base restaurée
      est toujours **manuelle**.

## 15bis. Rollback (mise en production échouée — mission durcissement C0→C8)

Ordre EXACT si la mise à jour vers cette version échoue et qu'il faut revenir
à l'état précédent. À dérouler dans CET ordre (arrêter avant de migrer en
arrière — jamais l'inverse) :

1. **Arrêter les applications** (jamais la base pendant qu'une app tourne
   dessus) :

   ```bash
   docker compose stop apsys-qr apsys-qr-public
   ```

2. **Downgrade Alembic — chaîne principale, dans l'ordre inverse d'upgrade**
   (retire `0023` puis `0022` ; la table `document_counters` disparaît, les
   documents déjà émis — BL/fiches/bundles — restent INTACTS, seul le
   compteur mission C est retiré) :

   ```bash
   docker compose run --rm migrate downgrade 0021_roles_permissions
   docker compose run --rm migrate current      # confirmer 0021
   ```

   ⚠️ Si la version précédente est ANTÉRIEURE à la mission RBAC (avant
   `0021`), continuer le downgrade vers la révision cible exacte de cette
   version-là — ne jamais deviner, se référer au CHANGELOG de la version
   restaurée pour la révision Alembic attendue à cette date.

3. **Chaînes mirror/portal/legacy : AUCUNE migration n'a été ajoutée par
   cette mission (C0→C8)** — rien à downgrader sur ces 3 chaînes
   spécifiquement pour CE rollback. Ne les toucher que si la version
   restaurée est antérieure à leur propre dernière migration (cas rare, se
   référer à leur historique respectif : `docs/database/LEGACY_DB_OPERATIONS.md`,
   `docs/database/PORTAL_CLIENT_OPERATIONS.md`).

4. **Retour à l'image Docker précédente** (tag de la version restaurée — le
   registre/build local doit avoir conservé l'image ou son Dockerfile à ce tag) :

   ```bash
   git checkout <tag-version-precedente>    # ex. v1.18.0, AVANT la mission
   docker compose build                     # ⚠️ TOUTES les images — piège connu
                                             # (une dépendance/un modèle Python
                                             # non repris par une image non
                                             # reconstruite fait échouer la
                                             # migration ou, pire, la valide
                                             # silencieusement en retard —
                                             # cf. §4 et recette 1.0.0)
   ```

5. **Si le downgrade Alembic seul ne suffit pas** (corruption, données
   incohérentes) : restaurer depuis un dump AVANT la mise à jour — dérouler
   la procédure **§15** (« Test de restauration ») avec le dump le plus
   récent antérieur au déploiement, PUIS reprendre à l'étape 4 ci-dessus.
   Ne JAMAIS promouvoir une base restaurée sans vérification manuelle des
   comptes de lignes clés (produits, BL, fiches, bundles, comptes portail).

6. **Redémarrer** :

   ```bash
   docker compose up -d apsys-qr apsys-backup
   docker compose -f docker-compose.yml -f docker-compose.public.yml up -d apsys-qr-public
   docker compose ps                         # tous "running (healthy)"
   curl -fsS http://127.0.0.1:8000/health    # {"status":"ok","database":"ok"}
   ```

- [ ] Piège connu (répété du §4/§7ter, RE-confirmé ici car c'est la cause la
      plus fréquente d'un rollback qui échoue à son tour) :
      **`docker compose build` reconstruit TOUTES les images AVANT toute
      commande `migrate`** — sauter cette étape après un `git checkout` en
      arrière laisse tourner du code NEUF sur une image ANCIENNE (ou
      l'inverse), symptôme typique : le conteneur ne devient jamais
      `healthy`, ou pire, démarre en silence sur un schéma désynchronisé.
- [ ] Le validateur de configuration fail-closed (§4bis) s'applique aussi au
      ROLLBACK : si la version restaurée est antérieure à sa mise en place
      (avant C3, `<v1.21.0`), il est absent — le démarrage ne le vérifiera
      pas, revenir aux vérifications manuelles de cette version-là.

## 16. CI et vérifications locales

Workflows GitHub Actions en place (aucune action requise, vérifiés le 2026-07-09) :

| Workflow | Job | Contrôles |
|---|---|---|
| `.github/workflows/ci.yml` | `lint-and-test` | Ruff, `compileall`, pytest (Testcontainers MariaDB), couverture (`pytest-cov`, artefact `coverage-report`, pas de seuil bloquant — durcissement C7) |
| `.github/workflows/ci.yml` | `mypy-new-layers` | `mypy --strict` ciblé sur les nouvelles couches C1/C4 (idempotence, batchs mobile, curseur pagination, compteurs, validateur config prod) — durcissement C7, indépendant du job principal |
| `.github/workflows/security.yml` | — | gitleaks, pip-audit, Trivy (binaire direct, bloquant sur CRITICAL, exceptions `.trivyignore`), Bandit (MEDIUM+) |

Vérification locale minimale avant tout déploiement :

```bash
python -m ruff check .
python -m compileall app tests scripts
python -m pytest
```

> **Docker requis pour la suite complète** : les tests d'intégration utilisent
> Testcontainers (MariaDB). Sans démon Docker actif, ils s'auto-skippent
> (`tests/conftest_mariadb.py`) — la suite passe mais ne couvre alors que l'unitaire.

## 17. Audit de séparation intranet / public — constats (2026-07-09)

Vérifié dans le code à cette date, **aucune correction nécessaire** :

- ✅ L'app publique est une application dédiée (`app/public_main.py`) qui n'importe
  aucun router intranet : ses seules routes sont `/`, `/lookup` (410), `/health`,
  `/p/{token}`, `/product` (410), `/b/{token}`, `/bundle` (410), `/public-assets/…`
  et `/static`. Pas de `/docs` ni `/redoc`.
- ✅ Aucune connexion à la base principale côté public : moteur miroir uniquement
  (`app/domain/public_mirror.py`), identifiants principaux absents de `.env.public`,
  et même le journal d'erreurs public n'écrit pas en base principale (F3).
- ✅ Démarrage refusé (F6) si la base miroir n'est pas configurée ou pas à jour
  (validation lecture seule `validate_mirror_schema`).
- ✅ Compte SQL public **lecture seule** (`apsys_qr_public_reader`, `GRANT SELECT`
  sur `apsys_qr_mirror.*` uniquement — `database/provisioning/01_create_accounts.sql.example`).
- ✅ Anti-énumération : accès par jeton opaque validé en format + rate-limit ;
  tous les anciens chemins par numéro de série répondent **410**.
- ✅ Assets internes (easter egg `app/static_internal/`) : jamais montés par
  `public_main` **et** supprimés physiquement de l'image publique
  (`Dockerfile`, étage `public`, `rm -rf /app/app/static_internal`).
- ✅ Réseau Compose : `db` sans port publié ; `8000` et `8081` liés à `127.0.0.1`
  par défaut (`APSYS_BIND_HOST` / `APSYS_PUBLIC_BIND_HOST`) ; pas d'Adminer ;
  conteneurs `read_only`, `cap_drop: ALL`, `no-new-privileges`.
- ✅ En-têtes de sécurité + TrustedHost + rate-limit publics ; `--proxy-headers`
  restreint à `FORWARDED_ALLOW_IPS` (défaut `127.0.0.1`).

## 18. Points restant à vérifier manuellement avant ouverture publique

1. - [ ] **HTTPS intranet** (décision PO 2026-07-09 : DDNS Synology) : dérouler
         la procédure du §10 (DDNS `<nom-nas>.synology.me`, certificat wildcard
         Let's Encrypt, règle proxy + profil d'accès LAN, bascule des URL en
         HTTPS), puis builder l'APK release sur
         `https://intranet.<nom-nas>.synology.me/`.
2. - [ ] **DNS public** : enregistrement `A` du `<domaine-public>` → IP publique ;
         le domaine réel ne vit que dans les `.env` du NAS (jamais dans le dépôt).
3. - [ ] **Test d'exposition réel** depuis l'extérieur (§11) après configuration box.
4. - [ ] **Recette APK terrain** sur appareil réel (statut actuel :
         `docs/ai/DECISION_GO_NOGO_APK.md` = NO-GO tant que la recette terrain
         n'est pas déroulée).
5. - [ ] **Copie hors-hôte réelle** des sauvegardes (Hyper Backup ou partage distant)
         + un test de restauration complet (§15) documenté.
6. - [ ] **Durcissement DSM** : 2FA admin, pare-feu DSM limité au LAN pour 5000/5001,
         compte `admin` par défaut désactivé, mises à jour DSM.
7. - [ ] **Rotation des secrets** si des `.env` de test ont circulé (banc local,
         démos) — aucun secret de test ne doit être réutilisé en production.
8. - [ ] **Finalisation historique git** : le force-push du nettoyage d'historique
         (IP NAS) reste à faire par le PO (`docs/scrub-ip-nas/`).
9. - [ ] **Décision PO** : reset du versioning à `1.0.0` (Python + mobile) au
         moment du lancement.
10. - [ ] **Portail client** (espace client, mission dédiée) : si activé, dérouler
          le scénario de validation terrain complet de
          `docs/database/PORTAL_CLIENT_OPERATIONS.md` §3 (entreprise/compte/
          attribution de test, isolation inter-clients, absence de série en URL)
          avant d'ouvrir l'accès à un vrai client.

---

## Rappel des interdits (résumé)

| Interdit | Pourquoi |
|---|---|
| NAT box vers 8000 / 3306 / 5000 / 5001 | Intranet, MariaDB et DSM ne sont jamais exposés |
| `FORWARDED_ALLOW_IPS=*` | Spoofing d'IP depuis Internet (rate-limit contourné) |
| `APSYS_ALLOWED_NETWORKS=0.0.0.0/0` | Ouvre l'intranet à tout Internet |
| Rejouer un SQL de `docs/archive/sql-legacy/` | Source concurrente d'Alembic (schéma corrompu) |
| `--workers > 1` sans Redis | Rate-limit en mémoire par processus |
| Secrets / domaine réel / IP réelle dans le dépôt | Dépôt consultable — tout passe par les `.env` du NAS |
