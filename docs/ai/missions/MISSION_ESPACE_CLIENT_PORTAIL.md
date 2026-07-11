# MISSION — Espace client sécurisé sur l'application publique (portail client)

> **Statut** : ✅ TERMINÉE — 6/6 lots livrés (v1.6.0). Reste au PO : revue de la branche
> `feature/client-portal-access`, merge dans `main`, déploiement production
> (procédure : `docs/database/PORTAL_CLIENT_OPERATIONS.md`).
> **Branche** : `feature/client-portal-access` (worktree `D:/feat-client-portal`, base `origin/main` @ `f9a0bce`, v1.0.1).
> **Spec d'origine** : dictée par le PO le 2026-07-10 (conversation « Mission — Création d'un espace
> client sécurisé sur l'application publique APSYS QR »). Ce fichier est la version OPÉRATIONNELLE :
> décisions actées + état d'avancement. En cas de doute sur une exigence, la spec PO fait foi.

---

## 1. Objectif en une phrase

Ajouter à l'application **publique** un espace client authentifié (`/client/*`) permettant à une
entreprise cliente de rechercher un produit ou bundle **par numéro de série exact** et de consulter
uniquement les fiches **explicitement attribuées** à son entreprise — sans jamais toucher au
fonctionnement des QR à jeton opaque (`/p/{token}`, `/b/{token}`) ni donner à l'application publique
un accès à la base principale.

## 2. Règles non négociables (résumé de la spec PO)

- **Refus par défaut** : un asset non attribué (ou attribué à une autre entreprise) est invisible ;
  réponse générique unique « Produit introuvable ou non accessible. » — ne JAMAIS révéler l'existence
  d'un équipement d'un autre client (ni par le message, ni par le timing, ni par le code HTTP).
- **Isolation** : app publique = base miroir (lecture) + base portail dédiée `apsys_qr_portal`.
  Jamais la base principale, jamais les comptes/sessions/secrets intranet.
- **Recherche par série** : uniquement authentifiée, exacte, normalisée, POST + CSRF + redirect vers
  `/client/assets/{portal_asset_id}` (identifiant opaque). Jamais de série dans une URL.
  `/lookup` et `/?sn=` restent fermés (410) pour les anonymes.
- **Auth** : Argon2id (primitives existantes `app/core/security.py`), politique 12 caractères,
  sessions **serveur** (cookie HttpOnly + hash du token en base), inactivité 30 min, absolu 8 h,
  rotation à la connexion et au changement de mot de passe, `session_version` pour invalidation
  globale, verrouillage compte après échecs, rate limits séparés login/recherche/mot de passe.
