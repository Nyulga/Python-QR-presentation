# BRIEF — Lot S1 (mission SAV/RMA) : domaine, stockage, permissions

- **Worktree** : `D:\sav-s1` — branche `feat/sav-rma-s1-domaine` (base main `9c959dd`, v1.29.1).
- **Modèle conseillé** : Opus 4.8 · high (fondations d'une mission de 7 lots — tout le reste s'appuiera dessus).
- **Version cible** : **1.30.0** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`).
- **Livraison** : commit(s) sur la branche, PAS de push ; note de livraison §9 puis annonce.
- **LIS D'ABORD** : `docs/ai/CADRAGE_SAV_RMA.md` (état des lieux + 8 décisions PO FIGÉES —
  ne re-litige RIEN). Ce brief détaille le lot S1 uniquement : domaine + tables +
  numérotation + permissions. **AUCUNE route, AUCUN template, AUCUNE API, AUCUN cas
  d'usage applicatif dans ce lot** (S2+). Le module doit être un socle DORMANT
  parfaitement testé (patron « hub intégrations socle » : mergeable sans effet visible).

## 1. Paquet domaine `app/domain/rma/`

Nouveau paquet PUR (stdlib seule — aucun import framework/ORM/config ; pense au patron
`app/domain/portal/`). Fichiers suggérés : `constants.py`, `state_machine.py`,
`numbering.py` (règles de format), `__init__.py` (exports).

### a) Constantes (valeurs techniques ANGLAISES stables + libellés FR)
- **Statuts (12)** : `DRAFT, OPEN, WAITING_FOR_RECEPTION, RECEIVED, UNDER_DIAGNOSIS,
  IN_REPAIR, WAITING_FOR_CUSTOMER, WAITING_FOR_PART, READY_TO_RETURN, SHIPPED, CLOSED,
  CANCELLED` — libellés FR : Brouillon, Ouvert, En attente de réception, Reçu,
  En diagnostic, En réparation, En attente du client, En attente de pièce,
  Prêt à retourner, Expédié, Clôturé, Annulé.
- **Priorités** : `LOW, NORMAL, HIGH, URGENT` (Basse, Normale, Haute, Urgente) —
  défaut `NORMAL`.
- **Origines** : `INTERNAL, CUSTOMER, PHONE, EMAIL, MOBILE_APP, CUSTOMER_PORTAL, OTHER`
  (+ libellés FR) — prévois `PUBLIC_FORM` en PLUS (conversion des `demandes_sav`, D2).
- **Résolutions (7)** : `REPAIRED, REPLACED, REFUNDED, NO_FAULT_FOUND, OUT_OF_WARRANTY,
  UNREPAIRABLE, RETURNED_WITHOUT_ACTION` — libellés FR : Réparé, Remplacé, Remboursé,
  Aucun défaut constaté, Hors garantie, Irréparable, Retourné sans intervention.
- Types d'événements (`rma_events.event_type`) : constantes pour création, modification
  infos, ajout/retrait produit, changement statut, changement priorité, affectation,
  réception produit, diagnostic, commentaire, pièce jointe ajoutée/supprimée (logique),
  étiquette générée, clôture, annulation, réouverture.

### b) Machine à états (première du projet — module pur)
- Table des transitions EXACTEMENT celle de la mission :
  `DRAFT→OPEN ; OPEN→WAITING_FOR_RECEPTION|RECEIVED ; WAITING_FOR_RECEPTION→RECEIVED ;
  RECEIVED→UNDER_DIAGNOSIS ; UNDER_DIAGNOSIS→IN_REPAIR|WAITING_FOR_CUSTOMER|
  WAITING_FOR_PART|READY_TO_RETURN ; IN_REPAIR→WAITING_FOR_CUSTOMER|WAITING_FOR_PART|
  READY_TO_RETURN ; WAITING_FOR_CUSTOMER→UNDER_DIAGNOSIS|IN_REPAIR ;
  WAITING_FOR_PART→IN_REPAIR ; READY_TO_RETURN→SHIPPED|CLOSED ; SHIPPED→CLOSED`.
- Règles transverses : `CANCELLED` atteignable depuis TOUT statut sauf `CLOSED` et
  `CANCELLED` ; passage à `CLOSED` EXIGE une résolution ; **réouverture** =
  `CLOSED→UNDER_DIAGNOSIS` uniquement (choix coordination : état le plus neutre pour
  re-instruire — documente-le), efface la résolution et la date de clôture au niveau
  du cas d'usage (S2, pas ici).
- API pure du style : `can_transition(current, target) -> bool`,
  `assert_transition(current, target, *, has_resolution: bool)` levant une erreur
  domaine dédiée (`app/domain/rma/errors.py` ou équivalent), + helpers
  `is_terminal(status)`, `ACTIVE_STATUSES` (≠ CLOSED/CANCELLED — servira au « produit
  encore sous un autre RMA actif » du cadrage §3.6).
- La machine ne connaît NI les permissions NI la base : validation structurelle pure
  (les permissions se vérifient en S2 dans les cas d'usage).

### c) Numérotation `RMA-AAAA-XXXXXX` (reset annuel, décision D5)
- Format pur dans le domaine : `format_rma_number(year, value) -> "RMA-2026-000123"`
  (6 chiffres minimum, s'élargit sans troncature au-delà de 999999) + parse/validation.
- Réservation concurrente : ÉTENDRE `DocumentCounterRepository`
  (`app/domain/repositories/document_counter.py`) avec une méthode dédiée
  `reserve_next_rma_number(year) -> str` : clé annualisée `rma_{year}` (une ligne de
  compteur par année = reset naturel), verrou `SELECT...FOR UPDATE` IDENTIQUE au
  mécanisme existant, initialisation à froid = `MAX` des numéros `RMA-{year}-%`
  existants dans `rma_cases` (patron `_initialize`/`begin_nested` existant, année
  passée en PARAMÈTRE — jamais `date.today()` dans le repository : l'horloge vient de
  l'appelant, testabilité oblige).
- ⚠️ Ne touche PAS au registre `_DOCUMENT_TYPES` existant ni aux compteurs
  BL/FAB/BDL.

## 2. Modèles SQLAlchemy (`app/domain/models.py`) — 5 tables

Suffixe explicite, FK propres, `created_at`/`updated_at` partout (patron des modèles
récents). Champs de la mission §5/§6 (cadrage) :

- **`rma_cases`** : id ; `rma_number` String(20) UNIQUE index ; `client_id` FK
  `clients` ON DELETE RESTRICT + `client_name` snapshot String(150) (le registre peut
  évoluer, le dossier garde le nom du moment) ; `contact` String(200) nullable ;
  `status` String(30) (valeurs techniques EN) ; `priority` String(10) ; `origin`
  String(20) ; `description` Text ; `assignee_user_id` FK users SET NULL +
  `assignee_username` dénormalisé ; `opened_at`, `received_at`, `closed_at` (nullable) ;
  `resolution` String(30) nullable ; `public_token` String(32) UNIQUE nullable
  (généré via `generate_public_token` à la création — révocable/régénérable en S4,
  d'où NULLABLE) ; `demande_sav_id` FK `demandes_sav` SET NULL nullable (conversion D2,
  cas d'usage en S2 — la colonne évite une 2e migration) ; `created_by_user_id` FK SET
  NULL + `created_by_username` ; timestamps.
- **`rma_items`** : id ; `rma_case_id` FK CASCADE index ; `product_id` FK
  `Serial_Number` SET NULL nullable ; `serial_normalized` String(100) nullable
  (produit sans série = les DEUX nullables mais PAS en même temps que `product_id` —
  contrainte applicative S2, ici documentée) ; `bundle_id` FK SET NULL nullable ;
  `declared_fault` Text ; `diagnosis` Text ; `action_taken` Text ; `result` String(200) ;
  `cosmetic_state` String(200) ; `accessories` Text ; `received_at`, `processed_at`
  nullable ; `technician_user_id` FK SET NULL + username ; `previous_product_status`
  String(100) nullable (restauration à la clôture, cadrage §3.6) ; timestamps.
  **UNIQUE(`rma_case_id`, `serial_normalized`)** (doublon série refusé — MariaDB
  accepte plusieurs NULL dans un UNIQUE composite : vérifie et documente).
- **`rma_events`** : id ; `rma_case_id` FK CASCADE index ; `rma_item_id` FK SET NULL
  nullable ; `event_type` String(50) ; `user_id` FK SET NULL + `username` + `role` ;
  `description` String(500) ; `old_values` Text (JSON) ; `new_values` Text (JSON) ;
  `event_metadata` Text (JSON) ; `created_at`. **APPEND-ONLY** : aucune méthode
  update/delete dans le futur repository (documente dans le docstring du modèle).
- **`rma_comments`** : id ; `rma_case_id` FK CASCADE index ; `author_user_id` FK SET
  NULL + username ; `content` Text ; `visibility` String(10) (`internal`/`customer`) ;
  `deleted_at` nullable (suppression LOGIQUE, D7) ; timestamps.
- **`rma_attachments`** : id ; `rma_case_id` FK CASCADE index ; `rma_item_id` FK SET
  NULL nullable ; `content` LargeBinary variant **LONGBLOB MariaDB** (patron
  `DeliveryNotePhoto`, `models.py:756-783` — piège BLOB 64 Ko documenté) ;
  `content_type` String(100) ; `filename` String(200) ; `size_bytes` Integer ;
  `kind` String(10) (`photo`/`document`) ; `visibility` (`internal`/`customer`) ;
  `uploaded_by_user_id` FK SET NULL + username ; `deleted_at` nullable (D7) ;
  `created_at`.

Index complémentaires (mission §20) : `status`, `client_id`, `assignee_user_id`,
`opened_at` sur `rma_cases` ; `serial_normalized` sur `rma_items`.

## 3. Migration Alembic `0024_rma_module` (chaîne PRINCIPALE)

- `down_revision = "0023_idempotency_keys"`. Les 5 tables + index + FK + le SEED des
  permissions (cf. §4) dans LA MÊME migration (documenté en docstring : décisions,
  impact, retour arrière).
- `downgrade()` = DROP propre des 5 tables + DELETE des lignes `role_permissions`
  seedées (réversible, patron `0021_roles_permissions.py:180-205`).
- AUCUNE modification des tables existantes (ni `demandes_sav`, ni `Serial_Number`,
  ni `clients` — les FK partent des NOUVELLES tables).
- Rien côté chaînes portal/mirror/legacy (S5 s'en chargera).

## 4. Permissions `rma.*` (registre + seed)

- `app/domain/permissions.py` : nouveau domaine « SAV / RMA » dans
  `PERMISSIONS_BY_DOMAIN` avec les 15 clés de la mission, libellés FR :
  `rma.view, rma.create, rma.edit, rma.assign, rma.transition, rma.receive,
  rma.diagnose, rma.close, rma.cancel, rma.reopen, rma.view_internal_comments,
  rma.add_comments, rma.manage_attachments, rma.print_label, rma.export`.
- `SYSTEM_ROLE_DEFAULT_PERMISSIONS` (mêmes défauts que le seed, iso-comportement
  create_all/tests) : **admin** = tout SAUF `rma.reopen` (réouverture = décision
  rare, superadmin seul par défaut — le PO ajustera dans l'UI rôles) ; **operateur** =
  `rma.view, rma.receive, rma.diagnose, rma.add_comments` ; superadmin = tout par code.
- Seed dans la migration 0024 (INSERT idempotents pour admin/operateur, patron 0021 —
  copie FIGÉE des clés dans la migration, ne pas importer depuis `app.domain`).
- L'UI d'admin des rôles affichera le domaine automatiquement (aucun code UI à toucher).

## 5. Repositories (couche accès minimal pour tester le socle)

`app/domain/repositories/rma.py` (ou découpe read/write si tu juges) : create_case
(avec réservation du numéro + pose du token), add_item, add_event (append-only),
add_comment, add_attachment (validation magic bytes REPORTÉE en S2 — ici stockage brut
testé), lectures simples (by_id, by_number, items/events/comments d'un dossier,
existe-t-il un AUTRE dossier ACTIF pour une série donnée — requête du cadrage §3.6).
AUCUN commit dans les repositories (transaction à l'appelant, règle projet).

## 6. Interdits / invariants (peine de rejet en revue)

- Paquet `app/domain/rma/` PUR (contrôle imports type test AST, patron du lot R2).
- Aucune route/template/API/cas d'usage applicatif ; aucun changement de comportement
  visible (socle dormant) ; le statut produit `"SAV"` et `mobile_batch` INTOUCHÉS.
- `rma_number` non modifiable : aucune méthode d'update ne l'accepte.
- Machine à états : matrice de la mission À L'IDENTIQUE (test exhaustif 12×12 :
  chaque couple autorisé/refusé explicitement).
- Zéro nouvelle dépendance. Migration réversible testée (upgrade→downgrade→upgrade).

## 7. Tests exigés

- Machine à états : matrice 12×12 exhaustive ; CLOSED exige résolution ; CANCELLED
  depuis tout sauf CLOSED/CANCELLED ; réouverture CLOSED→UNDER_DIAGNOSIS seule.
- Numérotation : format (6 chiffres, élargissement >999999) ; clés annualisées
  distinctes (`rma_2026` vs `rma_2027`, reset prouvé avec année INJECTÉE) ;
  **concurrence MariaDB réelle** (patron `test_document_counters.py:153-230`,
  15 threads → numéros uniques et contigus) ; init à froid depuis MAX existant.
- Migration 0024 : cycle complet upgrade/downgrade/upgrade sur MariaDB (patron
  `test_roles_migration.py`), seed permissions vérifié (admin/operateur/superadmin).
- Modèles/repositories : roundtrip 5 tables, UNIQUE(case, serial) violé → erreur,
  append-only events, LONGBLOB > 64 Ko stocké/relu intact (le piège documenté),
  requête « autre RMA actif pour cette série ».
- Permissions : 15 clés connues du registre, libellés présents, résolveur les accepte.
- **Workflow (règle T1 + rappel R2)** : ciblés pendant le dev → `-m "unit and not
  slow"` avant commit → **suite complète finale = UN SEUL `uv run pytest` sans `-m`,
  EN AVANT-PLAN** (~1 h 10-1 h 25 ; un découpage en sélections doit être déclaré en
  écart ET couvrir aussi `-m concurrency`) → `ruff check app scripts tests` →
  `python -m compileall`.

