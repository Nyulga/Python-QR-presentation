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

_(commit(s), fichiers, chiffres RÉELS, liste des écarts, points d'attention revue —
puis annonce « Livraison S1 prête pour revue »)_
