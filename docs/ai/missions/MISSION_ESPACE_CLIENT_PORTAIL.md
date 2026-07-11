# MISSION — Espace client sécurisé sur l'application publique (portail client)

> **Statut** : EN COURS — Lot 0 (cadrage) livré, Lot 1 en préparation.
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
| 6 | `test(portal)` + `docs(portal)` + CI + stack Docker Desktop de recette | Sonnet 5 / moyen possible | à faire |

Versioning : Lot 1 = **1.1.0** (origin/main était à 1.0.1), puis bump minor/patch par lot selon la
règle du projet (pyproject + `app/__init__.py` + CHANGELOG).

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

## 8. Critères d'acceptation (verbatim spec PO, à cocher en fin de mission)

1. QR tokens opaques fonctionnent toujours ; 2. recherche anonyme par série impossible ;
3. client connecté ne voit que SES produits/bundles ; 4. jamais de fuite d'existence inter-clients ;
5. app publique sans accès base principale ; 6. comptes clients ≠ comptes internes ;
7. Argon2id ; 8. sessions serveur rotatives/révocables/expirables ; 9. CSRF partout ;
10. anti-bruteforce login + recherche ; 11. aucune donnée interne/financière exposée ;
12. droits explicites et révocables ; 13. actions admin auditées ; 14. migrations explicites et
réversibles ; 15. tests sécurité/métier/architecture verts ; 16. design cohérent avec l'existant ;
17. zéro régression intranet/APK/QR/bundles/miroir.
