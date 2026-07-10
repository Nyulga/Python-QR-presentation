# MISSION — Journal de bugs → module d'observabilité interne (mini-Sentry)

> **Branche mission :** `feat/journal-bugs-observabilite` (créée depuis `origin/main` @ `61aa9be`, v2.65.0)
> **Gouvernance :** session Claude **Fable 5, effort élevé** — relit chaque lot, exécute les validations, committe, versionne, met à jour `PROJECT_MEMORY.md`. Les exécutants ne committent pas.
> **Workflow :** jamais de commit sur `main` ; à la fin, PR `feat/journal-bugs-observabilite` → `main`.
> **Référence :** `SKILL.md` racine (architecture 4 couches, transactions hors présentation, Alembic obligatoire, docstrings/commentaires en français).

---

## 1. Objectif

Faire évoluer le journal de bugs existant (`error_logs` + `/admin/bugs`) en outil complet de
diagnostic : regroupement des erreurs identiques, contexte riche mais **rédigé** (jamais de
secret), workflow de résolution (open → in_progress → resolved / ignored / duplicate),
événements sécurité séparés, signalements utilisateurs, exports développeur.
**Sans casser l'existant** : la page `/admin/bugs`, le handler global et les anciennes lignes
restent fonctionnels à chaque lot.

## 2. État des lieux VÉRIFIÉ (2026-07-09, main v2.65.0)

| Élément | Fichier | Constat |
|---|---|---|
| Config logging + redaction + `request_id` | `app/core/logging.py` | `redact()`/`_redact_str()` (clés + motifs `k=v`), `build_error_record()` (payload borné, déjà rédigé), `persist_error()` best-effort (session dédiée, ne relève jamais, `trim_to` max rows) |
| Modèle | `app/domain/models.py:590` | `ErrorLog` : id, request_id, level, source, method, path, status_code, exc_type, message, traceback, username, client_ip, resolved, created_at |
| Repository | `app/domain/repositories/error_log.py` | record / list_recent / count / find / set_resolved / purge_all / trim_to — **ne committe jamais** |
| Cas d'usage | `app/application/journaux/bugs.py` | `resoudre_bug`, `purger_bugs` — portent le commit (pattern à réutiliser) |
| Routes | `app/web/routes/logs.py` | `/admin/bugs` (filtres source/q/only_unresolved, pagination 50), détail, resolve, purge — superadmin via `require_web_user(..., ("superadmin",))`, CSRF ok |
| Templates | `app/templates/admin/bugs.html`, `bug_detail.html` | — |
| Handlers globaux | `app/main.py` (intranet, persiste) ; `app/public_main.py` (public : **ne persiste PAS** — isolation F3) | |
| Rétention | `app/core/config.py:115` `log_retention_max_rows=5000` | par nombre de lignes uniquement |
| Migrations | `alembic/versions/` — dernière `0012_clients_registry.py` | → nouvelles : **0016, 0017, 0018, 0019** |
| Tests existants sur ce module | **AUCUN** | à créer dès le lot 1 |

### Bugs/pièges confirmés (à connaître avant de coder)

1. **Compteur « non résolues » faux** — `app/templates/admin/bugs.html:19` calcule
   `total − résolues de la page courante` : faux dès la page 2 ou avec filtre.
   Correction lot 1 : compteurs calculés côté repository (requêtes dédiées), pas dans le template.
2. **Isolation F3 du service public** — `app/public_main.py` journalise ses exceptions en
   stdout/fichier **sans** écrire dans la base principale. **NE PAS casser cette isolation** :
   toutes les nouvelles tables vivent dans la base PRINCIPALE ; le conteneur public n'y écrit jamais.
   `source="public"` ne peut donc venir que de flux internes (ex. sync miroir côté intranet).
