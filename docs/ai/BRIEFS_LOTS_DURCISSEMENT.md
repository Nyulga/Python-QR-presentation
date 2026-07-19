# Briefs exécuteurs — Mission C Durcissement backend

> Émis par le coordinateur (Fable 5). Un brief par lot, ajouté APRÈS la revue du lot
> précédent. Fiche mère : `docs/ai/missions/MISSION_DURCISSEMENT_BACKEND.md`.
> Worktree de mission : `D:/hardening-backend`, branche `hardening/backend-post-rbac`
> (base `main` = `00a6bf8`, v1.18.0, post-missions A et B).

## Règles communes à tous les lots (rappel — non négociables)

1. Travailler UNIQUEMENT dans `D:/hardening-backend`. Jamais de commit sur `main`,
   jamais de `git switch` dans `D:/New project` (checkout partagé).
2. Bump version à chaque lot : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`
   (patch pour C0, minor pour C1-C8).
3. Suite pytest complète **AVEC Docker** (testcontainers MariaDB) : la DoD d'un lot
   exige `0 failed / 0 skipped`. Leçon mission B : deux sessions sans Docker ont
   laissé passer une régression que la CI a attrapée.
4. Outils qualité, invocations exactes de la CI :
   - `uv run ruff check app scripts tests`
   - `uv run bandit -r app -c pyproject.toml -ll` (suppressions au dialecte
     `# nosec BXXX`, jamais `noqa`)
   - `uv sync --extra dev` pour l'environnement.
5. Sécurité des contenus : AUCUN secret, AUCUNE valeur de déploiement
   (`APSYS_MIRROR_PUBLIC_BASE_URL`), AUCUNE IP réelle du NAS dans un fichier tracké
   (placeholder : `192.168.0.10`).
6. Compatibilité descendante obligatoire : APK 1.1.2 fonctionnel à chaque lot
   (tests contrat mobile existants verts SANS modification), portail et intranet
   iso-fonctionnels sauf durcissement voulu.
7. Migrations : `0022+` chaîne principale ; chaînes mirror/portal/legacy = leur
   prochain numéro propre ; toute migration non prévue par la fiche = STOP,
   question au coordinateur.
8. Iso-comportement par défaut : tout changement observable non prescrit par la
   fiche = question au coordinateur AVANT de coder.
9. Tenir `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` à jour en fin de lot (créé au C0).
   Commits sur la branche de mission ; le PUSH est fait par le coordinateur après
   revue.

---

## Brief Lot C0 — Baseline et audit différentiel — **Sonnet 5 · medium**

**Interdiction : aucune correction dans ce lot.** C0 mesure et cartographie ;
il ne répare rien (pas même un warning « facile »). Tout écart trouvé = une ligne
dans le rapport, pas un patch. Seuls fichiers modifiés/créés autorisés :
`STATUS_DURCISSEMENT_BACKEND.md` (création), CHANGELOG, pyproject,
`app/__init__.py` (bump **patch** → 1.18.1).

### Contexte vérifié par le coordinateur (2026-07-17, sur v1.18.0)

- Les 3 générateurs `COUNT(*)+1` (cible C1) sont toujours en place :
  `app/domain/repositories/delivery_note.py:30`, `manufacturing_sheet.py:28`,
  `bundle.py:20`.
- Chaîne de migrations principale : dernière = `0021_roles_permissions.py` →
  le durcissement commence à `0022`. Recenser aussi la dernière migration de
  chaque chaîne mirror/portal/legacy.
- `DEMANDE_CI_FIX_TRIVY.md` est RÉSOLUE (security.yml installe le binaire Trivy
  en direct) mais l'install passe par `curl | sh` d'un script non épinglé sans
  checksum → à consigner comme écart confirmé pour C3.
- Baseline attendue avant mission : **979 tests passed / 0 failed / 0 skipped**
  (DoD mission B, avec Docker). Toute divergence = à expliquer dans le rapport.
- La mission B a réécrit les guards (`require_web_user(..., permission=...)`,
  `require_api_user(..., permission=...)`, `PermissionResolver`, registre
  `app/domain/permissions.py`) : l'inventaire des surfaces C2/C4/C5 doit refléter
  cet état, pas celui de l'audit de 2026-06.

### Travail demandé

1. **Baseline outillée** (consigner versions d'outils + invocations + résultats
   bruts chiffrés) :
   - `uv sync --extra dev` (environnement propre du worktree) ;
   - `uv run ruff check app scripts tests` ;
   - `uv run bandit -r app -c pyproject.toml -ll` (lire le VERDICT, pas les
     métriques de confiance) ;
   - `uv run pip-audit` (ou équivalent uv) sur l'environnement résolu ;
   - compilation : `uv run python -m compileall app scripts` ;
   - `uv run pytest` COMPLET avec Docker actif — compte exact
     passed/failed/skipped + durée.
2. **Inventaire des surfaces** (tableaux dans le STATUS) :
   - routes FastAPI par routeur (web / api mobile / portail / public mirror /
     legacy), avec garde et permission RBAC appliquée ;
   - routes acceptant un corps (JSON, multipart, CSV/XLSX, images, PDF) et l'état
     actuel de leurs bornes (acquis mission A : lectures bornées
     `csv_max_bytes + 1` sur imports catalogue/legacy — vérifier ce qui reste
     SANS borne, dont `/api/mobile/login` avant auth) ;
   - les 4 bases (principale / mirror / portal / legacy) : dernière migration de
     chaque chaîne, tables, points d'entrée croisés.
