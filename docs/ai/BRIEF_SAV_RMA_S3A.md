# BRIEF — SAV/RMA lot S3a : web interne (noyau) — liste + création + détail + items + cycle de vie

> Émis le 2026-07-24 par la coordination backend (Fable 5). **Lot BACKEND, duo backend.**
> Worktree `D:\sav-s3a`, branche `feat/sav-rma-s3a`, base `f01624d` = main = **v1.34.0** (S2 inclus).
> Cadrage : `docs/ai/CADRAGE_SAV_RMA.md`. **Aucun secret / URL / IP. Aucune migration Alembic.**

## 0. But & découpage

S3 (« web interne ») est découpé par la coordination en **S3a (ce lot, noyau déployable)** et
**S3b (suivant : réception, diagnostic, commentaires, pièces jointes, conversion demandes)**.

**S3a livre la première surface UI UTILISABLE du SAV** : créer un dossier, y ajouter des produits
(→ statut `SAV`), le faire avancer dans son cycle de vie, le clôturer (→ restauration du statut).
S3a **branche les guards de permission** (`require_web_user`) et le **CSRF** autour des cas d'usage
S2 (déjà en prod, dormants). **S3a ne réécrit AUCUNE logique métier** : il expose les cas d'usage.

Périmètre S3a : liste paginée+filtrée, création, détail à sections (lecture), ajout/retrait
d'items, actions de cycle de vie au niveau dossier (transition nominale, clôture, annulation,
réouverture, affectation, édition). **Hors S3a (→ S3b)** : `receive_item`, `diagnose_item`,
commentaires, pièces jointes, liste `demandes_sav` + conversion.

## 1. Modèle / effort

**Claude Opus 4.8, effort HAUT.** Beaucoup de surfaces (routes + templates + repo liste), un
invariant de sécurité (permission + CSRF sur CHAQUE action, erreurs métier → flash jamais 500), et
la charte à respecter. Répétitif mais la rigueur prime. Escalade au coordinateur si ambigu.

## 2. Cas d'usage S2 à exposer (déjà en prod — NE PAS réécrire)

`app/application/rma/` (import direct des fonctions) :
- `cases.py` : `create_case(db, user, *, client_id, client_name, priority?, origin?, contact?,
  description?, status?)` → `RmaCase` ; `update_case(db, user, case, *, priority?, description?,
  contact?)` ; `assign_case(db, user, case, assignee|None)` ; `transition_status(db, user, case,
  target)` (transitions NOMINALES seulement) ; `close_case(db, user, case, *, resolution)` ;
  `cancel_case(db, user, case)` ; `reopen_case(db, user, case)`.
- `items.py` : `add_item(db, user, case, *, product_id?, serial?, bundle_id?, declared_fault?)` ;
  `remove_item(db, user, case, item)`.
- Erreurs domaine levées (à ATTRAPER dans les routes → flash) : `RmaDomainError` et sous-classes
  (`UnknownStatusError`, `TransitionNotAllowedError`, `ResolutionRequiredError`,
  `InvalidRmaValueError`, `CaseNotEditableError`, `ItemIdentifierRequiredError`,
  `DuplicateItemSerialError`) — `app/domain/rma/errors.py`. Le `str(exc)` est un message lisible.
- Vocabulaire pour les selects : `from app.domain.rma import constants` — `STATUSES`,
  `STATUS_LABELS`, `PRIORITIES`, `PRIORITY_LABELS`, `ORIGINS`, `ORIGIN_LABELS`, `RESOLUTIONS`,
  `RESOLUTION_LABELS`, `ALLOWED_TRANSITIONS` (`state_machine`), `status_label()`, etc.

Les cas d'usage **portent leur transaction et committent** : les routes n'ouvrent AUCUNE
transaction, ne committent JAMAIS (garde-fou `tests/test_architecture_garde_fous.py`).

## 3. Extensions de repository (liste)

`app/domain/repositories/rma.py` — ajouter, sur le patron `error_log.py` (`_filtered`/`count`/
`list_recent`, cf. `error_log.py:208,244,270`) :
- `count(self, *, status="", client_id=None, assignee_user_id=None, query="") -> int`
- `list_recent(self, limit=50, offset=0, *, status="", client_id=None, assignee_user_id=None,
  query="", sort="recent") -> list[...]`
- WHERE dynamiques sur les 4 axes indexés (`status`, `client_id`, `assignee_user_id`, `opened_at`
  pour le tri) + recherche texte `query` = `LIKE` sur `rma_number` OU `client_name` (bornée 100 car.).
- Tris : au moins `recent` (par `opened_at`/`created_at` desc) et éventuellement par statut.
- **Aucun `commit`** (lecture seule ; flush non nécessaire).
- Choisis le type de retour (entités `RmaCase` ou dicts) selon ce qui sert le template ; documente.

## 4. Routes web (nouveau module `app/web/routes/rma.py`)