- **V1 volontairement simple** : 1 compte par entreprise (modèle N comptes prêt), gestion 100 %
  superadmin intranet (création compte, mot de passe temporaire affiché UNE fois, reset,
  désactivation, attribution/révocation d'assets). Pas d'email, pas de MFA, pas d'inscription.
- **Aucune route portail sous `/api`**, aucune dans le schéma OpenAPI, docs/redoc désactivés.
- Pages `/client/*` : `Cache-Control: no-store`, `Pragma: no-cache`, `X-Robots-Tag: noindex, nofollow`.
- Mono-worker conservé (rate limiting en mémoire, comme aujourd'hui).

## 3. Arbitrages actés (Lot 0 — validés implicitement par le PO au GO du 2026-07-10)

| # | Sujet | Décision |
|---|-------|----------|
| A1 | Cookie `__Host-` | Le préfixe `__Host-` exige `Secure` TOUJOURS (spec navigateurs) → nom `__Host-apsys-portal` **en production uniquement** ; hors production (Docker local HTTP) nom `apsys-portal` sans préfixe. Piloté par `settings.is_production`. |
| A2 | Grants SQL fins | Pas de GRANT par colonne (fragile) : `UPDATE` table entière sur `portal_accounts` pour le compte public (sans INSERT/DELETE), garde applicative pour ne modifier que les colonnes prévues. |
| A3 | Bundle attribué | La fiche bundle portail liste ses produits membres (comme la fiche QR publique) : assumé, l'admin attribue de façon cohérente. |
| A4 | Logs admin internes | ~~`record_security_event`~~ **RÉVISÉ au Lot 5** : cette table trace des tentatives *refusées* (CSRF/rôle/rate-limit), sémantique différente d'un CRUD légitime. Adopté le pattern déjà utilisé par `users.py` (`password_reset`, `user_deleted`) : `_logger.warning("portal_xxx actor=... cible=...")` dans `app/web/routes/portal_admin.py`, un log structuré par action (spec §13 : 6 noms d'événements). `portal_audit_logs` (base portail) reste la source structurée, déjà alimentée automatiquement par les services du Lot 2 (aucun ajout nécessaire). Zéro migration sur la chaîne principale. |
| A5 | Chaîne de migrations | 3e environnement Alembic **`alembic/portal/`** (chaîne indépendante, `0001_portal_initial_schema`), clone du pattern miroir (`alembic/mirror/` + `scripts/mirror_migrate.py` + `_alembic_runner.py`). Aucune collision avec la numérotation principale (0016-0019 pris). |
| A6 | Comptes SQL | Noms de la spec : `apsys_portal_public` (app publique), `apsys_portal_admin` (intranet), + `apsys_portal_migrator` (DDL, service `portal-migrate` uniquement). Backup : `apsys_qr_backup` reçoit SELECT sur `apsys_qr_portal.*`. |
| A7 | Variables d'env | `APSYS_PORTAL_DB_HOST/PORT/NAME/USER/PASS` — mêmes noms partout, compte différent par conteneur (`.env` intranet = admin, `.env.public` = public, `.env.portal-migrate` = migrator), exactement comme `APSYS_DB_*` app vs migrate aujourd'hui. Portail « activé » ⇔ variables présentes (même convention que le miroir). |
| A8 | Unicité d'attribution | En base : `UNIQUE (organization_id, asset_type, normalized_serial)`. L'unicité GLOBALE d'un asset actif (1 seule entreprise à la fois) est garantie par le cas d'usage d'attribution (permet l'historique revoked A → granted B). |
| A9 | Fiche portail | Rendue depuis les lecteurs miroir internes existants `read_public_product(serial)` / `read_public_bundle(serial)` (`app/domain/public_mirror.py`) ; le `public_token` et le `qr_url` sont retirés du contexte avant rendu (jamais affichés au portail). ⚠️ **PR #40 (code mort, mergée pendant la mission) a SUPPRIMÉ `read_public_bundle`** — à RESTAURER au Lot 4 (`read_public_product` a survécu). |
| A10 | Attribution admin | Par saisie du n° de série exact, existence vérifiée côté intranet (base principale) avant écriture du droit en base portail. |
| A11 | Rollback migration portail | `downgrade()` de `0001_portal_initial_schema` = DROP des 5 tables (base d'auth recréable par l'admin). Sauvegarde préalable exigée par la checklist de déploiement. |
| A12 | Identifiants clients | `username_normalized` = lowercase + trim, unique globalement (pas par entreprise). |

## 4. Base portail `apsys_qr_portal` — 5 tables (chaîne `alembic/portal/`)

- `portal_organizations` : id, public_key (UUID4 unique), display_name, status, created_by_user_id
  (informative, PAS de FK inter-bases), created_at/updated_at.
- `portal_accounts` : id, organization_id (FK), username_normalized (unique), password_hash (Argon2id),
  status (active/disabled/locked), force_password_change, failed_login_count, locked_until,
  password_changed_at, session_version, last_login_at, created_at/updated_at.
- `portal_sessions` : id, account_id (FK), token_hash (SHA-256, unique — JAMAIS le token en clair),
  session_version, created_at, last_seen_at, expires_at, revoked_at, user_agent_hash, ip_hash.
- `portal_asset_access` : id, portal_asset_id (UUID4 unique — jamais la série), organization_id (FK),
  asset_type (product/bundle), source_asset_reference, normalized_serial, is_active, granted_at,
  revoked_at, source_sync_reference (future synchro BL — hors mission), created_at/updated_at,
  UNIQUE(organization_id, asset_type, normalized_serial), index normalized_serial.