3. **Validation de schéma au boot** — `app/core/schema_validation.py` :
   ajouter chaque nouvelle table à `REQUIRED_MAIN_TABLES` (et NE PAS l'ajouter aux tables miroir).
4. **Anti-dérive Alembic** — `tests/test_alembic_no_drift.py` : tout changement de modèle
   sans migration synchronisée fait échouer la suite. Modèle + migration dans le même lot, toujours.
5. **`persist_error` est best-effort** — il ne doit JAMAIS lever ni ralentir sensiblement la
   réponse d'erreur. Toute nouvelle logique (fingerprint, occurrences) reste dans le même
   contrat : échec de journalisation ⇒ log console, réponse inchangée.
6. **Tests MariaDB** — `tests/conftest_mariadb.py` (testcontainers) disponible pour les
   comportements spécifiques MySQL/MariaDB (upsert, concurrence du regroupement).

## 3. Règles transverses (tous lots)

- **Sécurité (SKILL §16 + spéc mission)** : jamais en clair — mot de passe/hash, cookie,
  session, tokens (CSRF/API/bearer), clés, contenu de formulaire sensible, fichier uploadé,
  dump SQL, variables `.env`. TOUT contexte capturé passe par la redaction centralisée de
  `app/core/logging.py` (l'étendre, ne pas la dupliquer). Traceback et contexte visibles
  uniquement superadmin.
- **Architecture** : routes dans `app/web/routes/`, cas d'usage (avec commit) dans
  `app/application/journaux/`, repositories dans `app/domain/repositories/`, modèles dans
  `app/domain/models.py`, migrations Alembic, templates dans `app/templates/admin/`.
  Pas de SQL brut en route, pas de logique métier en template, pas de `commit()` en présentation.
- **Compatibilité** : ne supprimer aucune colonne existante ; `resolved` reste alimenté
  (calculé depuis `status`) tant que le lot 4 n'a pas basculé toute l'UI ; anciennes lignes
  lisibles après chaque migration (backfill §13.4 de la spéc).
- **Docstrings & commentaires en français** (SKILL §18) ; expliquer chaque effet de bord.
- **Versioning** : bump minor par lot dans `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`
  (numéro exact = prochain minor disponible au moment du commit).
- **`docs/observabilite/journal_bugs.md`** : créée au lot 1, enrichie à CHAQUE lot (schéma,
  flux, réglages env, limites).
- **`docs/ai/PROJECT_MEMORY.md`** : entrée ajoutée à la fin de chaque lot.
- **Données personnelles** : IP/user-agent/utilisateur visibles superadmin uniquement ; rétention configurée.
- **Interdit** : toucher au comportement métier produit/QC/SAV ; toucher aux données de prod ;
  désactiver un contrôle de sécurité existant pour « faire passer » un test.

### Commandes de validation (fin de chaque lot — exécutées par la gouvernance)

```powershell
python -m ruff check app scripts tests
python -m compileall -q app scripts
python -m pytest -q
```

Contrôle manuel si Docker dispo : `docker compose up --build`, `/health`, `/admin/bugs`, `/admin/bugs/{id}`.

## 4. Découpage en lots — roadmap

> Dépendances : L1 → L2 → L3 → L4 forment le tronc (séquentiels). L5, L6, L7 dépendent de L1
> (et de L2 pour l'affichage d'occurrences) mais sont indépendants entre eux.
> Exécution recommandée : séquentielle L1→L7 sur cette branche unique, revue de gouvernance
> entre chaque lot.

### Lot 1 — Stabilisation + gravité/catégorie/statut (v2.67.0, migration 0016)

- **Modèle & agent :** Sonnet 5 — effort **élevé**. (Migration fondatrice + compat backfill ;
  périmètre balisé mais tout le reste s'appuie dessus.)
- **Objectif :** corriger les faiblesses actuelles et poser TOUTES les colonnes cibles.
- **Migration 0016 (unique extension de `error_logs`, cf. spéc §5.1)** : ajouter en une fois
  `severity, category, status, fingerprint, occurrence_count, first_seen_at, last_seen_at,
  environment, app_version, commit_sha, route_name, query_string_redacted,
  request_body_redacted, user_id, user_role, user_agent, referer, resolved_by_user_id,
  resolved_by_username, resolved_at, resolution_comment, fixed_in_version,
  linked_github_issue, linked_github_pr, linked_commit_sha, ignored_reason,
  duplicate_of_error_id` — défauts non dangereux, colonnes nullables.
  **Backfill** : `status = resolved ? "resolved" : "open"`, `severity="error"`,
  `category="unknown"`, `occurrence_count=1`, `first_seen_at=last_seen_at=created_at`.
  (Les colonnes de contexte restent vides jusqu'aux lots 2/3 — assumé et documenté.)
- **Code** : enums/validations `severity` (info|warning|error|critical), `category`
  (liste spéc §5.2), `status` (open|in_progress|resolved|ignored|duplicate) ; `resolved`
  maintenu en cohérence avec `status` à chaque écriture ; compteurs de la liste calculés
  par le repository (total, ouverts, critiques, nouveaux 24 h) — **fix du compteur faux** ;
  affichage gravité/catégorie/statut dans liste + détail (badges simples, l'UI complète = lot 4).
- **Tests (premiers du module)** : droits (superadmin ok / admin refusé / opérateur refusé /
  anonyme redirigé), repository (record, filtres, compteurs, résolution avec statut),
  compat anciennes lignes (backfill), redaction existante (caractérisation :
  password/csrf/authorization/cookie/api_key + dict imbriqué).
- **Acceptation :** validations vertes ; `/admin/bugs` fonctionne ; anciens bugs lisibles ;
  compteur « non résolues » exact sur données paginées.

### Lot 2 — Groupement fingerprint + table d'occurrences (v2.68.0, migration 0017)

- **Modèle & agent :** **Opus 4.8 — effort élevé.** (Cœur algorithmique de la mission :
  refonte de `persist_error` sans casser son contrat best-effort, concurrence MariaDB.)
- **Objectif :** 1 bug groupé + N occurrences, plus jamais 50 lignes identiques.
- **Migration 0017** : table `error_log_occurrences` (spéc §6 : id, error_log_id FK,
  request_id, method, path, status_code, message, traceback, username, user_id, user_role,
  client_ip, user_agent, referer, query_string_redacted, request_body_redacted, created_at).
  Index sur `error_log_id`, `created_at` ; index sur `error_logs.fingerprint`.
- **Code** : normalisation de chemin (`/product/123` → `/product/{id}`, préférer
  `route_name`/template FastAPI si disponible) ; fingerprint =
  `source|method|path_normalisé|exc_type|première_ligne_traceback_app` → SHA-256 tronqué ;
  `persist_error` : cherche le fingerprint ouvert → incrémente `occurrence_count` +
  `last_seen_at` + crée l'occurrence, sinon crée le bug groupé + première occurrence.
  Gérer la concurrence (2 requêtes qui plantent en même temps) : upsert/verrou court,
  et en dernier recours dégradation propre (2 groupes valent mieux qu'une exception).
  Un bug `resolved` qui réapparaît → nouveau groupe ouvert (permet de détecter les régressions).
- **Rétention** : `APSYS_ERROR_LOG_RETENTION_DAYS=90`, `APSYS_ERROR_OCCURRENCE_RETENTION_DAYS=30`
  (settings + application au même point que `trim_to`) ; `trim_to` conservé.
- **UI minimale** : badge « répété N fois » en liste ; dernières occurrences dans le détail.
- **Tests** : même exception 10× ⇒ 1 groupe + 10 occurrences ; exceptions différentes ⇒ groupes
  distincts ; normalisation chemins ; réapparition après résolution ; purge occurrences ;
  test MariaDB (testcontainers) sur l'incrément concurrent ; `persist_error` n'explose jamais
  (simuler échec DB).
- **Acceptation :** critère spéc §14 lot 2 ; handler global inchangé vu de l'extérieur.

### Lot 3 — Contexte enrichi + redaction renforcée (v2.69.0, pas de migration)

- **Modèle & agent :** **Opus 4.8 — effort élevé.** (Lot sécurité : une erreur ici = secrets
  en base. Les colonnes existent depuis 0016, on les remplit proprement.)
- **Objectif :** chaque bug est reproductible sans exposer de secret.
- **Code** : enrichir `build_error_record` + le handler intranet : `environment`,
  `app_version` (depuis `app/__init__.py`), `commit_sha` (env/déploiement, vide sinon),
  `route_name`, `user_id`/`user_role` (depuis la session courante si dispo), `user_agent`,
  `referer`, `query_string_redacted`, `request_body_redacted`.
  Redaction centralisée étendue dans `app/core/logging.py` : body **max 8 Ko après**
  redaction, multipart/upload ⇒ jamais lu (placeholder `***fichier***`), form urlencoded ⇒
  dict rédigé par clés, JSON ⇒ `redact()` récursif, binaire ⇒ placeholder. Cookies jamais
  capturés. La lecture du body ne doit pas casser les handlers en aval (lire le body déjà
  consommé/mis en cache par Starlette, sinon renoncer silencieusement).
- **Tests** : redaction query string + body (urlencoded, JSON, multipart, imbriqué, >8 Ko
  tronqué) ; aucun cookie/en-tête Authorization en base ; champ contexte présent dans
  l'entrée créée par une exception de test ; user anonyme ⇒ champs user vides.
- **Acceptation :** critère spéc §14 lot 3.

### Lot 4 — Interface admin + workflow de résolution + export Markdown (v2.70.0, pas de migration)

- **Modèle & agent :** Sonnet 5 — effort **moyen**. (Gros volume routes/templates, faible
  risque architectural ; réutilise redaction et cas d'usage existants.)
- **Objectif :** suivre la vie complète d'un bug en 2 clics.
- **Liste `/admin/bugs`** : compteurs (total/ouverts/critiques/nouveaux 24 h), filtres
  (source, catégorie, gravité, statut, version, recherche texte), tri (dernière occurrence,
  nb occurrences), badges gravité/statut/« répété N fois », colonnes spéc §9.1.
- **Détail** : sections Résumé/Contexte/Occurrences/Traceback/Utilisateur/Requête/Résolution/
  Liens GitHub ; actions : en cours, résolu (commentaire + `fixed_in_version` + qui/quand),
  ignorer (raison), doublon (`duplicate_of_error_id`), rouvrir, liens issue/PR/commit
  éditables. Nouveaux cas d'usage dans `app/application/journaux/bugs.py` (commit en
  application, routes fines).
- **Export** : bouton « Copier rapport développeur » ⇒ Markdown (format spéc §9.3, généré
  serveur, contenu déjà rédigé).
- **Purge sélective** (spéc §11.3) : résolus > X jours, ignorés, occurrences d'un bug ;
  purge totale conservée avec confirmation forte.
- **Badge dashboard admin** (spéc §10.1) : « N ouverts / M critiques » pour superadmin.
- **Tests** : chaque transition de statut (avec auteur/date), filtres combinés, export MD
  sans secret (injecter un secret rédigé et vérifier l'export), droits sur chaque nouvelle
  route, purges sélectives.
- **Acceptation :** critères spéc §14 lot 4 + §15 (bug critique visible en ≤ 2 clics).

### Lot 5 — Événements sécurité (v2.71.0, migration 0018) — ✅ LIVRÉ 2026-07-09

- **Modèle & agent :** Sonnet 5 — effort **élevé**, **revue de gouvernance renforcée**
  (on instrumente CSRF/rate-limit/contrôle d'accès : additif STRICT, zéro changement de
  comportement de ces chemins).
- **Migration 0018** : table `security_events` (spéc §8.1) + ajout à `REQUIRED_MAIN_TABLES`
  (24 tables). Livrée telle quelle.
- **Code** : `record_security_event(...)` (même contrat best-effort que `persist_error`,
  session dédiée, jamais d'exception) ; appels depuis : refus CSRF (`verify_csrf`/
  `verify_api_csrf`), rôle insuffisant sur route web/API (`require_web_user`/
  `require_api_user` — pas la simple redirection anonyme, trop fréquente pour rester un
  signal utile), rate-limit login web/API (`LoginRateGuard`), rate-limit + honeypot +
  SAV désactivé **côté intranet uniquement** (`app/web/routes/sav.py`, isolation F3
  vérifiée — le service public n'importe jamais `verify_csrf`/`core.auth`), IP hors
  réseau autorisé (`PrivateNetworkMiddleware`, jamais monté côté public). Rétention
  `APSYS_SECURITY_EVENT_RETENTION_DAYS=180`.
- **Non instrumenté (dette assumée)** : « hôte non autorisé » — `TrustedHostMiddleware`
  est un middleware Starlette tiers ; le wrapper aurait ajouté un risque de régression
  jugé disproportionné pour un chemin de sécurité. Documenté dans le CHANGELOG.
- **Architecture** : les écritures (`resolve`/`purge`) passent par
  `app/application/journaux/security_events.py` (nouveaux cas d'usage) — **zéro commit
  en présentation**, conforme au garde-fou `test_architecture_garde_fous.py` (vérifié vert).
- **Page `/admin/security-events`** : superadmin uniquement, filtres type/gravité/statut,
  détail rédigé, marquer traité/rouvrir, purge totale.
- **Tests** : `tests/test_security_events.py` (19 cas) — chaque type d'événement
  enregistré ; redaction message/métadonnées ; non-régression explicite (CSRF/rôle/
  rate-limit/réseau continuent de refuser à l'identique, **y compris si la persistance
  de l'événement échoue** — testé en cassant `SessionLocal`) ; droits page ; rétention.
  Suites existantes revérifiées vertes : `test_login_ratelimit.py`, `test_login_rate_guard.py`,
  `test_security_permissions.py`, `test_security.py` (48 passed), `test_architecture_garde_fous.py`.
- **Acceptation :** critère spéc §14 lot 5 — atteint (à l'exception de « hôte non autorisé »,
  documenté ci-dessus).

### Lot 6 — Signalement utilisateur (v2.72.0, migration 0019) — ✅ LIVRÉ 2026-07-09

- **Modèle & agent :** Sonnet 5 — effort **moyen**.
- **Migration 0019** : table `user_bug_reports` (quoi faisait / attendu / obtenu, page,
  request_id, user, created_at, statut simple, lien optionnel `error_log_id`) +
  `REQUIRED_MAIN_TABLES` (25 tables). Livrée telle quelle.
- **Code** : bouton « Signaler un bug » dans le chrome interne (`app/templates/base.html`),
  ouvert à **tout utilisateur connecté** (`require_web_user(request, db)` sans restriction
  de rôle) ; formulaire `GET/POST /report-bug` capturant automatiquement la page courante
  (`request.url.path`) et le `request_id` (nouveau `current_request_id` exposé par
  `app/core/templating.py::render()`) ; page superadmin de consultation
  `/admin/user-bug-reports` (filtre statut, détail, liaison manuelle vers `error_logs`
  avec validation de la cible — `LinkedBugNotFoundError` si inexistante, purge totale).
  Champs libres rédigés par la redaction centralisée avant écriture
  (`app/application/journaux/user_bug_reports.py::signaler_bug`).
- **Architecture** : écritures via `app/application/journaux/user_bug_reports.py`
  (nouveaux cas d'usage) — zéro commit en présentation, garde-fou vague3 vérifié vert.
- **Tests** : `tests/test_user_bug_reports.py` (18 cas) — création (droits : les 3 rôles
  peuvent signaler), redaction du texte libre, liaison (cible valide/invalide/déliaison,
  jamais de 500 sur une cible manquante), statut, purge, consultation superadmin seule.
- **Acceptation :** critère spéc §14 lot 6 — atteint.

### Lot 7 — Export développeur + événements système (v2.73.0, pas de migration) — ✅ LIVRÉ 2026-07-10

- **Modèle & agent :** Sonnet 5 — effort **moyen**.
- **Code** : `generer_export_json(entry, occurrences)` (fonction pure, `app/application/journaux/bugs.py`)
  servi par `GET /admin/bugs/{id}/report.json` (bouton « Export JSON ») ; `record_system_event(category,
  message, *, severity="error", metadata=None)` (`app/core/logging.py`) — même contrat best-effort que
  `persist_error`/`record_security_event`, écrit dans **`error_logs`** via le **même pipeline groupé**
  (`ErrorLogRepository.record_occurrence`, empreinte basée sur `category` seule pour regrouper les
  tentatives successives du même incident). Catégories `archive`/`system` ajoutées à
  `CATEGORY_CHOICES` (`mirror`/`backup`/`migration` déjà présentes depuis le Lot 1).
- **Points instrumentés** : échec réel de synchronisation miroir (`MirrorSyncService.run`,
  `app/domain/mirror_sync.py`, catégorie `mirror`, uniquement sur `SQLAlchemyError` — **pas** sur un
  simple défaut de configuration, déjà signalé à l'UI sans être un incident) ; validation de schéma
  en échec au démarrage (`app/main.py` lifespan, catégorie `migration` — tentative best-effort AVANT
  le `raise`/refus de démarrage, inchangé ; si `error_logs` n'existe pas encore l'écriture échoue
  silencieusement, contrat best-effort).
- **Backup NON instrumenté (dette assumée, documentée)** : `apsys-backup` (`docker-compose.yml`) est
  un conteneur bash/MariaDB séparé (`mariadb-dump`/`gzip`/copie offsite), sans accès réseau à
  l'application Python et sans privilège pour écrire dans `error_logs` — aucun hook in-process
  possible sans élargir la surface de risque (ex. donner un accès applicatif à ce conteneur).
  Catégorie `backup` conservée dans `CATEGORY_CHOICES` pour un usage manuel/futur.
- **Liens GitHub finalisés** : `linked_github_issue`/`linked_github_pr` (Lot 4) affichés en lecture
  seule au-dessus du formulaire d'édition, rendus en lien cliquable si la valeur est une URL complète
  (`http…`) ; le bouton « créer une issue » (nécessiterait un token API GitHub) reste explicitement
  HORS périmètre, comme prévu dès la spéc initiale.
- **Tests** : `tests/test_system_events.py` (12 cas) — regroupement par catégorie (3 appels même
  catégorie ⇒ 1 groupe/3 occurrences), catégories distinctes ⇒ groupes distincts, message rédigé,
  contrat best-effort (`SessionLocal` cassé ⇒ ne lève jamais), échec sync miroir simulé (`_target_engine`
  monkeypatché) ⇒ événement visible catégorie `mirror`, config miroir absente ⇒ **aucun** événement
  (pas un incident), export JSON (champs attendus, sans secret, occurrences vides par défaut), droits
  d'accès sur `/admin/bugs/{id}/report.json` (anonyme redirigé, superadmin 200).
- **Acceptation :** critère spéc §14 lot 7 (rapport donnable à Claude/Codex sans secret) — atteint.
  **Dernier lot de la mission — 7/7 lots livrés.**

### Hors périmètre (dette explicite, ne pas implémenter)

- Notifications email (`APSYS_BUG_EMAIL_*`) et création automatique d'issues GitHub
  (spéc §10.2/§10.3) — prévues par le schéma, non câblées.
- Persistance des erreurs du conteneur public en base (interdit par F3 à ce jour).

## 5. Protocole d'exécution d'un lot

1. La gouvernance (Fable 5) fournit à l'exécutant : cette fiche + le lot visé + rappel des pièges §2.
2. L'exécutant travaille sur `feat/journal-bugs-observabilite`, **sans committer**, et rend :
   fichiers modifiés/créés, migration éventuelle, tests ajoutés, résultat des 3 commandes,
   hypothèses prises, risques restants (format SKILL §21).
3. La gouvernance : relit le diff complet (sécurité/redaction d'abord — SKILL §0),
   ré-exécute les validations, vérifie compat + docstrings FR + absence de commit() en
   présentation, bump version + CHANGELOG, met à jour `PROJECT_MEMORY.md` et la doc
   observabilité, committe (`feat(bugs): … (vX.Y.0)` / `migration:` si séparé).
4. Un lot refusé est renvoyé avec la liste des écarts ; on ne passe pas au lot suivant
   avec une validation rouge.

## 6. Suivi d'avancement

| Lot | Contenu | Modèle / effort | Version | Migration | État |
|---|---|---|---|---|---|
| 1 | Stabilisation + sévérité/catégorie/statut + tests socle | Sonnet 5 / élevé | v2.67.0 | 0016 | ✅ Livré |
| 2 | Fingerprint + occurrences + rétention jours | **Opus 4.8 / élevé** | v2.68.0 | 0017 | ✅ Livré |
| 3 | Contexte enrichi + redaction renforcée | **Opus 4.8 / élevé** | v2.69.0 | — | ✅ Livré |
| 4 | UI admin + workflow + export MD + purge sélective | Sonnet 5 / moyen | v2.70.0 | — | ✅ Livré |
| 5 | `security_events` + page admin | Sonnet 5 / élevé (revue ++) | v2.71.0 | 0018 | ✅ Livré |
| 6 | Signalements utilisateurs | Sonnet 5 / moyen | v2.72.0 | 0019 | ✅ Livré |
| 7 | Export JSON + événements système | Sonnet 5 / moyen | v2.73.0 | — | ✅ Livré |

**Mission complète : 7/7 lots livrés (2026-07-10).**

**Critères de réussite globaux** : spéc §15 (aucun secret en clair, critique visible ≤ 2 clics,
regroupement, occurrences consultables, workflow complet, version corrigée renseignable,
export sans secret, accès strictement superadmin, tests redaction/persistance/droits/
regroupement, CI verte).
