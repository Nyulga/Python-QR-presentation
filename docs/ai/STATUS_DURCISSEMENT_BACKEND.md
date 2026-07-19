# STATUS — Mission C : Durcissement backend (hardening/backend-post-rbac)

> Tenu à jour par **chaque session** (coordinateur et exécuteurs) à la fin de son
> intervention. Fiche mission : `docs/ai/missions/MISSION_DURCISSEMENT_BACKEND.md` ·
> briefs : `docs/ai/BRIEFS_LOTS_DURCISSEMENT.md`.

## Règles de la mission (rappel exécuteurs)

Cf. `BRIEFS_LOTS_DURCISSEMENT.md` §« Règles communes ». Résumé : worktree
`D:/hardening-backend` uniquement, branche `hardening/backend-post-rbac`,
un seul exécuteur à la fois, bump patch (C0) / minor (C1-C8), suite pytest
complète AVEC Docker exigée en DoD, migrations 0022+ (principale) et prochain
numéro propre par chaîne mirror/portal/legacy, push fait par le coordinateur
après revue.

## Avancement

| Lot | Contenu | Modèle | Statut | Version | Revue coordinateur |
|---|---|---|---|---|---|
| C0 | Baseline et audit différentiel | Sonnet 5 | ✅ livré 2026-07-17 | 1.18.1 | ✅ approuvé 2026-07-17 (sans correctif) |
| C1 | Numéros métier transactionnels | Opus 4.8 | ✅ livré 2026-07-17 | 1.19.0 | ✅ approuvé 2026-07-17 (sans correctif) |
| C2 | Limites requêtes et uploads | Opus 4.8 | ✅ livré 2026-07-17 | 1.20.0 | ✅ approuvé 2026-07-17 (2 correctifs coordinateur, v1.20.1) |
| C3 | Configuration prod et supply-chain | Sonnet 5 | ✅ livré 2026-07-18 | 1.21.0 | ✅ approuvé 2026-07-18 (sans correctif) |
| C4 | Contrats API mobile et performances | Opus 4.8 | ✅ livré 2026-07-18 | 1.22.0 | ✅ approuvé 2026-07-18 (1 correctif documentaire coordinateur) |
| C5 | Audit complet portail client | Opus 4.8 | ✅ livré 2026-07-18 | 1.22.1 | ✅ approuvé 2026-07-19 (2 correctifs documentaires coordinateur) |
| C6 | Legacy DB, imports et charge | Sonnet 5 | ✅ livré 2026-07-19 | 1.22.2 | ✅ approuvé 2026-07-19 (1 correctif documentaire coordinateur) |
| C7 | Qualité, couverture, observabilité | Sonnet 5 | ✅ livré 2026-07-19 | 1.23.0 | ✅ approuvé 2026-07-19 (2 correctifs coordinateur : borne de charge flaky + chiffres partition) |
| C8 | Recette et livraison | Sonnet 5 | ✅ livré 2026-07-19 | 1.23.1 | ✅ approuvé 2026-07-20 (2 correctifs mineurs coordinateur) — **MISSION TERMINÉE, PR unique ouverte par le coordinateur** |

## 1. Baseline outillée (2026-07-17, worktree `D:/hardening-backend` @ `00a6bf8`)

Environnement : `uv sync --extra dev` — 67 paquets dev résolus, install propre.