Créer `app/web/routes/rma.py` avec `router = APIRouter()`, l'ajouter à `app/web/routes/__init__.py`
(import + `router.include_router(rma.router)`). Chemins ABSOLUS, **préfixe `/sav/dossiers`**
(distinct de `/sav` = formulaire public d'admission existant, à NE PAS toucher).

⚠️ **Ordre de déclaration** : déclarer `/sav/dossiers/nouveau` AVANT `/sav/dossiers/{case_id}`
(sinon `nouveau` est capturé comme un id — cf. leçon `.pdf` avant `{serial}` en logistique).

Patron OBLIGATOIRE de chaque route (cf. `logs.py`, `logistique.py`) :
- **GET** : `user = require_web_user(request, db, permission="rma.xxx")` ; `if isinstance(user,
  RedirectResponse): return user` ; charger ; introuvable → `redirect_to("/sav/dossiers",
  msg="Dossier introuvable.")` ; `render(request, "rma/<t>.html", {...})`.
- **POST** : `form = await request.form()` → **`verify_csrf(request, form)` EN PREMIER** →
  `require_web_user(..., permission="rma.xxx")` → appeler le cas d'usage S2 dans un
  `try/except RmaDomainError as exc: return redirect_to(<retour>, msg=str(exc))` → succès :
  `redirect_to(<retour>, msg="…")` (PRG 303). **Jamais de 500 sur une erreur métier.**

Routes S3a :

| Méthode + chemin | Permission | Action |
|---|---|---|
| `GET /sav/dossiers` | `rma.view` | Liste paginée + filtres (statut, client, affecté, recherche) |
| `GET /sav/dossiers/nouveau` | `rma.create` | Formulaire de création |
| `POST /sav/dossiers/nouveau` | `rma.create` | `create_case` (+ items initiaux facultatifs via `add_item`) → PRG vers le détail |
| `GET /sav/dossiers/{case_id}` | `rma.view` | Détail à sections (lecture) |
| `POST /sav/dossiers/{case_id}/edit` | `rma.edit` | `update_case` (priorité/description/contact) |
| `POST /sav/dossiers/{case_id}/assign` | `rma.assign` | `assign_case` |
| `POST /sav/dossiers/{case_id}/transition` | `rma.transition` | `transition_status(target)` |
| `POST /sav/dossiers/{case_id}/close` | `rma.close` | `close_case(resolution)` |
| `POST /sav/dossiers/{case_id}/cancel` | `rma.cancel` | `cancel_case` |
| `POST /sav/dossiers/{case_id}/reopen` | `rma.reopen` | `reopen_case` |
| `POST /sav/dossiers/{case_id}/items` | `rma.edit` | `add_item` (product_id OU série) |
| `POST /sav/dossiers/{case_id}/items/{item_id}/remove` | `rma.edit` | `remove_item` |

- **Année pour la création** : `create_case` accepte `year` optionnel ; passe l'année COURANTE
  côté route (jamais dans le domaine). Utilise l'horloge applicative existante (`utc_now().year`
  ou l'équivalent projet) — le numéro `RMA-AAAA-XXXXXX` en dépend (reset annuel).
- **Client** : à la création, l'UI choisit un client existant (select alimenté par le repo clients).
  Passe `client_id` + `client_name` (snapshot) au cas d'usage.

## 5. Templates (nouveau dossier `app/templates/rma/`)

Charte réelle = classes **`.ds-*`** (design-system) et **`.pg-*`** (pages), **PAS** `.pf-*`. Helper
de permission Jinja = **`user_can("rma.xxx")`** (défini `templating.py:109`), `csrf_token` injecté
d'office par `render()`. Réutilise les composants existants (`components.css`) : `.ds-panel`,
`.ds-ph`, `.ds-btn(-gold/-blue/-red/-ghost/-sm)`, `.ds-field`, `.ds-alert(-success/-error)`,
`.pg-table`, `.pg-pager`, `.pg-chip(-ok/-blue/-warn/-red/-gray/-critical)`.

- `rma/list.html` (patron `admin/bugs.html`) : barre de filtres `method="get"` (selects statut/
  client/affecté + champ recherche `q`), tableau `.pg-table` (n° RMA, client, statut en `.pg-chip`,
  priorité, affecté, date), pagination `.pg-pager` via le helper `path('/sav/dossiers', page=…,
  **pager_params)`. Bouton « Nouveau dossier » gardé `{% if user_can('rma.create') %}`.
- `rma/create.html` (patron `sav/form.html`) : `<input type="hidden" name="csrf_token"
  value="{{ csrf_token }}">`, `.ds-field` pour client (select), priorité, origine, description, +
  bloc optionnel « produits » (série/produit). Bandeau flash `{% if message %}`.
- `rma/detail.html` (patron `admin/bug_detail.html`) : sections `.ds-panel` — (a) en-tête
  (n° RMA, statut `.pg-chip`, client, priorité, origine, affecté, dates) ; (b) items (tableau) ;
  (c) journal d'événements (timeline, lecture) ; (d) formulaires d'action, **chacun entouré de
  `{% if user_can("rma.xxx") %}`** (transition : select des cibles `ALLOWED_TRANSITIONS[status]` ;
  clôture : select résolution ; annuler/rouvrir : boutons avec `data-confirm` ; affecter : select
  utilisateur ; éditer : priorité/description/contact ; ajouter/retirer un produit). Un dossier
  terminal masque les actions d'édition (miroir du `CaseNotEditableError` serveur).
- **Menu** : ajouter dans `base.html` (parmi les `nav-item`) une entrée « SAV » gardée
  `{% if user_can("rma.view") %}` pointant `/sav/dossiers` (icône `material-symbols-rounded`
  `build` ou `handyman`).

**Défense en profondeur** : `user_can` MASQUE le contrôle dans le template ; `require_web_user`
INTERDIT au niveau route. Les deux, toujours (jamais l'un sans l'autre).

## 6. Statuts → chips

Mappe les 12 statuts RMA sur les variantes `.pg-chip-*` (ex. DRAFT=gray, OPEN/…=blue,
IN_REPAIR/WAITING_*=warn, READY_TO_RETURN/SHIPPED=ok, CLOSED=ok/gray, CANCELLED=red). Centralise le
mapping (un dict Jinja ou un helper) pour ne pas le disperser.

## 7. Tests (obligatoires, dans ce lot)

Tests de ROUTE (client de test FastAPI, cf. patrons `tests/` existants) :
- **Permission** : chaque route refuse (403) sans la permission ; passe avec ; un non-connecté est
  redirigé. (Au moins un test par permission distincte.)
- **CSRF** : chaque POST refuse (419 `ApiError`) sans jeton / jeton faux ; passe avec.
- **Liste** : filtres (statut/client/affecté/recherche) et pagination (offset/pages) corrects ;
  `count`/`list_recent` du repo testés unitairement (WHERE dynamiques).
- **Création → détail** : POST crée le dossier (numéro `RMA-AAAA-…`), redirige (303) vers le
  détail ; le détail affiche le dossier.
- **Actions** : chaque action appelle le bon cas d'usage et redirige avec flash ; **erreur métier
  → flash (302/303), JAMAIS 500** (ex. transition interdite, clôture sans résolution → message).
- **Items** : ajout d'un produit passe le produit en `SAV` (via le cas d'usage) ; retrait restaure.
- **Non-régression** : mettre à jour `test_le_socle_reste_sans_route_ni_template` — S3a ajoute
  LÉGITIMEMENT des routes/templates web référençant RMA ; le test doit désormais n'interdire que
  `api` (le contrat mobile est en S6). Déclarer cet écart. Garde-fou `commit` en présentation
  RESTE vert (aucun commit/rollback dans les routes).

