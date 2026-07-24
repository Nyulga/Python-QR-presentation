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

## 10. Note de livraison (à remplir par l'exécuteur)

_(vide — à remplir à la livraison)_
