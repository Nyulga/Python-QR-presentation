---
validated: yes
---
# Plan — Story s17-fix-double-soumission

Branch: `feature/s17-fix-double-soumission`
Research: `docs/research/s17-fix-double-soumission.md` — read it first; this plan does not repeat it.
Work source: `docs/tickets/s17-fix-double-soumission.md` (ticket:#99). Decision: `docs/decisions/001-tests-navigateur-playwright.md`.

## Target story
Empêcher qu'un formulaire POST de l'intranet soit envoyé deux fois, et supprimer la resoumission
silencieuse de `live-forms.js` après un échec.
- AC1 — Pendant l'envoi d'un formulaire POST, un second clic ou une seconde validation n'émet pas de seconde requête.
- AC2 — Un formulaire `data-live` en échec (réseau ou HTTP) n'est pas renvoyé automatiquement : un message d'échec s'affiche et le formulaire redevient utilisable.
- AC3 — Une confirmation `data-confirm` annulée ne verrouille pas le formulaire : une confirmation acceptée ensuite, même suivie d'un double clic, envoie exactement une requête.
- AC4 — Un double clic sur un bouton de soumission nommé envoie exactement une requête, et elle porte la paire `name`/`value` de ce bouton.

Pas d'écran nouveau ni modifié (aucun `docs/designs/`) : le seul ajout visible est un message
d'échec sur le partiel des réglages clients, avec une classe d'alerte existante.

## Tasks (ordered)
1. [x] **Outillage** (aucun test à lui seul ; prouvé par la tâche 2) :
   - `pyproject.toml` : ajouter `playwright` (borne `>=1.5x,<2`, version résolue par uv) à `[project.optional-dependencies].dev` ; déclarer le marqueur `browser` dans `[tool.pytest.ini_options].markers` (« tests navigateur Playwright, Chromium requis, exclus de la boucle rapide ») ; `uv lock` → `uv.lock`.
   - `AGENTS.local.md` : `E2E tool: playwright` ; `E2E: uv run pytest -m browser` ; `E2E targets: chromium` ; `Test: uv run pytest -m "unit and not slow and not browser"`.
   - `.github/workflows/ci.yml` : après « Install project », étape `uv run playwright install --with-deps chromium` (job pytest seulement).
   - Vérif : `uv sync --frozen --extra dev` OK ; `uv run playwright --version` OK.
2. [x] **Tests d'acceptation, rouges, gelés** — `tests/test_web_formulaires_double_soumission_browser.py`, marqueur `browser` au niveau module :
   - Fixture locale : Chromium headless (`sync_playwright`), contexte, `page.route("http://intranet.test/**", …)` qui sert une page HTML minimale (formulaires du test) + les fichiers réels `app/static/js/app.js` et `live-forms.js` lus depuis le disque ; les POST sont **comptés** et **retenus** (réponse différée ~500 ms) pour laisser le second clic arriver pendant l'envoi ; corps de requête conservé pour AC4.
   - 4 tests (table ci-dessous), sélecteurs stables (`data-testid`, rôle `alert`), jamais de texte de libellé.
   - Squelettes : aucun (le JS existe ; les tests échouent sur leurs assertions de compte/de message). Lancer `uv run pytest tests/test_web_formulaires_double_soumission_browser.py` : **4 rouges sur assertion**, consigner la sortie dans `.ztp/evidence/s17-fix-double-soumission/red.txt`.
   - Revue des tests per `Test validation: agent`, puis commit seul : `test(s17-fix-double-soumission): tests d'acceptation` ; `docs/tests/s17-fix-double-soumission.md` liste le fichier gelé.
3. [x] **Verrou des formulaires POST classiques** — `app/static/js/app.js`, nouvelle fonction `initVerrouSoumission()` appelée depuis `initInnledUiBindings` :
   - écouteur `submit` sur `document` en **bouillonnement** ; ignorer si `event.defaultPrevented` (confirmation annulée, `data-live`), si méthode ≠ POST, ou si le formulaire porte `data-live` ;
   - si le formulaire est déjà marqué en cours (`data-envoi-en-cours`) → `preventDefault()` (AC1) ;
   - sinon marquer le formulaire, puis désactiver ses boutons de soumission **au tick suivant** (`setTimeout(…, 0)`) pour que la paire `name/value` du `submitter` parte (AC4) ; `aria-busy="true"` sur le formulaire ;
   - `pageshow` avec `event.persisted` → retirer marque, `disabled` et `aria-busy` de tous les formulaires (retour « Précédent »).
   - Vérif : tests AC1, AC3, AC4 verts (`Test focused`).
4. [x] **`live-forms.js` sans resoumission** — `send()`/`onSubmit()` :
   - formulaire déjà en cours → `preventDefault()` et rien (pas de second `fetch`) ;
   - pendant le `fetch` : marque `data-envoi-en-cours` + boutons de soumission désactivés après lecture du `submitter` ;
   - `.catch` : **supprimer** `trigger.submit()` ; afficher dans la région cible un message `role="alert"` (classes existantes `ds-alert ds-alert-error`, `app/static/css/components.css:409` — n'en créer aucune) « L'envoi a échoué. Vérifiez la connexion puis réessayez. » ; retirer la marque et réactiver les boutons ; garder le repli des liens `data-live` GET (`window.location.href`) inchangé ;
   - succès : la région est remplacée (`swap`), aucune réactivation nécessaire ; si le formulaire survit au swap, retirer la marque.
   - Vérif : test AC2 vert.
5. [x] **Cache-busting** — `app/templates/base.html:463-464` : incrémenter les `?v=` de `app.js` et `live-forms.js`. Vérif : diff d'une ligne chacun.
6. [x] **Clôture** — suite complète une fois (`uv run pytest`, Docker démarré, seul), type check (`Typecheck`), `uv run ruff check app scripts tests` ; `docs/verif/s17-fix-double-soumission.md` ; capture du message d'échec AC2 en `.ztp/evidence/s17-fix-double-soumission/ac2.png` (prise par le test ou à la main).

## Run interdicts
- Aucun fichier sous `app/web/`, `app/api/`, `app/application/`, `app/domain/`, `alembic/` dans le diff.
- `playwright` jamais dans `[dependency-groups].dev` ; `Dockerfile` inchangé.
- Aucune nouvelle classe CSS ni fichier CSS modifié ; aucun template modifié hors `base.html` (`?v=`).
- Le bouton « Supprimer » d'un client (`_clients_body.html:62-66`) reste sans confirmation : hors périmètre (#104 voisin).
- Pas de verrou sur les formulaires GET ni sur les clics de liens.
- Les tests gelés ne sont ni édités ni marqués `skip`/`xfail` pendant les tâches 3-6.
- `.claude/` et `AGENTS.md` non modifiés (installés) ; `install.sh` se relance après merge, pas ici.

## The point everything turns on
Verrouiller **sans perdre la soumission légitime**. Trois endroits où ça peut casser :
1. **Le `submitter`** : désactivé trop tôt, sa paire `name/value` disparaît et le serveur exécute une autre action (`formaction`, boutons nommés : recherche §fait 4). Comparer avec AC4 et avec un formulaire à `formaction` de `product/attributes.html`.
2. **L'ordre des écouteurs** : le verrou doit voir `defaultPrevented` posé par `form[data-confirm]` (`app.js:556-562`, écouteur sur le formulaire, donc avant celui du `document` en bouillonnement). Comparer avec AC3.
3. **Le retour « Précédent »** : sans `pageshow`, un formulaire restauré reste bloqué. Pas de test automatique (bfcache non fiable en headless) : à vérifier en revue par lecture du code et, si possible, à la main.

## Files touched
`app/static/js/app.js`, `app/static/js/live-forms.js`, `app/templates/base.html`,
`tests/test_web_formulaires_double_soumission_browser.py`, `pyproject.toml`, `uv.lock`,
`AGENTS.local.md`, `.github/workflows/ci.yml`, `docs/decisions/001-tests-navigateur-playwright.md`,
`docs/tickets/…`, `docs/research/…`, `docs/plans/…`, `docs/tests/s17-fix-double-soumission.md`.

## Acceptance tests

| Criterion | Test (file › name) | Layer |
|---|---|---|
| AC1 | tests/test_web_formulaires_double_soumission_browser.py › test_ac1_double_clic_post_une_seule_requete | navigateur (Chromium), page minimale + vrais app.js/live-forms.js, POST interceptés |
| AC2 | tests/test_web_formulaires_double_soumission_browser.py › test_ac2_echec_data_live_sans_resoumission_et_message | navigateur (Chromium), page minimale, POST data-live coupé (réseau) puis répondu 500 |
| AC3 | tests/test_web_formulaires_double_soumission_browser.py › test_ac3_confirmation_annulee_ne_verrouille_pas | navigateur (Chromium), dialogue refusé puis accepté |
| AC4 | tests/test_web_formulaires_double_soumission_browser.py › test_ac4_bouton_nomme_une_requete_avec_sa_valeur | navigateur (Chromium), corps du POST lu |

4 tests sur un `Test budget` de 25.

## Test strategy
- **Pourquoi navigateur et non pytest + TestClient** : la règle vit dans le JS (verrou, repli) ; aucun test Python ne l'exécute. Une page minimale charge le vrai code : c'est la couche de la règle, pas un bout-en-bout (pas de serveur, pas de base).
- **Rouges attendus** : AC1, AC3, AC4 → 2 POST reçus au lieu de 1 ; AC2 → 2 POST (resoumission) et aucun `role="alert"`.
- **Pièges à éviter** (formes creuses) : AC1 doit cliquer **pendant** l'envoi (réponse retenue), sinon il est vert sans verrou ; AC2 doit compter les POST après l'échec, pas seulement chercher le message ; AC4 doit lire le corps réellement envoyé, pas l'attribut du bouton.
- **Rien d'autre** : pas de test de rendu, pas de test par template. Le bfcache (point 3) est vérifié en revue.
- **Contrôle visuel** (`UI check`) : capture du message AC2 ; le PO peut vérifier sur la stack locale après merge (réglages clients, coupure du conteneur).
- Suite complète une fois (`Full suite: execute-end`) ; E2E au ship (`E2E stage: ship`, `E2E scope: story` → ce fichier).

## Definition of Done
- Les 4 tests d'acceptation passent ; gelés depuis leur commit.
- Suite complète verte (navigateur compris), ruff et type check OK, record `docs/verif/` à jour.
- Revue passée (aucun critique), PR unique avec recherche, ADR, plan et revue.
- `install.sh` relancé après merge (nouveaux réglages `E2E`), issue #99 fermée par la PR.
- Déploiement NAS selon `docs/deployment.md` (JS statique seulement, image reconstruite), smoke test vert.