**Grille tests (règle des briefs)** : ciblés pendant le dev → `uv run pytest -m "unit and not slow"`
avant commit → **suite complète finale = UN SEUL `uv run pytest` sans `-m`, EN AVANT-PLAN, chiffre
dans la note**. Tout découpage = écart déclaré ET doit couvrir `-m concurrency`.

## 8. Versioning

Bump mineur : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md` + **`uv.lock`** (ne pas
oublier). **Numéro : prochain mineur libre à l'intégration** — ⚠️ le lot `fiche-plaque-unique` est
AUSSI en vol (vise 1.35.0) ; prends le prochain libre selon l'état réel de `main` au merge, le
coordinateur tranche l'ordre. Le signaler dans la note.

## 9. Interdits / garde-fous

- **Aucune réécriture de logique métier** : les routes appellent les cas d'usage S2. Pas de nouvelle
  transition, pas de mutation de statut produit hors cas d'usage. Pas de migration.
- **Aucun `commit`/`rollback` dans les routes** (les cas d'usage committent). CSRF + permission sur
  CHAQUE action, sans exception.
- Ne pas toucher `/sav` (formulaire public), `mirror_sync`, `public_main`, `alembic/`, le domaine
  `app/domain/rma/` (sauf rien ici), les cas d'usage `app/application/rma/`.
- Périmètre S3a strict : PAS de réception/diagnostic/commentaires/pièces jointes/conversion (→ S3b).
- Pas de `git add -A` ; indexe seulement les fichiers du lot. Branche parallèle, jamais `main`.
  Aucun push sans revue indépendante + GO PO. Hygiène Docker (pas de `stop`/`rm` par filtre global).
- Aucun secret / IP NAS réelle dans les fichiers trackés.

## 10. Livraison attendue

Fichiers touchés + diff ; `pytest` complet vert (chiffre, un seul run sans `-m`) ; ruff vert ;
version bumpée (4 fichiers) ; note de livraison §11 remplie (routes livrées, mapping statuts→chips,
écart test socle, décisions — dont type de retour du repo liste —, écarts TOUS déclarés).
**Déploiement NAS visible** ensuite (code-only : rebuild apsys-qr + up -d ; recette navigateur :
menu SAV, créer un dossier, l'ouvrir, ajouter un produit, transition, clôture). Puis arrêt sur
« Revue S3a ».

## 11. Note de livraison (à remplir par l'exécuteur)

_(vide — à remplir à la livraison)_
