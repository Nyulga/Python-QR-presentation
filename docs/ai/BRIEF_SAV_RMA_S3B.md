# BRIEF — SAV/RMA lot S3b : web interne (suite) — réception, diagnostic, commentaires, pièces jointes, conversion

> Émis le 2026-07-24 par la coordination backend (Fable 5). **Lot BACKEND, duo backend.**
> Worktree `D:\sav-s3b`, branche `feat/sav-rma-s3b`, base `4c5a3a4` = main = **v1.36.0** = PROD NAS.
> Cadrage : `docs/ai/CADRAGE_SAV_RMA.md`. Lot précédent : `docs/ai/BRIEF_SAV_RMA_S3A.md`.
> **Aucun secret / URL / IP. Aucune migration Alembic.**

## 0. But du lot

S3a a livré le **noyau web** du SAV (liste, création, détail, items, cycle de vie) — en prod
depuis v1.36.0. **S3b complète la surface interne** en exposant les cas d'usage S2 restants :
réception et diagnostic **par produit**, commentaires (interne/client), pièces jointes
(**upload + download web**), et la **liste des demandes publiques `/sav` + leur conversion en
dossier** (décision PO D2).

Après S3b, le module SAV interne est **fonctionnellement complet** (restent S4 étiquette,
S5 consultation client publique, S6 contrat mobile, S7 recette+doc).

**Périmètre : ZÉRO nouvelle logique métier.** Tous les cas d'usage existent déjà en S2 (en prod).
S3b **branche les guards** (`verify_csrf` + `require_web_user`) autour d'eux, exactement comme S3a.
**AUCUNE migration** (schéma 0024 déjà en prod). Si tu crois en avoir besoin → STOP, remonte au
coordinateur avant d'écrire.

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** Le lot manipule des **binaires** (upload/download de pièces
jointes) : c'est une surface de sécurité (validation, permission au download, pas de fuite de
binaire dans les listes). Plus la conversion demande→dossier qui touche deux tables. Rigueur
prime. Escalade au coordinateur si un point paraît ambigu.

## 2. Cas d'usage S2 à exposer (déjà en prod — NE PAS réécrire)

`app/application/rma/` :
- `items.py` : `receive_item(db, user, case, item, *, received_at=None, cosmetic_state=None,
  accessories=None)` ; `diagnose_item(db, user, case, item, *, diagnosis=None, action_taken=None,
  result=None, technician=None)`.
- `comments.py` : `add_comment(db, user, case, *, content, visibility=DEFAULT_VISIBILITY)` ;
  `delete_comment(db, user, case, comment)` (suppression LOGIQUE).
- `attachments.py` : `add_attachment(db, user, case, *, content: bytes, kind, filename=None,
  visibility=DEFAULT_VISIBILITY, rma_item_id=None)` — **valide déjà** (vocabulaire, vide, magic
  bytes image, `%PDF-`, taille par settings, quota par dossier) et lève
  `AttachmentValidationError` / `InvalidRmaValueError` ; `delete_attachment(db, user, case,
  attachment)` (logique).
- `conversion.py` : `convert_demande_to_case(db, user, demande_id, *, client_id, client_name,
  year=None, priority=DEFAULT_PRIORITY)` → `RmaCase` (origine `PUBLIC_FORM`, renseigne
  `demande_sav_id`, passe la demande en `en_cours`, ATOMIQUE). Lève `DemandeNotFoundError`.

Erreurs à attraper → flash : `RmaDomainError` et sous-classes (`app/domain/rma/errors.py`), dont
`AttachmentValidationError`, `CaseNotEditableError`, `DemandeNotFoundError`. `str(exc)` est lisible.

Les cas d'usage **portent leur transaction et committent** : **aucun `commit`/`rollback` en route**
(garde-fou `tests/test_architecture_garde_fous.py`, allowlist ∅ — doit rester vert).

## 3. Extensions de repository (3 manques identifiés)