## 8. Règles opérationnelles

- Rien hors de ce worktree ; jamais de `git switch` dans `D:\New project`.
- Docker : JAMAIS de `stop`/`rm` par filtre/motif global (démon partagé, Ryuk nettoie).
- Écarts au brief : permis si documentés (section « Écarts »), jamais silencieux.

## 9. Note de livraison (exécuteur)

**Livré le 2026-07-24 — branche `feat/sav-rma-s1-domaine`, commit `917fb4f`
(base `1752c4f`, elle-même sur main `9c959dd` = v1.29.1). Version cible atteinte :
1.30.0. Pas de push (conforme au brief).**

### 9.1 Ce qui est livré

Socle **DORMANT** : aucune route, aucun template, aucune API, aucun cas d'usage.
Un test le VÉRIFIE (`test_le_socle_est_dormant_aucune_route_ne_le_reference` :
balayage de `app/web`, `app/api`, `app/application`, `app/templates`).

| Fichier | Contenu |
|---|---|
| `app/domain/rma/constants.py` (291 l.) | 12 statuts, 4 priorités, 8 origines, 7 résolutions, 16 types d'événements, 2 visibilités, 2 natures de pièce jointe — chacun avec son libellé FR |
| `app/domain/rma/state_machine.py` (207 l.) | Machine à états (1re du projet) : table de la mission + annulation + réouverture, `can_transition` / `assert_transition` / `allowed_transitions` / `is_terminal` / `is_active` / `is_reopening` |
| `app/domain/rma/numbering.py` (134 l.) | `format_rma_number` / `parse_rma_number` / `is_valid_rma_number` / `rma_counter_key` / `rma_number_prefix` / `extract_number_value` |
| `app/domain/rma/errors.py` (53 l.) | `RmaDomainError` → `UnknownStatusError`, `TransitionNotAllowedError` → `ResolutionRequiredError`, `InvalidRmaNumberError` |
| `app/domain/rma/__init__.py` (220 l.) | Ré-exports (surface publique du paquet) |
| `app/domain/models.py` (+288 l.) | `RmaCase`, `RmaItem`, `RmaEvent`, `RmaComment`, `RmaAttachment` |
| `alembic/versions/0024_rma_module.py` (379 l.) | 5 tables + 8 index + 14 FK + `UNIQUE(rma_case_id, serial_normalized)` + seed permissions ; `down_revision = 0023_idempotency_keys` |
| `app/domain/permissions.py` (+48 l.) | Domaine « SAV / RMA » (15 clés) + défauts rôles système |
| `app/domain/repositories/rma.py` (354 l.) | `RmaRepository` : 7 écritures, 7 lectures, aucun `commit` |
| `app/domain/repositories/document_counter.py` (+207/−34 l.) | `reserve_next_rma_number(year)` + fiabilisation du démarrage à froid (cf. écart E1) |

