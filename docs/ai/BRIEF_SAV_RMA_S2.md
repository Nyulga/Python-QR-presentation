# BRIEF — SAV/RMA lot S2 : cas d'usage + intégration statut produit (couche application)

> Émis le 2026-07-24 par la coordination backend (Fable 5). **Lot BACKEND, duo backend.**
> Worktree `D:\sav-s2`, branche `feat/sav-rma-s2`, base `124ba55` = main = **v1.33.0** = prod NAS.
> Cadrage de référence : `docs/ai/CADRAGE_SAV_RMA.md` (décisions PO D1-D8 FIGÉES).
> Socle posé par S1 (v1.30.0, PR #62) : voir §2. **Aucun secret / URL / IP dans le lot.**

## 0. But du lot

Rendre le socle RMA **vivant mais sans interface** : écrire la **couche application (cas
d'usage)** qui orchestre le domaine pur + les repositories dans des transactions, et brancher
l'**intégration du statut produit** (passage en `"SAV"` à la prise en charge, restauration à la
clôture). C'est le contrat interne que **S3 (web)** et **S6 (mobile)** consommeront ensuite.

**Décision de périmètre (coordinateur) — LIRE ATTENTIVEMENT :**
- **AUCUNE route HTTP, AUCUN template, AUCune permission vérifiée dans ce lot.** Le cadrage §4
  place les routes web gardées par permission en **S3** (« création, actions gardées par
  permission ») et le contrat mobile en **S6**. « API interne » de S2 = l'**API applicative
  interne** = les fonctions de cas d'usage (leur signature = le contrat). Les guards
  `require_web_user`/`require_api_user` seront posés par S3/S6 **autour** de ces fonctions.
- Le lot se vérifie donc **entièrement par pytest** (session DB), sans navigateur. C'est voulu.
- **AUCUNE migration Alembic** : le schéma (5 tables) est déjà en prod (0024). Si tu crois en
  avoir besoin → STOP, remonte au coordinateur avant d'écrire quoi que ce soit.

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** C'est le lot le plus dense en logique du projet : orchestration
de la machine à états, **intégration du statut produit avec restauration conditionnelle**
(l'endroit piégeux, cf. §5), validation de pièces jointes, conversion `demandes_sav`. La
correctness prime. Escalade au coordinateur tout point du cadrage qui te paraît ambigu.

## 2. Ce que S1 a DÉJÀ livré (dormant) — à réutiliser, NE PAS refaire

Domaine pur `app/domain/rma/` (import via `from app.domain.rma import ...`) :
- **`state_machine.py`** : `assert_transition(current, target, *, has_resolution=True)` (lève
  `UnknownStatusError` / `ResolutionRequiredError` / `TransitionNotAllowedError`),
  `can_transition(...)`, `allowed_transitions(current)`, `is_terminal/is_active(status)`,
  `is_reopening(current, target)` (True ssi CLOSED→UNDER_DIAGNOSIS), `REOPEN_TARGET_STATUS`,
  `ALLOWED_TRANSITIONS`. **Table des transitions déjà fixée** (CANCELLED depuis tout non-terminal ;
  CLOSED exige résolution ; reopen = CLOSED→UNDER_DIAGNOSIS). N'y touche pas.
- **`constants.py`** : 12 `STATUS_*` (valeurs techniques ANGLAISES), `STATUSES`, `TERMINAL_STATUSES`
  `{CLOSED,CANCELLED}`, `ACTIVE_STATUSES`, 4 `PRIORITY_*`/`PRIORITIES`/`DEFAULT_PRIORITY`, 8
  `ORIGIN_*`/`ORIGINS`/`DEFAULT_ORIGIN` (dont `ORIGIN_PUBLIC_FORM` pour la conversion), 7
  `RESOLUTION_*`/`RESOLUTIONS`, `VISIBILITY_INTERNAL`/`VISIBILITY_CUSTOMER`/`VISIBILITIES`,
  `ATTACHMENT_KIND_PHOTO`/`ATTACHMENT_KIND_DOCUMENT`/`ATTACHMENT_KINDS`, 16 `EVENT_*`/`EVENT_TYPES`,
  et les fonctions `*_label()`.
- **`numbering.py`** + `DocumentCounterRepository.reserve_next_rma_number(year)`
  (`document_counter.py:113`) : réservation concurrente-safe, reset annuel. **On passe TOUJOURS
  l'année en paramètre** (jamais `date.today()` dans le domaine ; l'appelant applicatif décide
  l'année — cf. E1 de S1).
- **`errors.py`** : `RmaDomainError` (base), `UnknownStatusError`, `TransitionNotAllowedError`,
  `ResolutionRequiredError`, `InvalidRmaNumberError`.

Modèles `app/domain/models.py:1014-1275` : `RmaCase`, `RmaItem` (dont `previous_product_status`
`:1154`, unique `(rma_case_id, serial_normalized)`), `RmaEvent` (append-only), `RmaComment`
(`visibility`, `deleted_at`), `RmaAttachment` (LONGBLOB, `deleted_at`).

Repository `app/domain/repositories/rma.py` — `RmaRepository(db)`, **fonctionnel, jamais de
`commit` (flush seul)** :
- écritures : `create_case(*, year, client_id, client_name, status=DRAFT, priority, origin,
  contact, description, opened_at, demande_sav_id, created_by_user_id, created_by_username)`
  (réserve numéro + `public_token`), `add_item(case, *, product_id, serial_normalized, bundle_id,
  declared_fault, previous_product_status)`, `add_event(case, *, event_type, rma_item_id, user_id,
  username, role, description, old_values, new_values, event_metadata)` (**seule écriture du
  journal**, JSON déjà sérialisé), `add_comment(...)`, `soft_delete_comment(...)`,
  `add_attachment(case, *, content, kind, visibility, rma_item_id, content_type, filename,
  uploaded_by_user_id, uploaded_by_username)` (**AUCUNE validation — à faire en S2**),
  `soft_delete_attachment(...)`.
- lectures : `find_by_id`, `find_by_number`, `find_by_public_token`, `items_of`, `events_of`,
  `comments_of(case_id, *, include_deleted=False)` (ne filtre PAS visibility), `attachments_of`.
- **`has_other_active_case_for_serial(serial_normalized, *, exclude_case_id=None) -> bool`**
  (`rma.py:332`) : True s'il existe un AUTRE dossier de statut ∈ `ACTIVE_STATUSES` portant cette
  série. C'est LA brique de la restauration du statut produit (§5).

Permissions `rma.*` déjà déclarées + seedées (S1) — **rien à ajouter côté permissions.**

## 3. Livrables — cas d'usage (`app/application/rma/`)

Patron du projet (cf. `app/application/logistique/expedier_produits.py`,
`.../photos_bon_livraison.py`, `.../mobile_batch/__init__.py`) : **module = fonctions libres**
`def verbe(db: Session, user: User, ...) -> resultat`, la fonction **porte la transaction** (utilise
`with transaction(db):` de `app/core/uow.py` — atomicité indispensable pour les cas multi-écritures),
appelle les repositories, journalise, **ne vérifie PAS les permissions** (S3/S6 le font en amont).

Écris les cas d'usage suivants (regroupe-les en sous-modules cohérents, ex. `cases.py`, `items.py`,
`comments.py`, `attachments.py`, `conversion.py` — à ta main) :

1. **Création / édition dossier** : `create_case(...)` (client OBLIGATOIRE ; origine interne par
   défaut ; statut initial `DRAFT` ou `OPEN` — tranche et documente), `update_case(...)` (champs
   éditables : priorité, description, contact ; refuse d'éditer un dossier terminal), `assign_case(...)`.
   Chaque action émet l'événement adéquat (`EVENT_CASE_CREATED`, `EVENT_CASE_UPDATED`,
   `EVENT_PRIORITY_CHANGED`, `EVENT_ASSIGNED`).
2. **Items** : `add_item(...)` / `remove_item(...)`. Voir §4 (contrainte produit-sans-série,
   doublon) et §5 (statut produit). Émet `EVENT_ITEM_ADDED` / `EVENT_ITEM_REMOVED`.
3. **Réception** (D8 : statut au dossier, détails par item) : `receive_item(...)` (dates, état
   esthétique `cosmetic_state`, accessoires `accessories`). Émet `EVENT_ITEM_RECEIVED`.
4. **Diagnostic / réparation** : `diagnose_item(...)` (`diagnosis`, `action_taken`, `result`,
   `technician_*`). Émet `EVENT_ITEM_DIAGNOSED`.
5. **Transitions** : `transition_status(db, user, case, target)` — appelle
   `assert_transition(case.status, target, has_resolution=bool(case.resolution))`, applique le
   statut, pose les horodatages (`opened_at` au passage OPEN, `received_at` au RECEIVED, `closed_at`
   au CLOSED), émet `EVENT_STATUS_CHANGED`. **Clôture** (`close_case`) : résolution OBLIGATOIRE
   (paramètre), pose `resolution` + `closed_at`, déclenche la restauration produit (§5), émet
   `EVENT_CASE_CLOSED`. **Annulation** (`cancel_case`) : depuis tout non-terminal, restauration
   produit (§5), émet `EVENT_CASE_CANCELLED`. **Réouverture** (`reopen_case`) : CLOSED→UNDER_DIAGNOSIS
   via `is_reopening`, **efface `resolution` et `closed_at`**, repasse les produits en SAV (§5), émet
   `EVENT_CASE_REOPENED`.
6. **Commentaires** : `add_comment(...)` (visibilité `internal`/`customer`), `delete_comment(...)`
   (suppression LOGIQUE via `soft_delete_comment`). Émet `EVENT_COMMENT_ADDED`.
7. **Pièces jointes** : `add_attachment(...)` (VALIDATION §6 AVANT persistance),
   `delete_attachment(...)` (logique). Émet `EVENT_ATTACHMENT_ADDED` / `EVENT_ATTACHMENT_REMOVED`.
8. **Conversion `demandes_sav` → dossier** (D2) : `convert_demande_to_case(...)` — crée un dossier
   d'origine `ORIGIN_PUBLIC_FORM`, renseigne `demande_sav_id`, recopie les infos utiles de la
   demande, et **marque la demande `en_cours`**. Émet `EVENT_CASE_CREATED` (metadata : origine
   demande). Nécessite d'étendre `SavRepository` (§7).

**Validation du vocabulaire (IMPORTANT)** : le repository ne valide PAS les valeurs
(statut/priorité/origine/résolution/visibilité/nature PJ). **Chaque cas d'usage doit rejeter une
valeur hors vocabulaire AVANT persistance** (appartenance aux tuples de `constants.py`), avec une
erreur claire. Ajoute au besoin une exception dédiée dans `app/domain/rma/errors.py` (ex.
`InvalidRmaValueError(RmaDomainError)`) — extension additive, pas de refonte.

**Signalement d'erreur** : suis la convention projet — les cas d'usage **lèvent des erreurs
domaine** (`RmaDomainError` & sous-classes) ou renvoient un résultat ; ils ne lèvent PAS de
`HTTPException` (c'est le rôle des routes S3/S6). Journalisation des événements RMA via
`RmaRepository.add_event` ; journalisation des changements de statut **produit** via
`ProductLogger(db).log(...)` (cf. §5), comme le fait déjà `return_sav`.

## 4. Contrainte « produit sans série » + doublon (rappels S1)

- **Produit sans série** (rappel consigné en revue S1) : `product_id` et `serial_normalized` sont
  tous deux NULLABLE au schéma, mais un item doit porter **au moins un identifiant** — refuse
  l'ajout d'un item sans `product_id` ET sans `serial_normalized`. Contrainte **applicative** (pas
  SQL), à poser dans `add_item`.
- **Doublon de série dans un dossier** : la contrainte UNIQUE `(rma_case_id, serial_normalized)`
  lève une `IntegrityError` au flush. **Pré-vérifie** (les items du dossier via `items_of` ou une
  requête d'existence) et lève une erreur métier propre **avant** le flush, plutôt que de laisser
  remonter l'`IntegrityError` brute.

## 5. Intégration du statut produit — LE POINT CRITIQUE

Décision PO D4 : le produit passe au statut **`"SAV"`** (`SAV_STATUS`, `constants.py:22`) quand il
est pris en charge, et **retrouve son statut antérieur** à la clôture. Point d'écriture central :
**`ProductWriteMixin.update_status(serial, status, user)`** (`product_write.py:217`) — passe
TOUJOURS par lui (ne réécris pas `product.statut` en direct), et journalise via `ProductLogger`
(patron `return_sav`, `mobile_batch/__init__.py:215-224`). **N'introduis AUCUNE machine à états
globale produit** (hors périmètre, risque cadrage §6.2).

Règles :
- **À l'ajout d'un item** portant un produit résolu (`product_id`/série connue) : capture le statut
  courant dans `rma_items.previous_product_status`, puis passe le produit en `SAV`.
- **⚠️ Cas piégeux — même série sur PLUSIEURS dossiers actifs** : si, à l'ajout, le produit est
  **déjà en `SAV`** (retenu par un autre dossier actif), ne stocke PAS `"SAV"` comme
  `previous_product_status` (sinon la restauration remettra le produit en « SAV » à tort). Récupère
  le **vrai** statut antérieur depuis l'item de l'autre dossier actif (propage-le). La restauration
  ne doit JAMAIS produire `previous_product_status == "SAV"`.
- **À la clôture / annulation** : pour chaque item à produit résolu, si
  `has_other_active_case_for_serial(serial, exclude_case_id=case.id)` est **False** → restaure
  `previous_product_status` ; sinon → **laisse en `SAV`** (le produit reste retenu ailleurs).
- **À la réouverture** : repasse les produits concernés en `SAV` (le dossier redevient actif).
- **Au retrait d'un item** (`remove_item`) : même logique de restauration conditionnelle que la
  clôture, pour ce seul item.

Toute écriture de statut produit est **journalisée** (`ProductLogger`, ancien→nouveau, motif
`rma_open`/`rma_close`/etc.) ET reflétée dans le journal du dossier (`add_event`). Le tout dans la
**même transaction** que l'action RMA (atomicité : un `close_case` = muter le dossier + restaurer N
produits + événements, tout ou rien).

## 6. Validation des pièces jointes (rappel S1 : AVANT toute persistance)

`RmaRepository.add_attachment` stocke le binaire **sans contrôle**. Le cas d'usage `add_attachment`
doit **valider avant** d'appeler le repo :
- **Photos** : `sniff_image_type(content)` (`app/core/file_signatures.py`, magic bytes JPEG/PNG/
  GIF/WEBP/HEIC) — refuse si `None` ; déduis le `content_type` réel.
- **Documents** : check `%PDF-` (patron `quality_rules.py:396` — `content[:5].startswith(b"%PDF-")`).
- **Taille** : plafond par settings (§8) ; **quota par dossier** : nombre max de PJ par dossier
  (settings), refus au-delà (patron `DeliveryNoteRepository.add_photo`, `delivery_note.py:140-178`).
- Renseigne `size_bytes = len(content)`, `filename` nettoyé, `kind` cohérent avec le type réel.
Refuse proprement (erreur métier) : contenu vide, type non autorisé, dépassement taille/quota.

## 7. Extensions de repository nécessaires

- **`SavRepository`** (`app/domain/repositories/sav.py`, aujourd'hui `create` seul) : ajoute
  `get(demande_id) -> SavRequest | None` et `set_status(demande_id, statut)` (pour la conversion —
  passage `nouvelle`→`en_cours`). **PAS de `list`** (la liste interne des demandes = S3).
- **`RmaRepository`** : si tu as besoin de muter des champs de dossier/item, tu peux **modifier les
  attributs des entités chargées** dans la transaction du cas d'usage (idiome SQLAlchemy, le
  `transaction(db)` flush+commit) — ou ajouter de fines méthodes d'update si c'est plus lisible.
  N'ajoute PAS de méthode qui committe. Ajoute au besoin une requête d'existence de doublon série
  intra-dossier (§4) si `items_of` ne te suffit pas.

## 8. Settings (`app/core/config.py`)

Ajoute des settings `APSYS_`-préfixés (patron `Settings(BaseSettings)`, cf. `legacy_upload_max_bytes`
`config.py:149`), avec défauts sûrs :
- `rma_attachment_max_bytes: int` (défaut proposé `8 * 1024 * 1024` pour les photos ; si tu veux un
  plafond distinct pour les PDF, ajoute `rma_document_max_bytes`, défaut `20 * 1024 * 1024` —
  aligne-toi sur `MAX_PROCEDURE_PDF_BYTES`).
- `rma_max_attachments_per_case: int` (défaut proposé `30`, patron `MAX_PHOTOS_PER_NOTE`).
Documente chaque défaut. Surchargeables via `.env` (`APSYS_RMA_ATTACHMENT_MAX_BYTES`, etc.).

## 9. Tests (obligatoires, dans ce lot)

Couvre au minimum (session DB ; MariaDB testcontainer pour l'intégration, SQLite pour l'unitaire
selon les patrons existants) :
- **Cycle de vie complet** : create → add items → OPEN → receive → diagnose → transitions →
  close(résolution) ; vérifie horodatages, événements émis, statut produit SAV puis **restauré**.
- **Résolution obligatoire** : close sans résolution → `ResolutionRequiredError`.
- **Réouverture** : CLOSED→UNDER_DIAGNOSIS, `resolution`/`closed_at` effacés, produits re-`SAV`.
- **Annulation** depuis un statut intermédiaire → produits restaurés.
- **Statut produit — cas piégeux §5** : même série sur 2 dossiers actifs ; clôture du 1er → produit
  **reste SAV** (retenu par le 2e) ; clôture du 2e → produit restauré à son **vrai** statut d'origine
  (JAMAIS « SAV »). C'est le test qui fait foi sur §5.
- **Contrainte produit-sans-série** : item sans product_id ni série → refus.
- **Doublon série** intra-dossier → erreur métier propre (pas d'`IntegrityError` brute).
- **Vocabulaire** : statut/priorité/origine/résolution/visibilité/kind hors liste → refus.
- **Pièces jointes** : refus contenu non-image et non-PDF (octets bidons), refus hors-taille, refus
  au-delà du quota ; acceptation d'une image et d'un PDF valides ; suppression logique conserve le
  binaire.
- **Commentaires** : visibilité, suppression logique.
- **Conversion `demandes_sav`** : dossier d'origine `PUBLIC_FORM`, `demande_sav_id` renseigné,
  demande passée `en_cours`.
- **Transactionnalité** : une erreur en cours de `close_case` (ex. produit introuvable) laisse le
  dossier ET les produits inchangés (rollback).
- **Non-régression** : garde-fou `tests/test_architecture_garde_fous.py` (aucun `commit`/`rollback`
  hors couche autorisée) **reste vert** — tes cas d'usage committent, pas de route ici.

**Grille de travail tests (règle des briefs)** : ciblés pendant le dev → `uv run pytest -m "unit and
not slow"` avant chaque commit → **suite complète finale = UN SEUL `uv run pytest` sans `-m`, EN
AVANT-PLAN, chiffre complet dans la note**. Tout découpage = écart déclaré ET doit couvrir
`-m concurrency`.

## 10. Versioning

Bump mineur (nouvelle surface applicative) : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`
+ `uv.lock` (version du package éditable — **ne l'oublie pas**, cf. incident C4bis). **Numéro visé :
`1.34.0`** ; confirme que c'est bien le prochain mineur libre à l'intégration (aucun lot backend
concurrent en vol à ce jour) et signale-le dans la note.

## 11. Interdits / garde-fous

- **Pas de route, pas de template, pas de permission vérifiée** (S3/S6). Pas de migration, pas de
  DDL au boot. Pas de machine à états produit globale.
- Aucun `commit`/`rollback` hors couche application ; les cas d'usage portent la transaction.
- Ne modifie PAS le domaine `app/domain/rma/` (state_machine/constants/numbering) sauf ajout
  additif dans `errors.py`. Ne touche pas `mirror_sync`/`public_main`/`alembic/`.
- Écriture du statut produit UNIQUEMENT via `ProductWriteMixin.update_status` + `ProductLogger`.
- Pas de `git add -A` ; indexe seulement les fichiers du lot. Branche parallèle, jamais `main`.
  Aucun push sans revue indépendante + GO PO.
- Hygiène Docker : jamais de `docker stop`/`rm` par filtre global (Ryuk nettoie les testcontainers ;
  ne touche que tes conteneurs par id exact).
- Aucun secret dans le dépôt ni la conversation ; IP NAS réelle interdite dans les fichiers trackés.

## 12. Livraison attendue

Fichiers touchés + diff exact ; `pytest` complet vert (chiffre dans la note, un seul run sans `-m`) ;
ruff vert ; version 1.34.0 (4 fichiers) ; settings documentés ; note de livraison §13 remplie
(cas d'usage livrés, décisions de conception — dont statut initial DRAFT vs OPEN et gestion du cas
piégeux §5 —, extensions repo, écarts TOUS déclarés). Puis arrêt sur « Revue S2 ».

## 13. Suite (hors ce lot)

Après intégration S2 : **S3** (web interne : liste paginée+filtres, création, détail à sections,
routes gardées par permission — c'est lui qui branche `require_web_user` autour des cas d'usage S2),
puis S4 (étiquette + token révocable), S5 (consultation client publique), S6 (contrat mobile),
S7 (recette + doc). Rappel : `rma.reopen` (détenue par superadmin seul) sera à revoir avec le PO
dans l'UI rôles **après S3**.

## 14. Note de livraison (remplie par l'exécuteur)

**Lot S2 livré — cas d'usage SAV/RMA + intégration statut produit (couche application).**
Base `d05b656` (= main `124ba55` v1.33.0 + ce brief). Branche `feat/sav-rma-s2`.

### Suite complète (avant-plan, UN SEUL run sans `-m`)
`uv run --extra dev pytest` → **1641 passed, 0 failed, 0 error, 1 warning** en
**1:11:12** (4272 s). Docker présent → integration (MariaDB testcontainers) ET
concurrency INCLUS dans ce run unique (aucun découpage, aucun `-m`). Le warning
est bénin et préexistant (`PytestAssertRewriteWarning: conftest_mariadb` déjà
importé). Boucle de dev pendant l'écriture : `pytest -m "unit and not slow"`
verte à chaque commit. `ruff check` vert, `bandit -c pyproject.toml` vert sur le
code du lot, `uv lock --check` vert.

### Cas d'usage livrés (`app/application/rma/`)
- `cases.py` : `create_case` (+ `create_case_core` sans transaction),
  `update_case`, `assign_case`, `transition_status`, `close_case`, `cancel_case`,
  `reopen_case`.
- `items.py` : `add_item` (+ `add_item_core`), `remove_item`, `receive_item`,
  `diagnose_item`.
- `comments.py` : `add_comment`, `delete_comment` (suppression logique).
- `attachments.py` : `add_attachment` (validation §6 AVANT persistance),
  `delete_attachment` (logique).
- `conversion.py` : `convert_demande_to_case` (D2).
- `product_status.py` : intégration statut produit (le point critique §5).
- `_shared.py` : briques internes (JSON journal, garde éditable, `record_event`,
  `default_year`, sentinelle `_UNSET`).
Chaque cas d'usage porte sa transaction (`with transaction(db)`), journalise
l'événement adéquat via `RmaRepository.add_event`, et **ne vérifie aucune
permission** (S3/S6 posent les guards autour). Aucune route, aucun template,
aucune migration.

### Décisions de conception
- **Statut initial : `DRAFT` par défaut** (point d'entrée naturel de la machine à
  états `DRAFT → OPEN` ; laisse assembler le dossier avant ouverture). `OPEN`
  accepté explicitement (intake déjà qualifié, dont la conversion `/sav`). Aucun
  autre statut initial permis (on n'entre jamais au milieu du cycle).
- **Cas piégeux §5 (même série sur N dossiers actifs)** : à l'ajout, si le produit
  est déjà en `SAV`, on NE mémorise PAS `"SAV"` comme `previous_product_status` ;
  on propage le vrai antérieur depuis un autre dossier actif via la nouvelle
  requête `previous_statuses_for_serial_in_active_cases` (filtrage du `SAV`
  côté application, le repo ne connaît pas ce statut). Introuvable (produit mis en
  `SAV` hors RMA, ex. retour SAV mobile) → `None`. **La restauration ne produit
  JAMAIS `previous == "SAV"`** (garde-fou explicite `if not previous or previous
  == SAV_STATUS: return`). À la clôture/annulation/retrait : restauration
  conditionnée à `has_other_active_case_for_serial(..., exclude_case_id=case.id)`
  (encore retenu ailleurs → reste `SAV`). Réouverture → re-`SAV`,
  `previous_product_status` conservé. Toute écriture via
  `ProductWriteMixin.update_status` + `ProductLogger` (motifs `rma_open`/`_close`/
  `_cancel`/`_reopen`/`_remove`). **Test qui fait foi** :
  `test_cas_piegeux_meme_serie_deux_dossiers_actifs` (+ 
  `test_previous_status_jamais_sav_meme_si_produit_deja_sav_hors_rma`).
- **Conversion ATOMIQUE** : `create_case_core` + `add_item_core` (variantes sans
  transaction) composés dans UNE seule `transaction(db)` avec le passage
  `nouvelle → en_cours` de la demande. Pas de dossier orphelin ni de demande à
  moitié convertie en cas d'échec.
- **`transition_status`** ne gère que les transitions nominales ; clôture,
  annulation et réouverture ont leurs cas d'usage dédiés (résolution obligatoire,
  restauration produit, effacement résolution). Garde défensif : appeler
  `transition_status` avec `CLOSED`/`CANCELLED`/réouverture lève une erreur
  domaine (aiguille vers la bonne fonction).
- **Commentaires/pièces jointes autorisés sur dossier terminal** (documenter un
  dossier clos est légitime) ; édition/produits/réception/diagnostic refusés sur
  terminal (`CaseNotEditableError`). `delete_comment` n'émet pas d'événement (le
  vocabulaire figé n'a pas de « commentaire supprimé » et le journal est
  append-only ; la trace est `rma_comments.deleted_at`).
- **Vocabulaire** rejeté AVANT persistance dans chaque cas d'usage
  (`InvalidRmaValueError`) : statut initial, priorité, origine, résolution,
  visibilité, nature de PJ. Client obligatoire à la création.

### Extensions de repository (aucun `commit` ajouté)
- `SavRepository` : `get`, `set_status` (conversion). Pas de `list` (= S3).
- `RmaRepository` : `serial_exists_in_case` (pré-check doublon série propre),
  `previous_statuses_for_serial_in_active_cases` (cas piégeux §5),
  `remove_item` (suppression physique d'un item — pas de `deleted_at` au schéma),
  `count_attachments` (quota sans charger les binaires). Import de `func` ajouté.

### Domaine (ajout ADDITIF autorisé, `errors.py` seulement)
`InvalidRmaValueError`, `CaseNotEditableError`, `ItemIdentifierRequiredError`,
`DuplicateItemSerialError`, `AttachmentValidationError`, `DemandeNotFoundError`.
Pures (stdlib), garde-fou AST `test_rma_domain.py` toujours vert. `__init__.py`
du paquet NON touché (imports directs `from app.domain.rma.errors import ...`).

### Settings (`config.py`, `APSYS_`-préfixés, documentés)
`rma_attachment_max_bytes` (8 Mo, photos), `rma_document_max_bytes` (20 Mo, PDF),
`rma_max_attachments_per_case` (30). Surchargeables via `.env`.

### Versioning — **1.34.0** (prochain mineur libre confirmé)
`pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` (package éditable
1.33.0 → 1.34.0). Aucun autre lot backend en vol → 1.34.0 libre (le lot C4bis
avait figé 1.32.0, mirror-statut 1.33.0).

### Écarts déclarés (TOUS)
1. **Test S1 modifié** : `test_le_socle_est_dormant_aucune_route_ne_le_reference`
   → renommé `test_le_socle_reste_sans_route_ni_template` et RESTREINT à
   `web`/`api`/`templates`. Motif : S1 vérifiait que le socle était DORMANT
   (aucune couche ne le référençait) ; **S2 active LÉGITIMEMENT la couche
   `application`** (c'est l'objet du lot). Le test continue d'interdire toute
   référence RMA dans les routes/templates jusqu'à S3/S6. Seul écart de test hors
   ajout pur.
2. **`create_case_core` / `add_item_core`** : variantes sans transaction extraites
   pour rendre la conversion atomique (voir « Conversion ATOMIQUE »). Surface
   applicative additive, non exposée par le `__init__` public du paquet.
3. Aucun test découpé, aucun `-m` sur le run final, `concurrency` couvert (inclus
   dans le run unique).

### Revue S2 — ✅ VALIDÉE par la coordination (2026-07-24)

Revue empirique sur `ed313a7` (branche `feat/sav-rma-s2`, base v1.33.0) :
- **Périmètre CONFORME** : couche application seule (`app/application/rma/`), zéro
  route/template/permission, zéro migration (confirmé au diffstat).
- **§5 (statut produit) lu ligne à ligne** — le point critique : `capture_previous_status`
  propage le vrai antérieur depuis un autre dossier actif et ne mémorise JAMAIS `SAV`
  (double garde) ; `restore_or_hold_product` exclut le dossier courant par id, laisse en
  `SAV` si retenu ailleurs, ne restaure jamais `SAV`. Le test
  `test_cas_piegeux_meme_serie_deux_dossiers_actifs` valide le scénario complet (clôture
  A → reste SAV ; clôture B → restauré au vrai statut). Toute écriture via
  `ProductWriteMixin.update_status` + `ProductLogger`, aucune machine à états produit
  globale.
- **Atomicité** : chaque cas d'usage porte `transaction(db)` ; conversion `demandes_sav`
  = create+add+set_status en un seul tout-ou-rien (`create_case_core`/`add_item_core`).
- **Pièces jointes** : validation (vocabulaire, magic bytes, `%PDF-`, taille par settings,
  quota) AVANT persistance. Repos : flush seul, aucun `commit` ; quota exclut les supprimées.
- **Écart n°1 ACCEPTÉ** : le test S1 « socle dormant » est légitimement restreint à
  `web`/`api`/`templates` (S2 active la couche `application` à dessein) ; l'invariant
  « aucune route/template ne référence RMA avant S3/S6 » est conservé.
- **Preuves rejouées par le coordinateur** : RMA application + storage + garde-fou
  architecture = **63/63** (4 min 12, testcontainers MariaDB) ; ruff propre. Suite complète
  exécuteur = **1641/0/0** (1:11:12, un seul `uv run pytest` sans `-m`, concurrency incluse).

**Décision de version** : 1.34.0 visé — ⚠️ le lot `fiche-plaque-unique` vise AUSSI 1.34.0 ;
le coordinateur tranchera l'ordre au merge (le premier intégré prend 1.34.0, l'autre 1.35.0),
patron C4bis/mirror-statut.

Verdict : **GO intégration** (numéro définitif fixé au merge selon l'ordre).