Dans `app/domain/repositories/rma.py` (lecture seule, **aucun `commit`**) :
1. **Getter unitaire de pièce jointe** (ABSENT aujourd'hui) — équivalent de
   `DeliveryNoteRepository.get_photo` (`delivery_note.py:208-213`) : renvoie le binaire + le
   `content_type` (+ le `filename` si utile pour l'en-tête), ou `None`. **Doit exclure les PJ
   supprimées logiquement** (`deleted_at` non nul) — une PJ supprimée ne se télécharge plus.
   Doit permettre de vérifier l'appartenance au dossier (voir §4, sécurité IDOR).
2. **Liste d'aperçu des pièces jointes SANS binaire** : `attachments_of` (`rma.py:437`) charge
   `content` (LONGBLOB) — inacceptable pour afficher la liste d'un dossier. Ajoute une projection
   (id, filename, content_type, size_bytes, kind, visibility, uploadeur, date) **sans le binaire**,
   et utilise-la dans le détail. (`attachments_of` reste pour les usages qui ont besoin du contenu.)
3. **Getter unitaire de commentaire** (pour la suppression logique) — absent aussi.

Dans `app/domain/repositories/sav.py` (`SavRepository`, aujourd'hui `create`/`get`/`set_status`) :
4. **`list`/`count`** des demandes `demandes_sav`, filtrables au minimum par `statut`, paginées
   (patron `error_log.py` `_filtered`/`count`/`list_recent`, comme S3a l'a fait pour les dossiers).

## 4. Routes web (compléter `app/web/routes/rma.py`)

Réutilise les helpers S3a : `_load_for_action(request, db, permission)` (fait `form` →
`verify_csrf` → `require_web_user` → chargement du dossier) et `_detail_path(case_id)`.
Patron POST identique à S3a : cas d'usage dans `try/except RmaDomainError` → `redirect_to(...,
msg=str(exc))` (PRG 303) ; **jamais de 500 sur une erreur métier**.

| Méthode + chemin | Permission | Cas d'usage |
|---|---|---|
| `POST /sav/dossiers/{case_id}/items/{item_id}/receive` | `rma.receive` | `receive_item` |
| `POST /sav/dossiers/{case_id}/items/{item_id}/diagnose` | `rma.diagnose` | `diagnose_item` |
| `POST /sav/dossiers/{case_id}/comments` | `rma.add_comments` | `add_comment` |
| `POST /sav/dossiers/{case_id}/comments/{comment_id}/delete` | `rma.add_comments` | `delete_comment` |
| `POST /sav/dossiers/{case_id}/attachments` | `rma.manage_attachments` | `add_attachment` (multipart) |
| `POST /sav/dossiers/{case_id}/attachments/{attachment_id}/delete` | `rma.manage_attachments` | `delete_attachment` |
| `GET /sav/dossiers/{case_id}/attachments/{attachment_id}` | `rma.manage_attachments` | download binaire |
| `GET /sav/demandes` | `rma.view` | liste `demandes_sav` (paginée + filtre statut) |
| `GET /sav/demandes/{demande_id}/convertir` | `rma.create` | formulaire de conversion (choix client) |
| `POST /sav/demandes/{demande_id}/convertir` | `rma.create` | `convert_demande_to_case` → PRG détail |

⚠️ **Ordre de déclaration** : `/sav/demandes` et `/sav/demandes/{id}/convertir` ne doivent pas
entrer en collision avec `/sav` (formulaire public) ni `/sav/dossiers/...`. Vérifie l'ordre dans le
routeur ; déclare les chemins littéraux avant les chemins paramétrés.

### Points de sécurité OBLIGATOIRES

- **Upload (patron `logistique.py:431-465`)** : lire le fichier depuis le form multipart
  (`form.getlist(...)` ou `form.get(...)` → `UploadFile`), **lecture BORNÉE** :
  `await upload.read(<max> + 1)` où `<max>` vient des settings (`rma_attachment_max_bytes` pour une
  photo, `rma_document_max_bytes` pour un PDF — prends la borne la plus haute puis laisse le cas
  d'usage refuser au-delà). Ne charge JAMAIS un fichier non borné en mémoire. `content_type` et
  `filename` lus via `getattr` défensif. La validation reste celle du cas d'usage S2 (ne la
  duplique pas côté route).
- **Download (patron `logistique.py:416-428`)** : permission d'abord, puis
  `Response(content=..., media_type=...)`. **IDOR** : l'`attachment_id` DOIT être vérifié comme
  appartenant au `case_id` de l'URL (sinon on peut lire la PJ d'un autre dossier en changeant l'id).
  Renvoie 404 si absent, supprimé logiquement, ou d'un autre dossier. **Ne devine jamais le
  `content_type` depuis le nom de fichier** : utilise celui stocké (déjà déduit des magic bytes en
  S2). Ajoute un `Content-Disposition` (nom de fichier assaini) si tu le juges utile — déclare le
  choix.
- **`rma_item_id`** (PJ rattachée à un produit) : si fourni, vérifie qu'il appartient au dossier.

### Détail du dossier (`GET /sav/dossiers/{case_id}`, `rma.py:229-256`)

Charge en plus : les **commentaires** et l'**aperçu des pièces jointes** (projection SANS binaire,
cf. §3.2). **Filtrage des commentaires internes** : un utilisateur sans `rma.view_internal_comments`
ne doit **pas** recevoir les commentaires `visibility == internal` (ni dans le contexte, ni dans le
HTML). Le repo ne filtre PAS sur `visibility` (`rma.py:428-430`) → c'est à la route de le faire.
C'est un **invariant testé**.

## 5. Templates

- **`app/templates/rma/detail.html`** — ajouter des sections `.ds-panel` (points d'insertion : après
  « Produits » l.113, ou entre « Journal » et « Actions ») :
  - **Réception / diagnostic par produit** : par item, un formulaire (date de réception, état
    esthétique, accessoires) et un formulaire (diagnostic, intervention, résultat, technicien).
    Peut être intégré à la table Produits (chaque `item` a déjà `received_at` affiché l.84) ou en
    section dédiée — à ta main, déclare le choix.
  - **Commentaires** : liste (auteur, date, badge visibilité interne/client) + formulaire d'ajout
    (textarea + select visibilité) + suppression (logique).
  - **Pièces jointes** : liste (nom, type, taille, uploadeur, date) avec lien de téléchargement +
    formulaire d'upload `enctype="multipart/form-data"` (patron
    `logistique/delivery_note.html:130-137`) + suppression.
  - **Chaque action entourée de `{% if user_can("rma.xxx") %}`** et masquée si le dossier est
    terminal quand le cas d'usage le refuse (réception/diagnostic refusés sur terminal ;
    commentaires et PJ RESTENT permis sur un dossier clos — c'est la règle S2).
- **`app/templates/rma/demandes.html`** (nouveau) : liste paginée des demandes `/sav` (patron
  `admin/bugs.html` / `rma/list.html`), filtre statut, chip de statut, bouton « Convertir » gardé
  `{% if user_can("rma.create") %}`.
- **`app/templates/rma/convertir.html`** (nouveau) : rappel de la demande (série, nom, e-mail,
  problème) + choix du client (select) + priorité → POST.
- **Menu** (`base.html`) : ajouter une entrée « Demandes SAV » vers `/sav/demandes`, gardée
  `user_can("rma.view")`, à côté de l'entrée « SAV » existante.
- Charte : `.ds-*` / `.pg-*` (PAS `.pf-*`). Réutilise la macro `status_chip` de `rma/_macros.html`.

## 6. Tests (obligatoires, dans ce lot)

- **Permission** : chaque route refuse (403) sans sa permission, passe avec ; non connecté redirigé.
  En particulier : `rma.receive`, `rma.diagnose`, `rma.add_comments`, `rma.manage_attachments`.
- **CSRF** : chaque POST refuse (419) sans jeton / jeton faux.
- **Commentaires internes** : un utilisateur SANS `rma.view_internal_comments` ne voit AUCUN
  commentaire interne (ni contexte, ni HTML) ; avec la permission, il les voit. **Test d'invariant.**
- **Upload** : une image valide passe ; un contenu bidon (non-image, non-PDF) est refusé avec flash
  (pas 500) ; un fichier au-delà du plafond est refusé ; le quota par dossier est respecté.
- **Download** : sert le binaire avec le bon `media_type` ; **404 si la PJ appartient à un AUTRE
  dossier** (test IDOR explicite) ; 404 si supprimée logiquement ; 403 sans permission.
- **Aperçu sans binaire** : la liste des PJ du détail n'embarque pas le `content` (vérifie la
  projection, pas seulement le HTML).
- **Réception / diagnostic** : renseignent les champs, émettent l'événement, refusés sur dossier
  terminal (flash).
- **Conversion** : liste des demandes filtrée/paginée ; conversion crée un dossier `PUBLIC_FORM`
  avec `demande_sav_id`, passe la demande `en_cours`, redirige vers le détail ; demande inexistante
  → flash (pas 500).
- **Non-régression** : garde-fou `test_architecture_garde_fous` vert (aucun `commit` en route) ;
  suites S3a (routes RMA) et S2 vertes.

**Grille tests (règle des briefs)** : ciblés pendant le dev → `uv run pytest -m "unit and not slow"`
avant commit → **suite complète finale = UN SEUL `uv run pytest` sans `-m`, EN AVANT-PLAN, chiffre
dans la note**. Tout découpage = écart déclaré ET doit couvrir `-m concurrency`.

## 7. Versioning

Bump mineur : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` + **`uv.lock`** (ne pas
oublier). **Numéro visé : `1.37.0`** — confirme que c'est le prochain mineur libre au moment de
l'intégration (aucun autre lot backend en vol à ce jour) et signale-le dans la note.

## 8. Interdits / garde-fous

- **Aucune réécriture de logique métier** : les routes appellent les cas d'usage S2. Pas de
  validation de fichier dupliquée en route. Pas de migration, pas de DDL.
- **Aucun `commit`/`rollback` en route.** CSRF + permission sur CHAQUE action, sans exception.
- **Jamais de binaire dans une liste** (projection sans `content`). **Jamais de download sans
  vérifier l'appartenance au dossier.**
- Ne pas toucher : `/sav` (formulaire public), `mirror_sync`, `public_main`, `alembic/`, le domaine
  `app/domain/rma/`, les cas d'usage `app/application/rma/`.
- Pas de `git add -A` ; indexe seulement les fichiers du lot. Branche parallèle, jamais `main`.
  Aucun push sans revue indépendante + GO PO. Hygiène Docker (jamais de `stop`/`rm` par filtre
  global — Ryuk nettoie ; ne touche que tes conteneurs par id exact).
- Aucun secret / IP NAS réelle dans les fichiers trackés.

## 9. Livraison attendue

Fichiers touchés + diff ; `pytest` complet vert (chiffre, un seul run sans `-m`) ; ruff vert ;
version bumpée (4 fichiers) ; note de livraison §10 remplie (routes livrées, extensions repo,
décisions — dont emplacement réception/diagnostic et `Content-Disposition` —, écarts TOUS
déclarés). **Déploiement NAS visible ensuite** (code-only : rebuild `apsys-qr` + `up -d` ; recette :
réception/diagnostic, commentaire interne vs client, upload+download d'une PJ, conversion d'une
demande). Puis arrêt sur « Revue S3b ».

## 10. Note de livraison (remplie par l'exécuteur)

> Branche `feat/sav-rma-s3b`, base `4c5a3a4` = main = v1.36.0. **Version livrée : 1.37.0.**
> **Aucune migration Alembic. Aucun secret / IP / URL. Aucun push.**

### 10.1 Routes livrées (10) — `app/web/routes/rma.py`

| Méthode + chemin | Permission | Cas d'usage S2 |
|---|---|---|
| `POST /sav/dossiers/{case_id}/items/{item_id}/receive` | `rma.receive` | `receive_item` |
| `POST /sav/dossiers/{case_id}/items/{item_id}/diagnose` | `rma.diagnose` | `diagnose_item` |
| `POST /sav/dossiers/{case_id}/comments` | `rma.add_comments` | `add_comment` |
| `POST /sav/dossiers/{case_id}/comments/{comment_id}/delete` | `rma.add_comments` | `delete_comment` |
| `POST /sav/dossiers/{case_id}/attachments` | `rma.manage_attachments` | `add_attachment` (multipart) |
| `GET /sav/dossiers/{case_id}/attachments/{attachment_id}` | `rma.manage_attachments` | download (repo) |
| `POST /sav/dossiers/{case_id}/attachments/{attachment_id}/delete` | `rma.manage_attachments` | `delete_attachment` |
| `GET /sav/demandes` | `rma.view` | `SavRepository.list_recent/count` |
| `GET /sav/demandes/{demande_id}/convertir` | `rma.create` | (formulaire) |
| `POST /sav/demandes/{demande_id}/convertir` | `rma.create` | `convert_demande_to_case` |

**Ordre de déclaration vérifié** par introspection du routeur (22 routes RMA au total,
12 de S3a + 10 de S3b) : `/sav/demandes` est un littéral sur un segment distinct de
`dossiers`, aucune collision avec `/sav` (routeur `sav`, inclus AVANT) ni avec
`/sav/dossiers/{case_id}`. Le littéral `/sav/demandes` reste déclaré avant
`/sav/demandes/{demande_id}/convertir`.

Aucune route n'ouvre de transaction : `test_architecture_garde_fous` reste vert avec
son allowlist ∅.

### 10.2 Extensions de repository (4 demandées, 5 méthodes livrées)

`app/domain/repositories/rma.py` (lecture seule, aucun `commit`) :
1. **`get_attachment_content(case_id, attachment_id)`** → `(bytes, content_type, filename)`
   ou `None` — équivalent de `DeliveryNoteRepository.get_photo`, avec le **dossier dans le
   critère** et exclusion des PJ supprimées logiquement.
2. **`find_attachment(case_id, attachment_id)`** → entité, **binaire différé** (`defer`).
   *Écart déclaré : le §3.1 demandait UN getter, j'en livre DEUX.* La suppression a besoin
   de l'entité ORM, le téléchargement du binaire : les séparer évite de charger un LONGBLOB
   (jusqu'à 20 Mo) sur le chemin « supprimer ». Même garde anti-IDOR sur les deux.
3. **`attachments_preview(case_id)`** → liste de dicts SANS `content` (§3.2). `attachments_of`
   est conservé tel quel pour les usages qui ont besoin du contenu.
4. **`find_comment(case_id, comment_id)`** → entité, bornée au dossier, supprimés exclus (§3.3).

`app/domain/repositories/sav.py` : **`_filtered` / `count` / `list_recent`** (§3.4), patron
`error_log`, filtre `statut`, pagination bornée (`limit` ∈ [1, 200], `offset` ≥ 0).

### 10.3 Points de sécurité §4 — comment ils sont tenus

- **Lecture bornée à l'upload** : `_upload_read_cap()` = `max(rma_attachment_max_bytes,
  rma_document_max_bytes) + 1`, lue depuis les settings à chaque appel ; `await upload.read(cap)`.
  Un fichier plus gros est tronqué à `cap` octets et refusé par le cas d'usage — il n'est
  **jamais** chargé en entier. Aucune validation dupliquée en route : magic bytes, taille,
  quota et vocabulaire restent dans `add_attachment`.
- **IDOR au download** : le `case_id` de l'URL est **dans la clause WHERE** du repository, pas
  vérifié après coup. Une PJ absente, supprimée logiquement, ou appartenant à un autre dossier
  donne un `404` **indistinguable** (aucune fuite d'existence). `media_type` = celui **stocké**
  (déduit des magic bytes en S2), jamais deviné du nom de fichier.
- **`Content-Disposition` — choix déclaré** : `attachment; filename="<nom assaini>"`, plus
  `X-Content-Type-Options: nosniff`. Une pièce de dossier SAV se télécharge ; la servir `inline`
  n'apporte rien (la liste n'affiche pas de vignettes) et élargirait la surface de rendu dans
  l'origine du site. Le nom est **ré-assaini au service** (jeu `[A-Za-z0-9._-]`, défense en
  profondeur : lignes écrites avant S3b) — guillemet, `;`, CR et LF sont impossibles par
  construction, donc pas d'injection d'en-tête ni de besoin d'encodage RFC 5987. Repli
  `piece-jointe-<id>` si le nom est vide.
- **`rma_item_id`** (PJ rattachée à un produit) et **`item_id`** (réception / diagnostic) :
  chargés par `_load_item(db, case, ...)`, qui exige `item.rma_case_id == case.id`. Un id d'un
  autre dossier est traité comme introuvable (flash), jamais comme une cible.
- **Commentaires internes** : `_visible_comments()` retire les `visibility == internal` du
  **contexte de rendu** (pas seulement du HTML) quand l'utilisateur n'a pas
  `rma.view_internal_comments`. Testé sur le contexte ET sur le HTML.

### 10.4 Décisions / écarts — TOUS déclarés

1. **Emplacement réception/diagnostic** : section `.ds-panel` **dédiée** (« Réception &
   diagnostic »), après « Produits », un bloc par produit. Motif : sept champs de saisie par
   ligne rendraient la table « Produits » illisible, et les deux gestes portent des permissions
   distinctes (`rma.receive` vs `rma.diagnose`) — les séparer permet de n'afficher que ce que
   l'utilisateur peut faire. Masquée si le dossier est terminal (les deux cas d'usage refusent) ;
   commentaires et PJ restent affichés sur un dossier clos, conformément à la règle S2.
2. **`Content-Disposition: attachment` + `nosniff`** — cf. §10.3 (le brief laissait le choix).
3. **Deux getters de PJ au lieu d'un** — cf. §10.2, motif : ne pas charger le binaire sur le
   chemin « supprimer ».
4. **Durcissement AJOUTÉ (hors brief)** : la suppression d'un commentaire `internal` est refusée
   (flash « introuvable ») à un utilisateur sans `rma.view_internal_comments`. Sans cela, un
   opérateur — qui a `rma.add_comments` mais ne voit pas les commentaires internes — pouvait en
   effacer un par identifiant forgé. C'est une garde d'autorisation en route, pas de la logique
   métier ; testé.
5. **Vocabulaire `demandes_sav`** (`nouvelle`/`en_cours`/`terminee`/`annulee`) + libellés déclarés
   **dans le module de route** (`_DEMANDE_STATUSES` / `_DEMANDE_STATUS_LABELS`). Motif : cette
   table legacy n'a pas de module de domaine ; ces valeurs ne servent qu'à borner le filtre et à
   l'afficher (la source de vérité reste l'ENUM du modèle). `app/domain/rma/constants.py` — qui
   décrit le vocabulaire *des dossiers* — n'a volontairement pas été élargi.
6. **Macros ajoutées** : `demande_status_chip` (vocabulaire des demandes, disjoint de celui des
   dossiers — `status_chip` les aurait toutes rendues grises) et `visibility_badge`.
   `status_chip` reste réutilisée telle quelle pour les dossiers.
7. **Date de réception** : `<input type="datetime-local">` interprété dans le fuseau applicatif
   puis converti en UTC (`_parse_local_datetime`). Une saisie vide **ou illisible** retombe sur
   `None` → le cas d'usage prend « maintenant » ; on ne rejette pas une réception pour un champ
   de confort mal saisi. Testé.
8. **UX signalée, non corrigée** : un opérateur (a `rma.add_comments`, pas
   `rma.view_internal_comments`) peut poster un commentaire à visibilité `internal` — le défaut
   du domaine — qu'il ne verra pas ensuite dans la liste. Changer ce défaut serait une décision
   métier (le domaine pose « jamais public par accident ») : **laissé tel quel, à arbitrer par
   le PO** si la recette le remonte.
9. **Refactor minime de S3a** : `rma_remove_item` utilise désormais `_load_item` (même
   vérification, factorisée). Aucun changement de comportement.
10. **Tests de pagination `SavRepository`** placés dans le fichier de routes S3b plutôt que dans
    un `test_rma_liste_repository`-bis : un seul fichier pour tout le lot.
11. **Non traité (hors périmètre S3b)** : une demande déjà convertie reste « convertible » (le
    cas d'usage S2 ne l'interdit pas) ; son statut `en_cours` est visible dans la liste. Aucune
    logique ajoutée — à arbitrer si le PO veut un blocage.

### 10.5 Preuves

- **Suite complète : `uv run pytest` — UN SEUL run, SANS `-m` : 1778 passés, 0 échec,
  0 erreur, 1 warning** (durée 1 h 29 min 58 s). Aucun `addopts` de sélection dans
  `pyproject.toml` : les marqueurs `unit`, `slow`, `integration` **et `concurrency`** sont
  donc tous couverts par ce run (les conteneurs MariaDB ont bien tourné).
  *Précision d'exécution : l'outil shell de la session
  plafonne une commande au premier plan à 10 minutes ; le run — unique et non découpé — a donc
  été lancé en tâche suivie et sa sortie intégrale relue. Ce n'est pas un découpage : aucune
  sélection par `-m`, `-k` ou chemin.*
- Suite ciblée du lot : `tests/test_rma_web_routes_s3b.py` → **69 tests, 69 passés**.
- Non-régression S3a : `tests/test_rma_web_routes.py` + `tests/test_architecture_garde_fous.py`
  → **40 passés** (dont garde-fou « zéro transaction en présentation », allowlist ∅ intacte).
- `uv run ruff check app/ tests/` → **All checks passed!**
- Version : `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` → **1.37.0**.
  Confirmé libre : `main` = `4c5a3a4` = v1.36.0 ; seules autres réfs distantes
  `feat/sav-rma-s3b` (le brief) et `feat/legacy-portail` (docs), aucune ne bumpe.

### 10.6 Fichiers touchés (5 commits atomiques par surface)

| Commit | Surface |
|---|---|
| `b56b1a9` | `app/domain/repositories/rma.py`, `app/domain/repositories/sav.py` |
| `94bfea9` | `app/web/routes/rma.py` |
| `74efc43` | `app/templates/rma/{_macros,detail,demandes,convertir}.html`, `app/templates/base.html` |
| `dbf93e3` | `tests/test_rma_web_routes_s3b.py` (nouveau) |
| `267f057` | `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` |

### 10.7 Recette attendue après déploiement (code-only, zéro migration)

Rebuild `apsys-qr` + `up -d`, puis sur un dossier SAV : (1) réception et diagnostic d'un
produit ; (2) un commentaire `interne` et un commentaire `client`, relus avec un compte
**opérateur** (l'interne doit être ABSENT) ; (3) upload d'une photo puis téléchargement
(le fichier doit arriver intact) ; (4) conversion d'une demande depuis « Demandes SAV ».