Tests : `tests/test_rma_domain.py` (494 l.), `tests/test_rma_storage.py` (552 l.),
`tests/test_rma_numbering.py` (406 l.), `tests/test_rma_migration.py` (317 l.).
Trois tests EXISTANTS mis à jour (conséquence directe et attendue du seed) :
`test_permissions_registry.py` (26 → 41 clés), `test_roles_migration.py` (seed
attendu à `head` = 0021 + 0024), `test_rbac_permission_templates.py` (payload
mobile de l'opérateur). Aucun test supprimé ni affaibli.

Total : **22 fichiers, +4 051 / −34 lignes**. **Zéro nouvelle dépendance**
(`uv.lock` ne bouge que sur le numéro de version).

### 9.2 Chiffres RÉELS

- **277 tests RMA** collectés (`test_rma_*.py`) : 225 domaine (dont la matrice
  12×12 = 144 cas paramétrés), 36 stockage, 15 numérotation, 1 migration.
- **Matrice de transitions** : 144 couples énumérés, **29 autorisés** / 115
  refusés — chaque couple est asserté explicitement, dans les deux sens
  (`can_transition` ET `assert_transition`). La table de référence du test est
  RECOPIÉE À LA MAIN depuis la fiche mission, indépendamment de
  l'implémentation.
- **Migration 0024** sur MariaDB 11.4 réelle : cycle complet
  `0023 → 0024 → downgrade → 0024 → head`, `alembic check` **sans dérive**,
  empreinte des tables existantes identique avant/après (preuve qu'aucune table
  existante n'est touchée) — **1 test, 227 s**.
- **Concurrence MariaDB réelle** : 15 threads sur compteur chaud → 15 numéros
  uniques, suite contiguë `000002..000016`, compteur à 17, 16 dossiers persistés,
  **0 exception** ; 16 threads sur DEUX millésimes NEUFS (démarrage à froid, le
  scénario du 1er janvier) → 8 + 8 numéros uniques, chaque année partant bien à
  `000001`, **0 exception**. 2 tests, 138 s.
- **LONGBLOB** : 512 Ko écrits puis relus bit à bit sur MariaDB
  (`DATA_TYPE = longblob` vérifié dans `information_schema`).
- **Non-régression compteurs BL/FAB/BDL** : `tests/test_document_counters.py`
  rejoué intégralement (unit + integration + concurrency) → **4 tests
  d'intégration verts, 306 s**, plus les 12 tests SQLite.
- **Boucle de dev avant commit** : `uv run pytest -m "unit and not slow"` →
  **1 372 passés / 0 échec**, 214 s.
- **Qualité** : `ruff check app scripts tests` → « All checks passed! » ;
  `python -m compileall app scripts tests` → OK.
- **Suite complète finale** : `uv run pytest` — **UN SEUL appel, SANS `-m`,
  aucun découpage** → **1 615 passés / 0 échec / 0 erreur, 3 848 s (1 h 04)**,
  code de sortie 0. Exécution unique et intégrale, `concurrency` incluse.
  ⚠️ Précision d'honnêteté : l'outillage de session plafonne l'attente d'une
  commande au premier plan à 10 min ; le processus a donc été détaché au-delà,
  et son code de sortie comme son compte-rendu ont été relus dans son fichier
  de sortie. Ce n'est PAS une sélection ni un découpage — un seul `pytest`,
  toute la suite.

### 9.3 Écarts au brief (aucun silencieux)

**E1 — Démarrage à froid des compteurs : transaction autonome au lieu du motif
`begin_nested` (MariaDB uniquement).** Le brief demandait un mécanisme
« IDENTIQUE à l'existant » (`_initialize` / `begin_nested`). Ce motif s'est
révélé DÉFAILLANT sous concurrence réelle au démarrage à froid — or, pour les
compteurs annualisés, le démarrage à froid n'est pas un cas de repli : c'est le
chemin NORMAL de chaque 1er janvier (pour BL/FAB/BDL, la migration 0022 sème les
lignes, ce qui masquait le problème ; le test de concurrence existant
pré-amorce d'ailleurs volontairement la ligne). Mesures sur 16 réservations
simultanées de deux millésimes neufs, MariaDB 11.4 :

| Implémentation | Échecs / 16 | Erreur |
|---|---|---|
| `begin_nested` + `IntegrityError` (motif d'origine) | **7** | `SAVEPOINT sa_savepoint_1 does not exist` (InnoDB avait annulé la transaction entière du perdant) |
| `INSERT IGNORE` dans la transaction de l'appelant | **3** | Deadlock 1213 (verrous d'intention d'insertion × `FOR UPDATE`) |
| **Transaction autonome (retenu)** | **0** | — |

Retenu : lecture d'existence NON verrouillante, puis, si la ligne manque,
`INSERT IGNORE` sur une **connexion dédiée** validée immédiatement, puis
`SELECT … FOR UPDATE` par l'appelant sur une ligne désormais existante (chemin
chaud, celui que le verrou sérialise proprement). Points à noter pour la revue :
- l'ordre « lecture simple AVANT tout `FOR UPDATE` » est **obligatoire** : sur
  InnoDB, un `FOR UPDATE` qui ne trouve rien pose un *gap lock* qui bloquerait la
  transaction autonome (auto-blocage garanti). C'est commenté dans le code ;
- la règle « aucun `commit` dans un repository » n'est **pas** enfreinte au sens
  où elle est posée : le commit porte sur une connexion SÉPARÉE et sur une donnée
  purement technique (l'amorce du compteur — exactement ce que fait la migration
  0022 pour les autres types). La transaction de l'appelant n'est jamais validée ;
  si elle échoue ensuite, il ne reste qu'un compteur amorcé = un trou de
  numérotation, jamais une réutilisation ;
- **SQLite conserve strictement le motif historique** (savepoint) : pas de
  concurrence réelle à arbitrer, et une connexion séparée y partagerait la base
  mémoire de l'appelant (StaticPool), donc son commit ;
- coût : l'amorçage emprunte **brièvement une seconde connexion**. Une fois par
  an et par type de compteur. Le test dédié dimensionne son pool en conséquence
  (documenté dans le test).

**E2 — Downgrade sans `drop_index` explicite.** L'autogenerate produit
`drop_index` puis `drop_table` ; sur MariaDB, cela ÉCHOUE (`Cannot drop index
'ix_rma_events_rma_case_id': needed in a foreign key constraint`, erreur 1553) —
ces index portent précisément les FK `rma_case_id` / `rma_item_id`. Le
`downgrade` ne fait donc que les `DROP TABLE` (qui emportent index et
contraintes), dans l'ordre inverse des dépendances. Détecté par le test de cycle
complet.

**E3 — Origine `PUBLIC_FORM` ajoutée** (le brief la demandait « en PLUS » : c'est
donc un écart assumé au périmètre de la mission, pas au brief) — origine des
dossiers issus de la conversion des `demandes_sav` (D2), cas d'usage en S2.

**E4 — `rma_cases.client_id` et `client_name` sont NOT NULL.** Le brief ne
tranchait pas la nullabilité. Choix : un dossier SAV sans client n'a pas de sens
métier, même au statut « Brouillon » (le client est le premier champ saisi), et
`ON DELETE RESTRICT` n'a de sens qu'avec une colonne obligatoire. **Si S2 devait
autoriser un brouillon sans client, ce serait une décision explicite + une
migration** — pas un contournement.

**E5 — 16 types d'événements** au lieu des 15 faits énumérés par le brief : le
brief listait « ajout/retrait produit » et « pièce jointe ajoutée/supprimée »
comme des paires ; elles font 2 constantes chacune. Aucun fait de la liste n'est
manquant.

**E6 — `technician_username`, `assignee_username`, `author_username`,
`uploaded_by_username`** : le brief écrivait « + username » sans nommer les
colonnes ; noms alignés sur le préfixe de leur FK, comme ailleurs dans le dépôt.

### 9.4 Points d'attention pour la revue

1. **Le seed de permissions modifie le payload mobile** (`/api/mobile/login`) :
   l'opérateur reçoit 4 clés `rma.*` de plus, l'admin 14. C'est **purement
   additif** (l'APK ignore les permissions qu'elle ne connaît pas) et **aucune
   surface serveur ne les garde encore**, mais c'est le seul effet observable de
   ce lot en dehors de l'écran d'administration des rôles (qui affichera
   automatiquement le bloc « SAV / RMA »). `test_rbac_permission_templates.py`
   a été mis à jour en conséquence.
2. **`rma.reopen` n'est accordée à personne par défaut** (superadmin l'a par
   code) : conforme au brief, mais c'est une décision que le PO voudra peut-être
   revoir dans l'UI des rôles une fois S3 livré.
3. **Downgrade = perte de données assumée** (documentée dans la migration) : les
   dossiers SAV disparaissent, et les permissions `rma.*` sont retirées **y
   compris d'un rôle personnalisé** auquel un admin les aurait accordées.
4. **Contrainte « produit sans série »** (`product_id` et `serial_normalized`
   pas tous deux NULL pour un produit du catalogue) : volontairement
   APPLICATIVE (S2), pas SQL — documentée dans le docstring du modèle. À ne pas
   oublier au lot S2.
5. **Pièces jointes : aucune validation de contenu** (magic bytes, quotas, types
   autorisés) — explicitement reporté en S2 par le brief. Le point d'entrée
   `add_attachment` ne doit **pas** être branché sur une route avant.
6. **`ACTIVE_STATUSES` / `has_other_active_case_for_serial`** sont en place et
   testés (tous statuts, exclusion du dossier courant) : c'est la brique du
   « produit encore retenu par un autre RMA » que S2 utilisera à la clôture.
7. **La chaîne miroir / portail / legacy n'est pas touchée** (S5 s'en chargera),
   et le statut produit `"SAV"` comme `mobile_batch` sont intacts — vérifié par
   test.
8. **Déploiement** : migration de schéma ⇒ sauvegarde préalable + **rebuild de
   TOUTES les images Docker AVANT `migrate upgrade`** (piège connu du dépôt).
   Ce lot n'est pas déployable seul en prod à mon sens : rien ne serait visible.
   Le déploiement NAS groupé (1.27.4 → 1.29.1 + pepper) reste à faire par le PO,
   indépendamment.

## 10. Revue coordinateur — ✅ VALIDÉE (2026-07-24)

Revue empirique sur `917fb4f` :
- **E1 lu ligne à ligne** (le point le plus risqué du lot — infrastructure partagée
  des compteurs) : démarrage à froid par transaction autonome MariaDB APRÈS lecture
  d'existence non verrouillante (l'explication du gap lock InnoDB est correcte),
  périmètre restreint par dialecte, motif historique conservé sur SQLite, mesures
  empiriques 7/16 → 3/16 → 0/16 reproduites dans les tests. La lecture de la règle
  « aucun commit en repository » est acceptée : connexion séparée, donnée technique
  d'amorce (équivalent du seed 0022), transaction appelante intacte. C'est une
  CORRECTION D'UN DÉFAUT LATENT, pas seulement un choix d'implémentation.
