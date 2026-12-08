# Research — Story s17-fix-double-soumission

Source : brief `docs/tickets/s17-fix-double-soumission.md` (ticket:#99, révision 2026-12-08T12:56:42Z).
Worktree : `D:\New project\.worktrees\s17-fix-double-soumission`, branche `feature/s17-fix-double-soumission` (depuis `main` = `bb4bc66`).

## The five structuring facts
1. **Prémisse vérifiée, mais avec une portée plus étroite que le titre** : la resoumission automatique (`app/static/js/live-forms.js:82-86`) ne touche que les formulaires `data-live`, présents dans **un seul partiel** (`app/templates/settings/_clients_body.html:47,62,82`, inclus par `settings/clients.html:20`). Elle se déclenche sur échec réseau **et** sur toute réponse non-OK (`live-forms.js:75` lève `Error("HTTP "+status)`). Le double clic, lui, touche **les 110 formulaires `method="post"`** : aucun verrou nulle part.
2. **Aucun outil ne peut exercer ce JS aujourd'hui** : pas de Playwright/Selenium/jsdom (`pyproject.toml:36-47`, `:131-136`), `E2E tool: —` et `E2E: —` dans `AGENTS.local.md`. Les navigateurs Playwright sont déjà en cache sur le poste (`%LOCALAPPDATA%\ms-playwright\chromium-1255`), le paquet Python non (`ModuleNotFoundError`).
3. **Piège de l'image de prod** : `Dockerfile:51` lance `uv sync --frozen --no-cache` **sans** `--no-dev`. uv installe par défaut le groupe `[dependency-groups].dev` (`pyproject.toml:131-136` : mypy, bandit, pytest-cov — déjà dans l'image, contrairement au commentaire `Dockerfile:49-50`). L'extra `[project.optional-dependencies].dev` (`pyproject.toml:37`), lui, n'est installé qu'avec `--extra dev` (CI `.github/workflows/ci.yml:29,78`). → Playwright doit aller dans l'**extra** `dev` (ou un extra dédié), jamais dans le groupe `dev`.
4. **Désactiver le bouton au `submit` casse 2 familles de formulaires** : 7 boutons de soumission portent un `name` (`status`×2, `field_id`×2, `run_now`, `facture`, `action`) et 4 templates utilisent `formaction` (`manufacturing/finish.html`, `partials/fi_field_rows.html`, `product/attributes.html`, `product/create.html`). Un bouton désactivé avant la construction du jeu de données n'envoie plus sa paire `name/value` → le serveur reçoit une autre action. Le verrou doit laisser partir la valeur du `submitter` (AC4).
5. **Ordre des gestionnaires** : `live-forms.js:128` écoute `submit` en **capture** et fait `preventDefault` + `fetch` immédiatement ; les confirmations `form[data-confirm]` (`app.js:556-562`) écoutent en **bouillonnement** sur le formulaire. Un verrou global doit (a) ne verrouiller qu'après les confirmations, donc tester `event.defaultPrevented` en fin de propagation, et (b) traiter les formulaires `data-live` dans `live-forms.js` même (ils sont toujours `defaultPrevented`).

## Target story
Brief `docs/tickets/s17-fix-double-soumission.md` :
- AC1 — Pendant l'envoi d'un formulaire POST, un second clic ou une seconde validation n'émet pas de seconde requête.
- AC2 — Un formulaire `data-live` en échec (réseau ou HTTP) n'est pas renvoyé automatiquement ; message d'échec, formulaire de nouveau utilisable.
- AC3 — (non-régression) Confirmation `data-confirm` annulée → pas de verrou.
- AC4 — (non-régression) La paire `name`/`value` du bouton utilisé parvient au serveur.

## Current state of the code
- `app/static/js/live-forms.js` (131 l.) : interception `data-live` → `fetch` + en-tête `X-Live-Fragment: 1` (`:23,66`), remplacement de la région (`swap`, `:36-51`), `aria-busy` (`:53-57`), repli `trigger.submit()` (`:85`). Aucun verrou ni message.
- `app/static/js/app.js` (621 l.) : `initInnledUiBindings` (`:~430-614`), lancé à `DOMContentLoaded` (`:616-620`). Confirmations : `form[data-confirm]` sur `submit` (`:556-562`), `button[data-confirm]` sur `click` (`:564-570`, avant le `submit`). Aucune désactivation au submit (seuls usages de `disabled` : verrouillage de champs de référence `:106-122`).
- `app/templates/base.html:463-471` charge `app.js` puis `live-forms.js` (`?v=` de cache-busting à incrémenter si modifiés).
- CSP `script-src 'self'` (`app/core/middleware.py:94-96`) : pas de script inline dans les templates.
- Côté serveur, détection du fragment : `app/web/routes/routing.py` (`is_live_fragment`), utilisée par `settings.py:679-680`.

