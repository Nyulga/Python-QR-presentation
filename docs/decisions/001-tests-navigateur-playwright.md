# ADR 001 — Tester le JavaScript de l'intranet avec Playwright (Python), sur une page minimale

- Status: accepted
- Date: 2026-12-08
- Scope: story s17-fix-double-soumission

## Context
Le comportement des formulaires (double soumission, repli `live-forms.js`) vit dans le JavaScript
de l'intranet (`app/static/js/`). Le projet n'avait aucun outil capable de l'exécuter :
`E2E tool: —`, ni Playwright, Selenium, jsdom ni lanceur JS. La méthode exige un test par critère,
prouvé rouge avant le code. Le PO a choisi le 2026-12-08 d'ajouter un outil de test navigateur
en dépendance de développement (voie A).

## Decision
- **Outil** : `playwright` pour Python, piloté depuis pytest (API synchrone, sans plugin
  `pytest-playwright`), navigateur Chromium.
- **Forme des tests** : une page HTML minimale servie par `page.route` sur une origine fictive,
  qui charge les **vrais** `app/static/js/app.js` et `live-forms.js` depuis le disque ; les
  requêtes POST sont interceptées et comptées par `page.route`. Pas de serveur ni de base.
- **Placement** : dans l'extra `[project.optional-dependencies].dev` (jamais dans
  `[dependency-groups].dev`, que `uv sync` du `Dockerfile` installe en production).
- **Sélection** : marqueur pytest `browser`, exclu de la commande `Test` ; commande `E2E` =
  `uv run pytest -m browser` ; CI : `playwright install chromium` avant pytest.

## Considered options
- Selenium + chromedriver — rejeté : gestion de pilote, attentes manuelles, interception réseau absente.
- Node + jsdom (ou Vitest) — rejeté : nouvelle chaîne (Node, `package.json`) absente du projet, et
  jsdom n'implémente ni la navigation ni la soumission réelle d'un formulaire.
- Playwright sur l'application complète (uvicorn + base) — rejeté pour ces tests : serveur et
  données par test, lent, alors que la règle testée vit entièrement dans le JS. Reste possible
  pour un futur scénario de bout en bout.

## Consequences
- Les défauts d'écran de l'audit (#98, #100…) deviennent testables avec le même outil.
- Chromium doit être installé là où tourne la suite complète (`uv run playwright install chromium`).
- Une page minimale ne voit pas le HTML réel des templates : un test ne prouve que le contrat JS
  (attributs `data-*`, `method`, `formaction`), pas qu'un template donné l'utilise.