| Outil | Invocation | Résultat |
|---|---|---|
| Ruff | `uv run ruff check app scripts tests` | **All checks passed!** (0 erreur) |
| Bandit | `uv run bandit -r app -c pyproject.toml -ll` | **No issues identified** (Medium/High = 0 ; 23 Low + 7 `# nosec` dialecte préexistants hors seuil `-ll`, tous déjà documentés missions précédentes) |
| pip-audit | `uvx pip-audit -r <export uv dev sans -e .>` (CI utilise l'action `pypa/gh-action-pip-audit@v1.1.0`, invocation équivalente en local — `uv run pip-audit` indisponible : outil absent de `[project.optional-dependencies].dev`) | **1 vulnérabilité connue** : `pytest 8.4.2` → `PYSEC-2026-1845`, correctif en `9.0.3` (dépendance **dev uniquement**, aucune exposition en production) |
| Compilation | `uv run python -m compileall app scripts` | Propre, aucune erreur de syntaxe/bytecode |
| Suite pytest | `uv run pytest` (Docker Desktop actif, testcontainers MariaDB) | **Voir §1.1** |

### 1.1 Résultat pytest complet

**Deux exécutions**, la première contaminée par ma propre contention Docker,
la seconde isolée et conforme à la DoD :

| Run | Contexte | Résultat | Durée |
|---|---|---|---|
| 1 | Lancée en tâche de fond PENDANT que je rejouais en parallèle 4× le test de concurrence portail (§1.2), lui-même testcontainers — deux suites Docker-lourdes simultanées sur la même machine | **950 passed, 29 skipped, 0 failed** | 39 min 57 (2397.52s) |
| 2 | **Isolée** (aucune autre commande Docker en parallèle) | **979 passed, 0 failed, 0 skipped** — reproduit EXACTEMENT la DoD de la mission B (979/0/0) | (numérotation exacte confirmée : `--collect-only` → 979 tests collectés ; run réel → exit code 0, zéro entrée `SKIPPED` sous `-rs`, cohérent avec 979/979 passés) |

**Conclusion C0** : la baseline reproductible du lot est le **run 2** (979
passed / 0 failed / 0 skipped). Le run 1 n'est **pas** une régression du
dépôt — c'est un artefact de contention Docker que j'ai moi-même provoqué en
lançant deux suites testcontainers en parallèle (leçon consignée : ne jamais
lancer un test/suite Docker supplémentaire pendant que la suite complète
tourne, même pour un rejeu ciblé comme §1.2). Aucune correction de code
requise ni appliquée.

### 1.2 Test flaky rejoué (consigne brief C0)

`tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
rejoué en isolation **4 fois** (au lieu de 3, la 1re série ayant chevauché en
partie le lancement de la suite complète en tâche de fond — contention Docker
volontairement documentée plutôt que dissimulée) :

| Run | Résultat | Détail |
|---|---|---|
| 1 | ✅ passed (185.85s) | — |
| 2 | ⚠️ **skipped** (129.75s) | `pytest.skip(f"Docker/MariaDB indisponible : {exc}")` — le test a son propre garde-fou auto-skip (`tests/test_portal_repositories.py:48-49`) ; échec de démarrage du conteneur MariaDB pendant que la suite complète (elle-même testcontainers) tournait en parallèle dans une autre invocation `pytest` sur la même machine Docker — **contention de ressources, pas une flakiness du test lui-même** |
| 3 | ✅ passed (100.20s) | — |
| 4 | ✅ passed (94.32s) | — |

**Conclusion C0** : 3/4 passed, 1/4 skip pour cause documentée et non liée à la
logique testée (le test verrouille bien « exactement 1 gagnant » quand il
s'exécute réellement — cf. mémoire mission portail 2026-07-11, 8 threads
`threading.Barrier`). Pas de preuve de flakiness fonctionnelle sur cet
échantillon. Recommandation pour C5 (qui réutilise ce test) : l'exécuter seul,
jamais en parallèle d'une autre suite Docker-lourde.

## 2. Inventaire des surfaces

### 2.1 Routes FastAPI par routeur, garde et permission RBAC

Table exhaustive déjà produite par le Lot R2 de la mission B :
`docs/ai/missions/ANNEXE_ROUTE_PERMISSION_R2.md` — **revérifiée par grep
exhaustif** (`permission="..."` sur `app/`, ~140 occurrences) le 2026-07-17 :
**toujours exacte**, aucune dérive de fichier:ligne détectée entre l'annexe et
l'état réel v1.18.0. Résumé par routeur :

- **Web** (`app/web/routes/`, 24 fichiers) : gardes `require_web_user(...,
  permission=...)` sur toutes les routes protégées. Permissions couvertes :
  `scan.utiliser`, `produits.consulter/creer/modifier/exporter/corbeille`,
  `referentiel.gerer`, `produits.importer` (superadmin-only, D5),
  `qc.effectuer/administrer`, `fabrication.valider`, `logistique.expedier/administrer`,
  `series.generer`, `reglages.modifier/systeme`, `legacy.consulter/administrer`,
  `journal.consulter`, `utilisateurs.gerer`, `roles.gerer`, `facturation.gerer`,
  `portail.administrer`.
- **API mobile** (`app/api/routes/`, 8 fichiers + `mobile/` sous-paquet 3
  fichiers) : `require_api_user(..., permission=...)`. `POST /mobile/login`
  (fichier `auth.py:37-72`) utilise un chemin dédié (pas de garde
  générique — vérification mot de passe factice anti-énumération A21 avant le
  contrôle `mobile.acces`, cf. §2.2). `GET /mobile/me` → `mobile.acces`.
  Préférences personnelles (layout, mot de passe) → authentifié seul, pas de
  permission métier (inchangé R2).
- **Portail client** (`app/portal_web/routes.py`) : **hors RBAC principal** —
  authentification par session dédiée base `apsys_qr_portal`
  (`PortalSessionService`), pas de permission du registre `app/domain/permissions.py`.
  Administration intranet du portail (`app/web/routes/portal_admin.py`) EST
  dans le RBAC principal (`portail.administrer`, superadmin seul).
- **Mirror public** (`app/public_main.py`) : app FastAPI séparée, aucune
  authentification (fiches publiques anonymes par jeton opaque `/p/{token}`,
  `/b/{token}`) — hors périmètre RBAC par conception (LOT 4 QR jeton opaque).
- **Legacy** : consultation (`legacy_consult.py`) → `legacy.consulter`
  (SCAN) ; administration import/suppression (`legacy_admin.py`) →
  `legacy.administrer` (superadmin seul, aucun rôle seedé, D5 respectée).

### 2.2 Routes acceptant un corps et état de leurs bornes

| Route / point d'entrée | Type de corps | Borne actuelle | Fichier:ligne |
|---|---|---|---|
| `/api/products/legacy/*` import Legacy (xlsx/xlsm) | multipart | **Bornée** : `upload.read(legacy_upload_max_bytes + 1)` puis rejet si dépassé (30 Mo) | `app/web/routes/legacy_admin.py:90-93` |
| Import catalogue (référentiel) | multipart CSV/XLSX | **Bornée** : `upload.read(csv_max_bytes + 1)` puis rejet (1 Mo) | `app/web/routes/referentiel.py:274-275` |
| Photos BL web (`/logistique/.../photos`) | multipart (plusieurs fichiers) | **NON bornée en lecture** : `content = await upload.read()` — lecture intégrale en mémoire AVANT tout contrôle ; la borne (`MAX_PHOTO_BYTES` 8 Mo) n'est vérifiée qu'**après** en aval (`len(image) > self.MAX_PHOTO_BYTES`) | `app/web/routes/logistique.py:450` (lecture) → `app/domain/repositories/delivery_note.py:141,162` (contrôle a posteriori) |
| Photos BL mobile (`/mobile/logistique/.../photo`) | multipart | **NON bornée en lecture**, même schéma (lecture intégrale puis contrôle en aval) | `app/api/routes/mobile/logistique.py:249` |
| PDF procédure QC (upload admin) | multipart | Contrôle a posteriori seulement (`MAX_PROCEDURE_PDF_BYTES` 20 Mo, vérifié après lecture complète) | `app/domain/repositories/quality_rules.py:387,398` |
| Logo/plaque paramètres (`/settings/nameplate-identity`) | multipart image | **NON bornée en lecture** : `content = await upload.read()` sans limite explicite avant traitement | `app/web/routes/settings.py:60` |
| Assets publics (fiche publique, logos famille) | — (lecture, pas upload direct utilisateur) | Bornes déclarées `max_bytes` (5/20/80 Mo selon type) mais contrôle après lecture complète (`len(content) > max_bytes`) | `app/domain/public_assets.py:87-108,287-288` |
| `POST /api/mobile/login` (avant authentification) | JSON/CSV/form via `request_data()` | **AUCUNE borne** : `await request.body()` intégral, décodage UTF-8, AVANT le rate-limit (`_login_guard.allow`) et AVANT toute vérification de mot de passe — accessible à un client anonyme | `app/api/routes/request_parsing.py:19-20` appelé depuis `app/api/routes/auth.py:37-39` |
| Toutes les autres routes `request.form()`/`request.json()` (CSRF, formulaires web) | form/JSON | **AUCUNE borne applicative explicite** ; dépend uniquement des limites par défaut de Starlette/serveur ASGI (aucune config `max_upload_size` trouvée) | ~35 occurrences `await request.form()` dans `app/web/routes/` et `app/api/routes/` |
| **Aucune limite globale de corps HTTP** | — | Confirmé : aucun middleware de limite de taille dans `app/main.py` (middlewares présents : `SecurityHeadersMiddleware`, `PrivateNetworkMiddleware`, `SessionMiddleware`, `TrustedHostMiddleware`, `CORSMiddleware`) — aucun n'impose de plafond de `Content-Length` ni de flux chunké | `app/main.py:110-125` |

**Constat C0 (pour C2)** : les bornes existantes de la mission A
(`csv_max_bytes+1`, `legacy_upload_max_bytes+1`) restent en place et sont les
SEULES à borner la lecture EN AMONT (avant de charger le contenu en mémoire).
Toutes les autres surfaces (photos BL web/mobile, PDF procédure, logo/plaque,
assets publics) ne bornent qu'**après** avoir lu l'intégralité du flux —
protection contre le stockage d'un fichier trop gros, pas contre l'épuisement
mémoire par un flux volumineux. `/api/mobile/login`, accessible sans
authentification, n'a aucune borne du tout.

### 2.3 Les 4 bases et leurs chaînes de migrations

| Base | Chaîne Alembic | Dernière migration | Tables requises (validées au démarrage, lecture seule) |
|---|---|---|---|
| Principale (`apsys_qr_*`, défaut) | `alembic/versions/` | **`0021_roles_permissions.py`** (Revises 0020) — durcissement commence à **0022** | 27 tables (`REQUIRED_MAIN_TABLES`, `app/core/schema_validation.py:34-64`) : dont `users`, `roles`, `role_permissions` (RBAC v1.18.0), `Serial_Number`, `bundles`/`bundle_items`, `manufacturing_sheets`, `delivery_notes`, `security_events`, `user_bug_reports`. Tables interdites (CMS retiré) : `cms_contents`, `cms_media` |
| Mirror public (`apsys_qr_mirror`) | `alembic/mirror/versions/` | **`0003_mirror_bundle_public_token.py`** — prochain numéro propre : **0004** | 3 tables (`REQUIRED_MIRROR_TABLES:69-75`) : `mirror_public_product_sheets`, `mirror_public_bundles`, `mirror_public_family_assets` |
| Portail client (`apsys_qr_portal`) | `alembic/portal/versions/` | **`0001_portal_initial_schema.py`** — prochain numéro propre : **0002** | 5 tables (`REQUIRED_PORTAL_TABLES:79-87`) : `portal_organizations`, `portal_accounts`, `portal_sessions`, `portal_asset_access`, `portal_audit_logs` |
| Legacy (`apsys_qr_legacy`) | `alembic/legacy/versions/` | **`0001_legacy_initial_schema.py`** — prochain numéro propre : **0002** | 3 tables (`REQUIRED_LEGACY_TABLES:91-97`) : `legacy_imports`, `legacy_rows`, `legacy_upload_staging` |

**Validation au démarrage** : `app/core/schema_validation.py` compare la
révision Alembic enregistrée en base (`alembic_version`) au *head* du dossier
de révisions — lecture seule, refus de démarrer si dérive (mission Alembic
source de vérité, PR #6). Points d'entrée croisés : app principale valide la
base principale au lifespan ; app publique (`app.public_main`) valide mirror
+ portail (si configuré) au lifespan ; 3 scripts CLI dédiés
(`db_migrate.py`/`mirror_migrate.py`/`portal_migrate.py`) exposent chacun une
action `validate-schema`. Aucune connexion croisée entre bases au niveau
applicatif (isolation par construction — vérification approfondie multi-
tenant/isolation réservée au Lot C5 pour le portail, C6 pour la Legacy).

## 3. Audit différentiel de la fiche mission

Chaque affirmation des « Points d'ancrage vérifiés » (fiche, lignes 23-39) et
des lots C1-C8 re-vérifiée sur l'état réel v1.18.0 (`00a6bf8`), le 2026-07-17.

| # | Affirmation de la fiche | Verdict | Détail |
|---|---|---|---|
| Ancrage 1 | C1 confirmé : 3 générateurs `COUNT(*)` — `delivery_note.py:30`, `manufacturing_sheet.py:28`, `bundle.py:20` | **CONFIRMÉ** | Grep direct : les 3 lignes exactes contiennent toujours `select(func.count()).select_from(...)` suivi de `+1` implicite dans la génération du numéro. Aucune régression depuis l'audit du 2026-07-16. |
| Ancrage 2 | C5 : portail revu multi-agents avant merge PR #41, 8 bugs corrigés dont TOCTOU d'attribution (test de concurrence) | **CONFIRMÉ (spot-check)** | `SELECT ... FOR UPDATE` toujours présent (`app/domain/portal_repositories/portal_asset_access.py:132-146`) ; `revoke()` filtre toujours `organization_id` dans le `WHERE` (`portal_asset_access.py:211-226`). Les 6 autres correctifs (IntegrityError capture, filter_int, mot de passe temporaire keyé, 3 UX) **non revérifiés en détail dans ce lot** — audit complet exhaustif = mandat explicite du Lot C5, pas du C0 (la fiche elle-même le précise : « C5 part de ces conclusions »). |
| Ancrage 3 | Déjà acquis mission A : `uv.lock` tracké ; lectures bornées `csv_max_bytes+1` catalogue/legacy ; `openpyxl>=3.1,<4` épinglé | **CONFIRMÉ** | `git ls-files` liste `uv.lock` ; `referentiel.py:274` et `legacy_admin.py:90` bornent bien en `max+1` ; `pyproject.toml:25` = `openpyxl>=3.1,<4`. |
| Ancrage 4 | C3 : demande CI Trivy existante, non tracké côté PO | **ÉVOLUÉ** | Le brief C0 (2026-07-17) indique déjà que `DEMANDE_CI_FIX_TRIVY.md` est RÉSOLUE côté action GitHub (Trivy installé en direct) MAIS l'installation `curl \| sh` reste non épinglée et sans vérification de checksum. **Reconfirmé tel quel** (`security.yml:63-66`) : install par script distant non épinglé, aucun `sha256sum`. Écart réel à traiter en C3, pas un simple report de fiche obsolète. |
| Ancrage 5 | Baseline post-merges à établir ; à la date de la fiche (v1.9.0) : 775 tests, ruff 0 | **ÉVOLUÉ** | Attendu (fiche datée mission A, avant B). Baseline réelle post-RBAC (v1.18.0) = voir §1 : ruff 0 confirmé, nombre de tests voir résultat pytest §1.1 (référence DoD mission B = 979 passed/0 failed/0 skipped). |
| Lot C0 | Rebaser sur main post-RBAC, inventaire, lancer les 5 outils + pytest, créer STATUS, aucune correction | **CONFIRMÉ (ce lot)** | Worktree déjà sur `00a6bf8` (post-merge PR #48) dès l'ouverture de la mission — aucun rebase nécessaire. Inventaire et outils : §1-2 ci-dessus. Zéro correction appliquée (conforme interdiction du brief). |
| Lot C1 | 3 générateurs `COUNT(*)+1` à corriger, compteur SQL monotone + verrou transactionnel | **CONFIRMÉ (cible toujours valide)** | Rien n'a changé sur ces 3 fichiers depuis le cadrage — le lot C1 peut démarrer sur les lignes annoncées sans réajustement. |
| Lot C2 | Limites requêtes/uploads à généraliser, aucune limite globale actuelle | **CONFIRMÉ** | §2.2 : confirmé qu'aucun middleware ne borne le corps HTTP globalement, et que plusieurs surfaces (photos BL, logo, PDF, `/mobile/login`) ne sont pas bornées EN AMONT de la lecture. |
| Lot C3 | Config prod fail-closed à ajouter ; `uv sync --frozen` ; Trivy à épingler ; pytest à mettre à jour (avis en cours) | **CONFIRMÉ + PRÉCISÉ** | pip-audit confirme l'avis pytest : `PYSEC-2026-1845` (fix 9.0.3), dépendance dev uniquement. Existant : `scripts/validate_production_config.py` déjà présent (mission portail, mais son périmètre exact face à HTTPS/cookies/secrets/réseaux reste à vérifier par l'exécuteur C3 — non audité en détail ici, hors mandat C0 qui est un audit de SURFACE, pas un audit de conformité point par point de chaque validateur). |
| Lot C4 | Pagination `/api/mobile/products`, endpoints batch idempotents, contrat documenté | **CONFIRMÉ (cible toujours valide)** | `/api/mobile/products` (`app/api/routes/product.py:399-406`, permission `produits.consulter`) appelle `products.active_list()` sans aucun paramètre de pagination — liste complète non paginée confirmée. Décisions figées avec Codex dans `MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md` toujours présentes et non entamées. |
| Lot C5 | Portail à auditer en profondeur (angles listés dans la fiche) | **CONFIRMÉ (périmètre inchangé)** | Portail toujours en base séparée `apsys_qr_portal`, 3e chaîne Alembic isolée (§2.3). Aucun angle de la liste C5 traité par C0 au-delà du spot-check de l'ancrage 2. |
| Lot C6 | Legacy DB : isolation, bornes XLSX/CSV, pagination, requêtes non indexées | **CONFIRMÉ (cible toujours valide)** | Base `apsys_qr_legacy` toujours isolée en 3e chaîne (§2.3) ; bornes actuelles = `legacy_upload_max_bytes` (30 Mo) en taille SEULEMENT, aucune borne en nombre de lignes trouvée dans `legacy_admin.py` — reste un écart réel pour C6. |
| Lot C7 | Séparation tests, couverture CI, avertissements Starlette/httpx/Passlib | **NON AUDITÉ en détail** | Hors du périmètre outillage C0 (5 commandes de baseline) — un décompte des `DeprecationWarning` lors du run pytest sera visible dans le log complet (§1.1) mais leur traitement est le mandat C7, pas C0. |
| Lot C8 | Recette finale, migration depuis sauvegarde, rollback documenté | **NON APPLICABLE à ce stade** | Dernier lot de la mission, rien à vérifier en C0. |
| Points de réexamen | `/mobile/csv/import` sur `scan.utiliser` (candidat C4) | **CONFIRMÉ inchangé** | `app/api/routes/product.py:210-214` : toujours `permission="scan.utiliser"`. Arbitrage coordinateur R2 (2026-07-17, STATUS_ROLES_PERSONNALISABLES.md) déjà tranché : reste ainsi, réexamen prévu C4 (contrat mobile 1.2), pas une régression à corriger ici. |
| Points de réexamen | Test flaky portail à rejouer 3× | **FAIT** | §1.2 : 4 exécutions (3 passed, 1 skip documenté pour contention Docker, pas pour logique). |

## 4. Écarts confirmés (synthèse pour les lots suivants)

1. **C1** : 3 générateurs `COUNT(*)+1` toujours en `app/domain/repositories/{delivery_note.py:30, manufacturing_sheet.py:28, bundle.py:20}` — cible inchangée.
2. **C2** : aucune limite globale de corps HTTP (pas de middleware) ; `/api/mobile/login` lit le corps intégral sans borne AVANT authentification (`request_parsing.py:19-20`) ; 4 surfaces d'upload (photos BL web/mobile, logo/plaque, PDF procédure, assets publics) bornent APRÈS lecture complète, pas avant.
3. **C3** : install Trivy CI par `curl | sh` non épinglé sans checksum (`security.yml:63-66`) ; `pytest` dev a un avis CVE connu (`PYSEC-2026-1845`, fix 9.0.3).
4. **C6** : import Legacy borné en taille (30 Mo) mais aucune borne en nombre de lignes détectée dans `legacy_admin.py`.
5. **Test flaky portail** : le skip observé est un artefact de contention Docker (2 suites testcontainers concurrentes), pas une flakiness de la logique testée — à garder en tête pour C5/C7 (ne pas lancer ce test en parallèle d'une autre suite lourde).

## 5. Questions au coordinateur

Aucune question bloquante à l'issue de ce lot — tous les écarts identifiés
sont documentés avec fichier:ligne et rentrent dans le périmètre déjà prévu
des lots C1-C8 suivants. Point d'attention à transmettre à l'exécuteur C2 :
le choix de la stratégie de bornage EN AMONT pour les 4 surfaces d'upload
non bornées (actuellement bornées seulement a posteriori) devra couvrir à la
fois le multipart classique et le cas `/api/mobile/login` (JSON/form avant
authentification, donc accessible anonymement).

## 6. Lot C1 — Numéros métier transactionnels (livré 2026-07-17, v1.19.0)

### 6.1 Ce qui a changé

Les 3 générateurs `COUNT(*)+1` + sonde linéaire (delivery_note / manufacturing_sheet / bundle) sont remplacés par un **service commun à compteur monotone verrouillé** :

- **Table `document_counters`** (migration 0022, chaîne principale) : `counter_key` (PK VARCHAR(50)), `next_value` (BIGINT NOT NULL). Une ligne par type de document. Modèle `DocumentCounter` déclaré dans `app/domain/models.py` (les fixtures SQLite `create_all` fabriquent donc la table).
- **Seed au `MAX+1`** (migration, SQL statique par type) : chaque compteur initialisé au plus grand suffixe numérique **existant** + 1 (REGEXP `^PREFIXE[0-9]+$` + `CAST(SUBSTRING(...) AS UNSIGNED)`), PAS un `COUNT`. Sur une base où des documents ont été supprimés, le compteur repart après le plus grand numéro encore présent — jamais en dessous. Base vide → 1.
- **Service `DocumentCounterRepository.reserve_next_serial(counter_key)`** (`app/domain/repositories/document_counter.py`) : `SELECT ... FOR UPDATE` sur la ligne du compteur → lecture `next_value` → incrément → `flush`, **le tout dans la transaction possédée par la couche application** (aucun `commit` dans le repository, SKILL §10). Le verrou est donc tenu jusqu'au `commit` applicatif → deux créations concurrentes sont sérialisées. Registre `counter_key → (modèle, colonne serial, préfixe)`. Chemin de démarrage à froid (ligne absente : fixtures SQLite ou 1re utilisation) : init au `MAX+1` avec repli `IntegrityError` (savepoint) si course — en production la migration sème la ligne, ce chemin n'est jamais le hot-path concurrent.
- Format `{prefix}{n:06d}` **inchangé** (BL/FAB/BDL), zéro changement de contrat (routes web/mobile intactes, APK 1.1.2 non impacté). `BUNDLE_SERIAL_PREFIX="BDL"` sorti en constante (`app/domain/constants.py`) au lieu du littéral en dur. `document_counters` ajoutée à `REQUIRED_MAIN_TABLES` (28 tables).

### 6.2 Invariants prouvés par les tests (`tests/test_document_counters.py`)

1. **Pas de réutilisation** (SQLite, 3 types) : créer 2 documents, supprimer le dernier, recréer → le numéro supprimé n'est **pas** repris (`{prefix}000003`, pas `000002`). L'ancien `COUNT(*)+1` l'aurait réattribué.
2. **Concurrence réelle** (MariaDB testcontainers, 3 types) : 15 créations simultanées (`threading.Barrier`) → 15 serials **uniques**, suite **contiguë** 000002..000016, **zéro exception**, compteur final cohérent. `with_for_update` étant un no-op SQLite, ce test tourne **exclusivement** sur MariaDB (auto-skip sinon).
3. **Migration 0022** (MariaDB) : sur base peuplée à trous (BL000003+BL000007, FAB000002+FAB000005, BDL000009) → seed `{delivery_note:8, manufacturing_sheet:6, bundle:10}` (MAX+1, pas COUNT+1) ; downgrade (drop) ; re-upgrade (restauration) → reconstruction déterministe à l'identique.

`alembic check` (test_alembic_no_drift) **vert** : le modèle `DocumentCounter` et la DDL de 0022 ne divergent pas.

### 6.3 Recommandation soft-delete (ÉTUDE — décision PO requise, aucune implémentation)

**Contexte.** La fiche C1 demande d'« étudier le soft-delete pour les documents de traçabilité (recommandation motivée au PO si changement de sémantique) ». Aujourd'hui les 3 documents sont en **hard delete** (`DeliveryNoteRepository.delete`, `ManufacturingSheetRepository.delete`, `BundleRepository.delete_bundle` → `db.delete(...)`). À noter : `Product` porte DÉJÀ un soft-delete (`deleted_at`, `app/domain/models.py:295`) — il existe donc un précédent maison cohérent.

**Le compteur C1 rend le soft-delete NON nécessaire pour corriger la réutilisation de numéro** : la non-réutilisation est désormais garantie par le compteur, quel que soit le mode de suppression. Le soft-delete répondrait à un besoin **différent** (conservation/traçabilité/audit des documents supprimés), pas au défaut C1.

**Recommandation : NE PAS implémenter le soft-delete dans cette mission, le laisser à l'arbitrage PO comme évolution fonctionnelle distincte.** Motifs :

- **Le défaut de sécurité C1 est déjà corrigé** sans lui — l'ajouter maintenant élargirait le périmètre d'un lot « durcissement » vers une évolution fonctionnelle (rétention documentaire), hors mandat.
- **Impact transverse non trivial** si adopté : il faudrait un `deleted_at` sur les 3 tables (migration), filtrer `deleted_at IS NULL` dans TOUTES les lectures (`search`, `find_by_serial`, `list_bundles`, `stock_bundles`, générateurs PDF, sélecteurs logistique), décider du sort des `bundle_items`/`delivery_note_photos` liés, et arbitrer l'UX (un document « supprimé » reste-t-il consultable ? réactivable ? exclu des recherches ?). Chaque lecture oubliée = fuite ou incohérence.
- **Question métier réelle pour le PO** : la suppression d'un bon de livraison / fiche de fab / bundle doit-elle être *définitive* (RGPD/minimisation, comportement actuel) ou *réversible avec archivage* (traçabilité renforcée) ? C'est une décision de politique documentaire, pas une décision technique.

**Si le PO demande le soft-delete plus tard**, le chemin le moins risqué : (a) migration ajoutant `deleted_at` aux 3 tables ; (b) remplacer `db.delete()` par un set `deleted_at=utc_now()` dans les 3 repositories ; (c) ajouter `.where(Model.deleted_at.is_(None))` à chaque lecture (auditer exhaustivement) ; (d) le compteur C1 reste inchangé (il ne relit jamais les documents pour numéroter, sauf au seed de migration/démarrage à froid où il faudra alors décider si les documents soft-deleted comptent dans le MAX — **oui**, pour ne jamais réutiliser leur numéro). Réutiliser le précédent `Product.deleted_at`.

## 7. Lot C2 — Limites des requêtes et uploads (livré 2026-07-17, v1.20.0)

### 7.1 Ce qui a changé

**Plafond global de corps HTTP** — nouveau middleware ASGI `BodyLimitMiddleware`
(`app/core/body_limit.py`), monté EN DERNIER (le plus externe) sur `app.main`
(plafond `APSYS_MAX_REQUEST_BODY_BYTES` = 100 Mo, couvre la vidéo d'asset public
80 Mo + marge multipart) ET sur `app.public_main` (plafond
`APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES` = 1 Mo, l'app publique n'a aucun upload).
Double contrôle : rejet immédiat si `Content-Length` déjà au-dessus du plafond, +
enveloppe de `receive` qui **compte le flux réel** (défense contre un
`Content-Length` mensonger ou un corps *chunked* sans en-tête). **Ne consomme
jamais le corps** (pas de `request.body()` dans le middleware — piège Starlette) :
il enveloppe `receive` et lève une exception interne captée avant que la réponse
n'ait commencé. 413 propre : JSON sous `/api`, texte sinon.

**`/api/mobile/login` (anonyme, avant auth)** : `request_data()` accepte désormais
un `max_bytes` optionnel et, quand il est fourni, lit le corps JSON/CSV **de façon
bornée** (`request.stream()` coupé au 1er octet en trop). Le login passe
`APSYS_LOGIN_MAX_BODY_BYTES` = 64 Ko → un gros corps anonyme est rejeté (413) sans
être chargé. Les autres routes mobiles (dont `/mobile/csv/import`) restent au
plafond global (comportement APK 1.1.2 inchangé).

**4 surfaces d'upload bornées EN AMONT** (`upload.read(max+1)` au lieu de
`upload.read()` intégral ; le contrôle aval `> max` existant rejette proprement) :
photos BL web (`logistique.py`), photos BL mobile (`mobile/logistique.py`), assets
publics de famille (`settings.py`, borne = `max_bytes` du type d'asset), PDF
procédure QC (`settings.py`, 20 Mo). **Grep de sortie : plus aucun `upload.read()`
sans argument ni `request.body()` non borné hors `request_parsing`.**

**Bornes de contenu Excel + anti zip-bomb** — nouveau `app/domain/services/excel_guard.py` :
`assert_safe_xlsx_archive` inspecte le **répertoire central** du ZIP (tailles
déclarées, SANS décompresser) et refuse un volume décompressé > 1 Go OU un taux de
compression > 200 (une bombe dépasse allègrement 1000) ; un faux `.xlsx` (non-ZIP)
est rejeté proprement (`ExcelValidationError`, sous-classe de `ValueError` déjà
attrapée par les `except` des routes → zéro 500). `ExcelParser` appelle le guard au
début de `parse`/`sheet_names`/`read_sheet`, borne le nombre de colonnes lues
(`MAX_COLUMNS` = 1024) et tronque les cellules à 32767 caractères (limite propre à
Excel → aucune perte réelle). Les bornes de **lignes** existaient déjà
(`legacy_max_rows_per_sheet` = 200 000, `read_only=True`).

**Signatures réelles (magic bytes)** : les photos BL valident désormais les octets
réels (`app/core/file_signatures.py::sniff_image_type`, couvre JPEG/PNG/WEBP/GIF/HEIC)
dans `DeliveryNoteRepository.add_photo` — un fichier au `Content-Type` mensonger est
refusé avant stockage. Déjà en place et **inchangés** : assets publics famille
(`public_assets._validate_file`, magic bytes + type) et PDF QC
(`quality_rules.set_procedure_pdf`, contrôle `%PDF-`).

**Volet ops** : `docs/PROD_CHECKLIST.md` §10.1 — aligner `client_max_body_size` du
reverse proxy DSM sur le plafond applicatif (100 Mo intranet / 1 Mo public), IP
d'illustration `192.168.0.10` uniquement.

**Aucune migration, aucun changement de schéma, aucune nouvelle permission.**

### 7.2 Invariants prouvés par les tests

- `tests/test_body_limits.py` : middleware (Content-Length 413, flux réel 413,
  *chunked* sans Content-Length 413, corps sous plafond OK, JSON vs texte) ; login
  gros JSON → 413 / login normal → non bloqué (401) ; photo trop lourde → rejet,
  photo mal signée → rejet « signature invalide », PNG valide → accepté.
- `tests/test_excel_guard.py` : zip-bomb rejetée avant expansion, faux `.xlsx`
  rejeté proprement, classeur réel OK, borne colonnes appliquée, troncature cellule.
- Non-régression : `test_delivery_note_photos`, `test_catalog_import`,
  `test_api_auth`, `test_public_app_cutover`, `test_legacy_import`,
  `test_portal_web_auth` rejoués verts sans modification.

### 7.3 Compatibilité

Aucun flux légitime cassé : le plafond global (100 Mo) dépasse le plus gros upload
légitime (vidéo 80 Mo, Legacy 30 Mo, PDF 20 Mo, photo 8 Mo) ; les bornes par type
restent aux valeurs actuelles (aucune resserrée). APK 1.1.2 : tests contrat mobile
verts SANS modification. Note transmise à C8/ops : un envoi web de **plusieurs**
photos en un seul POST dont le total dépasse 100 Mo recevrait un 413 — l'usage réel
ajoute les photos une par une ; documenté dans PROD_CHECKLIST §10.1.

## 8. Lot C3 — Configuration de production et supply-chain (livré 2026-07-18, v1.21.0)

### 8.1 Audit de l'existant (`scripts/validate_production_config.py`)

Avant toute modification : le script existait déjà (mission portail) et
couvrait DÉJÀ secret faible/exemple, mot de passe SQL d'exemple, auth
désactivée en prod, HTTPS/cookies sécurisés, HSTS (avertissement), réseau
intranet ouvert, bases miroir/portail partageant des identifiants avec la
principale. **Gap réel identifié** : appelé UNIQUEMENT en manuel
(`scripts/deploy_release.py`, pré-déploiement) — **jamais au démarrage réel de
l'application**. C'est ce gap que ce lot comble.

### 8.2 Ce qui a changé

**Validateur fail-closed au lifespan** — la logique de `check()` est déplacée
vers `app/core/production_config_validation.py` (source unique, aucune
duplication) avec un nouveau `validate_production_config(settings)` qui lève
`ConfigValidationError` (message actionnable, une ligne par erreur, jamais de
valeur de secret) si des erreurs bloquantes existent. Câblé dans les DEUX
lifespans, **avant** la validation de schéma (ne nécessite pas de connexion
BD) :
- `app.main` (intranet) : erreur → `record_system_event("system", ...)` (log
  best-effort dans `error_logs`, catégorie déjà existante — `"config"` n'était
  PAS dans `CATEGORY_CHOICES`, `"system"` utilisée à la place) ;
- `app.public_main` : **aucun** `record_system_event` (écrirait dans la base
  PRINCIPALE via `SessionLocal` — interdit par l'isolation F3, cf. docstring
  du fichier) — log seul.

`scripts/validate_production_config.py` devient une fine enveloppe CLI
important `check` depuis la source unique — comportement manuel identique,
zéro duplication de logique.

**README** : le bloc `.env` de l'exemple « production » combinait
`APSYS_ENV=production` avec `APSYS_PUBLIC_BASE_URL=http://...` (HTTP) et
`APSYS_SECURE_COOKIES=false` — configuration que le NOUVEAU validateur
refuserait désormais. Remplacé par deux profils explicites (dev/prod) non
interchangeables.

**Supply-chain** :
- `uv sync --frozen` en CI (`ci.yml`, remplace `pip install -e .[dev]`) et
  dans le `Dockerfile` (remplace `pip install .`) — échoue si `uv.lock`
  diverge de `pyproject.toml`. `uv` lui-même épinglé à une version exacte
  (`0.5.9`, pip dans le Dockerfile ; `astral-sh/setup-uv@<sha>` en CI).
- `pytest` → `9.1.1` (satisfait `>=9.0.3,<10`, purge `PYSEC-2026-1845`) —
  **pip-audit rejoué : « No known vulnerabilities found »**, zéro avis
  restant. Aucun breaking change pytest 9 rencontré sur la suite (voir §8.3).
- **Toutes** les GitHub Actions (`ci.yml` + `security.yml`, 5 actions
  distinctes) épinglées par SHA de commit (jamais un objet tag annoté — chaque
  SHA déréférencé et vérifié réel via `gh api` avant écriture, commentaire
  `# vX.Y.Z` conservé à côté).
- **Trivy** (`security.yml`) : le `curl | sh` du script d'installation
  officiel (non épinglé, sans vérification, écart confirmé au C0) remplacé par
  un téléchargement de la release EXACTE (`v0.72.0`) + **`sha256sum -c` avant
  extraction** (checksum officiel récupéré du fichier
  `trivy_0.72.0_checksums.txt` de la release GitHub). `DEMANDE_CI_FIX_TRIVY.md`
  marquée résolue.
- **Image Python épinglée par digest** :
  `python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de`
  — digest récupéré via l'API publique Docker Hub (2 requêtes indépendantes,
  valeur identique) le 2026-07-18 pour le tag `3.12-slim`. **Vérifié par un
  build Docker local réel** (`docker build --target intranet`, §8.3) : le
  build a réussi (si le digest avait été erroné, Docker aurait refusé le pull
  avec une erreur de somme cryptographique — jamais un pull silencieux d'une
  mauvaise image).
- **SBOM** : nouveau job CI `sbom` (`security.yml`) — build des 2 images
  (intranet + publique), génération CycloneDX via le même binaire Trivy
  épinglé, upload en artefact de build (rétention 90 jours). Syntaxe Trivy
  standard non ré-exécutée localement (poste Windows, binaire Linux only) —
  à confirmer par le premier run CI.

**Aucune migration, aucun changement de schéma.**

### 8.3 Validation empirique

- **Build Docker réel** (`docker build --target intranet .`, image de test
  supprimée après coup) : **réussi** — confirme le digest Python correct,
  `uv sync --frozen` fonctionnel, dépendances **dev absentes** de l'image
  (grep de la sortie : ni `pytest` ni `ruff` ni `bandit` dans les paquets
  installés — `[project.optional-dependencies].dev` n'est PAS le mécanisme
  PEP 735 « dependency-groups », donc `uv sync --frozen` sans `--extra dev`
  les exclut par défaut, aucun flag supplémentaire nécessaire). Image testée :
  `python --version` → 3.12.13, `python -c "import app; print(app.__version__)"`
  → `1.20.1` (version au moment du build de test, avant le bump final de ce
  lot), venv actif sur `PATH` (`which python` → `/app/.venv/bin/python`).
- **Tests lifespan** (`tests/test_production_config_lifespan.py`, 7 cas) :
  refus prod invalide + message actionnable (intranet ET publique), message
  listant CHAQUE variable en erreur, config valide ne bloque pas la garde
  (schéma neutralisé pour isoler le test), **mode dev strictement inchangé**
  même avec un secret catastrophique (intranet ET publique).
- **pytest 9 — échantillon avant suite complète** : 37 tests ciblés C2/C3
  (body limits, excel guard, config validation/lifespan) + 43 tests plus
  larges (bons de livraison, fiches fab, compteurs documents, auth API, RBAC,
  validation schéma) — **tous verts**, aucun breaking change pytest 9
  rencontré.
- `ruff` propre, `bandit -ll` « No issues identified » (0 Medium/High),
  `compileall` propre, YAML des 2 workflows validé (`yaml.safe_load`).
- **Suite complète AVEC Docker : 1008 passed / 0 failed / 0 skipped en 45 min
  39** (1001 baseline C2 + 7 nouveaux tests lifespan C3) — DoD tenue, **sur
  pytest 9.1.1**. Aucun conteneur orphelin avant le run (vérifié
  `docker ps`), aucune contention rencontrée cette fois.

## 9. Lot C4 — Contrats API mobile et performances (livré 2026-07-18, v1.22.0)

Contrat complet publié : **`docs/api/MOBILE_API_1_2.md`** (chaque affirmation
adossée à un test), consommé par le futur Lot D5 Android (Codex). Décisions
figées avec Codex (`MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md`) appliquées
telles quelles. **Zéro régression APK 1.1.2** : les tests contrat mobiles
existants (dont `test_api_mobile_split` qui fige les routes du sous-paquet
`mobile`) passent SANS modification.

### 9.1 Ce qui a changé

- **Pagination curseur `/api/mobile/products`** (capacité
  `products.cursor_pagination`) : **réponse legacy par défaut** (compat 1.1.2,
  aucun champ curseur) ; pagination **opt-in** dès `?cursor=`/`?paginated=1`/
  `?limit=` → page de 50 max (bornée serveur) + `next_cursor` **opaque signé**
  (`itsdangerous`, `app/domain/services/mobile_cursor.py`) + `has_more`. Keyset
  `id DESC` (`ProductRepository.active_page`, `id < pivot`) = pas de dérive. Un
  changement de filtre invalide le curseur (empreinte des filtres) → 400
  `cursor_invalid`.
- **Endpoints batch** (nouveau routeur `app/api/routes/mobile_batch.py`, monté
  sur `/api` mais **DISTINCT** du sous-paquet `mobile` dont le contrat de routes
  est figé — d'où zéro impact 1.1.2). Format de réponse **unique**
  `{status, results[]}` (`client_item_id`/`serial`/`status`/`error_code`/
  `message`), atomicité **par invariant métier** :
  - `POST /mobile/batch/scan/check` (`batch.scan_check`) : lecture, succès
    **partiel**, un résultat par élément dans l'ordre d'entrée ;
  - `POST /mobile/batch/status` (`batch.status_transition`) : transition d'un lot
    homogène **tout-ou-rien** (`target="stock"` en 1.2 — préconditions de
    `mettre_en_stock_mobile` réutilisées), un élément invalide ⇒ **aucune
    écriture**. Use-cases : `app/application/mobile_batch/`.
  - **Arbitrage de périmètre** (documenté au contrat §3.2) : la 1.2 livre la
    cible `stock` du `batch.status_transition` ; d'autres cibles pourront
    s'ajouter de façon **additive** sans casser le contrat. Les autres invariants
    (QC atomique par produit/partiel entre produits, expédition tout-ou-rien,
    photos idempotentes) restent portés par les endpoints **existants** (contrat
    §3.3), inchangés — la revue Codex du 2026-07-16 les a validés tels quels.
- **Idempotence** (`idempotency.v1`) : en-tête `Idempotency-Key` (UUID), scope
  **(utilisateur, endpoint)**, rétention **7 jours**. Table `idempotency_keys`
  (migration **0023**), modèle `IdempotencyKey`, repo
  `IdempotencyRepository`, orchestration `app/application/idempotence`
  (`execute_idempotent`) : la ligne d'idempotence est écrite dans la **même
  transaction** que l'opération (`commit` unique — atomicité). Rejeu → réponse
  d'origine **octet à octet** (stockée, pas recalculée) ; même clé + corps
  différent → 409 `idempotency_payload_mismatch` ; clé expirée → 409
  `idempotency_key_expired` (jamais de ré-exécution silencieuse). Concurrence :
  l'unicité `(scope, endpoint, clé)` sérialise deux rejeux (le perdant annule ses
  écritures et rejoue le gagnant).
- **`api_capabilities`** (login ET `/me`) : ajout de `products.cursor_pagination`,
  `batch.scan_check`, `batch.status_transition`, `idempotency.v1` — additif,
  distinct des permissions RBAC.
- **`ApiError`** gagne un `error_code` machine STABLE (optionnel, additif au
  message), exposé dans la réponse JSON quand fourni ; les erreurs historiques
  (1.1.2) gardent leur payload `{"error": …}` exact.
- **Addendum C4 — retour/SAV au scan (décision PO 2026-07-18, additif)** :
  intégré à ce lot. `scan_status_payload` ajoute
  `secondary_actions: ["return_sav"]` **uniquement** pour un produit « Expédié »
  (`next_action` reste `view_product` — aucune valeur existante ne change, compat
  1.1.2). Le batch `POST /mobile/batch/status` accepte `target="return_sav"`
  (Expédié → `SAV`, tout-ou-rien, `motif` optionnel borné 500 c. **journalisé par
  produit**, motif d'item prioritaire sur motif de lot), permission
  `scan.utiliser`. Pas de nouveau statut ni d'endpoint (SAV déjà en
  `constants.py`). Capacité `scan.return_sav`. Table de routage `next_action` →
  écran publiée au contrat §9. Tests : `test_services.py` (2 : présence/absence de
  `secondary_actions`), `test_mobile_batch.py` (3 : transition + rejet
  tout-ou-rien + `secondary_actions` au scan), `test_mobile_batch_mariadb.py`
  (1 : tout-ou-rien + motif journalisé prouvé en base).

### 9.2 Performances (N+1) — mesure avant/après

Deux N+1 éliminés (une requête de lot `values_for_products` au lieu d'un
`values_for_product` par produit) :

- **Expédition** (`/mobile/ship`) : construction des entrées du bon de livraison ;
- **Fin de fabrication** (`/mobile/manufacturing/save`) : construction de la
  fiche persistée.

Preuve par comptage SQL (`tests/test_mobile_n1_queries.py`). Mesure sur
`/mobile/manufacturing/save` (SELECT sur `product_custom_field_values`) :

| N produits validés | Avant (double boucle) | Après (C4) |
|---|---|---|
| 3 | ~2·N (pente 2/produit) | **5** (pente 1/produit) |
| 6 | ~2·N | **8** |

La pente est passée de **2 lectures/produit** à **1** : la construction de fiche
n'émet plus qu'**une** requête de lot (le `+cste` du tableau), la lecture
résiduelle (1/produit) étant une validation `missing_required_labels` distincte,
hors périmètre de ce correctif (candidate C7). La primitive `values_for_products`
est prouvée O(1) requête (`test_values_for_products_is_single_query`).

### 9.3 Index (EXPLAIN) — pas de migration 0024

`EXPLAIN` sur MariaDB 11.4 des requêtes chaudes mobiles (500 produits, ~2 %
supprimés) :

| Requête | `type` | `key` | Verdict |
|---|---|---|---|
| Page keyset (`deleted_at IS NULL AND id < pivot ORDER BY id DESC LIMIT 51`) | `range` | `PRIMARY` | Optimal (range sur la PK). |
| Première page (`deleted_at IS NULL ORDER BY id DESC LIMIT 51`) | `index` | `PRIMARY` | Optimal (`rows`=51, LIMIT sur la PK). |
| `active_by_serials` (`serial IN (...)`) | `range` | `serial` | Optimal (index `serial` existant). |

Les requêtes chaudes utilisent **déjà** la clé primaire et l'index `serial`
existant → **aucun index supplémentaire justifié**, migration **0024 non
créée** (conforme au brief : index « SI justifiés par EXPLAIN »).

### 9.4 Validation empirique

- Tests C4 (tous verts) : `test_mobile_products_pagination.py` (7),
  `test_mobile_idempotency.py` (6), `test_mobile_batch.py` (6),
  `test_mobile_n1_queries.py` (2) — SQLite ; `test_mobile_batch_mariadb.py` (5) —
  **MariaDB** : atomicité tout-ou-rien prouvée EN BASE (rejet ⇒ aucune écriture),
  succès persisté, rejeu idempotent appliqué **une seule fois**, QC partiel entre
  produits, migration 0023 up/down (table + unicité + index).
- Non-régression contrat mobile : `test_api_mobile_split`, `test_mobile_workflows`,
  `test_api_product`, `test_mobile_references_contract`, `test_api_auth`,
  `test_mobile_logistique`, `test_mobile_resolve_token` → **52 passed** sans
  modification. `test_alembic_no_drift` + `test_schema_validation` (29 tables) →
  **5 passed** (MariaDB) : modèle ↔ migration 0023 cohérents.
- `ruff check app scripts tests` propre ; `bandit -r app -c pyproject.toml -ll`
  « No issues identified ».
- **Suite complète AVEC Docker : voir entrée de journal ci-dessous.**

## 10. Lot C5 — Audit complet du portail client (livré 2026-07-18, v1.22.1)

**Mandat** : audit AVEC PREUVES des 10 surfaces de la fiche mère §C5, en partant
de la revue multi-agents PR #41 (v1.6.1). **Résultat : conformité intégrale du
portail, AUCUN écart de comportement de production trouvé.** Bump **patch**
(1.22.1) et non minor : l'audit ne modifie aucun code de production — seuls sont
ajoutés 3 tests de verrouillage (invariants réels non couverts jusqu'ici) et
cette grille. Base séparée `apsys_qr_portal`, 3e chaîne Alembic isolée (§2.3),
servie par `app.public_main` (compte SQL `apsys_portal_public`, moindre
privilège) ; administration intranet par `app.web.routes.portal_admin`
(`portail.administrer`, superadmin, compte `apsys_portal_admin`).

### 10.1 Non-régression des 8 correctifs PR #41 (v1.6.1) — point de départ obligatoire

| # | Correctif PR #41 | État actuel (fichier:ligne) | Verdict | Preuve (test) |
|---|---|---|---|---|
| 1 | TOCTOU `grant()` — unicité globale, `SELECT … FOR UPDATE` une transaction | `portal_asset_access.py:140-209` (verrou + décision + écriture atomiques) | **CONFORME** | `test_grant_concurrence_reelle_un_seul_gagnant` (MariaDB, 8 threads) — **rejoué SEUL 2026-07-18 : 1 passed (90 s)**, 1 gagnant / 7 conflits |
| 2 | `revoke()` filtre `organization_id` dans le WHERE | `portal_asset_access.py:224` (`AND organization_id = :org`) | **CONFORME** | `test_asset_access_attribution_recherche_revocation_reactivation`, service `revoke` §198-201 ; grille 10.2 #7-8 |
| 3 | `create_account` capture `IntegrityError` → `UsernameAlreadyExistsError` | `portal_accounts.py:129-132` | **CONFORME** | `test_accounts_username_unique_en_base`, `test_creation_compte_identifiant_deja_pris_refusee` |
| 4 | `filter_int` sur `organization_id` (3 routes portal_admin) | `portal_admin.py:345,375,455` (`filter_int(...)`) | **CONFORME** | `test_organization_id_non_numerique_ne_provoque_pas_de_500` |
| 5 | Mot de passe temporaire keyé par `account_id` en session | `portal_admin.py:100-129` (`_stash`/`_pop_temp_password_for`) | **CONFORME** | `test_deux_creations_sans_recharger_aucun_mot_de_passe_perdu` |
| 6 | `portal_configured` masque le CTA quand portail absent | `portal_admin.py:180` ; home publique idem | **CONFORME** | `test_page_liste_gere_portail_non_configure` ; `test_home_publique_sans_recherche_anonyme_et_cutover_intact` |
| 7 | Lien pied de page fiche → `/client` en `portal_view` (pas `/`) | `routes.py:389` (`portal_view=True` coupe `/product?sn=`) | **CONFORME** | `test_fiche_bundle_liens_coupes_et_colonne_piegee_absente` (`href="/product"` absent) |
| 8 | Intitulé colonne « Mot de passe » (pas « 1re connexion ») | `templates/admin/portal_organization_detail.html` | **CONFORME** | rendu vérifié par `test_creation_compte_affiche_le_temporaire_une_seule_fois` |

**Conclusion 10.1 : les 8 correctifs sont TOUS présents et non régressés** par
les missions A/B/C1-C4 (vérif. par grep + lecture directe + rejeu réel du test
de concurrence, le plus critique).

### 10.2 Grille d'audit surface par surface (fiche §C5)

| # | Surface | Constat (fichier:ligne) | Verdict | Preuve (test) |
|---|---|---|---|---|
| 1 | **Isolation `apsys_qr_portal`** | `portal_db.py:17` « ne lit ni n'écrit JAMAIS la base principale ni le miroir » ; moteur dédié, comptes SQL distincts par conteneur (`portal_db.py:12-15`) ; validation prod C3 refuse le partage d'identifiants | **CONFORME** | `test_public_main_never_imports_main_database_or_intranet_routes`, `test_portal_web_package_never_imports_main_database_or_intranet_routes`, `test_portal_public_routes_contain_no_raw_sql`, `test_portal_admin_route_contains_no_raw_sql` |
| 2 | **Mots de passe / temporaire usage unique** | Argon2id réutilisé (`authentication.py:26-30` → `app.core.security`) ; politique 12+/4 classes ; temporaire 16 c. 4 classes mélange `secrets` (`rules.py:136-156`), affiché une fois, jamais journalisé ; `force_password_change` bloque tout `/client*` jusqu'au remplacement | **CONFORME** | `test_generate_temporary_password_conforme_politique`, `test_create_account_temporaire_conforme_et_force_change`, `test_premiere_connexion_force_le_changement_partout`, `test_changement_succes_rotation_et_ancienne_session_morte` (ancien mdp refusé après changement) |
| 3 | **Sessions : rotation / invalidation / fixation / rejeu** | Rotation à la connexion (`open_session`, token neuf) et après changement (`rotate`, `routes.py:499`) ; invalidation atomique par `session_version` (`portal_accounts.py:177-203`) ; token toujours généré serveur (`rules.py:93`), jamais dérivé d'une entrée client (anti-fixation) ; révocation revérifiée à CHAQUE requête (`sessions.py:103-127`) | **CONFORME** | `test_changement_succes_rotation_et_ancienne_session_morte`, `test_session_invalidee_par_changement_de_mot_de_passe`, `test_logout_revoque_efface_le_cookie_et_protege_par_csrf` + **NOUVEAUX** `test_session_fixation_cookie_arbitraire_non_honore`, `test_rejeu_cookie_revoque_apres_logout_refuse` |
| 4 | **Cookies Secure/HttpOnly/SameSite + `__Host-`** | `http.py:54-79` : session HttpOnly, `secure=is_production`, SameSite=Lax, Path=/, sans Domain ; préfixe `__Host-apsys-portal` en prod uniquement (A1) ; CSRF cookie idem HttpOnly | **CONFORME** | `test_set_session_cookie_prod_secure_et_host_prefix`, `test_set_csrf_cookie_prod_prefixe_et_secure`, `test_set_session_cookie_dev_pas_secure_pas_host_prefix` |
| 5 | **CSRF lié à la session** | Double-soumission avant session (`http.py:116-123`) ; jeton HMAC(secret, hash token session) sous session (`http.py:126-142`) — non réutilisable entre comptes | **CONFORME** | `test_session_csrf_token_deterministe_et_lie_a_la_session`, `test_changement_csrf_lie_a_la_session_pas_reutilisable`, `test_login_sans_csrf_refuse`, `test_search_csrf_invalide_refuse` |
| 6 | **Rate-limit IP+compte+session + refus génériques** | Limiteurs AVANT tout accès base (`routes.py:164-170` login IP+identifiant, `:298-306` recherche session+IP, `:454-458` mdp session) ; refus non écrits en base ; message login UNIQUE (`routes.py:61`), refus recherche = MÊME redirection générique | **CONFORME** | `test_rate_limit_ip_sur_la_connexion`, `test_rate_limit_par_identifiant_independant_de_l_ip`, `test_rate_limit_changement_par_session`, `test_login_reponse_identique_compte_inconnu_et_mauvais_mot_de_passe`, `test_search_rate_limit_reponse_generique_meme_pour_un_droit_valide`, `test_authenticate_compte_inconnu_meme_issue_et_verify_appele` (hash factice A21) |
| 7 | **Multi-tenant : séparation parfaite** | `resolve_serial` ne rend que le droit ACTIF de l'org du compte (`asset_access.py:58-93`) ; `authorize_view` revérifie org à CHAQUE GET, y compris id opaque d'une autre org (`asset_access.py:95-127`, `routes.py:350`) ; `None` indistinct | **CONFORME** | `test_authorize_view_isolation_stricte_entre_entreprises`, `test_fiche_refus_uniforme_inconnu_autre_entreprise_revoque` (URL directe / id deviné / autre org / révoqué), `test_search_serie_d_une_autre_entreprise_indistinguable` |
| 8 | **Concurrence + révocation immédiate** | `grant` sérialisé par `FOR UPDATE` (10.1 #1) ; révocation → `is_active=0` revérifié à chaque affichage (l'accès tombe à la requête suivante, session intacte) | **CONFORME** | `test_grant_concurrence_reelle_un_seul_gagnant` (MariaDB, **rejoué seul**) + **NOUVEAU** `test_revocation_immediate_mid_session_tombe_a_la_requete_suivante` ; `test_reinitialisation_mot_de_passe_coupe_les_sessions` (MariaDB) |
| 9 | **Fuites / entêtes / journalisation** | Sanitisation A9 `fiche.py:19-57` (top/values/payload/items/visible_fields expurgés de `public_token`/`qr_url`) ; `no-store`/`noindex` sur tout `/client*` (`public_main.py:147-161`, redirections/erreurs comprises) ; CSP `default-src 'self'` + `frame-ancestors 'none'` (`middleware.py:82-94`) ; audit structuré `portal_audit_logs` + écho intranet | **CONFORME** | `test_fiche_produit_autorisee_rendue_sans_aucun_token`, `test_sanitize_public_product_expurge_partout`, `test_sanitize_public_bundle_expurge_items_et_colonnes`, `test_espace_avec_session_et_en_tetes_no_store_partout` (redirections incluses), `test_audit_roundtrip_filtres_et_metadata`, `test_journal_portail_visible_sur_la_fiche` |
| 10 | **Anti-lockout administrateurs (intranet « Accès clients »)** | **Conforme par construction** : `portal_admin` gère UNIQUEMENT des comptes CLIENTS d'une base séparée — il ne touche jamais la table `users` intranet (aucun auto-verrouillage admin possible) ; toute désactivation client/org est RÉVERSIBLE par le superadmin | **CONFORME** | `test_portal_admin_route_contains_no_raw_sql` + isolation d'import (surface 1) ; réversibilité `test_desactivation_reactivation_compte`, `test_bascule_statut_organisation` ; garde superadmin `test_operateur_recoit_403`, `test_anonyme_redirige_vers_connexion` |

### 10.3 Observations non bloquantes (candidates C7, hors mandat C5)

Aucune ne justifie un changement de code dans un lot d'audit à iso-comportement
(règle commune §8) — signalées pour transparence :

1. **`GET /client/assets/{id}` non rate-limité** : seul le POST de recherche
   l'est (20/session, 40/IP). Un client authentifié pourrait marteler des UUID
   aléatoires ; risque réel FAIBLE (UUID4 = 122 bits non devinables, réponse
   TOUJOURS générique, session valide requise), mais chaque appel écrit une
   ligne d'audit `asset_view` DENIED → croissance non bornée du journal sous
   abus. Piste C7 : limiteur session sur l'affichage de fiche, ou plafond des
   refus. **Question au coordinateur** : traiter en C7 ou acter le risque
   comme acceptable ?
2. **SameSite=Lax** (et non `Strict`) sur le cookie de session : choix assumé
   (A1) pour préserver la navigation QR→portail ; les jetons CSRF couvrent les
   POST. Aucun changement recommandé.
3. **Double-soumission CSRF de connexion** : sensible en théorie à une fixation
   du cookie CSRF anonyme (login CSRF, faible sévérité) ; les actions
   authentifiées utilisent le jeton lié à la session (non concerné). Documenté,
   pas de correctif.

### 10.4 Tests ajoutés (verrouillage d'invariants — aucune modif de production)

- `tests/test_portal_web_auth.py` (+2) : `test_session_fixation_cookie_arbitraire_non_honore`,
  `test_rejeu_cookie_revoque_apres_logout_refuse`.
- `tests/test_portal_web_search.py` (+1) : `test_revocation_immediate_mid_session_tombe_a_la_requete_suivante`.

Les 3 tournent sur le harness SQLite en mémoire (services portail factices
injectés — sémantiques SQL prouvées par ailleurs sur MariaDB par
`test_portal_repositories`). **3 passed** en isolation (2,6 s). Le test de
concurrence MariaDB a été **rejoué SEUL** (consigne §1.2) : **1 passed (90 s)**.

### 10.5 Validation empirique

- `ruff check` propre (tests modifiés + suite), `bandit -r app -c
  pyproject.toml -ll` « No issues identified » (aucun code `app/` touché).
- **Suite complète AVEC Docker : 1043 passed / 0 failed / 0 skipped en 49 min
  17** (1040 baseline C4 + 3 tests de verrouillage C5) — DoD tenue, aucun skip,
  aucun flaky (Docker au calme). Reproduit sur pytest 9.1.1.

## 11. Lot C6 — Legacy DB, imports et charge (livré 2026-07-19, v1.22.2)

**Mandat** : audit AVEC PREUVES des 8 surfaces de la fiche mère §C6 (base
`apsys_qr_legacy`, mission A). **Résultat : conformité intégrale, AUCUN écart
de comportement de production trouvé.** Bump **patch** (1.22.2) et non minor :
l'audit ne modifie aucun code de production — seuls sont ajoutés 8 tests de
verrouillage (invariants réels non couverts jusqu'ici, dont un défaut de
méthodologie de test corrigé en cours de route, cf. §11.3) et cette grille.
Aucune migration (les 4 chaînes restent inchangées).

### 11.1 Grille d'audit surface par surface (fiche §C6)

| # | Surface | Constat (fichier:ligne) | Verdict | Preuve (test) |
|---|---|---|---|---|
| 1 | **Isolation `apsys_qr_legacy`** | `legacy_db.py:18` « ne lit ni n'écrit JAMAIS la base principale, le miroir ou le portail » ; moteur dédié (`legacy_engine()`, `legacy_db.py:31-50`) ; routes Legacy montées UNIQUEMENT dans `app.web.routes` (`web/routes/__init__.py:16-17,55-56`), jamais dans `app.public_main` (qui n'inclut que `portal_router`) ; repository SQL n'ouvre que `self._engine` (le moteur Legacy), `db` (session principale) sert uniquement à l'auth/CSRF/signalement dans les routes | **CONFORME** | `test_public_main_never_imports_main_database_or_intranet_routes` (générique, `app.web.routes` entier interdit) + **NOUVEAU** `test_public_main_never_reaches_legacy_database_or_routes` (nommé, cible directement `app.domain.legacy_db` + les 2 routeurs Legacy) |
| 2 | **Cycle import / remplacement / suppression** | `replace_import` ne touche QUE le jeu visé (`legacy_imports.py:148-191`, `DELETE ... WHERE import_id = :id` puis ré-insertion, dans UNE transaction) ; `delete_import` cascade FK (`fk_legacy_rows_import ... ON DELETE CASCADE`, migration 0001:100-102) ; compteurs (`row_count`) mis à jour dans la même transaction | **CONFORME** | `test_replace_touches_only_target` (B intact après remplacement de A), `test_delete_cascades_rows` (lignes à 0 après suppression), `test_two_imports_coexist_independently` |
| 3 | **Bornes import XLSX/CSV** | Anti zip-bomb AVANT tout parsing openpyxl (`excel_guard.py:50-77`, volume décompressé plafonné à 1 Go OU taux de compression > 200 → refus propre) câblé dans `ExcelParser.read_sheet`/`sheet_names` (`excel_parser.py:74,101,133`), donc dans `analyze_workbook`/`_build_payload` (`imports.py:139,169`) ; `max_rows` (`legacy_max_rows_per_sheet`, 200 000 par défaut) tronque SANS erreur et signale la coupure à l'écran de sélection AVANT confirmation (`analyze.html:54,66-68`) ; champs indexés tronqués sans erreur (`_SERIAL_MAX`/`_REFERENCE_MAX`/`_DESIGNATION_MAX`/`_CLIENT_MAX`, `imports.py:45-49,108-124`) | **CONFORME** | `test_zip_bomb_rejected_before_expansion` + **NOUVEAU** `test_analyze_rejects_zip_bomb_through_the_real_route` (bout en bout, vraie route HTTP, pas seulement le parseur nu) ; `test_parser_caps_rows_and_flags_truncation` + **NOUVEAU** `test_analyze_surfaces_row_truncation_through_the_real_route` (avertissement visible à l'écran, pas un 500) ; `test_prepare_sheet_rows_extracts_indexed_and_keeps_full_data` (troncature champs) |
| 4 | **Pagination de la consultation** | `_PER_PAGE = 100` codé en dur, **aucun** paramètre `page_size` exposé (`legacy_consult.py:34`, signature de route) ; borne serveur `current_page = min(max(int(page or 1), 1), total_pages)` (`legacy_consult.py:88`) ; `page` typé `int` FastAPI (rejet propre 422 si non numérique) | **CONFORME** | `test_pagination_on_large_dataset` (cas nominal) + **NOUVEAU** `test_pagination_hostile_page_values_never_yield_unpaginated_response` (page=0 → page 1, page=-5 → page 1, page=999999 → dernière page réelle, page="abc" → 422, jamais 500 ni réponse non paginée) |
| 5 | **Requêtes non indexées (EXPLAIN)** | Recherche libre (`q`) : `LIKE '%...%'` OR-combiné sur 4 colonnes — **structurellement** non indexable par un B-tree (joker en tête), quel que soit l'index posé ; ce n'est PAS un index manquant. EXPLAIN réel (40 020 lignes, 2 jeux) : `type=ALL, possible_keys=NULL` pour la recherche libre — attendu, mesuré ACCEPTABLE (0,36 s pour ~8 900 résultats, cf. §11.2). Filtre exact (`import_id` + `sheet`, chemin réel de navigation « un jeu parmi plusieurs ») : EXPLAIN `type=index_merge`, `key=ix_legacy_rows_import_id,ix_legacy_rows_sheet` (`Using intersect ... Using index`), 0,013 s — les 2 index posés à la migration 0001 (`ix_legacy_rows_import_id`, `ix_legacy_rows_sheet`, `ix_legacy_rows_serial`, `ix_legacy_rows_reference`, `ix_legacy_rows_client`) sont exploités quand la requête s'y prête. **Aucun index manquant → pas de STOP.** | **CONFORME** | **NOUVEAU** `test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente` (EXPLAIN réel capturé sur les 2 requêtes, cf. §11.2 pour le texte exact des plans) |
| 6 | **Test de charge (dizaines de milliers de lignes)** | Import direct par le repository (paquets de 500, `_ROWS_CHUNK`, `legacy_imports.py:26,108-111`) de 40 000 lignes générées : **32,3 s**, pic mémoire Python **0,7 Mo** (mesure `tracemalloc`, `resource`/`psutil` indisponibles sous Windows — preuve indirecte mais réelle que le chunking ne duplique pas le jeu en mémoire) ; recherche libre ensuite : **0,36 s** (8 880 résultats) ; filtre exact : **0,013 s** (20 résultats) — consultation/recherche restent fluides à ce volume (ordre de grandeur de la recette réelle mission A, ~37 400 lignes) | **CONFORME** | `test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente` — chiffres exacts consignés §11.2 |
| 7 | **Bouton de signalement (`POST /legacy/report-error`)** | Le contexte du rapport (n° de série, référence, jeu, feuille) est **relu en base par `row_id`** (`legacy_consult.py:179-193`) — les champs `serial`/`reference`/`dataset_name`/`sheet` postés par le client ne sont **jamais lus** par la route ; écrit dans `user_bug_reports` (base PRINCIPALE, système existant, PAS la base Legacy) via `signaler_bug` ; aucun `\| safe` dans les templates admin (auto-échappement Jinja par défaut) ; `verify_csrf` + `require_web_user(permission="legacy.consulter")` avant tout traitement | **CONFORME** | `test_operator_can_report_error_creates_bug_report` (cas nominal) + **NOUVEAU** `test_report_error_ignores_forged_context_reads_it_from_db` (des valeurs FORGÉES dans le formulaire — serial/référence/jeu/feuille inventés — n'apparaissent JAMAIS dans le rapport enregistré ; seules les valeurs réelles relues en base y figurent) |
| 8 | **RBAC `legacy.consulter` vs `legacy.administrer`** | Permissions distinctes déclarées (`permissions.py:93-96`) ; `legacy.consulter` par défaut aux 3 rôles système (`_OPERATEUR_DEFAULT_PERMISSIONS`, `permissions.py:125-134`, hérité par admin) ; `legacy.administrer` — **aucun rôle système** (D5, superadmin par code uniquement) ; gardes réels vérifiés sur `/legacy` (consult), `/legacy/rows/{id}` (détail), `/legacy/report-error` (signalement), `/legacy/imports` + `/analyze` + `/confirm` + `/{id}/delete` (admin) | **CONFORME** | `test_d5_legacy_administrer_refused_for_all_seeded_roles`, `test_admin_cannot_analyze`/`_confirm_import`/`_delete_import`, `ROUTE_MATRIX` (ids `legacy_imports`/`legacy_consult`) + **NOUVEAU** `test_custom_role_without_legacy_permission_denied_everywhere` (rôle personnalisé SANS AUCUNE permission Legacy → 403 sur les 4 routes ; invariant jamais exercé côté refus jusqu'ici car les 3 rôles système ont TOUS `legacy.consulter` par défaut) |

### 11.2 Test de charge — chiffres exacts (sonde isolée, 2026-07-19)

Mesurés sur un run dédié (MariaDB 11.4.12 testcontainers, hors suite pytest,
même code que `test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente`) :

- **Import 40 000 lignes** (1 sheet, paquets de 500) : **32,28 s**, pic mémoire
  Python (`tracemalloc`) **0,7 Mo**.
- **Recherche libre** (`q="REF1"`, sur 40 020 lignes au total, 2 jeux) : **8 880**
  résultats, **0,362 s**. Plan EXPLAIN :
  `type=ALL, possible_keys=NULL, rows≈39936, Extra="Using where"` — scan complet
  attendu (LIKE à joker en tête sur 4 colonnes OR-combinées), mesuré rapide.
- **Filtre exact** (`import_id` + `sheet`, jeu de 20 lignes isolé parmi les
  40 020) : **20** résultats, **0,013 s**. Plan EXPLAIN :
  `type=index_merge, key=ix_legacy_rows_import_id,ix_legacy_rows_sheet, rows≈1,
  Extra="Using intersect(...); Using where; Using index"` — les 2 index sont
  bien exploités par intersection quand la requête s'y prête (chemin réel de
  navigation « un jeu parmi plusieurs »).

**Piège de méthodologie corrigé en cours de rédaction du test** : un premier
jet filtrait sur l'UNIQUE import de la table (le gros lui-même) — `import_id`
n'y réduisait alors RIEN (sélectivité 0 %, 100 % des lignes matchent), et
l'optimiseur choisissait à raison un scan complet (`type=ALL`) plutôt que
l'index, ce qui aurait été rapporté à tort comme un index manquant. Corrigé en
semant un second jeu, petit, à côté du gros — scénario honnête (plusieurs
imports coexistent toujours en usage réel, cf. `test_two_imports_coexist_independently`).

### 11.3 Observations non bloquantes (candidates C7, hors mandat C6)

Aucune ne justifie un changement de code dans un lot d'audit à iso-comportement
(règle commune §8) — signalées pour transparence :

1. **Pas de FULLTEXT sur la recherche libre** : le scan complet (`type=ALL`)
   de la recherche `q` reste rapide au volume actuel (0,36 s / 40 000 lignes)
   mais dégradera linéairement avec le volume Legacy cumulé (plusieurs
   classeurs importés au fil du temps). Piste C7 si le volume dépasse
   nettement l'ordre de grandeur validé ici : index `FULLTEXT` MariaDB sur
   `serial`/`reference`/`designation`/`client` — **changement de schéma**,
   donc hors mandat d'un lot d'audit (migration legacy 0002, à cadrer si
   besoin réel constaté).
2. **`designation` sans index dédié** (`legacy_rows`, migration 0001) —
   sans conséquence pratique : `designation` n'apparaît que dans la recherche
   libre à joker en tête (surface 5), jamais dans un filtre exact ; un index
   n'y changerait rien tant que le motif reste `LIKE '%...%'`.

### 11.4 Tests ajoutés (verrouillage d'invariants — aucune modif de production)

- `tests/test_legacy_import.py` (+3) : `test_public_main_never_reaches_legacy_database_or_routes`,
  `test_analyze_rejects_zip_bomb_through_the_real_route`,
  `test_analyze_surfaces_row_truncation_through_the_real_route`.
- `tests/test_legacy_consult.py` (+3) : `test_pagination_hostile_page_values_never_yield_unpaginated_response`,
  `test_report_error_ignores_forged_context_reads_it_from_db`,
  `test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente`.
- `tests/test_rbac_permissions_routes.py` (+1) : `test_custom_role_without_legacy_permission_denied_everywhere`.

Soit **+7 tests** (pas +8 : la table ci-dessus liste `test_public_main_never_...`
une fois par surface qu'elle appuie, mais un seul test a été écrit pour la
surface 1). Testcontainers MariaDB pour tout ce qui touche la sémantique SQL
(6 des 7), un seul test pur (isolation d'imports, sans base).

### 11.5 Validation empirique

- `ruff check app scripts tests` propre, `bandit -r app -c pyproject.toml -ll`
  « No issues identified » (aucun code `app/` touché par ce lot).
- `tests/test_legacy_import.py` : **29 passed** (Docker, 227 s).
- `tests/test_legacy_consult.py` : **15 passed** (Docker, ~5 min ; le test de
  charge a nécessité un correctif de méthodologie en cours de route, cf. §11.2
  — première version rejouée et corrigée AVANT tout commit).
- `tests/test_rbac_permissions_routes.py` : **9 passed** (SQLite, 7,7 s).
- **Suite complète AVEC Docker : 1050 passed / 0 failed / 0 skipped en 52 min
  34** (1043 baseline C5 + 7 tests C6) — DoD tenue, aucun skip. Historique des
  runs, en toute transparence : run 1 = 1 échec =
  `test_grant_concurrence_reelle_un_seul_gagnant` (portail), **deadlock
  MariaDB 1213 sous contention** — le flaky déjà documenté au C0 §1.2 et déjà
  rencontré identiquement au C4 (journal 2026-07-18), **hors périmètre C6**
  (aucun code portail touché par ce lot) ; rejoué SEUL 2 fois pour confirmer
  la nature flaky avant de conclure (1 échec puis 1 succès, mêmes symptômes
  1213) ; run 2 (Docker au calme) = **1050/0/0 propre**, reproduit sur pytest
  9.1.1.

## 12. Lot C7 — Qualité, couverture et observabilité (livré 2026-07-19, v1.23.0)

**Mandat** : lot d'EXÉCUTION (pas d'audit) — solder le backlog C7 (6 points)
accumulé pendant la mission + le volet qualité/couverture/observabilité de la
fiche mère §C7 (5 points). **Bump minor** (1.23.0) : contrairement à C5/C6, ce
lot MODIFIE du code de production (points 1, 2, 10). Iso-comportement partout
ailleurs ; tests contrat mobiles 1.1.2 verts SANS modification (§12.6).
Aucune migration.

### 12.1 Grille — 11 points traités

| # | Point | Livré | Preuve |
|---|---|---|---|
| 1 | Bouton catalogue suit `produits.importer` | `app/templates/product/attributes.html:285` : `user.role == "superadmin"` → `user_can("produits.importer")` (même arbitrage que le bouton Legacy, revue R4 mission B) | `test_import_link_follows_permission_for_custom_roles` (rôle perso avec/sans permission ; superadmin/admin non-régressés) |
| 2 | Rate-limit `GET /client/assets/{id}` | Limiteur PAR SESSION (`app/portal_web/composition.py` : `asset_view_session_limiter`, mêmes réglages génériques que la recherche — 60/10 min) câblé dans `app/portal_web/routes.py:349-355` AVANT `authorize_view` ; refus = MÊME redirection générique `notfound` (jamais un 429 distinctif) | `test_fiche_rate_limit_reponse_generique_meme_pour_un_droit_valide`, `test_fiche_usage_normal_reste_intact_sous_la_borne` ; suite portail Docker rejouée (36 passed, concurrence incluse) |
| 3 | Timeouts testcontainers explicites | `tests/conftest_mariadb.py::start_mariadb_container` : timeout EXPLICITE et documenté par conteneur (200 s, `LogMessageWaitStrategy` sur le message de log réel « ready for connections », pas le seul statut Docker) — remplace le filet global gonflé ; `TC_MAX_TRIES` réduit à 60 s (filet résiduel pour Ryuk/pull d'image). Piège empirique corrigé en vol : le motif intégré `MySqlContainer.wait_strategy_check_string` (double occurrence) NE MATCHE PAS sur `mariadb:11.4.12-ubu2404` — remplacé par un motif simple à une occurrence, conforme au message réel émis | Smoke `tests/test_roles_migration.py` rejoué 2× (échec avec l'ancien motif documenté puis succès, 176,68 s) ; 10 fichiers migrés au helper centralisé, un seul point de vérité |
| 4 | Flaky portail stabilisé (deadlock 1213) | `tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant` : retry BORNÉ (4 tentatives) sur `OperationalError` MySQL 1213 DANS le test, invariant inchangé (1 gagnant, N-1 conflits propres) ; **code de production `grant()` NON modifié** (consigne du brief) | Rejoué SEUL **3 fois de suite** : 99,23 s / 145,00 s / 144,50 s — 3/3 passed (§12.4) |
| 5 | Avertissements dépréciation | 2 avertissements UPSTREAM connus, non actionnables sans dépendance majeure : Starlette recommande `httpx2` (paquet à part, vérifié installable mais non adopté automatiquement par `TestClient` — migrer ~43 fichiers = changement d'infra de test majeur, hors périmètre) ; passlib 1.7.4 (**dernière version publiée**, vérifié via `uv pip install --dry-run`) accède en interne à `argon2.__version__` deprecated côté argon2-cffi (bug upstream non maintenu). Filtrés PRÉCISÉMENT par message dans `pyproject.toml` (jamais en bloc) | Run ciblé confirmé : aucune section « warnings summary » sur un run qui les affichait avant (STATUS §12.1 note empirique) |
| 6 | Note FULLTEXT Legacy (aucun code) | Seuil de déclenchement consigné : volume Legacy cumulé dépassant NETTEMENT ~40 000 lignes ET recherche libre ressentie lente. Marche à suivre : index `FULLTEXT` MariaDB sur `serial`/`reference`/`designation`/`client` — **changement de schéma** (migration legacy 0002), à cadrer HORS mission C si le besoin se confirme | Backlog C7 point 6 (STATUS, historique) — aucun code, conforme au mandat |
| 7 | Marqueurs pytest unit/integration/concurrency | Câblés dans `pyproject.toml` (`markers = [...]`) ; détection AUTOMATIQUE par `pytest_collection_modifyitems` (`tests/conftest.py`) sur la clôture transitive des fixtures MariaDB (`mariadb_engine`/`mariadb_session`/`legacy_url`/`portal_url`/`portal_engine`) — AUCUN test individuel à modifier pour en hériter (sauf 6 tests qui démarrent un conteneur DIRECTEMENT dans leur corps, décorés explicitement). AUCUN test supprimé ni affaibli ; CI (sans filtre) continue de tout lancer | `-m integration` : 101/1059 ; `-m concurrency` : 5/1059 (sous-ensemble de integration) ; `-m unit` : 958/1059 — partition exacte (958+101=1059 ; chiffres corrigés en revue coordinateur : la grille initiale citait une mesure intermédiaire 952+101=1053, prise avant l'ajout des 6 derniers tests du lot) |
| 8 | Couverture mesurée en CI | `pytest-cov` ajouté (`uv add --dev`) ; CI (`ci.yml`) : `--cov=app --cov-report=xml --cov-report=html --cov-report=term-missing`, artefact `coverage-report` uploadé (30 j) — **PAS de `--cov-fail-under`** (mesure d'abord, seuil PO à venir) | Rapport complet joint §12.2 (run avec Docker, chiffres réels) |
| 9 | Typage progressif (mypy strict) | 6 fichiers ciblés (nouvelles couches C1/C4) : `app/application/idempotence/__init__.py`, `app/application/mobile_batch/__init__.py`, `app/domain/services/mobile_cursor.py`, `app/domain/repositories/idempotency.py`, `app/core/production_config_validation.py`, `app/domain/repositories/document_counter.py`. **7 erreurs corrigées** (annotations `Settings`, `InstrumentedAttribute[str]`, `CursorResult[Any]`, retour `Iterator[...]`) → **zéro erreur**. Job CI DÉDIÉ (`mypy-new-layers`), INDÉPENDANT du job principal (`--follow-imports=silent` : le reste du code, non typé, n'est jamais vérifié) | `mypy --strict --follow-imports=silent` sur les 6 fichiers : `Success: no issues found in 6 source files` (rejoué en local avant commit) |
| 10 | Métriques 413/429 (`record_system_event`) | **413** (`BodyLimitMiddleware`) : paramètre `log_events` (défaut `False`) — `app.main` l'active explicitement (`log_events=True`), `app.public_main` reste à `False` PAR DÉFAUT (isolation F3, décision C3, commentaire explicite au call-site). Catégorie `security`, route+méthode en message, regroupement NATIF du mini-Sentry par catégorie (empreinte = catégorie seule) → **zéro spam** même sous martèlement. **429** : audit du code existant révèle que les 3 sources intranet/API (`/login` web, `/api/mobile/login`, `/sav`) sont **déjà** instrumentées via `record_security_event` (table `security_events`, avec route auto-extraite) depuis les missions B/RBAC — AUCUN gap réel, aucun doublon ajouté (`record_system_event` aurait été redondant) | `test_413_with_log_events_true_logs_a_security_event_with_route` (1 ligne, `occurrence_count` ≥ 3 sous martèlement), `test_413_with_log_events_false_never_logs` (isolation F3) |
| 11 | Tests de charge ciblés | 4 nouveaux tests (`tests/test_load_c7.py`, SQLite en mémoire, patron C6 — bornes généreuses anti-dérive) : login intranet répété, recherche produits web (~10k), pagination mobile page ~50 (~10k), import catalogue (5 000 réf.) | Chiffres exacts §12.3 |

### 12.2 Couverture — chiffres (run complet AVEC Docker)

**Globale : 77 %** (13 978 lignes instruments, 3 197 non couvertes — `app/`
entier, `pytest --cov=app`).

| Surface prioritaire | Fichiers | Lignes | Couverture |
|---|---|---|---|
| **Sécurité/auth** | `core/security.py`, `core/login_rate_guard.py`, `core/rate_limit.py`, `core/body_limit.py`, `web/routes/auth.py`, `api/routes/auth.py` | 325 | **87 %** |
| **Transactions/compteurs C1** | `domain/repositories/{document_counter,delivery_note,manufacturing_sheet,bundle}.py` | 265 | **92 %** |
| **Portail** | `portal_web/*`, `domain/portal/*`, `domain/portal_repositories/*`, `application/portal/*`, `web/routes/portal_admin.py`, `domain/portal_db.py` | 1 189 | **95 %** |
| **API mobile** | `api/*` | 994 | **72 %** |
| **Legacy** | `domain/legacy*`, `domain/legacy_repositories/*`, `application/legacy/*`, `web/routes/legacy_{admin,consult}.py` | 443 | **87 %** |

Point faible identifié (API mobile, 72 %) : `api/routes/serial.py` (34 %),
`api/routes/settings.py` (30 %), `api/routes/users.py` (34 %) — routes
d'administration API peu exercées par les tests contrat existants (surface
candidate C8/backlog, hors mandat C7 qui mesure sans corriger).

**Seuil indicatif proposé au PO** : 80 % sur les surfaces prioritaires (déjà
atteint pour transactions/portail/legacy/sécurité, à rattraper côté API
mobile), 70 % global — **aucun gate bloquant posé à ce stade** (mesure
d'abord, conformément au mandat).

### 12.3 Tests de charge — chiffres exacts

- **Login intranet répété** (10 cycles complets : rendu page + connexion
  Argon2id + rendu `/admin` + déconnexion) : **200,14 s** (~20 s/cycle — coût
  Argon2id délibéré, spec sécurité, pas une régression). Borné à 600 s (60
  s/cycle en moyenne).
- **Recherche produits web** (~10 000 lignes, filtre substring) : **11,18 s**.
- **Pagination mobile `GET /api/mobile/products`** (page ~50, volume ~10 000,
  `limit=200`) : **2,29 s** au total pour 50 sauts de curseur ; dernier saut
  (profondeur 50) : bien en-deçà de 2 s — aucune dérive avec la profondeur.
- **Import catalogue** (5 000 références, service applicatif direct) :
  **8,24 s**.

Aucune donnée client réelle ; tout généré. Harnais SQLite (pas de sémantique
SQL spécifique MariaDB sur ces 4 surfaces, contrairement au test de charge
C6).

### 12.4 Flaky portail — 3 replays consignés (point 4)

| Tentative | Résultat | Durée |
|---|---|---|
| 1 (isolée) | passed | 99,23 s |
| 2 (isolée) | passed | 145,00 s |
| 3 (isolée) | passed | 144,50 s |

Rejoué SEUL à chaque fois (consigne §1.2). Retry borné sur deadlock 1213
DANS le test uniquement ; `grant()` (production) inchangé.

### 12.5 Backlog C7 — soldé

Les 6 points du backlog accumulé pendant la mission (§ »Backlog C7« ci-dessous)
sont TOUS traités par ce lot (grille §12.1, points 1-6). Aucun report.

### 12.6 Validation empirique

- `ruff check app scripts tests` propre, `bandit -r app -c pyproject.toml -ll`
  « No issues identified ».
- `mypy --strict` (6 fichiers ciblés) : 0 erreur (§12.1 point 9).
- Marqueurs : `-m unit` 952 passed (aucun Docker) ; `-m integration` +
  `-m concurrency` couverts par la suite complète ci-dessous.
- **Suite complète AVEC Docker (+ couverture) : 1059 passed / 0 failed / 0
  skipped en 47 min 19** (1050 baseline C6 + 9 tests C7 : 1 RBAC bouton
  catalogue, 2 rate-limit portail, 2 journalisation 413, 4 charge) — DoD
  tenue, aucun skip, aucun flaky sur ce run (concurrence incluse dans la
  suite, pas de deadlock 1213 rencontré). Couverture globale **77 %**
  (détail §12.2). Reproduit sur pytest 9.1.1.
- Tests contrat mobiles 1.1.2 (`test_mobile_batch.py`, `test_mobile_idempotency.py`,
  `test_mobile_products_pagination.py`, `test_services.py`) : verts, **aucune
  modification** de ces fichiers dans ce lot.

## 13. Lot C8 — Recette et livraison (DERNIER lot, livré 2026-07-19, v1.23.1)

**Mandat** : recette globale de la branche `hardening/backend-post-rbac`
(C0→C7, v1.18.0 → v1.23.0) et préparation de la livraison. Ce lot NE MERGE
PAS — la PR unique vers `main` est ouverte par le coordinateur après revue.
**Résultat : iso-comportement total, AUCUN correctif de code de production
nécessaire** — un gap de méthodologie de test a été trouvé et comblé (chaîne
mirror, §13.2), zéro régression de comportement applicatif. **Bump patch**
(1.23.1), conforme au mandat (recette/doc/tests, aucun code app/ modifié).

### 13.1 Rapport de recette — DoD backend (PO) → preuve

| # | Critère DoD | Preuve |
|---|---|---|
| 1 | Aucun numéro métier réutilisable ou concurrent | C1 (`document_counters`, verrou `FOR UPDATE`, migration 0022 seedée au MAX+1) ; **reconfirmé ce lot** par `test_recette_migration_0021_vers_head_puis_retour_avec_donnees_representatives` sur un jeu représentatif de 111 lignes AVEC trous de numérotation volontaires (§13.2) |
| 2 | Aucun corps HTTP chargé sans limite | C2 (`BodyLimitMiddleware`, plafonds intranet/public/login dédié) + C7 (413 journalisés côté intranet, isolation F3 préservée côté public) |
| 3 | Portail client audité et isolé | C5 (audit 10 surfaces, 8 correctifs PR #41 non régressés) + C7 (rate-limit `GET /client/assets/{id}`) — suite portail rejouée ce lot (§13.4) |
| 4 | Configuration de production fail-closed | C3 (`production_config_validation.py`, câblé au lifespan des 2 apps) — documenté PROD_CHECKLIST §4bis ce lot |
| 5 | API mobile paginée et batchée | C4 (curseur opaque, 2 endpoints batch, idempotence migration 0023) — contrat 1.1.2 non modifié, preuve §13.3 |
| 6 | Aucun problème Bandit moyen/élevé | `bandit -r app -c pyproject.toml -ll` : « No issues identified » (rejoué ce lot) |
| 7 | Aucune vulnérabilité runtime connue | `pip-audit` (via `uv run --with pip-audit`, scope = dépendances RÉELLES du projet, pas un environnement éphémère isolé) : **No known vulnerabilities found** (seul `apsys-qr-intranet` lui-même skippé, package local non publié — normal) ; Security CI (Gitleaks/Trivy/Bandit) verte sur le dernier push (§13.4) |
| 8 | Suite complète et migrations vertes | Suite complète AVEC Docker : voir §13.5 ; 4 chaînes de migrations vertes (principale 0021→head→0021 + mirror/portal/legacy upgrade head), détail §13.2 |

### 13.2 Test de migration depuis un état représentatif

**Chaîne principale** (`test_recette_migration_0021_vers_head_puis_retour_avec_donnees_representatives`,
`tests/test_recette_migration_c8.py`) : upgrade jusqu'à `0021` (état
main/NAS post missions A+B) → peuplement GÉNÉRÉ représentatif (**111
lignes** : 60 produits, 27 bons de livraison sur 30 créés — 3 supprimés dont
le DERNIER —, 18 fiches de fabrication sur 20 — 2 supprimées dont la
DERNIÈRE —, 14 bundles sur 15 — 1 supprimé) → `alembic upgrade head` (0022
puis 0023, un seul saut, comme en prod) → **vérifications** :
- `document_counters` seedé exactement au MAX des serials SURVIVANTS + 1 par
  type (`delivery_note: 28`, `manufacturing_sheet: 19`, `bundle: 15`) —
  jamais au total créé, ce qui aurait autorisé une collision future si le
  dernier numéro d'un type avait été supprimé (cas couvert délibérément) ;
- `idempotency_keys` (0023) créée ;
- **zéro perte ni duplication** de donnée métier pendant l'upgrade (comptage
  exact des 4 tables avant/après) ;
- `alembic downgrade` complet → `0021` : `document_counters` et
  `idempotency_keys` disparaissent, **les données métier survivent
  intactes** (comptages identiques, premier BL toujours `BL000001`) — preuve
  que seule la mission C est réversible, jamais les données antérieures.

**Chaînes mirror/portal/legacy** — écart de méthodologie DÉCOUVERT en
préparant ce lot (le brief C8 supposait les 3 « déjà couvertes par les tests
existants » ; vérifié plutôt que supposé, conformément à la discipline de
toute la mission) :
- **legacy** et **portal** : RÉELLEMENT couvertes par
  `test_legacy_migrations.py::test_legacy_migrations_full_lifecycle` et
  `test_portal_migrations.py::test_portal_migrations_full_lifecycle`
  (`alembic upgrade head` exécuté pour de vrai contre un conteneur MariaDB
  vierge) — rejouées ce lot, vertes (§13.5).
- **mirror** : **PAS réellement couverte** — les 2 tests qui touchent son
  schéma (`test_mirror_sync_run_integration.py`, `test_public_assets.py`)
  reproduisent le DDL attendu À LA MAIN dans une fixture (leurs propres
  commentaires le disent : « le manager ne crée plus la table, la fixture
  reproduit ce DDL ») — **aucun test n'exécutait jamais réellement**
  `alembic/mirror/versions/000{1,2,3}`. Une régression dans ces 3 fichiers de
  migration (ex. syntaxe invalide sur une version MariaDB donnée) serait
  passée inaperçue indéfiniment. **Comblé dans ce lot** :
  `test_recette_mirror_chain_upgrade_head_matches_tests_hardcoded_schema`
  exécute réellement les 3 migrations mirror depuis une base vierge et
  compare le résultat au schéma que les 2 fixtures existantes supposent —
  **aucune divergence trouvée** (mêmes tables, mêmes colonnes, `public_token`
  bien ajouté par la 0002/0003) : le gap était méthodologique (test non
  représentatif du mécanisme réel), pas un bug de schéma. Aucun correctif de
  code nécessaire — seul un test manquant comblé, cohérent avec le bump
  patch de ce lot.

### 13.3 Vérification contrat mobile 1.1.2 avant déploiement

Fichiers contrat (liste exacte, fiche §C8) : `test_api_auth.py`,
`test_api_mobile_split.py`, `test_api_product.py`, `test_mobile_logistique.py`,
`test_mobile_logistique_specific.py` (les 2 fichiers réels derrière le
glob `test_mobile_logistique*.py`), `test_mobile_references_contract.py`,
`test_mobile_resolve_token.py`, `test_mobile_workflows.py`.

- `git diff 00a6bf8..HEAD -- <ces 8 fichiers>` : **vide** (0 ligne, tous
  fichiers confirmés existants avant diff — pas un faux zéro sur un chemin
  inexistant).
- Rejoués : **55 passed** (13,02 s, aucun Docker requis pour ces 8 fichiers).
- Contrat 1.2 (`docs/api/MOBILE_API_1_2.md`) : additif uniquement, consommé
  par Codex pour la future mission D5 Android — non touché par C0→C8.

### 13.4 Outils et CI/Security (constat, sans relance)

- `ruff check app scripts tests` : propre.
- `bandit -r app -c pyproject.toml -ll` : « No issues identified ».
- `mypy --strict --follow-imports=silent` (6 fichiers ciblés C7) : 0 erreur.
- `pip-audit` (`uv run --with pip-audit -- pip-audit`, scope = environnement
  RÉEL du projet) : **No known vulnerabilities found**.
- `gh run list --branch hardening/backend-post-rbac` : CI et Security
  **verts** sur le dernier push (`19b4d7b`, brief C8) — **constaté, pas
  relancé** (conforme au mandat). Détail par job (`gh run view --json jobs`) :
  `lint-and-test` ✅, `mypy-new-layers` ✅ (CI) ; Security ✅.
- CHANGELOG relu sur toute l'échelle v1.18.1 → v1.23.0 : chaîne de versions
  **complète et cohérente**, aucun saut, aucune entrée manquante (10
  entrées : 1.18.1, 1.19.0/C1, 1.20.0+1.20.1/C2, 1.21.0/C3, 1.22.0/C4,
  1.22.1/C5, 1.22.2/C6, 1.23.0/C7).

### 13.5 Suite complète — chiffres finaux

**1061 passed / 0 failed / 0 skipped en 49 min 42** (1059 baseline C7 + 2
tests de recette C8 : migration représentative + chaîne mirror). Zéro flaky,
zéro skip, run unique et propre. Migrations vertes sur les 4 chaînes :
principale (0021→head→0021, §13.2), mirror (upgrade head réel, gap comblé),
portal (`test_portal_migrations_full_lifecycle`, 95,06 s), legacy
(`test_legacy_migrations_full_lifecycle`, 86,36 s) — les deux dernières
REJOUÉES telles quelles (aucune modification), confirmant que « déjà
couvertes par les tests existants » était exact pour elles (contrairement à
mirror, §13.2). Concurrence portail : incluse dans ce run complet (pas
rejouée séparément ce lot, déjà stabilisée et prouvée 3× au Lot C7) — aucun
deadlock 1213 rencontré. Reproduit sur pytest 9.1.1.

### 13.6 Synthèse de mission (C0 → C8, v1.18.0 → v1.23.1)

**Ce que la mission a changé** (résumé exécutif pour la description de PR,
détail complet §6-§13 de ce document) :
- **C1** — numéros métier (BL/fiches/bundles) : `COUNT(*)+1` → compteur
  persistant verrouillé (`FOR UPDATE`), migration 0022, aucune réutilisation
  ni collision concurrente possible.
- **C2** — plafond global de corps HTTP (middleware dédié intranet/public),
  borne dédiée basse sur le login mobile anonyme, bornes upload (photos,
  Excel anti zip-bomb, magic bytes images/PDF).
- **C3** — configuration de production fail-closed (les 2 apps refusent de
  démarrer si la config est dangereuse), supply-chain CI durcie (actions
  épinglées SHA, Trivy vérifié, image Python par digest, SBOM).
- **C4** — contrat API mobile 1.2 additif (pagination curseur, 2 endpoints
  batch, idempotence migration 0023, N+1 éliminés) — zéro régression APK 1.1.2.
- **C5** — audit complet du portail client (10 surfaces, conformité intégrale).
- **C6** — audit complet Legacy DB (8 surfaces, conformité intégrale, test
  de charge 40 000 lignes).
- **C7** — qualité/observabilité : RBAC bouton catalogue, rate-limit fiche
  portail, testcontainers stabilisés, couverture mesurée, typage progressif,
  métriques 413, tests de charge.
- **C8** — recette globale, gap de test mirror comblé, doc de rollback,
  PROD_CHECKLIST à jour, brouillon de PR.

**Dettes assumées** (décisions actées, PAS des oublis) :
- Couverture API mobile **72 %** (`serial.py`/`settings.py`/`users.py` peu
  exercés) — mesuré C7, aucun gate posé, seuil à décider par le PO.
- FULLTEXT Legacy — non posé (changement de schéma hors mandat d'audit),
  seuil de déclenchement consigné §11.3 (C6).
- `-m unit` ne tient pas le <2 min visé par la fiche C7 (24-27 min réel,
  coût Argon2id délibéré sur les tests d'authentification — choix de
  sécurité assumé, pas un bug).
- 3 observations non bloquantes du portail (C5 §10.3) et 2 du Legacy (C6
  §11.3) restent en l'état, actées par le coordinateur.

**Backlog pour missions futures** (hors mandat C0→C8) :
1. Décider un seuil de couverture CI (aujourd'hui mesuré, non bloquant).
2. FULLTEXT Legacy si le volume cumulé dépasse largement ~40 000 lignes.
3. Couverture API mobile ciblée sur `serial.py`/`settings.py`/`users.py`.
4. Mission E (Legacy → portail, cadrage déjà fait, backlog PO).
5. Mission D mobile Android (Codex, consomme le contrat 1.2 additif).

## Journal

- **2026-07-20 — Revue coordinateur C8 (Fable 5) : APPROUVÉE, 2 correctifs
  mineurs — MISSION C TERMINÉE.** Rejeux empiriques : suite complète AVEC
  Docker rejouée par le coordinateur → **1061 passed / 0 failed / 0 skipped
  en 55 min 05** (identique à la livraison) ; les 8 fichiers contrat 1.1.2 rejoués
  **55/55** ET `git diff 00a6bf8..HEAD` re-vérifié VIDE par le coordinateur
  lui-même ; les 2 tests de recette rejoués **2/2 (4 min 32)** ;
  `ruff`/`bandit`/`mypy` (6 fichiers)/`pip-audit` (« No known vulnerabilities
  found ») rejoués propres ; échelle CHANGELOG 1.18.1 → 1.23.1 vérifiée sans
  saut ; ajouts PROD_CHECKLIST scannés : aucun secret, aucune IP réelle ;
  §15bis rollback relu (ordre stop → downgrade → rebuild TOUTES images →
  restore §15 si besoin : correct). Correctif 1 : `get_settings.cache_clear()`
  ajouté au teardown du test de migration principal (cache lru pollué pour la
  suite du run si le test tournait isolé — même hygiène que le test mirror).
  Correctif 2 : ligne C8 du tableau des lots (restée « à venir », 3e
  occurrence de cet oubli). Salué : le gap de méthodologie mirror découvert
  en vérifiant plutôt qu'en supposant (le brief affirmait les 3 chaînes déjà
  couvertes — c'était faux pour mirror). Push coordinateur + CI, puis **PR
  unique vers `main`** sur la base du brouillon
  `docs/ai/PR_DESCRIPTION_DURCISSEMENT.md`.

- **2026-07-19 — C8 (exécuteur, Sonnet 5) — DERNIER LOT** : recette et
  livraison. **Version 1.23.0 → 1.23.1** (patch — recette/doc/tests
  uniquement, AUCUN code de production modifié). Aucune migration. 6 travaux
  (fiche §C8) : suite + outils rejoués (ruff/bandit/mypy/pip-audit propres,
  CI+Security constatées vertes sur le dernier push sans relance) ; test de
  migration représentatif 0021→head→0021 (111 lignes générées, trous de
  numérotation volontaires, compteurs 0022 vérifiés au MAX survivant + 1,
  0023 vérifiée, zéro perte de donnée métier au round-trip) ; **gap de
  méthodologie découvert et comblé sur la chaîne mirror** (aucun test
  n'exécutait RÉELLEMENT ses 3 migrations avant ce lot — 2 fixtures
  reproduisaient le schéma à la main ; comblé, zéro divergence trouvée,
  aucun correctif de code nécessaire) ; rollback documenté (nouvelle section
  PROD_CHECKLIST §15bis, ordre exact downgrade→image→restauration, pièges
  connus rappelés) ; PROD_CHECKLIST à jour (§4bis nouvelles variables C0-C7,
  §16 job mypy ajouté) ; contrat mobile 1.1.2 reconfirmé (diff vide sur les
  8 fichiers réels, 55/55 rejoués verts) ; CHANGELOG relu (chaîne complète
  v1.18.1→v1.23.0) ; STATUS §13 = rapport de recette DoD→preuve + synthèse
  de mission complète + brouillon de PR déposé
  (`docs/ai/PR_DESCRIPTION_DURCISSEMENT.md`). **Suite complète AVEC Docker :
  1061 passed / 0 failed / 0 skipped en 49 min 42** (1059 + 2 tests C8),
  zéro flaky, migrations des 4 chaînes vertes. **Prochaine étape : revue
  coordinateur, puis PR unique vers `main` (coordinateur) — DERNIER LOT de
  la mission.**

- **2026-07-19 — Revue coordinateur C7 (Fable 5) : APPROUVÉE, 2 correctifs
  coordinateur.** Rejeux empiriques : suite complète AVEC Docker rejouée par le
  coordinateur → **1059 passed / 0 failed / 0 skipped en 46 min 26** ; suite
  `-m unit` seule → **958 passed sans Docker (27 min, tests de charge
  inclus)** ; concurrence portail rejouée SEULE (1 passed, 2 min 09, retry C7
  en place) ; `ruff`/`bandit` propres ; `mypy --strict` sur les 6 fichiers
  ciblés : 0 erreur ; partition des marqueurs vérifiée par collecte. Critère
  n°1 vérifié : fichiers contrat APK 1.1.2 **sans aucune diff** (seul
  `test_mobile_batch_mariadb.py`, créé au C4, migre au helper conteneur).
  Code de production relu en entier : limiteur fiche portail placé AVANT
  `authorize_view` (les refus n'écrivent plus d'audit — objectif atteint),
  refus générique conforme ; 413 → `record_system_event` catégorie `security`
  (valide dans `CATEGORY_CHOICES`, aucune collision d'appelant, best-effort
  interne), isolation F3 préservée (`log_events` omis côté public) ; 7
  corrections mypy = annotations pures ; teardown conteneur garanti
  (`finally: container.stop()`) ; retry flaky borné conforme au brief,
  `grant()` intouché. **Correctif 1 (vrai flaky attrapé en revue)** :
  `test_charge_import_catalogue` a échoué en run combiné (borne 30 s dépassée
  sous contention CPU, 8 s nominal) → borne portée à 120 s (anti-dérive
  toujours discriminant, une O(n²) se chiffrerait en minutes). **Correctif 2**
  : chiffres de partition §12.1 corrigés (952+101=1053 = mesure intermédiaire
  → réel livré 958+101=1059 ; idem la mention « 952 passed » de §12.6, lue
  comme historique du run exécuteur). Push coordinateur + surveillance CI.

- **2026-07-19 — C7 (exécuteur, Sonnet 5)** : qualité, couverture et
  observabilité livrées. **Version 1.22.2 → 1.23.0** (minor — ce lot MODIFIE
  du code de production, contrairement à C5/C6). **Aucune migration.** 11
  points traités (grille §12.1) : bouton catalogue aligné sur la permission
  réelle ; rate-limit par session posé sur `GET /client/assets/{id}` (portail
  rejoué avec Docker, concurrence incluse, 36/36) ; timeouts testcontainers
  explicites par conteneur (piège empirique corrigé : le motif intégré de la
  librairie ne matchait pas l'image MariaDB réelle) ; flaky portail stabilisé
  par retry borné sur deadlock 1213 DANS le test (production `grant()`
  inchangée), rejoué SEUL 3× (99/145/145 s) ; 2 avertissements de dépréciation
  filtrés précisément (upstream non actionnables, passlib déjà à sa dernière
  version) ; note FULLTEXT Legacy consignée sans code ; marqueurs
  unit/integration/concurrency câblés par détection AUTOMATIQUE (clôture
  transitive des fixtures, aucun test individuel touché) ; couverture mesurée
  en CI (artefact, sans gate) ; mypy strict sur 6 fichiers des nouvelles
  couches C1/C4 (7 erreurs corrigées → 0), job CI dédié indépendant ; 413
  journalisés dans le mini-Sentry existant côté intranet (isolation F3
  préservée côté public) — audit du 429 : déjà entièrement instrumenté par
  les missions B/RBAC, aucun gap réel, aucun doublon ajouté ; 4 tests de
  charge ciblés (login, recherche, pagination mobile profonde, import
  catalogue). `ruff`/`bandit`/`mypy` propres. **Suite complète AVEC Docker +
  couverture : 1059 passed / 0 failed / 0 skipped en 47 min 19** (1050 + 9
  tests C7), **couverture globale 77 %** (détail par surface prioritaire
  §12.2 : sécurité/auth 87 %, transactions/compteurs C1 92 %, portail 95 %,
  API mobile 72 %, Legacy 87 %).

- **2026-07-19 — Revue coordinateur C6 (Fable 5) : APPROUVÉE, 1 correctif
  documentaire.** Rejeux empiriques : suite complète AVEC Docker rejouée par le
  coordinateur → **1050 passed / 0 failed / 0 skipped en 42 min 22** (identique
  à la livraison, aucun flaky sur ce run) ; les 3 fichiers de tests touchés
  rejoués → **53/53 en 8 min 48** (dont le test de charge 40 000 lignes
  MariaDB) ; `ruff` propre, `bandit` « No issues identified ». Nature du lot
  vérifiée par `git diff` : **zéro code de production modifié** (bump seul ;
  `uv.lock` = simple rattrapage de la version projet restée à 1.22.0) — bump
  patch 1.22.2 justifié, aucune migration. Spot-checks fichier:ligne de la
  grille §11, tous exacts (public_main ne monte que `portal_router`,
  `assert_safe_xlsx_archive` aux 3 entrées du parseur, borne de pagination,
  contexte de signalement relu en base, `replace_import` atomique borné au jeu
  visé). Verdict EXPLAIN validé : scan complet de la recherche libre = propriété
  du motif LIKE à joker en tête, PAS un index manquant — pas de STOP ; piège de
  sélectivité corrigé par l'exécuteur avant commit salué. Correctif
  coordinateur : ligne C6 du tableau des lots (restée « à venir »). Push
  coordinateur + surveillance CI.

- **2026-07-19 — C6 (exécuteur, Sonnet 5)** : audit Legacy DB, imports et
  charge livré. **Version 1.22.1 → 1.22.2** (patch — audit sans changement de
  code de production). **Aucune migration.** 8 surfaces auditées (fiche §C6),
  TOUTES conformes, chacune adossée à un test (§11.1). Isolation `apsys_qr_legacy`
  reconfirmée (routes Legacy exclusivement dans `app.web.routes`, jamais
  atteignables depuis `app.public_main`) ; bornes XLSX (anti zip-bomb, `max_rows`)
  prouvées de bout en bout via la vraie route HTTP, pas seulement le parseur nu ;
  pagination prouvée résistante aux valeurs hostiles (0, négatif, énorme, non
  numérique) ; EXPLAIN réel sur 40 020 lignes : recherche libre en scan complet
  (attendu — LIKE à joker en tête, pas un index manquant) mais rapide (0,36 s),
  filtre exact (jeu+feuille) en `index_merge` sur les 2 index posés (0,013 s) —
  aucun index manquant, pas de STOP ; test de charge 40 000 lignes : 32,3 s,
  pic mémoire Python 0,7 Mo (`tracemalloc`, `resource`/`psutil` indisponibles
  sous Windows) ; signalement d'erreur prouvé résistant à l'injection de
  contexte (valeurs forgées du formulaire jamais reprises, contexte relu en
  base par `row_id`) ; RBAC Legacy prouvé sur un rôle réellement personnalisé
  sans aucune permission Legacy (invariant jamais exercé jusqu'ici — les 3
  rôles système ont tous `legacy.consulter` par défaut). Piège de méthodologie
  de test corrigé en cours de rédaction (§11.2 : filtre EXPLAIN d'abord testé
  sur l'unique import de la table, sélectivité nulle, corrigé en semant un
  second jeu de données). 2 observations non bloquantes transmises à C7
  (§11.3, backlog mis à jour). `ruff`/`bandit` propres. **Suite complète AVEC
  Docker : 1050 passed / 0 failed / 0 skipped en 52 min 34** (1043 baseline C5
  + 7 tests C6) ; 1 échec flaky pré-existant hors périmètre
  (`test_grant_concurrence_reelle_un_seul_gagnant`, portail, deadlock MariaDB
  1213 — déjà vu identiquement au C4) confirmé flaky par rejeu isolé puis
  résolu par un second run complet propre (détail §11.5).

- **2026-07-19 — Revue coordinateur C5 (Fable 5) : APPROUVÉE, 2 correctifs
  documentaires.** Rejeux empiriques : suite complète AVEC Docker rejouée par
  le coordinateur → **1043 passed / 0 failed / 0 skipped en 40 min 08**
  (identique à la livraison) ; 3 tests de verrouillage rejoués (3/3, 2,9 s) ;
  test de concurrence portail rejoué SEUL sur MariaDB (1 passed, 1 min 46) ;
  `ruff` propre, `bandit` « No issues identified ». Nature du lot vérifiée par
  `git diff` : **zéro code de production modifié** (seul `app/__init__.py` pour
  le bump) — bump patch 1.22.1 justifié, aucune migration. Affirmations
  file:ligne de la grille §10 spot-checkées, toutes exactes (FOR UPDATE,
  revoke WHERE org, cookies `__Host-`, revérification de session à chaque
  requête, placement des limiteurs, sanitisation tokens, no-store/noindex,
  absence de limiteur sur le GET fiche). Correctifs coordinateur : (1) ligne
  C5 du tableau des lots mise à jour (restée « à venir ») ; (2) arbitrage de
  la question §10.3-1 → **point 5 ajouté au backlog C7** (limiteur session sur
  `GET /client/assets/{id}`). Push coordinateur + surveillance CI.

- **2026-07-18 — C5 (exécuteur, Opus 4.8)** : audit complet du portail client
  livré. **Version 1.22.0 → 1.22.1** (patch — audit sans changement de code de
  production). **Aucune migration.** Les 8 correctifs PR #41 confirmés non
  régressés ; 10 surfaces auditées, TOUTES conformes, chacune adossée à un test
  (§10.1/§10.2). 3 invariants réels non couverts jusqu'ici verrouillés par de
  nouveaux tests (fixation de session, rejeu de cookie révoqué, révocation
  immédiate mid-session — §10.4). Aucun écart de production trouvé (portail déjà
  durci par la revue 10 agents de la PR #41 + non-régression A/B/C1-C4). 3
  observations non bloquantes transmises à C7 (§10.3), dont 1 question au
  coordinateur (rate-limit de `GET /client/assets/{id}`). Test de concurrence
  MariaDB rejoué SEUL (consigne §1.2) : 1 passed (90 s). `ruff`/`bandit`
  propres. **Suite complète AVEC Docker : 1043 passed / 0 failed / 0 skipped en
  49 min 17** (1040 C4 + 3 C5, voir §10.5). Commit sur la branche, pas de push
  (revue coordinateur).

- **2026-07-18 — Revue coordinateur C4 (Fable 5) : APPROUVÉE, 1 correctif
  documentaire.** Rejeux empiriques : suite complète AVEC Docker rejouée par le
  coordinateur → **1040 passed / 0 failed / 0 skipped en 46 min 25** (identique
  à la livraison) ; tests ciblés C4 rejoués (60/60 dont les 6 MariaDB —
  atomicité tout-ou-rien prouvée en base, rejeu idempotent appliqué une seule
  fois, migration 0023 up/down) ; **contrat APK 1.1.2 : 52/52 verts et les 7
  fichiers de tests contrat INTACTS (diff vide)** — critère n°1 tenu ; `ruff`
  propre ; `bandit` « No issues identified ». Lecture intégrale :
  `mobile_cursor` (curseur signé, empreinte de filtres, `itsdangerous` déjà en
  dépendance → `--frozen` sain), `application/idempotence` (transaction unique,
  course concurrente par unicité + rollback/rejeu, purge opportuniste),
  `application/mobile_batch` (validation complète AVANT toute écriture),
  `active_page` (keyset `limit+1`), migration 0023, handler `ApiError.error_code`
  additif. Modification des 2 tests R4 jugée LÉGITIME (égalité stricte →
  présence : le champ `api_capabilities` est additif par conception). Absence de
  0024 validée (EXPLAIN §9.3 : PRIMARY/index `serial`).
  - **Correctif coordinateur (docs)** : les décisions figées mentionnaient
    « affectation d'un lot = tout-ou-rien » ; la 1.2 ne livre pas d'endpoint
    batch d'affectation (liste de capacités figée sans `batch.assign`) et
    `/mobile/scan/save` est intouchable (1.1.2). Ajout au contrat §3.3 de la
    ligne « Affectation d'un lot de scans » (comportement réel 1.1.2 : résultats
    par élément, commit unique) + note de périmètre, et entrée « (bis) » au
    canal Codex demandant confirmation (`batch.assign` additif si D5 en a
    besoin). Aucun correctif de code.

- **2026-07-18 — C4 (exécuteur, Opus 4.8)** : contrats API mobile 1.2 +
  performances livrés. **Version 1.21.0 → 1.22.0** (minor). **Migration 0023**
  (idempotence) ; **aucune 0024** (EXPLAIN : requêtes chaudes déjà sur PRIMARY /
  index `serial`, §9.3). Détail §9. Décisions figées avec Codex appliquées telles
  quelles ; **addendum C4 (retour/SAV au scan, décision PO 2026-07-18) intégré**.
  Contrat publié `docs/api/MOBILE_API_1_2.md` (chaque affirmation adossée à un
  test). Nouveaux modules : `mobile_cursor` (curseur signé), `IdempotencyKey`/
  `IdempotencyRepository` + `application/idempotence` (transaction unique
  opération+idempotence), `application/mobile_batch`, routeur `mobile_batch.py`
  (DISTINCT du sous-paquet `mobile` figé). N+1 ship + fiche fab → lecture de lot.
  - **Zéro régression APK 1.1.2** : contrat mobile **52/52** sans modification
    (dont `test_api_mobile_split`, routes figées). **2 tests R4**
    (`test_rbac_permission_templates.py`) figeaient `api_capabilities ==
    ["rbac.permissions"]` (égalité exacte) → mis à jour en **présence** (le champ
    est ADDITIF par décision Codex ; capacités additives = rétrocompatibles, un
    APK ignore les noms inconnus) : ce n'est PAS une régression de contrat APK,
    c'est l'assertion de test qui figeait une valeur que le lot fait sciemment
    croître.
  - Tests C4 : pagination (7), idempotence (6), batch (9 dont 3 return_sav),
    N+1 (2), `scan_status_payload`/secondary_actions (2) — SQLite ;
    `test_mobile_batch_mariadb.py` (6) — **MariaDB** : atomicité tout-ou-rien
    prouvée EN BASE (stock + return_sav), rejeu idempotent appliqué une seule
    fois, QC partiel entre produits, migration 0023 up/down.
  - `ruff` propre, `bandit -r app -c pyproject.toml -ll` « No issues identified »,
    `compileall` propre. `test_alembic_no_drift` + `test_schema_validation`
    (29 tables) verts (MariaDB) : modèle ↔ migration 0023 cohérents.
  - **Suite complète AVEC Docker : 1040 passed / 0 failed / 0 skipped en 41 min
    01** (1008 baseline C3 + 32 tests C4) — DoD tenue. Historique des runs, en
    toute transparence : run 1 = 2 échecs (les 2 assertions R4 d'égalité exacte
    `api_capabilities` ci-dessus, 0 skipped) → corrigées ; run 2 = 1 échec =
    `test_grant_concurrence_reelle_un_seul_gagnant` (portail), **deadlock MariaDB
    1213 sous contention** — le flaky documenté au C0 §1.2, hors périmètre C4
    (aucun code portail touché), **rejoué vert en isolation** (84 s) ; run 3
    (Docker au calme, aucun conteneur orphelin) = **1040/0/0 propre**. Premier
    commit = lot complet ; toute suite = commit de suite (JAMAIS d'amend, consigne
    de brief). Pas de push (revue coordinateur).

- **2026-07-18 — Revue coordinateur C3 (Fable 5) : APPROUVÉE, zéro correctif.**
  Rejeux empiriques : suite complète AVEC Docker sur pytest 9.1.1 rejouée par le
  coordinateur → **1008 passed / 0 failed / 0 skipped en 37 min 04** (confirme
  le run exécuteur) ; ruff/bandit propres ; 22/22 tests validateur ; épinglages
  vérifiés en AMONT et INDÉPENDAMMENT : checksum Trivy 0.72.0 conforme au
  `trivy_0.72.0_checksums.txt` officiel (curl + grep coordinateur), digest
  `python:3.12-slim` identique au tag courant via l'API Docker Hub (le
  `docker manifest inspect` local échouait pour cause réseau, PAS de digest
  faux — recoupé par le build local réel de l'exécuteur §8.3). pip-audit :
  plus aucun avis. Lecture de fond : source unique des contrôles bien
  factorisée, `record_system_event` absent du lifespan public (isolation F3
  respectée), README profils dev/prod nets. Seule inconnue assumée : syntaxe
  du job SBOM, jugée au premier run CI post-push (surveillé par le
  coordinateur). Hors mandat : incident Docker local du C2 soldé par le
  coordinateur (conteneurs db/backup recréés sur volumes INTACTS — zéro perte ;
  `.env.db` recréé placeholder, `.env.backup` à refournir par le PO). Brief C4
  émis. Push coordinateur.

- **2026-07-18 — C3 (exécuteur, Sonnet 5)** : configuration de production
  fail-closed + supply-chain livrées. **Version 1.20.1 → 1.21.0** (minor).
  **Aucune migration.** Audité l'existant en premier (§8.1) : le validateur
  était déjà complet fonctionnellement, seulement jamais appelé au démarrage
  réel — comblé en le déplaçant vers `app/core/production_config_validation.py`
  (source unique) et en le câblant au lifespan des 2 apps (avant la validation
  de schéma), mode dev strictement inchangé, `app.public_main` sans écriture
  base principale (isolation F3). README corrigé (exemple prod HTTP
  contradictoire — aurait été refusé par le validateur lui-même). Supply-chain
  complète : `uv sync --frozen` CI+Docker, pytest 9.1.1 (pip-audit "No known
  vulnerabilities found"), 5 GitHub Actions épinglées SHA (vérifiées `gh api`),
  Trivy par release exacte + `sha256sum -c`, image Python épinglée digest
  (**vérifiée par build Docker local réussi + inspection du venv/app importé**),
  job CI SBOM CycloneDX pour les 2 images. Digests/SHA récupérés via `gh api`
  (authentifié, fiable) plutôt que WebFetch quand possible — sinon
  double-vérifiés par 2 requêtes indépendantes. Tests :
  `tests/test_production_config_lifespan.py` (7 cas, refus/passage/mode dev ×
  intranet/publique). `ruff` propre, `bandit -ll` « No issues identified ».
  **Suite complète AVEC Docker : 1008 passed / 0 failed / 0 skipped en 45 min
  39, sur pytest 9.1.1** — DoD tenue. Premier commit `6c77b6a` (lot complet),
  cette entrée de STATUS = commit de suite (jamais d'amend, consigne du brief
  suite à la leçon C2). Pas de push (revue coordinateur).
  - ⚠️ **Point non résolu, hors mandat exécuteur** : `apsys-qr-app` reste
    `unhealthy` depuis l'incident Docker du Lot C2 (conteneurs `apsys-qr-db`/
    `apsys-qr-backup` supprimés par erreur, `docker compose up -d` bloqué par
    le classifier sur le checkout partagé `D:\New project`). Signalé au PO en
    fin de C2, non touché dans ce lot (hors périmètre, checkout partagé
    interdit par les règles de la mission). Le worktree `D:/hardening-backend`
    et le run pytest Docker (testcontainers, conteneurs indépendants) n'en
    dépendent pas.

- **2026-07-17 — Revue coordinateur C2 (Fable 5) : APPROUVÉE, 2 correctifs
  coordinateur (v1.20.1).** Lecture de fond sans reproche (middleware monté le
  plus externe → son exception interne est captée avant le
  `ServerErrorMiddleware` ; bornes max+1 aux 4 surfaces ; guard ZIP sans
  décompression ; magic bytes dans `add_photo`). Rejeux : ruff/bandit propres,
  1001 collectés, nouveaux tests + régression photos 23/23 + régression élargie
  de la revue C1 réutilisée. **Correctif 1 (doc)** : `config.py` renvoyait vers
  `docs/database/REVERSE_PROXY_NAS.md` (inexistant) → `docs/PROD_CHECKLIST.md
  §10.1` (absorbé ensuite dans le commit amendé du lot). **Correctif 2 (infra
  tests, anticipe C7)** : 3 runs complets coordinateur + 1 run exécuteur, tous
  **0 échec**, mais 66 / 34 / 13 skips selon la charge — cause unique prouvée :
  démarrage du conteneur MariaDB > 120 s sous contention (défaut testcontainers,
  conteneur pourtant démarré) → `TC_MAX_TRIES=300` posé dans `tests/conftest.py`
  (lu à l'import, couvre les ~20 points de création ; timeouts explicites par
  conteneur restent au C7) → **run final : 1001 passed / 0 failed / 0 skipped
  en 43 min 46 — DoD TENUE.** ⚠️ Process : lot livré NON committé (rappel R1),
  puis commit amendé par l'exécuteur APRÈS que le coordinateur avait committé
  le lot — pas de dégât (aucun push entre-temps), mais règle réaffirmée : un
  exécuteur ne réécrit JAMAIS un commit existant ; ses compléments vont dans un
  commit de suite. Brief C3 émis. Push coordinateur.

- **2026-07-17 — C2 (exécuteur, Opus 4.8)** : limites des requêtes et uploads
  livrées. **Version 1.19.0 → 1.20.0** (minor). **Aucune migration.** Middleware
  global `BodyLimitMiddleware` (main 100 Mo / public 1 Mo, Content-Length +
  comptage flux réel, 413 propre) ; borne dédiée login mobile (64 Ko, avant
  auth) ; 4 surfaces d'upload passées en lecture bornée `max+1` ; guard Excel
  anti zip-bomb + bornes colonnes/cellules (`excel_guard.py`) ; validation magic
  bytes des photos BL (`file_signatures.py`, HEIC inclus) — assets publics et
  PDF QC l'avaient déjà. Doc reverse proxy (PROD_CHECKLIST §10.1). Grep de
  sortie propre (plus aucun `upload.read()`/`request.body()` non borné hors
  middleware). Nouveaux tests : `test_body_limits.py`, `test_excel_guard.py`
  (verts) ; non-régression photos/catalogue/auth/public/legacy/portail vérifiée.
  `ruff` propre, `bandit -ll` « No issues identified ».
  - **Validation complète avec Docker : 988 passed / 13 skipped** (43 min 30).
    Les 13 skips sont **tous** des tests portail/legacy à conteneur MariaDB
    inline (`test_portal_repositories`, `test_portal_migrations`,
    `test_legacy_migrations`) dont le conteneur n'a pas émis « ready for
    connections » dans le délai de 120 s — **timeout de démarrage Docker sous
    contention**, exactement le motif documenté au C0 §1.2, sans rapport avec
    C2 (mes ajouts sont purs/SQLite, ils n'ouvrent aucun conteneur). Les tests
    MariaDB de la **chaîne principale** (`test_document_counters`,
    `test_roles_migration`, `test_alembic_no_drift`, `test_schema_validation`)
    ont **passé** dans ce même run → mes changements fonctionnent sur MariaDB
    réelle. **Rejeu en isolation des 13 skippés : 12/13 passés** ; le dernier
    (`test_portal_migrations`) ne skippait que par contention de démarrage
    conteneur (des testcontainers orphelins d'anciens runs saturaient Docker).
    Recommandation coordinateur : rejouer la suite Docker au calme (0 skip
    attendu), comme à la revue C1.
  - Commit sur la branche, pas de push (revue coordinateur).

- **2026-07-17 — Revue coordinateur C1 (Fable 5) : APPROUVÉE, zéro correctif.**
  Rejeux empiriques : les 7 tests du lot rejoués avec Docker par le
  coordinateur → **7/7 passed en 5 min 11** (concurrence MariaDB 15 threads ×
  3 types + migration 0022 seed/downgrade/restauration incluses) ; régression
  ciblée des surfaces touchées (BL, photos BL, fiches fab, bundles, logistique
  web+mobile) → **39/39 passed** ; ruff propre, bandit « No issues identified »,
  collecte = **986 tests** (979 baseline + 7 C1, cohérent avec le run complet
  986/0/0 de l'exécuteur). Lecture de fond : service commun sans commit
  (transaction possédée par la couche application, conforme SKILL §10),
  seed migration au MAX+1 par REGEXP (pas COUNT), démarrage à froid tolérant
  la course (savepoint + IntegrityError), `document_counters` bien ajoutée à
  `REQUIRED_MAIN_TABLES`, préfixe BDL sorti en constante. Étude soft-delete
  §6.3 conforme au brief (recommandation : NE PAS implémenter, décision PO —
  transmise au PO avec la revue). Brief C2 émis. Push coordinateur.

- **2026-07-17 — C1 (exécuteur, Opus 4.8)** : numéros métier transactionnels
  livrés. **Version 1.18.1 → 1.19.0** (minor). **Migration 0022** (chaîne
  principale, unique migration du lot). Les 3 générateurs `COUNT(*)+1` ont
  disparu au profit de `DocumentCounterRepository` (compteur monotone
  `SELECT ... FOR UPDATE` dans la transaction applicative). Format de serial et
  contrats inchangés (APK 1.1.2 intact). Tests : non-réutilisation après
  suppression (SQLite, 3 types), concurrence réelle 15 threads (MariaDB, 3
  types : unicité + suite contiguë + 0 exception), migration montante/
  descendante/restauration au MAX+1 — tous verts ; `alembic check` sans dérive,
  schema validation (28 tables) verte, `test_roles_migration` vert.
  Recommandation soft-delete rédigée (§6.3) : **ne pas implémenter dans la
  mission, décision PO** (le compteur corrige déjà la réutilisation ; le
  soft-delete répond à un besoin de rétention distinct, à fort impact
  transverse). **Validation complète AVEC Docker : suite entière
  986 passed / 0 failed / 0 skipped en 37 min 11** (baseline C0 = 979 + 7
  nouveaux tests C1 : 3 non-réutilisation SQLite + 3 concurrence MariaDB +
  1 migration 0022). `ruff` propre, `bandit -ll` « No issues identified »
  (0 Medium/High), `compileall` propre. Commit sur la branche, pas de push
  (revue coordinateur).

- **2026-07-17 — Revue coordinateur C0 (Fable 5) : APPROUVÉE, zéro correctif.**
  Vérifications empiriques : diff du commit `f0e4c42` conforme à l'interdiction
  de correction (5 fichiers : STATUS + bump + `uv.lock` limité à la version du
  projet lui-même) ; ruff et bandit rejoués par le coordinateur (propres) ;
  `pytest --collect-only` rejoué = **979 tests collectés** (cohérent baseline) ;
  affirmations fichier:ligne du §2.2 spot-checkées en direct
  (`request_parsing.py` corps intégral sans borne, `logistique.py:450` et
  `settings.py:60` lecture intégrale avant contrôle, `main.py` aucun middleware
  de taille) — toutes exactes. Double entrée `## 1.18.1` du CHANGELOG vérifiée :
  la 2e (ligne ~3183) est l'entrée historique de la première ère de versionnage
  (pré-reset 1.0.0), pas un doublon fautif. Honnêteté du rapport saluée (run 1
  contaminé documenté au lieu d'écarté silencieusement). Brief C1 émis dans
  `BRIEFS_LOTS_DURCISSEMENT.md`. Push coordinateur après cette revue.

- **2026-07-17 — C0 (exécuteur, Sonnet 5)** : baseline outillée + inventaire
  des surfaces + audit différentiel livrés. **Version 1.18.0 → 1.18.1**
  (patch). **Aucune correction appliquée** (conforme interdiction du brief).
  Ruff propre, Bandit « No issues identified », pip-audit = 1 CVE dev-only
  connue (`pytest`, déjà notée dans la fiche), compileall propre. Suite
  pytest complète relancée deux fois (§1.1) : run 1 contaminé par ma propre
  contention Docker (950 passed/29 skipped), run 2 isolé = **979 passed/0
  failed/0 skipped**, reproduit exactement la DoD mission B. Test flaky portail rejoué 4× (3 passed,
  1 skip pour contention Docker documentée, pas pour logique). Annexe R2
  (route→permission) revérifiée exhaustivement par grep : toujours exacte,
  aucune dérive. 4 bases/chaînes de migrations cartographiées
  (`schema_validation.py`). Écarts confirmés : voir §4. Zéro question
  bloquante.

## Backlog C7 — points collectés en cours de mission (à intégrer au brief C7)

**✅ SOLDÉ par le Lot C7 (2026-07-19, v1.23.0) — les 6 points ci-dessous sont
TOUS traités, détail §12.1 points 1-6. Conservé pour historique.**

1. **Timeouts testcontainers explicites par conteneur** (le `TC_MAX_TRIES=300`
   global de `tests/conftest.py` est un filet ; C7 pose les timeouts propres).
2. **Test flaky portail** `tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
   (rejouer 3 fois, consigner ; jamais 2 suites testcontainers en parallèle).
3. **Avertissements de dépréciation** Starlette/httpx (`StarletteDeprecationWarning`
   testclient) et Passlib.
4. **Alignement RBAC du bouton « Importer un catalogue »** (décision PO
   2026-07-18) : `app/templates/product/attributes.html:285` affiche le bouton
   sur `user.role == "superadmin"` alors que la route
   `/products/references/import` (`app/web/routes/referentiel.py:224`) vérifie la
   permission `produits.importer` → remplacer par
   `user_can("produits.importer")` pour qu'un rôle personnalisé doté de la
   permission voie le bouton (même arbitrage que le bouton « Gérer les imports
   Legacy », revue R4 mission B).
5. **Rate-limit de `GET /client/assets/{portal_asset_id}`** (observation C5
   §10.3-1, arbitrage coordinateur 2026-07-19 : à traiter en C7) : seul le POST
   de recherche est limité (20/session, 40/IP) ; le GET de fiche ne l'est pas
   (`app/portal_web/routes.py:328`). Risque d'accès quasi nul (UUID4 non
   devinable, réponse générique, session requise) mais chaque refus écrit une
   ligne d'audit `asset_view` DENIED → croissance non bornée du journal sous
   abus. Poser un limiteur par session sur l'affichage de fiche, cohérent avec
   le limiteur de recherche existant.
6. **FULLTEXT sur la recherche libre Legacy** (observation C6 §11.3-1) : la
   recherche `q` (`legacy_consult.py`, `LIKE '%...%'` OR-combiné sur 4
   colonnes) reste rapide au volume actuel mesuré (0,36 s / 40 000 lignes,
   scan complet) mais dégradera linéairement si le volume Legacy cumulé
   dépasse nettement cet ordre de grandeur. Piste : index `FULLTEXT` MariaDB
   sur `serial`/`reference`/`designation`/`client` — **changement de schéma**
   (migration legacy 0002), à ne poser que si un besoin réel est constaté
   (pas de STOP aujourd'hui, cf. grille §11.1 surface 5).