## Anchor points
- Verrou global des POST classiques : `app/static/js/app.js` (nouveau module d'init appelé depuis `initInnledUiBindings`, ou écouteur `document` en bouillonnement).
- Verrou + message d'échec des `data-live` : `live-forms.js` `send()` (`:59-88`) et `onSubmit()` (`:90-109`).
- Cache-busting : `base.html:463-464`.
- Tests navigateur : nouveau fichier `tests/test_*` (dossier plat, `.claude/rules/tests.md`).
- Outillage : `pyproject.toml` (extra), `uv.lock`, `AGENTS.local.md` (`E2E tool`, `E2E`), `docs/decisions/001-*.md` (dossier inexistant : premier ADR, gabarit `templates/adr.md`).

## Verified APIs / functions
- `send(url, options, trigger)` — `live-forms.js:59` ; `busy(el, on)` — `:53` ; `resolveTarget(el)` — `:25`.
- `onSubmit(event)` utilise `event.submitter` et ajoute sa paire au `FormData` (`live-forms.js:96-102`) : déjà conforme à AC4 pour les `data-live`.
- `initInnledUiBindings()` — `app.js` (appel `:617/619`).
- Aucune route web POST ne renvoie de fichier (balayage des 108 `@router.post` de `app/web/routes/` : les `Response`/`StreamingResponse` PDF/XLS sont sur des GET ; deux faux positifs vérifiés, `serial.py /serials/action` et `rma.py …/comments/{id}/delete`, redirigent). Les deux formulaires de téléchargement sont en `method="get"` (`logistique/bundle.html:59`, `rma/detail.html:346`) ; 0 formulaire `target="_blank"`.

## Traps & constraints
- **AC4** : ne pas désactiver le `submitter` de façon synchrone dans le `submit` ; soit laisser la soumission partir puis verrouiller (tick suivant), soit recopier la paire dans un champ caché.
- **Retour arrière (bfcache)** : un bouton désactivé reste désactivé quand la page est restaurée par « Précédent » → réactiver sur `pageshow` (`event.persisted`). Aucun gestionnaire `pageshow` aujourd'hui (grep vide).
- **Validation HTML5** (`required`, 51 occurrences) : le `submit` ne part pas si un champ est invalide → aucun verrou à poser ; vérifier qu'on ne verrouille pas sur `click`.
- **GET** (20 formulaires de recherche/filtres, téléchargements PDF) : hors verrou, sinon le bouton reste bloqué après un téléchargement.
- **Réglages clients** : le bouton « Supprimer » d'un client (`_clients_body.html:62-66`) part sans confirmation — hors périmètre (constat ERR-03 voisin), à ne pas corriger ici.
- **Tests** : `conftest.py` marque `unit` tout test sans fixture MariaDB → un test navigateur tomberait dans `Test` (`-m "unit and not slow"`) et exigerait Chromium partout. Un marqueur dédié est à décider (open question).
- **Docker** : ne pas ajouter Playwright au groupe `dev` (fait 3). Le `docker build` reste inchangé si la dépendance est dans un extra.
- Pas de migration : aucun chemin de `Sandbox schema` touché → données partagées, port de sandbox `8017` si l'app doit tourner.

## Open questions
1. **Forme du test navigateur** : (a) page HTML minimale chargée par Playwright (`set_content` + `add_script_tag(path=…)` des vrais `app.js`/`live-forms.js`, `page.route` pour compter les POST et simuler l'échec) — rapide, sans serveur ni base ; ou (b) vraie app servie par uvicorn sur SQLite. (a) teste la règle là où elle vit (le JS) ; (b) est un vrai E2E mais demande un serveur de test. À trancher au plan.
2. **Marqueur et commande** : nouveau marqueur (ex. `browser`) exclu de `Test`, et `E2E:` = `uv run pytest -m browser` ? Et `E2E stage: ship` rend le red-run des tests d'acceptation possible via `Test focused` — à confirmer au plan.
3. **CI** : `.github/workflows/ci.yml` ferait `uv sync --extra dev` puis `pytest` complet → il faudrait `playwright install chromium` ou exclure le marqueur. État d'activation de GitHub Actions non vérifié.
4. **Message d'échec `data-live`** (AC2) : aucun composant d'alerte commun (constat FB-03) ; réutiliser une classe existante (`ds-alert`) sans en créer.
5. **Profil** : `E2E tool` est écrit par `/ztp-architect` ; le PO a décidé de le changer sur cette branche (voie A, 2026-12-08). `install.sh` à relancer après merge.

## Real complexity
Brief : 3. Après lecture : **3**. Le correctif JS est petit (2 fichiers), mais les pièges AC4/bfcache/ordre des gestionnaires demandent du soin, et l'outillage (extra, marqueur, ADR, profil) double le périmètre. Voie `full` imposée de toute façon par le signal « dependency added ».

## Split proposal
Non requis (verdict < 5). Option si le plan dépasse ~6 tâches : sortir l'outillage (Playwright + ADR + profil) dans une chore préalable — mais la chore ne pourrait pas prouver un outil sans test à porter ; recommandé de garder l'ensemble.