3. **Audit différentiel de la fiche** : reprendre chaque affirmation de
   `MISSION_DURCISSEMENT_BACKEND.md` (ancrages C1→C8) et la marquer
   CONFIRMÉ / INFIRMÉ / ÉVOLUÉ sur l'état réel v1.18.0, avec fichier:ligne.
   Y intégrer les 2 points de réexamen déjà connus : permission de
   `/mobile/csv/import` (actuellement `scan.utiliser` — candidat C4) et test
   flaky `tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
   (candidat C7 — le rejouer 3 fois et consigner).
4. **Créer `docs/ai/STATUS_DURCISSEMENT_BACKEND.md`** sur le modèle de
   `STATUS_ROLES_PERSONNALISABLES.md` : tableau C0-C8 (état/version/revue),
   section baseline, section écarts confirmés, section questions au coordinateur.
5. Bump patch 1.18.1 + CHANGELOG (entrée « chore(hardening) : baseline C0 »).
   Commit(s) sur `hardening/backend-post-rbac`, PAS de push (revue coordinateur).

### Critère de sortie

Baseline reproductible (n'importe qui peut relancer les 6 commandes et obtenir
les mêmes chiffres) + chaque écart de la fiche re-vérifié sur l'état réel
post-merges avec référence fichier:ligne + STATUS créé + zéro correction.

> ✅ C0 livré (`f0e4c42`, v1.18.1) et revu/approuvé sans correctif le 2026-07-17.

---

## Brief Lot C1 — Numéros métier transactionnels — **Opus 4.8 · high**

**Baseline de départ** : v1.18.1, suite 979/0/0 avec Docker (cf. STATUS §1).
**Bump : minor → 1.19.0.** Migration : **0022** chaîne principale UNIQUEMENT.

### Cibles (confirmées C0, code identique dans les 3 fichiers)

Les 3 méthodes `_next_serial()` sont des clones du même motif fautif
`COUNT(*)+1` puis sonde linéaire d'unicité :
- `app/domain/repositories/delivery_note.py:29-37` (préfixe
  `DELIVERY_NOTE_SERIAL_PREFIX`, format `{prefix}{n:06d}`) ;
- `app/domain/repositories/manufacturing_sheet.py:27-35`
  (`MANUFACTURING_SHEET_SERIAL_PREFIX`) ;
- `app/domain/repositories/bundle.py:19-26` (préfixe `"BDL"` en dur).

Défauts à éliminer : (a) réutilisation d'un numéro après suppression du
dernier document (COUNT redescend) ; (b) course en concurrence — deux
transactions lisent le même COUNT, la sonde ne voit pas la ligne non committée
de l'autre → doublon ou 500 selon la contrainte ; (c) la sonde linéaire masque
le problème au lieu de le résoudre.

### Solution imposée (fiche mission)

1. **Migration 0022** : table de compteurs (ex. `document_counters` —
   `counter_key` PK VARCHAR, `next_value` BIGINT NOT NULL). Une ligne par type
   de document (`delivery_note`, `manufacturing_sheet`, `bundle`).
   **Initialisation depuis le MAXIMUM numérique existant des serials** (parser
   le suffixe numérique de `{prefix}NNNNNN`, PAS un COUNT), base vide → 0.
   Downgrade propre. Le modèle SQLAlchemy doit être déclaré dans
   `app/domain/models.py` pour que les fixtures SQLite (`create_all`)
   fabriquent la table dans les tests unitaires.
2. **Service commun** (un seul code, pas 3 clones) : réservation du prochain
   numéro par `SELECT ... FOR UPDATE` sur la ligne du compteur
   (`with_for_update()`), incrément, DANS LA MÊME transaction que la création
   du document (couche application = propriétaire de la transaction, cf.
   mission V3 : pas de commit dans les repositories). Rollback de la création
   → le verrou est relâché sans incrément commité ; un trou de numérotation
   éventuel est ACCEPTABLE et documenté, une RÉUTILISATION ne l'est jamais.
3. Collisions capturées (IntegrityError → rollback géré + erreur propre, zéro
   500) ; ordre strictement monotone ; format `{prefix}{n:06d}` conservé
   (au-delà de 999999 le format s'élargit naturellement — pas de troncature).
4. **Soft-delete des documents de traçabilité : ÉTUDE SEULEMENT** —
   recommandation motivée au PO dans le STATUS (impacts, sémantique, coût).
   AUCUNE implémentation dans ce lot sans décision PO.

### Contraintes

- ⚠️ `with_for_update()` est un no-op sur SQLite : les tests de concurrence
  DOIVENT tourner sur MariaDB réel (testcontainers), pas sur les fixtures
  SQLite. Les tests unitaires SQLite existants doivent rester verts sans
  modification de leur logique.
- Zéro changement de contrat : formats de serial identiques, routes web et
  mobile inchangées, APK 1.1.2 intact (tests contrat verts sans modification).
- Aucune autre migration que 0022 ; toute surprise = STOP coordinateur.

### Tests obligatoires (fiche mission, tous requis)

1. Suppression du dernier document de chaque type puis re-création → le
   numéro supprimé n'est PAS repris (sur les 3 types).
2. 10-20 créations concurrentes par type sur MariaDB testcontainers
   (threads + barrier, cf. motif `test_grant_concurrence_reelle_un_seul_gagnant`) :
   unicité totale, ordre monotone, zéro 500.
3. Migration 0022 montante sur base peuplée (serials existants → compteur
   initialisé au max) + downgrade + scénario de restauration (upgrade rejoué).
4. Suite complète AVEC Docker : 0 failed / 0 skipped.

### Critère de sortie

Les 3 `_next_serial` COUNT(*) ont disparu au profit du service commun ;
tests 1-4 verts ; recommandation soft-delete rédigée dans le STATUS ;
bump 1.19.0 + CHANGELOG ; commit(s) sur la branche, pas de push (revue
coordinateur).

> ✅ C1 livré (`3b08187`, v1.19.0) et revu/approuvé sans correctif le 2026-07-17
> (rejeux coordinateur : 7/7 Docker + 39/39 régression ciblée).

---

## Brief Lot C2 — Limites des requêtes et uploads — **Opus 4.8 · high**

**Baseline de départ** : v1.19.0, suite 986/0/0 avec Docker.
**Bump : minor → 1.20.0.** Migration : AUCUNE attendue (toute migration = STOP
coordinateur).

### Cibles (cartographiées au C0, STATUS §2.2 — à relire en entier)

1. **Aucune limite globale de corps HTTP** : aucun middleware de taille dans
   `app/main.py:110-125`. À créer : middleware ASGI de plafond configurable
   (réglage `APSYS_*` via `app/core/config.py`), qui vérifie `Content-Length`
   ET compte le flux réel (un client peut mentir ou envoyer du chunked sans
   `Content-Length`) → **413 propre** (JSON pour l'API, page/flash pour le
   web) dès le dépassement, sans charger le reste en mémoire. ⚠️ Piège
   Starlette : ne PAS consommer le body dans le middleware (wrapper de
   `receive` qui compte et coupe, pas un `await request.body()`).
   L'app publique (`app/public_main.py`) reçoit le même middleware (elle n'a
   aucun upload : plafond bas).
2. **`/api/mobile/login` (anonyme, AVANT auth)** : `request_data()`
   (`app/api/routes/request_parsing.py:19-20`) lit le corps intégral sans
   borne. Borner en amont (le middleware global suffit si son plafond
   s'applique bien à cette route ; sinon borne dédiée basse — un login
   n'a jamais besoin de plus de quelques Ko).
3. **4 surfaces bornées seulement APRÈS lecture complète** — basculer en
   lecture bornée `max+1` AVANT (motif mission A `referentiel.py:274`) :
   - photos BL web `app/web/routes/logistique.py:450` (8 Mo/photo) ;
   - photos BL mobile `app/api/routes/mobile/logistique.py:249` (8 Mo) ;
   - logo/plaque `app/web/routes/settings.py:60` ;
   - PDF procédure QC (`app/domain/repositories/quality_rules.py:387` fait le
     contrôle a posteriori — la borne amont se pose au point de lecture de
     l'upload, à localiser dans la route appelante).
4. **Bornes de contenu Excel** (imports catalogue + legacy) : nombre de
   lignes, nombre de colonnes, taille de cellule ; protection zip-bomb XLSX
   (ratio décompressé/compressé borné ou plafond d'octets décompressés — via
   inspection `zipfile` avant parse openpyxl). Constat C0/C6 : l'import
   Legacy est borné à 30 Mo compressés mais AUCUNE borne en lignes — la borne
   lignes posée ici doit laisser passer les classeurs réels de recette
   (~37 500 lignes, marge large : plancher 200 000 lignes ou configurable).
5. **Signatures réelles** : valider les magic bytes des images (logo, photos
   BL, assets famille) et des PDF (procédure QC) — pas l'extension ni le
   Content-Type déclaré. Rejet propre (message actionnable), pas de 500.
6. **Volet ops** : documenter la config du reverse proxy NAS
   (`client_max_body_size` ou équivalent, cohérent avec le plafond
   applicatif) dans la doc d'exploitation existante — IP NAS = placeholder
   `192.168.0.10` UNIQUEMENT.

### Contraintes de compatibilité (non négociables)

- Aucun flux légitime existant ne casse : import legacy 30 Mo, PDF QC 20 Mo,
  photos 8 Mo, import catalogue 1 Mo, CSV mobile — le plafond global doit
  dépasser le plus grand upload légitime, les plafonds par type restent aux
  valeurs actuelles (resserrer une valeur existante = décision coordinateur,
  pas exécuteur).
- APK 1.1.2 intact : tests contrat mobile existants verts SANS modification ;
  le CSV mobile (`/mobile/csv/import`) garde son comportement, borné au
  plafond global.
- Zéro migration, zéro changement de schéma, zéro nouvelle permission.

### Tests obligatoires (fiche mission)

1. Gros JSON anonyme sur `/api/mobile/login` (SANS authentification) → 413,
   mémoire non épuisée (le corps n'est pas chargé intégralement).
2. Multipart trop gros sur CHAQUE route d'upload (photos web/mobile, logo,
   PDF QC, import catalogue, import legacy) → 413/400 propre + message.
3. Corps chunked sans Content-Length dépassant le plafond → coupé proprement.
4. XLSX fortement compressé (zip-bomb synthétique) → rejeté AVANT expansion.
5. Fichiers corrompus/mal signés (fausse image, faux PDF, faux XLSX) →
   rejet propre, zéro 500.
6. Flux légitimes aux tailles maximales actuelles → toujours acceptés.
7. Suite complète AVEC Docker : 0 failed / 0 skipped.

### Critère de sortie

Plus aucune route ne charge un corps non borné (grep `await request.body()`,
`await upload.read()` sans argument → zéro occurrence hors middleware) ;
tests 1-7 verts ; doc reverse proxy à jour ; bump 1.20.0 + CHANGELOG ;
commit(s) sur la branche, pas de push (revue coordinateur).

> ✅ C2 livré (`6a073b8`, v1.20.0) et revu/approuvé le 2026-07-17 avec
> 2 correctifs coordinateur (v1.20.1) : pointeur doc config.py + filet
> `TC_MAX_TRIES=300` (DoD prouvée : 1001/0/0 en 43 min 46).

---

## Brief Lot C3 — Configuration de production et supply-chain — **Sonnet 5 · medium**

**Baseline de départ** : v1.20.1, suite 1001/0/0 avec Docker.
**Bump : minor → 1.21.0.** Migration : AUCUNE (toute migration = STOP
coordinateur). Périmètre : config runtime, CI, Docker, README — quasi aucun
code métier.

### 1. Validateur de configuration fail-closed (cœur du lot)

Existant à auditer d'abord : `scripts/validate_production_config.py` (hérité
mission portail — recenser ce qu'il couvre déjà et ce qui manque). Cible :
en **mode production**, le démarrage de l'application est REFUSÉ si la
configuration est invalide — appel automatique au lifespan (motif existant :
la validation de schéma read-only de `app/core/schema_validation.py` refuse
déjà de démarrer sur dérive Alembic ; s'en inspirer).

- Conditions bloquantes (au minimum) : secrets par défaut/vides ou trop
  courts (`APSYS_SECRET_KEY`…), `secure_cookies`/HSTS incohérents avec le
  mode prod, hôtes/réseaux autorisés vides ou ouverts à tout, URL publique
  absente quand le miroir est activé.
- Message d'erreur ACTIONNABLE (quelle variable, quelle valeur attendue) ;
  fail-closed mais jamais cryptique.
- Mode dev STRICTEMENT inchangé (aucune friction locale nouvelle) ; la
  bascule prod/dev s'appuie sur la config existante (pas de nouveau flag si
  un existant suffit).
- ⚠️ Ne JAMAIS écrire de valeur réelle de secret/IP/domaine dans le dépôt ou
  les messages : exemples avec placeholders uniquement.
- Critère fiche : un conteneur volontairement mal configuré refuse de
  démarrer — test qui instancie l'app en mode prod avec une config invalide
  et vérifie le refus + le message.

### 2. README : exemples HTTP contradictoires

Corriger les exemples qui montrent du HTTP là où la prod exige HTTPS
(cohérence avec le validateur ci-dessus et PROD_CHECKLIST).

### 3. Supply-chain CI/Docker

- `uv sync --frozen` OBLIGATOIRE en CI et dans les Dockerfiles (uv.lock reste
  tracké — acquis mission A) ; échec si lock désynchronisé.
- **pytest → 9.0.3** (purge `PYSEC-2026-1845`, seul avis pip-audit restant) ;
  attention aux breaking changes pytest 9 — la suite complète avec Docker
  doit rester 0 failed/0 skipped, c'est le vrai test du lot.
- GitHub Actions épinglées par **SHA de commit** (toutes les actions de
  `.github/workflows/*.yml`, commentaire `# vX.Y.Z` à côté).
- Trivy (`security.yml:63-66`) : remplacer `curl | sh` du script `main` par
  une installation ÉPINGLÉE (version fixe) avec **checksum sha256 vérifié**
  avant exécution.
- Images Docker : base Python épinglée par **digest** (`python:X.Y-slim@sha256:…`)
  dans les Dockerfiles.
- **SBOM** généré pour les images de prod (job CI ou étape build —
  syft/trivy sbom, artefact attaché).
- ⚠️ La CI doit rester VERTE : le coordinateur pousse et surveille, mais
  vérifie localement tout ce qui est vérifiable avant livraison (bandit,
  ruff, suite, build Docker local si possible).

### Tests obligatoires

1. Test du validateur : config prod invalide → refus de démarrage avec
   message actionnable ; config prod valide → démarre ; mode dev → inchangé.
2. Suite complète AVEC Docker : 0 failed / 0 skipped (sur pytest 9 !).
3. `uv run ruff check app scripts tests` + `bandit -ll` propres.

### Critère de sortie

Conteneur mal configuré = refus de démarrer prouvé par test ; pytest 9.0.3 ;
pip-audit sans avis ; actions épinglées SHA ; Trivy épinglé + checksum ;
digest image ; SBOM ; `uv sync --frozen` partout ; README corrigé ;
bump 1.21.0 + CHANGELOG ; **commit(s) sur la branche — chaque complément
APRÈS un commit = commit de suite, JAMAIS d'amend** ; pas de push (revue
coordinateur).

> ✅ C3 livré (`6c77b6a`+`c1557bb`, v1.21.0) et revu/approuvé sans correctif le
> 2026-07-18 (rejeu coordinateur 1008/0/0 pytest 9.1.1 ; checksum Trivy et
> digest Python vérifiés indépendamment en amont).

---

## Brief Lot C4 — Contrats API mobile et performances — **Opus 4.8 · high**

> ✅ C4 livré (`3690730`, v1.22.0) et revu/approuvé le 2026-07-18 (1 correctif documentaire coordinateur : contrat §3.3 affectation de lot).

**Baseline de départ** : v1.21.0, suite 1008/0/0 avec Docker (pytest 9.1.1).
**Bump : minor → 1.22.0.** C'est le lot le plus lourd de la mission : prends le
temps de lire la fiche mère §C4 EN ENTIER et le canal
`docs/ai/MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md` AVANT de coder.

### Décisions FIGÉES avec Codex (2026-07-16) — à appliquer TELLES QUELLES

1. **Pagination `/api/mobile/products`** : curseur opaque `next_cursor` +
   `has_more` (`total` optionnel), page bornée à 50, curseur invalidé par
   changement de filtre → 400 `cursor_invalid`. **Compat APK 1.1.2
   obligatoire** : réponse legacy par défaut (opt-in paginé ou champ additif —
   choix motivé dans le STATUS), tests contrat existants verts SANS
   modification.
2. **Endpoints batch** avec atomicité PAR INVARIANT MÉTIER :
   - vérification de scans : succès PARTIEL (résultat par élément) ;
   - affectation d'un lot / transition de statut / bundle-BL-expédition :
     TOUT-OU-RIEN (transaction unique) ;
   - QC : atomique PAR PRODUIT, partiel ENTRE produits ;
   - photos BL : indépendantes, idempotentes.
   Format de réponse UNIQUE : statut global + `results[]` par élément.
3. **`Idempotency-Key`** : UUID, scope (user, endpoint), rétention 7 jours ;
   rejeu → réponse originale ; 409 `idempotency_payload_mismatch` (même clé,
   corps différent) / `idempotency_key_expired`. Stockage persistant requis.
4. **`api_capabilities`** (login ET `/mobile/me`, ADDITIF au payload R4) :
   `products.cursor_pagination`, `batch.scan_check`,
   `batch.status_transition`, `idempotency.v1` (+ `rbac.permissions` déjà
   présent). Distinctes des permissions RBAC.

### Performances

- Éliminer les N+1 identifiés par la fiche : bundles, champs personnalisés,
  expéditions (mesurer AVANT/APRÈS : compter les requêtes SQL par endpoint via
  event listener SQLAlchemy dans un test dédié).
- `EXPLAIN` sur les requêtes chaudes mobiles → index SI justifiés.
- Borner/streamer les exports mobiles volumineux.

### Migrations AUTORISÉES (prévues par la fiche — tout autre = STOP)

- **0023** : table des clés d'idempotence (scope user+endpoint, payload hash,
  réponse sérialisée, expiration 7 j — prévoir la purge des clés expirées).
- **0024** (si nécessaire) : index justifiés par `EXPLAIN` (le STATUS documente
  chaque index avec son EXPLAIN avant/après).

### Livrable contrat

**`docs/api/MOBILE_API_1_2.md`** : contrat COMPLET consommé par le futur Lot
D5 Android (Codex) — endpoints, paramètres, curseur, sémantique d'atomicité
par endpoint, erreurs (`cursor_invalid`, 409 idempotence…), capacités,
exemples de requêtes/réponses. C'est un CONTRAT : chaque affirmation doit être
adossée à un test.

### Points de réexamen à trancher (documenter la décision dans le STATUS)

- Permission de `/mobile/csv/import` (aujourd'hui `scan.utiliser`, arbitrage
  R2) : la conserver sauf argument contraire — c'est le flux APK opérateur ;
  toute modification casserait la compat 1.1.2 (interdit).

### Contraintes

- ⚠️ ZÉRO régression APK 1.1.2 : les tests contrat mobile existants passent
  SANS modification — c'est le critère n°1 de la revue.
- Transactions possédées par la couche application (SKILL §10) ; les batchs
  tout-ou-rien s'appuient sur ce motif (cf. C1 : verrou tenu jusqu'au commit).
- Idempotence : la réponse rejouée doit être STRICTEMENT identique à
  l'originale (stockage de la réponse, pas re-calcul).
- Middleware C2 : les nouveaux endpoints batch restent sous le plafond global
  de corps ; pas de nouvelle limite dédiée sans raison motivée.

### Tests obligatoires (fiche + contrat Codex)

1. Contrat pagination : curseur stable, page 50, filtre changé → 400
   `cursor_invalid`, dernier lot → `has_more=false`.
2. Idempotence : rejeu (réponse identique prouvée octet à octet), conflit 409
   payload_mismatch, expiration 409 key_expired (horloge simulée), scope
   (user, endpoint) prouvé (même clé, autre user → indépendant).
3. Atomicité PROUVÉE EN BASE sur MariaDB : batch tout-ou-rien avec un élément
   invalide au milieu → AUCUNE écriture ; QC multi-produits avec échec sur un
   produit → les autres persistés.
4. Erreurs par élément : `results[]` aligné sur l'ordre d'entrée.
5. Compat 1.1.2 : tests contrat existants verts SANS modification + réponse
   legacy par défaut prouvée.
6. N+1 : test comptant les requêtes SQL (avant/après documenté au STATUS).
7. Suite complète AVEC Docker : 0 failed / 0 skipped.

### Critère de sortie

Contrat `MOBILE_API_1_2.md` complet et adossé aux tests ; capacités exposées ;
migrations 0023(/0024) montantes ET descendantes testées sur MariaDB ;
tests 1-7 verts ; bump 1.22.0 + CHANGELOG ; commit(s) sur la branche (JAMAIS
d'amend) ; pas de push (revue coordinateur).

### Addendum C4 — décision PO 2026-07-18 (ADDITIF, ne rouvre pas le gel Codex)

Le PO a acté côté mobile : **écran de scan UNIQUE** + **fonction retour/SAV au
scan d'un produit expédié**. Conséquences C4 (toutes additives, zéro impact
APK 1.1.2) :

1. **Table de routage scan dans le contrat** : `docs/api/MOBILE_API_1_2.md`
   documente la table COMPLÈTE `next_action` → écran (source :
   `scan_status_payload`, `app/domain/services/product_import_service.py:210-252`)
   pour que Codex construise l'écran unique. AUCUNE valeur `next_action`
   existante ne change (`Expédié` reste `view_product` — compat 1.1.2).
2. **Retour/SAV** : PAS de nouveau statut, PAS d'endpoint dédié — les statuts
   `SAV`/`Réparé` existent déjà (`app/domain/constants.py:65-79`, déjà
   accessibles opérateur). Le endpoint batch de transition de statut (décision
   figée n°2) doit couvrir la transition `Expédié → SAV` avec un champ
   OPTIONNEL `motif` (texte libre borné, journalisé via `ProductLogger`),
   permission `scan.utiliser` (alignée sur `/mobile/product/save`,
   `app/api/routes/product.py:239`).
3. **Champ additif scan** : quand `statut == Expédié`, la réponse scan ajoute
   `secondary_actions: ["return_sav"]` (champ NOUVEAU, ignoré par 1.1.2 ;
   tests contrat existants inchangés).
4. **Capacité** : + `scan.return_sav` dans `api_capabilities`.
5. Tests : transition `Expédié → SAV` (unitaire + batch tout-ou-rien avec
   motif journalisé prouvé en base), présence de `secondary_actions` pour un
   produit expédié, absence pour les autres statuts.

Hors périmètre C4 (rappel) : lookup Legacy mobile = mission E ; UX de l'écran
unique = mission D (Codex).

---

## Brief Lot C5 — Audit complet du portail client — **Opus 4.8 · high**

> ✅ C5 livré (`aae8e0e`, v1.22.1 — audit sans changement de code de production) et revu/approuvé le 2026-07-19 (2 correctifs documentaires coordinateur : tableau des lots + arbitrage §10.3-1 → backlog C7 point 5).

**Baseline de départ** : v1.22.0, suite **1040/0/0** avec Docker (STATUS §9).
**Bump : minor → 1.23.0** (des correctifs sont attendus ; si l'audit ne produit
AUCUN changement de code, bump patch 1.22.1 avec le rapport d'audit seul).
**Migration : AUCUNE prévue** — toute migration nécessaire = STOP + question au
coordinateur.

### Mandat

C'est un lot d'AUDIT AVEC PREUVES : chaque affirmation « conforme » doit être
adossée à un test qui échouerait si elle devenait fausse ; chaque écart devient
un correctif dans CE lot (ou un STOP si structurel). Aucune vérification sur
papier. Point de départ obligatoire : la revue multi-agents de la PR #41 (espace
client) — retrouver ses 8 correctifs dans le code actuel et vérifier qu'aucune
mission ultérieure (A/B/C1-C4) ne les a régressés.

### Surfaces à auditer et TESTER (fiche mère §C5)

1. **Isolation `apsys_qr_portal`** : aucune lecture/écriture croisée avec la base
   principale/miroir/legacy depuis le container public ; comptes SQL distincts
   (la validation C3 le refuse déjà en prod — vérifier le chemin portail).
2. **Mots de passe** : hashage/politique ; mot de passe temporaire à USAGE
   UNIQUE + changement forcé au premier login.
3. **Sessions** : rotation/invalidation (login, logout, changement de mot de
   passe), fixation de session, rejeu d'un cookie révoqué.
4. **Cookies** : Secure/HttpOnly/SameSite + préfixe `__Host-`.
5. **CSRF** lié à la session.
6. **Rate-limit** IP + compte + session ; refus GÉNÉRIQUES (anti-énumération de
   comptes ET de numéros de série).
7. **Multi-tenant** : séparation PARFAITE entre organisations — un compte de
   l'org A ne voit JAMAIS un produit/BL/document de l'org B, même par URL
   directe, même via un id deviné.
8. **Concurrence** : attributions de produits concurrentes (réutiliser
   `test_grant_concurrence_reelle_un_seul_gagnant` — ⚠️ le rejouer SEUL, jamais
   en parallèle d'une autre suite testcontainers, cf. STATUS §1.2) ; révocation
   immédiate d'un droit (l'accès tombe à la requête suivante).
9. **Fuites** : absence de tokens QR internes dans les réponses portail ;
   `no-store`/`noindex`/CSP ; journalisation des événements sensibles.
10. **Anti-lockout** administrateurs (côté intranet « Accès clients »).

### Contraintes

- Worktree `D:\hardening-backend` UNIQUEMENT ; règles communes du présent
  fichier (pas de push, commit(s) du lot, JAMAIS d'amend, pas de secret).
- Zéro impact API mobile et web intranet hors périmètre portail : les tests
  contrat mobiles restent verts SANS modification.
- Tests concurrents réels sur MariaDB (testcontainers), pas de mock.
- STATUS : nouvelle section §10 (grille d'audit surface par surface : constat,
  preuve fichier:ligne, test, verdict conforme/corrigé) + entrée de journal.

### Critère de sortie

Grille d'audit complète avec preuve testée par ligne ; correctifs appliqués et
testés ; suite complète AVEC Docker **0 failed / 0 skipped** ; `ruff` et
`bandit` propres ; bump + CHANGELOG ; commit(s) sur la branche, pas de push.

---

## Brief Lot C6 — Legacy DB, imports et charge — **Sonnet 5 · medium**

> ✅ C6 livré (`0966f68`, v1.22.2 — audit sans changement de code de production) et revu/approuvé le 2026-07-19 (1 correctif documentaire coordinateur : tableau des lots). Observations → backlog C7 point 6.

**Baseline de départ** : v1.22.1, suite **1043/0/0** avec Docker (STATUS §10.5).
**Bump : minor → 1.23.0** (des correctifs sont attendus ; si l'audit ne produit
AUCUN changement de code de production, bump patch 1.22.2 avec le rapport
d'audit seul — même règle que C5). **Migration : AUCUNE prévue** sur les 4
chaînes (principale, mirror, portal, legacy) — toute migration nécessaire =
STOP + question au coordinateur.

### Mandat

Même discipline que C5 : lot d'AUDIT AVEC PREUVES sur le périmètre Legacy
(mission A, base `apsys_qr_legacy`). Chaque affirmation « conforme » est
adossée à un test qui échouerait si elle devenait fausse ; chaque écart devient
un correctif dans CE lot (ou un STOP si structurel). Le module est récent et a
déjà des garde-fous (pagination `_PER_PAGE` sur `/legacy`, `max_rows` et
troncature des champs à l'import) — le mandat est de PROUVER qu'ils tiennent,
et de combler ce qui manque.

### État réel (repères vérifiés par le coordinateur)

- Module : `app/application/legacy/imports.py`, `app/domain/legacy_db.py`,
  `app/domain/legacy_repositories/`, routes `app/web/routes/legacy_admin.py`
  (analyze/confirm/delete, permission `legacy.administrer`) et
  `legacy_consult.py` (consultation paginée + `/legacy/rows/{row_id}` +
  `POST /legacy/report-error`, permission `legacy.consulter`).
- Le signalement d'erreur réutilise la table `user_bug_reports` EXISTANTE de la
  base principale (pas de table dédiée).
- C2 a posé les limites de corps HTTP/uploads globales ; C3 valide en prod que
  les comptes SQL legacy sont distincts.

### Surfaces à auditer et TESTER (fiche mère §C6)

1. **Isolation `apsys_qr_legacy`** : aucune lecture/écriture croisée avec la
   base principale/miroir/portail depuis le module Legacy ; moteur et comptes
   SQL dédiés ; le container public n'a AUCUN identifiant legacy ; tests
   d'import interdits (même patron que
   `test_public_main_never_imports_main_database_or_intranet_routes`).
2. **Cycle import/remplacement/suppression** : un jeu de données importé,
   remplacé puis supprimé laisse la base dans un état cohérent (pas de lignes
   orphelines, compteurs justes) ; la suppression est bien bornée au dataset
   visé.
3. **Bornes d'import XLSX/CSV** : taille DÉCOMPRESSÉE bornée (anti zip-bomb —
   un XLSX minuscule qui gonfle en mémoire doit être refusé proprement) ET
   nombre de lignes borné (`max_rows` : vérifier la valeur, le comportement au
   dépassement, et que le refus est propre, pas un 500) ; troncature des champs
   sans erreur.
4. **Pagination de la consultation** : impossible d'obtenir une réponse non
   paginée (paramètres `page` hostiles : 0, négatif, énorme, non numérique) ;
   taille de page bornée côté serveur.
5. **Requêtes non indexées** : EXPLAIN sur les requêtes de recherche/filtres de
   `legacy_consult` avec un volume réaliste — si un index manque, STOP +
   question au coordinateur (ce serait une migration legacy 0002, non prévue).
6. **Test de charge** : import réel de plusieurs DIZAINES de milliers de lignes
   (générées, pas de données client) sur MariaDB testcontainers — durée
   d'import raisonnable et bornée en mémoire, consultation/recherche fluides
   ensuite (le PO a validé la mission A sur ~37 400 lignes réelles : viser cet
   ordre de grandeur).
7. **Bouton de signalement** (`POST /legacy/report-error`) : aucune injection
   de contexte (le contenu de la ligne legacy ne peut pas forger/altérer le
   rapport ni exécuter quoi que ce soit au rendu), aucune fuite inter-base
   (le rapport écrit dans `user_bug_reports` ne doit véhiculer aucun
   identifiant sensible legacy non prévu), CSRF et permission vérifiés.
8. **RBAC des deux routes** : `legacy.consulter` (tous rôles) vs
   `legacy.administrer` (superadmin) — vérifier les gardes réels sur CHAQUE
   route (y compris delete et confirm) et qu'un rôle personnalisé sans la
   permission ne voit ni n'atteint rien.

### Contraintes

- Worktree `D:\hardening-backend` UNIQUEMENT ; règles communes du présent
  fichier (pas de push, commit(s) du lot, JAMAIS d'amend, pas de secret, aucune
  donnée client réelle dans les tests — données générées).
- Zéro impact API mobile, portail client et web intranet hors périmètre
  Legacy : les tests contrat mobiles restent verts SANS modification.
- Tests sur MariaDB testcontainers pour tout ce qui touche la sémantique SQL ;
  ⚠️ jamais 2 suites testcontainers en parallèle (STATUS §1.2) ; le test de
  charge peut être long — le journaliser avec sa durée.
- STATUS : nouvelle section §11 (grille d'audit surface par surface : constat,
  preuve fichier:ligne, test, verdict conforme/corrigé) + entrée de journal.
  Observations non bloquantes → backlog C7.

### Critère de sortie

Grille d'audit complète avec preuve testée par ligne ; correctifs appliqués et
testés ; test de charge consigné (volume, durée, mémoire) ; suite complète AVEC
Docker **0 failed / 0 skipped** ; `ruff` et `bandit` propres ; bump +
CHANGELOG ; commit(s) sur la branche, pas de push.

---

## Brief Lot C7 — Qualité, couverture et observabilité — **Sonnet 5 · medium**

> ✅ C7 livré (`89b74d9`, v1.23.0) et revu/approuvé le 2026-07-19 (2 correctifs coordinateur : borne du test de charge import 30→120 s — flaky réel attrapé en revue sous contention CPU — et chiffres de partition §12.1). Backlog C7 intégralement soldé.

**Baseline de départ** : v1.22.2, suite **1050/0/0** avec Docker (STATUS §11.5).
**Bump : minor → 1.23.0** (ce lot MODIFIE du code, contrairement à C5/C6).
**Migration : AUCUNE prévue** sur les 4 chaînes — toute migration nécessaire =
STOP + question au coordinateur (le FULLTEXT Legacy du backlog est explicitement
HORS périmètre, voir point 6).

### Mandat

Lot d'exécution (pas d'audit) : solder le backlog accumulé pendant la mission
(STATUS « Backlog C7 », 6 points) + le volet qualité/observabilité de la fiche
mère §C7. Discipline inchangée : chaque changement de comportement est couvert
par un test ; iso-comportement PARTOUT ailleurs (intranet, portail, API mobile,
Legacy) — les tests contrat mobiles 1.1.2 restent verts SANS modification.

### Travaux (dans cet ordre de priorité)

**A. Backlog (STATUS « Backlog C7 », points 1-6) :**

1. **Alignement RBAC du bouton « Importer un catalogue »** (décision PO) :
   `app/templates/product/attributes.html:285` passe de
   `user.role == "superadmin"` à `user_can("produits.importer")` — même
   arbitrage que le bouton Legacy (revue R4 mission B). Test : un rôle
   personnalisé doté de la permission voit le bouton ; un rôle sans ne le voit
   pas ; superadmin inchangé.
2. **Rate-limit de `GET /client/assets/{portal_asset_id}`** (arbitrage
   coordinateur post-C5) : limiteur PAR SESSION sur l'affichage de fiche
   portail (`app/portal_web/routes.py:328`), même patron que le limiteur de
   recherche existant (`search_session_limiter`) ; refus = MÊME redirection
   générique `notfound` (anti-énumération, pas un 429 distinctif côté client) ;
   borne généreuse (les navigations légitimes ne doivent JAMAIS la voir).
   Tests : martèlement au-delà de la borne → générique ; usage normal intact.
3. **Timeouts testcontainers explicites** : remplacer le filet global
   `TC_MAX_TRIES=300` de `tests/conftest.py` par une configuration délibérée
   et documentée par conteneur (démarrage MariaDB sous charge > 120 s vu au
   C2) ; garder le comportement effectif (pas de retour aux skips sous charge).
4. **Flaky portail** `test_grant_concurrence_reelle_un_seul_gagnant` (deadlock
   MariaDB 1213 sous contention, vu aux runs C4 et C6) : stabiliser le TEST
   sans affaiblir l'invariant (« 1 gagnant, N-1 conflits propres ») — un retry
   borné sur l'erreur 1213 DANS le test (le deadlock InnoDB entre threads
   concurrents est un comportement normal du moteur, pas un bug applicatif)
   est acceptable ; NE PAS modifier le code de production `grant()` sans STOP
   + question au coordinateur. Rejouer le test 3 fois de suite, consigner.
5. **Avertissements de dépréciation** Starlette/httpx (TestClient) et Passlib :
   corriger ce qui relève de NOTRE code d'appel ; si la correction exige un
   changement de dépendance majeur, documenter et question au coordinateur.
6. **FULLTEXT Legacy : AUCUN code** — consigner seulement dans le STATUS le
   seuil de déclenchement retenu (volume cumulé Legacy dépassant nettement
   ~40 000 lignes ET recherche libre ressentie lente) et la marche à suivre
   (migration legacy 0002, à cadrer hors mission C). C'est une note, pas un
   chantier.

**B. Fiche mère §C7 (qualité/couverture/observabilité) :**

7. **Séparation nette des suites** : marqueurs pytest `unit` / `integration`
   (MariaDB testcontainers) / `concurrency`, câblés dans `pyproject.toml` et
   documentés (lancer les unitaires seuls doit prendre < 2 min, sans Docker).
   AUCUN test supprimé ni affaibli ; la CI continue de tout lancer.
8. **Couverture mesurée en CI** : `pytest --cov` sur les surfaces prioritaires
   (sécurité/auth, transactions/compteurs C1, portail, API mobile, Legacy) —
   rapport en artefact CI + seuil indicatif consigné dans le STATUS (PAS de
   gate bloquant à ce stade : on mesure d'abord, le PO décidera d'un seuil).
9. **Typage progressif** : `mypy` (ou pyright) en mode strict ciblé sur les
   NOUVELLES couches de la mission C uniquement (`app/application/idempotence`,
   `app/application/mobile_batch`, `app/domain/services/mobile_cursor.py`,
   `app/domain/repositories/idempotency.py`, `app/core/production_config_validation.py`,
   compteurs C1) — zéro erreur sur ce périmètre, job CI dédié non bloquant pour
   le reste du code.
10. **Métriques d'exploitation** : s'appuyer sur le mini-Sentry EXISTANT
    (`record_system_event`) pour journaliser les événements 413 (corps trop
    grand) et 429 (rate-limit) côté intranet/API mobile avec leur route — SANS
    spam (échantillonnage ou dédoublonnage par fenêtre si nécessaire) et SANS
    aucune donnée sensible (pas de corps de requête, pas d'identifiants).
    ⚠️ Côté portail public : NE PAS brancher `record_system_event` (isolation
    F3, décision C3) — les métriques portail restent les logs structurés
    existants.
11. **Tests de charge ciblés** (patron du test C6, bornes généreuses
    anti-dérive, pas des SLA) : login intranet, recherche produits web,
    `GET /api/mobile/products` paginé (page 50 sur volume ~10k), import
    catalogue. Consigner durées dans le STATUS.

### Contraintes

- Worktree `D:\hardening-backend` UNIQUEMENT ; règles communes (pas de push,
  commit(s) du lot, JAMAIS d'amend, pas de secret, aucune IP réelle).
- Le point 2 touche le portail : rejouer les tests portail concernés + le test
  de concurrence SEUL ; jamais 2 suites testcontainers en parallèle.
- Nouvelles dépendances dev éventuelles (`pytest-cov`, `mypy`) : ajout via
  `uv add --dev` (lock tracké) — AUCUNE dépendance runtime nouvelle.
- STATUS : nouvelle section §12 (un tableau « point → livré/preuve » pour les
  11 points ci-dessus) + entrée de journal.

### Critère de sortie

11 points traités ou explicitement arbitrés (avec question au coordinateur si
STOP) ; tests contrat mobiles 1.1.2 verts SANS modification ; suite complète
AVEC Docker **0 failed / 0 skipped** ; flaky portail rejoué 3× consigné ;
`ruff` et `bandit` propres ; bump 1.23.0 + CHANGELOG ; commit(s) sur la
branche, pas de push.

---

## Brief Lot C8 — Recette et livraison — **Sonnet 5 · medium** (+ PR coordinateur)

> ✅ C8 livré (`bfd6767`, v1.23.1 — recette pure, zéro code de production) et revu/approuvé le 2026-07-20 (2 correctifs mineurs coordinateur : cache_clear teardown du test de migration + tableau des lots). **MISSION C TERMINÉE — PR unique vers main ouverte par le coordinateur.**

**Baseline de départ** : v1.23.0, suite **1059/0/0** avec Docker (STATUS §12.6,
confirmée revue coordinateur 46:26). **Bump : patch → 1.23.1** si le lot ne
produit que de la recette/documentation (attendu) ; **minor → 1.24.0** si un
correctif de code de production s'avère nécessaire (le signaler). **Migration :
AUCUNE prévue** — toute migration nécessaire = STOP + question au coordinateur.

### Mandat

DERNIER lot de la mission : recette globale de la branche
`hardening/backend-post-rbac` (C0→C7, v1.18.0 → v1.23.0) et préparation de la
livraison. Le lot NE MERGE PAS : la PR unique vers `main` est ouverte par le
coordinateur APRÈS revue de ce lot. Un écart découvert en recette = correctif
dans CE lot (ou STOP si structurel) — c'est la dernière occasion avant PR.

### Travaux (fiche mère §C8)

1. **Recette de la suite et des outils** : suite complète AVEC Docker
   0 failed / 0 skipped (consignée) ; `ruff`, `bandit -ll`, `mypy` (6 fichiers
   C7), `pip-audit` (local : `uv run pip-audit` ou équivalent uv — consigner
   les avis et leur traitement ; un avis runtime sans correctif possible =
   question au coordinateur) ; vérifier que les workflows CI + Security
   (Gitleaks/Trivy/SBOM) sont VERTS sur le dernier push de la branche
   (`gh run list`) — ne pas les relancer localement, constater.
2. **Test de migration depuis un état représentatif** : sur MariaDB
   testcontainers, partir d'un schéma à l'état PRÉ-mission C (chaîne
   principale à 0021 = état de main/NAS après missions A+B) avec des données
   GÉNÉRÉES représentatives (produits, BL, fiches de fab, bundles avec serials
   existants), puis `alembic upgrade head` → vérifier 0022 (compteurs seedés
   au MAX des serials existants + 1, pas de collision future) et 0023
   (idempotency_keys) ; puis `downgrade` complet → état 0021 restauré. Les 3
   autres chaînes (mirror/portal/legacy) : upgrade head depuis zéro, déjà
   couvert par les tests existants — les rejouer et consigner.
3. **Rollback documenté** : section dédiée dans la doc d'exploitation — ordre
   exact des commandes pour revenir en arrière sur le NAS si la mise en prod
   échoue (downgrade alembic par chaîne + retour d'image Docker + restauration
   depuis backup), avec les pièges connus (⚠️ `docker compose build` de TOUTES
   les images AVANT `migrate upgrade`, cf. recette 1.0.0).
4. **Recette Docker NAS sur documents** : PROD_CHECKLIST.md mis à jour pour la
   mission C (nouvelles variables : `mobile_products_page_size`,
   `idempotency_retention_days`, limiteur fiche portail, limites de corps C2,
   validateur fail-closed C3 — rappeler qu'il REFUSE de démarrer si la config
   prod est invalide et ce qu'il faut vérifier avant) ; reverse proxy HTTPS
   DSM §10.1 relu et toujours exact ; AUCUNE IP réelle ni secret (placeholders
   uniquement).
5. **Vérification mobile 1.1.2 avant déploiement** : rejouer les fichiers de
   tests contrat 1.1.2 (liste exacte à consigner — `test_api_auth.py`,
   `test_api_mobile_split.py`, `test_api_product.py`, `test_mobile_logistique*.py`,
   `test_mobile_references_contract.py`, `test_mobile_resolve_token.py`,
   `test_mobile_workflows.py`) et confirmer ZÉRO modification de ces fichiers
   sur toute la branche (`git diff 00a6bf8..HEAD -- <fichiers>` vide) ;
   consigner la preuve. Rappel contrat 1.2 : additif uniquement
   (`docs/api/MOBILE_API_1_2.md`, consommé par Codex D5).
6. **Documentation de livraison** : CHANGELOG relu sur toute l'échelle
   v1.18.1 → v1.23.x (cohérent, rien d'oublié) ; STATUS §13 = rapport de
   recette (tableau critère → preuve) + synthèse de mission (ce que C0→C8 ont
   changé, dettes assumées, backlog restant pour missions futures — ex.
   couverture API mobile 72 %, FULLTEXT Legacy, seuil de couverture à décider
   PO) ; brouillon de description de PR (sections : objectif, lots, migrations
   0022/0023, impacts déploiement, preuves) déposé dans
   `docs/ai/PR_DESCRIPTION_DURCISSEMENT.md` pour le coordinateur.

### Contraintes

- Worktree `D:\hardening-backend` UNIQUEMENT ; règles communes (pas de push,
  commit(s) du lot, JAMAIS d'amend, pas de secret, pas d'IP réelle, aucune
  donnée client réelle).
- Iso-comportement : ce lot ne change PAS le comportement de production
  (hors correctif d'écart découvert en recette, justifié et testé).
- Jamais 2 suites testcontainers en parallèle ; concurrence rejouée SEULE.
- STATUS : section §13 + entrée de journal.

### Critère de sortie

Rapport de recette §13 complet (chaque critère de la DoD backend de la fiche
mère → preuve) ; test de migration 0021→head→0021 consigné ; PROD_CHECKLIST et
doc de rollback à jour ; brouillon de PR prêt ; suite complète AVEC Docker
**0 failed / 0 skipped** ; bump + CHANGELOG ; commit(s) sur la branche, pas de
push. Ensuite : revue coordinateur, puis PR unique vers `main` (coordinateur).

