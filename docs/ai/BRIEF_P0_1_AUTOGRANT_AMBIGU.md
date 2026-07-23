# BRIEF — Lot P0-1 : blocage des auto-grants ambigus + alerte admin

- **Worktree** : `D:\p01-autogrant` — branche `fix/p0-1-autogrant-ambiguity` (base main `daab4e5`, v1.27.4).
- **Modèle conseillé** : Opus 4.8 · reasoning high.
- **Version cible** : **1.27.5** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` — 1.28.0 est réservée à la mission E1).
- **Livraison** : commit(s) sur la branche, **PAS de push** — note de livraison en fin de ce fichier, revue coordinateur avant intégration.

## 1. Contexte et décision PO (2026-07-22 — NE PAS RE-LITIGER)

Audit externe P0-1 : l'auto-grant portail (`grant_from_sync`) est additif par conception —
quand un nom de client normalisé est rattaché à PLUSIEURS entreprises actives, chaque produit
publié de ce client donne un droit à CHAQUE entreprise. Décision PO :

1. **Les droits historiques restent** — aucun retrait, aucune migration, aucun re-calcul de l'existant.
2. **On bloque uniquement les NOUVEAUX auto-grants ambigus** : au moment de la synchro, si le
   nom client normalisé est rattaché à **≥ 2 entreprises ACTIVES**, on ne pose AUCUN droit pour
   ce client (aucune des entreprises, aucun numéro de série de ce client dans ce run).
3. **Alerte interne** nécessitant une décision admin explicite : l'admin tranche ensuite via
   l'attribution MANUELLE existante (`grant()` — qui applique l'arbitrage A8 : unicité globale
   du couple type+série verrouillée FOR UPDATE).

Le cas nominal (client rattaché à exactement 1 entreprise) reste STRICTEMENT inchangé :
mêmes droits posés, même audit, même événement système de bilan.

## 2. Architecture imposée (garde-fou `tests/test_portal_architecture.py`)

Le paquet portail est PUR : `app/application/portal/auto_grant.py` n'importe RIEN de
l'intranet (pas de `record_system_event`, pas de `SessionLocal`). Le point d'émission des
événements système est la COMPOSITION intranet `app/application/settings/portal_auto_grant.py`
(elle émet déjà le bilan quand `summary.granted > 0`).

Découpage attendu :

### a) Service pur — `app/application/portal/auto_grant.py`
- Dans `grant_for_published` : après construction de `organizations_by_client`, un client dont
  l'entrée compte **≥ 2 organization_ids est AMBIGU** → skip complet (aucun `grant_from_sync`),
  collecte dans le bilan.
- Étendre `AutoGrantSummary` (dataclass frozen) : par ex.
  `ambiguous: dict[str, tuple[int, ...]]` (clé client normalisée → ids d'entreprises triés) +
  `ambiguous_serials_skipped: int` (nb de séries non posées à cause de l'ambiguïté). Nommage
  libre mais bilan EXPLOITABLE par la composition sans re-calcul.
- Audit portail : ajouter une constante d'événement dans `app/domain/portal/rules.py`
  (ex. `EVENT_ASSET_AUTO_GRANT_AMBIGUOUS = "asset_access.auto_grant_ambiguous"`) et un
  `self._audit.record(...)` **UNE fois par clé client ambiguë par run** (pas par série — ne pas
  inonder l'audit), metadata : ids d'entreprises, nb de séries sautées, `sync_reference`.
  ⚠️ Séries TOUJOURS masquées (`mask_serial`) si tu en mets dans les metadata ; le nom client
  normalisé peut figurer tel quel (donnée interne, comme dans les mappings).

### b) Composition intranet — `app/application/settings/portal_auto_grant.py`
- Si `summary.ambiguous` non vide → `record_system_event` **severity `warning`**, message
  explicite (« Rattachement portail : N client(s) ambigu(s) (rattachés à ≥ 2 entreprises),
  M droit(s) NON posé(s) — décision admin requise : attribuer manuellement via le portail
  admin ou détacher le rattachement en trop »), metadata = détail par client
  (clé → entreprises, nb séries).
- **Catégorie** : ajouter `"portal"` à `CATEGORY_CHOICES`
  (`app/domain/repositories/error_log.py:76` — tuple code-only, colonne String : ZÉRO
  migration ; vérifier le filtre UI `app/web/routes/logs.py` qui consomme la tuple, il suit tout seul).
- **Regroupement** : `record_system_event` (`app/core/logging.py:571`) calcule l'empreinte sur
  la catégorie SEULE → toutes les alertes d'ambiguïté se regrouperaient en 1 seul bug même pour
  des clients différents. Étendre la signature avec un paramètre optionnel rétro-compatible
  (ex. `dedup_key: str | None = None`, injecté dans `app_frame` du `compute_fingerprint`) et
  l'utiliser ici avec la clé client → **1 groupe de bug PAR client ambigu**, occurrences
  incrémentées à chaque run de synchro tant que non résolu. Défaut `None` = comportement
  actuel inchangé (mirror/backup/etc. ne bougent pas — tests de non-régression exigés).
- L'admin « décide » via le mini-Sentry existant (statuts open/in-progress/resolved) + pose
  manuelle du droit ou détachement du rattachement en trop. AUCUNE nouvelle UI dans ce lot.

### c) Documentation — `docs/PORTAL_CLIENT_OPERATIONS.md`
- Nouvelle sous-section : comportement en cas d'ambiguïté (blocage + alerte), procédure de
  résolution admin (3 issues possibles : attribuer manuellement à la bonne entreprise ;
  détacher le rattachement en trop puis laisser la synchro suivante poser ; ou assumer les
  2 rattachements et poser manuellement des deux côtés — impossible pour le MÊME numéro de
  série, A8 l'interdit, mais possible série par série).

## 3. Invariants (peine de rejet en revue)

- Aucun droit existant modifié/supprimé ; `grant_from_sync` lui-même INCHANGÉ (jamais de
  réactivation d'un droit révoqué — déjà le cas).
- Client à 1 entreprise : comportement bit-à-bit identique (droits, audit, bilan, événement).
- Zéro migration Alembic. Zéro nouvelle dépendance. Zéro nouvelle UI.
- `record_system_event` avec `dedup_key=None` : empreinte STRICTEMENT identique à avant
  (test de non-régression explicite).
- Idempotence : le même run rejoué → mêmes alertes regroupées (occurrence++), pas de spam de
  nouveaux groupes.
- Pas de secret/PII dans messages ni metadata (les redactors existants s'appliquent déjà).

## 4. Tests exigés

- `tests/test_portal_auto_grant*.py` (unit, service pur) : client ambigu (2 entreprises) → 0
  grant + bilan `ambiguous` correct + audit 1×/client ; client mono-entreprise inchangé ;
  mélange des deux dans un même run ; rattachement inactif/entreprise inactive ne comptent PAS
  dans l'ambiguïté (seuls les mappings ACTIFS comptent — `list_active_normalized`) ; dédup
  série intra-run toujours OK.
- Composition : événement `portal`/`warning` émis si ambiguïté, PAS émis sinon ; regroupement
  par client (2 clients ambigus → 2 groupes ; 2 runs même client → 1 groupe, 2 occurrences).
- Non-régression `record_system_event` sans `dedup_key` (empreinte inchangée).
- Intégration : étendre `tests/test_portal_auto_grant_integration.py` (parcours réel : synchro
  avec client ambigu → aucun droit posé en base, événement visible dans `/admin/bugs`).
- **Preuve chiffrée obligatoire** : suites ciblées détaillées + `uv run pytest` COMPLET
  (~1 h 15, le lancer EN AVANT-PLAN et attendre le résultat réel — ne jamais conclure sans),
  `ruff check app scripts tests`, `python -m compileall`.

## 5. Règles opérationnelles

- Tu ne touches à RIEN hors de ce worktree. Jamais de `git switch` dans `D:\New project`.
- **Docker : ne JAMAIS `docker stop`/`rm` par filtre ou motif global** — le démon est partagé
  entre sessions ; Ryuk (testcontainers) nettoie seul. Tu ne stoppes que des conteneurs que TU
  as créés, par id exact.
- Machine réservée : préviens dans ta note si une autre charge lourde tournait pendant tes runs.
- Écarts au brief : PERMIS s'ils sont documentés (section « Écarts » de ta note de livraison)
  avec justification — jamais silencieux.

## 6. Note de livraison (remplie par l'exécuteur — 2026-07-23)

**Livraison P0-1 prête pour revue.**

### Commit
- Branche `fix/p0-1-autogrant-ambiguity`, **commit `a62470b`** (parent = brief
  `34fb1bf`). **Non poussé** (revue coordinateur avant intégration).

### Fichiers touchés (13)
Code :
- `app/domain/portal/rules.py` — constante `EVENT_ASSET_AUTO_GRANT_AMBIGUOUS =
  "asset_access.auto_grant_ambiguous"`.
- `app/application/portal/auto_grant.py` — détection d'ambiguïté (`≥ 2`
  entreprises actives via `list_active_normalized`), skip complet du client,
  `AutoGrantSummary` étendu (`ambiguous`, `ambiguous_serials_skipped`), audit
  1×/client ambigu (série jamais en clair). Paquet resté PUR (aucun nouvel
  import intranet ; garde-fou `test_portal_architecture` vert).
- `app/application/settings/portal_auto_grant.py` — émission `record_system_event`
  catégorie `portal`/`warning`, `dedup_key` = clé client (1 groupe/client).
- `app/core/logging.py` — `record_system_event(..., dedup_key: str | None = None)` ;
  `app_frame = category` si `None` (empreinte inchangée), sinon `f"{category}|{dedup_key}"`.
- `app/domain/repositories/error_log.py` — `"portal"` ajouté à `CATEGORY_CHOICES`
  (colonne String, zéro migration ; filtre UI `logs.py` la reprend seul).

Version : `app/__init__.py`, `pyproject.toml`, `uv.lock` (report du bump),
`CHANGELOG.md` → **1.27.5**.

Doc : `docs/database/PORTAL_CLIENT_OPERATIONS.md` — sous-section « Rattachement
ambigu » (blocage + alerte + 3 issues de résolution admin).

Tests : `tests/test_portal_auto_grant.py` (cas multi-entreprises réécrit en cas
BLOQUANT + ambigu/mono mélangés + ambiguïté sur entreprises actives seules + 2
tests de composition wiring), `tests/test_system_events.py` (catégorie `portal`,
non-régression `dedup_key=None`, regroupement par clé), `tests/test_portal_auto_grant_integration.py`
(parcours réel MariaDB : 0 ligne posée + audit `auto_grant_ambiguous`).

### Résultats chiffrés
- **Suite complète (avant-plan)** : `1204 passed, 1 warning in 3666.04s
  (1:01:06)` — 0 échec, 0 erreur. Le warning est PRÉEXISTANT (pytest :
  `conftest_mariadb` déjà importé, `PytestAssertRewriteWarning`), sans rapport
  avec le lot.
- Ciblés : `test_portal_auto_grant.py` + `test_system_events.py` +
  `test_portal_architecture.py` = **34 passed** (52 s) ;
  `test_portal_auto_grant_integration.py` = **6 passed** (129 s, Docker/MariaDB).
- `ruff check app scripts tests` = **All checks passed**.
- `python -m compileall app scripts tests` = **exit 0**.

### Écarts au brief
1. **`ambiguous_serials_skipped` est un `dict[str, int]` (clé client → nb séries)**
   et non un `int` global comme suggéré §2a. Motif : la composition émet UNE
   alerte PAR client (contrainte de regroupement §2b) et a besoin du décompte
   PAR client sans recalcul — un total global n'aurait pas suffi. Le total reste
   trivialement `sum(...values())`. Conforme à « nommage libre mais bilan
   exploitable sans re-calcul ».
2. **Message d'alerte par client, pas un message agrégé « N clients / M droits »**
   comme l'exemple §2b. Motif : l'exigence de regroupement « 1 groupe de bug PAR
   client ambigu » (§2b + tests §4) impose un `record_system_event` par client
   avec `dedup_key` distinct — donc un message par client. Le wording dit « M
   série(s) non posée(s) » (honnête : avec K entreprises, M séries = M droits
   non posés côté 1 entreprise mais K×M potentiels ; on compte les séries, pas
   les couples). L'agrégat « N clients » reste lisible : N = nb de groupes.

### Points d'attention pour la revue
- **Visibilité `/admin/bugs`** : la remontée dans la base intranet principale
  passe par `record_system_event` (composition). L'intégration MariaDB portail
  ne monte PAS la base principale → la preuve `/admin/bugs` est portée par les
  tests unitaires (`test_system_events` sur SQLite = table `error_logs`
  réelle) + les 2 tests de wiring de la composition. Le test d'intégration
  prouve le versant données portail (0 ligne + audit portail). Choix documenté,
  pas de trou de couverture.
- **Idempotence / regroupement** : `dedup_key=None` ⇒ empreinte STRICTEMENT
  identique à l'ancienne (test dédié) ; même clé rejouée ⇒ occurrence++ (1
  groupe) ; clés distinctes ⇒ groupes distincts (tests dédiés).
- **Machine** : aucune autre charge lourde connue pendant les runs ; conteneurs
  testcontainers nettoyés par Ryuk (aucun `docker stop/rm` par filtre global).

## 7. Revue coordinateur — ✅ VALIDÉE (2026-07-23)

Revue empirique sur `a62470b` :
- **Diff lu intégralement** (13 fichiers, 440+/18-) : service portail resté PUR (aucun
  import intranet nouveau) ; détection ≥ 2 entreprises ACTIVES conforme ; cas
  mono-entreprise bit-à-bit inchangé (la boucle nominale n'est pas touchée) ; audit
  `OUTCOME_DENIED` 1×/client SANS aucune série (même masquée — mieux que le brief) ;
  `dedup_key=None` → `app_frame = category` strictement identique à avant ; `"portal"`
  ajouté à `CATEGORY_CHOICES` (code-only). Subtilité validée : un client ambigu sans
  produit publié au run n'alerte pas (documenté dans le code).
- **Preuves rejouées par le coordinateur** : ciblés 34/34 (12 s), intégration MariaDB
  6/6 (107 s), `ruff` propre, `compileall` OK, versions 1.27.5 cohérentes (3 fichiers +
  CHANGELOG détaillé), collecte totale = 1 204 tests (= la suite complète 1204/0/0
  annoncée, 1:01:06 en avant-plan côté exécuteur).
- **Écarts 1 et 2 : ACCEPTÉS** — le décompte par client est requis par le regroupement
  par `dedup_key`, et le message par client en est la conséquence directe. Le point
  d'attention couverture `/admin/bugs` est un choix de découpage correct (SQLite =
  vraie table `error_logs` ; l'intégration prouve le versant portail).

Verdict : **GO intégration v1.27.5.**