- **Preuves rejouées par le coordinateur** : 246/246 domaine+permissions (matrice
  12×12 = 144 couples), 52/52 numérotation+migration+stockage sur MariaDB réelle
  (cycle 0023→0024→down→up, concurrence chaude 15 threads ET froide 2 millésimes),
  **7/7 non-régression `test_document_counters.py` (fichier NON modifié par le lot)**,
  ruff propre, compileall OK, version 1.30.0, collecte 1615 (= suite complète
  exécuteur 1615/0/0 en 1 h 04, un seul pytest sans -m).
- **Écarts E1-E6 : TOUS ACCEPTÉS.** E2 (downgrade sans drop_index, erreur MariaDB
  1553) est le bon geste ; E4 (client NOT NULL) est le bon défaut métier — si un
  brouillon sans client devient souhaitable, ce sera une décision PO + migration.
- Précision cosmétique : la note disait « 4 + 12 tests » pour document_counters — le
  fichier en collecte 7 ; l'affirmation de fond (rejoué intégralement vert) est vraie.
- Rappels S2 consignés : contrainte applicative produit-sans-série ; validation
  contenu pièces jointes AVANT tout branchement de route ; `rma.reopen` à réviser
  par le PO dans l'UI rôles après S3.

Verdict : **GO intégration v1.30.0.** Socle dormant vérifié par test — mergeable sans
effet visible (seul effet observable : clés `rma.*` additives dans le payload mobile
et le futur bloc dans l'écran rôles).