- `portal_audit_logs` : id, account_id, organization_id (sans FK — l'audit survit à tout cycle de vie),
  event_type, outcome, asset_type, portal_asset_id, request_id, ip_hash, user_agent_hash,
  metadata_json, created_at. Jamais de mot de passe/hash/token/cookie/série en clair non nécessaire.

## 5. Plan de lots et état

| Lot | Contenu | Modèle/effort | État |
|-----|---------|---------------|------|
| 0 | Cadrage : worktree, branche, fiche mission, lecture patterns | Fable 5 / moyen | ✅ livré |
| 1 | `feat(portal)`: chaîne `alembic/portal/` + `scripts/portal_migrate.py` + config `APSYS_PORTAL_DB_*` + validation schéma au boot public + provisioning SQL + service compose `portal-migrate` + tests | Fable 5 / élevé | ⏳ en cours |
| 2 | `feat(portal)`: domaine + ports + repositories + services (SRP spec §14) | Fable 5 / élevé | ✅ livré (v1.2.0) |
| 3 | `feat(portal)`: auth + sessions + CSRF + rate limits + routes/pages login/logout/password | Fable 5 / élevé | ✅ livré (v1.3.0) |
| 4 | `feat(portal)`: recherche + fiche `/client/assets/{id}` + home publique (retrait champ anonyme) | Fable 5 / élevé | ✅ livré (v1.4.0) |
| 5 | `feat(portal)`: admin intranet « Accès clients » (superadmin) | Sonnet 5 / moyen | ✅ livré (v1.5.0) |
| 6 | `test(portal)` + `docs(portal)` + CI + stack Docker Desktop de recette | Sonnet 5 / moyen | ✅ livré (v1.6.0) |
| — | `fix(portal)`: durcissement post-revue multi-agents (10 angles), 8 correctifs — cf. §6ter | Fable 5 / élevé | ✅ livré (v1.6.1) |

Versioning : Lot 1 = **1.1.0** (origin/main était à 1.0.1), puis bump minor/patch par lot selon la
règle du projet (pyproject + `app/__init__.py` + CHANGELOG).

## 6bis. Correction Lot 6 — isolation des repositories portail

Les 5 repositories SQL portail (Lot 2) ont été **déplacés** de
`app/domain/repositories/portal_*.py` vers **`app/domain/portal_repositories/portal_*.py`**
(paquet neuf, sans agrégateur). Raison : `app/domain/repositories/__init__.py`
ré-exporte TOUS les repositories de la base PRINCIPALE ; Python exécute ce
fichier dès qu'UN SEUL sous-module est importé, même par un chemin complet
ciblé. `app/portal_web/composition.py` (app publique) important les repos
portail par ce chemin recouplait donc **structurellement** l'app publique à la
base principale par effet de bord — détecté par `tests/test_portal_isolation.py`
(nouveau garde-fou Lot 6, absent des Lots 2-5). Aucune connexion réelle n'était
ouverte (SQLAlchemy est paresseux), mais la mission interdit explicitement ce
couplage (critère #5). Tous les imports (`portal_admin.py`, `composition.py`,
`test_portal_repositories.py`) mis à jour ; suite complète revalidée verte.

## 6ter. Durcissement post-mission — revue multi-agents (v1.6.1)

À la demande du PO après la clôture du Lot 6 (« fait tout ce que tu peux »), revue de code
complète de toute la branche (diff vs `origin/main`, 76 fichiers, 9026 insertions) via 10 agents
« chercheurs » indépendants (5 angles correction, 3 angles nettoyage, 1 altitude, 1 conventions
CLAUDE.md), puis vérification de chaque signalement par lecture directe du code et, pour les 2
plus critiques/disputés, par test empirique réel plutôt que par simple relecture :

- Le plus sévère (TOCTOU sur `grant()`, unicité globale d'une attribution — violation potentielle
  du critère #4) a convergé indépendamment sur jusqu'à 5 des 10 agents. Confirmé et corrigé par
  verrouillage `SELECT ... FOR UPDATE` en une seule transaction, PROUVÉ par un test de concurrence
  réel (8 threads contre MariaDB réel via testcontainers, `threading.Barrier`) : exactement
  1 gagnant, 7 conflits, 0 exception inattendue.
- Un signalement concurrent (sémantique `rowcount` MySQL sur `set_status()`) contredisait
  directement un autre agent. Tranché par script empirique dédié (conteneur MariaDB jetable,
  `UPDATE` vers une valeur déjà identique) : `rowcount=1` (pymysql/SQLAlchemy activent
  `CLIENT_FOUND_ROWS` par défaut) → **infirmé, clos sans changement de code**.
- 7 autres correctifs (TOCTOU compte-jumeau : cf. CHANGELOG.md 1.6.1 pour le détail complet des
  8 correctifs et leur justification).

Résultat : **8/9 signalements confirmés et corrigés, 1 infirmé empiriquement.** Suite complète
revalidée : **741 passed, 0 failed** (19 min 29). `ruff`, `compileall`, `bandit -ll` propres.
Détail des 9 investigations : `docs/ai/PROJECT_MEMORY.md` (entrée du 2026-07-11, durcissement
post-revue) et `CHANGELOG.md` 1.6.1. Aucune migration nécessaire.

## 6. Patterns du dépôt à cloner (références exactes)

- Chaîne Alembic séparée : `alembic/mirror/env.py` (garde « base configurée »), `alembic/mirror/versions/0001_mirror_baseline.py` (DDL SQL explicite, pas d'ORM).
- Runner : `scripts/mirror_migrate.py` + socle `scripts/_alembic_runner.py` (dispatch commun).
- Validation read-only au boot : `app/core/schema_validation.py` (`_validate` générique, `REQUIRED_*_TABLES`, comparaison head Alembic) ; branchée dans `app/public_main.py` lifespan (production).
- Moteur DB léger : `app/domain/public_mirror.py::mirror_public_engine()` (lru_cache, pool 2).
- Compose : service `mirror-migrate` (profil tools, read_only, cap_drop ALL) ; compte DDL séparé via env_file en cascade comme `migrate` (`.env` puis `.env.migrate`).
- Provisioning : `database/provisioning/01_create_accounts.sql.example` + `docs/database/SQL_PRIVILEGES_MODEL.md`.
- Primitives sécurité : `app/core/security.py` (`hash_password`, `verify_password_or_dummy`, `validate_password_strength`, `normalize_serial`) ; limiteur : `app/core/rate_limit.py`.
- Tests : `tests/test_schema_validation.py` (pattern MariaDB testcontainers auto-skip), `tests/test_alembic_no_drift.py` (upgrade head sur conteneur jetable).

## 7. Gouvernance

- Checkout `D:\New project` PARTAGÉ entre sessions IA → travailler UNIQUEMENT dans le worktree
  `D:/feat-client-portal` ; jamais de `git switch` dans le checkout principal.
- Commits par lots sur `feature/client-portal-access` ; **pas de push ni PR sans consigne PO** ;
  c'est main qui merge à la fin.
- Avant chaque lot : `git fetch` + vérifier si origin/main a bougé (3 collisions de numérotation
  subies sur la mission journal-bugs) — ici risque faible (chaîne portail indépendante) mais vérifier
  quand même les fichiers partagés (config, compose, public_main).
- Tests avant chaque commit : `ruff check .`, `python -m compileall app tests scripts`, `pytest`,
  `bandit -r app -c pyproject.toml -ll`.
- Recette : conteneurs Docker Desktop construits depuis la branche (stack MariaDB + migrate +
  intranet + public + base portail) — au plus tard au Lot 6, dès le Lot 1 pour les migrations
  (testcontainers).
- Mettre à jour `docs/ai/PROJECT_MEMORY.md` à la fin de chaque lot.

## 8. Critères d'acceptation (verbatim spec PO) — ✅ TOUS VÉRIFIÉS (Lot 6, recette Docker réelle + suite automatisée)

1. ✅ QR tokens opaques fonctionnent toujours — `/p/{token}` testé en conditions réelles (curl, 200, anonyme).
2. ✅ Recherche anonyme par série impossible — `/lookup` et `/?sn=` toujours 410 (réel + automatisé).
3. ✅ Client connecté ne voit que SES produits/bundles — testé HTTP (services fakes) et Docker réel (isolation par entreprise).
4. ✅ Jamais de fuite d'existence inter-clients — chemin générique unique (recherche/fiche/rate-limit), vérifié par égalité de corps de réponse.
5. ✅ App publique sans accès base principale — `tests/test_portal_isolation.py` (garde-fou statique, corrige un couplage réel détecté au Lot 6).
6. ✅ Comptes clients ≠ comptes internes — base `apsys_qr_portal` dédiée, aucune table partagée.
7. ✅ Argon2id — primitives `app/core/security.py` réutilisées telles quelles.
8. ✅ Sessions serveur rotatives/révocables/expirables — testées (unitaire + HTTP + Docker réel), branche production (`__Host-`/`Secure`) couverte au Lot 6 (angle mort comblé).
9. ✅ CSRF partout — double-soumission (connexion) + jeton lié à la session (reste), testé non transférable entre comptes.
10. ✅ Anti-bruteforce login + recherche — limiteurs mémoire séparés, testés (y compris rate-limit indistinguable d'un refus générique).
11. ✅ Aucune donnée interne/financière exposée — sanitisation A9 testée par fiches piégées ET vérifiée en HTML réel (aucun `token` hors CSS/CSRF légitimes).
12. ✅ Droits explicites et révocables — `portal_asset_access`, refus par défaut, révocation idempotente testée.
13. ✅ Actions admin auditées — `portal_audit_logs` (structuré) + `_logger.warning` (journal interne) ; vérifié en conditions réelles (8 événements réels dans le journal après une session complète).
14. ✅ Migrations explicites et réversibles — chaîne `alembic/portal/` appliquée réellement via Docker ; `downgrade` documenté (DROP, sauvegarde préalable) dans `PORTAL_CLIENT_OPERATIONS.md`.
15. ✅ Tests sécurité/métier/architecture verts — suite complète pytest (741 passed, 0 failed, après durcissement v1.6.1 — cf. §6ter).
16. ✅ Design cohérent avec l'existant — gabarits `public.css`/`ds-*`/`pg-*` réutilisés, aucune nouvelle feuille de style hors 6 lignes ajoutées à `admin.css`.
17. ✅ Zéro régression intranet/APK/QR/bundles/miroir — suite complète verte + QR/cutover revérifiés en Docker réel ; APK hors périmètre (aucun fichier mobile touché par cette mission).

**Mission « espace client » TERMINÉE — 6/6 lots livrés + durcissement post-revue
(`570898a` → v1.6.1). Reste pour le PO : revue de branche, merge dans `main` (conflit
version/CHANGELOG à prévoir, origin/main a bougé — PR #40 v1.0.2), déploiement production.**
