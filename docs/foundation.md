# Foundation — Python QR (intranet de traçabilité innled)

> Written by /ztp-architect. Every item is run, not read: the command, its exit code, and the
> date. An item that does not apply says `n/a` and why. Existing codebase: a red item is
> reported, never silently fixed.
>
> Lancé le 2026-11-30 sur `main` à `6375fad`, poste Windows du PO, sans `.env` à la racine.

| # | Check | Command | Result |
|---|---|---|---|
| 1 | Dependencies install and the project configures from a clean checkout | `uv sync --frozen --extra dev` | exit 0 · 1 s (environnement déjà présent ; lock respecté) |
| 2 | The example test runs and passes | `uv run pytest -m "unit and not slow"` | exit 0 · **1874 passed**, 577 deselected · 9 min 56 s |
| 3 | The type check passes | `uv run mypy --strict --ignore-missing-imports --follow-imports=silent <6 modules de la CI>` + `uv run python -m compileall -q app scripts` | exit 0 · « no issues found in 6 source files » ; compile exit 0. Typage strict limité à 6 modules, comme en CI |
| 4 | The linter passes | `uv run ruff check app scripts tests` | exit 0 · « All checks passed! » |
| 5 | The release build succeeds | `docker build --target intranet -t apsys-qr-intranet .` | **exit 1 · ROUGE** — Docker Desktop non démarré (`dockerDesktopLinuxEngine` introuvable). Problème de poste, pas de code |
| 6 | The product starts in its target environment | `deploy-local.ps1` (stack Docker locale) | **non vérifié** — même cause que #5. En production, le NAS tourne en v1.2.1 (déployé le 2026-10-22, d'après les notes du PO) |
| 7 | Secrets are ignored by version control; an example environment file documents every variable | `git ls-files ".env*"` | oui — seuls les 11 `*.example` sont suivis ; `.gitignore` exclut `.env` et `.env.*` |
| 8 | "Project commands" in AGENTS.local.md match the repository — none invented | — | oui — `Test`, `Typecheck`, lint et install repris de `.github/workflows/ci.yml` et `pyproject.toml` ; `E2E`, `Deploy`, `Smoke test`, `Rollback` à `—` (inexistants ou manuels) |
| 9 | "Project conventions" in AGENTS.local.md describe the real code, as rules | — | oui — issues de la cartographie, écarts listés dans `docs/architecture.md` |
| 10 | "Project profile" in AGENTS.local.md is filled | — | oui — internal tool · browser + android device · UI check par navigateur intégré · E2E : — |
| 11 | Every structural choice has an ADR in docs/decisions/ | — | n/a — produit existant, choix antérieurs à ZTP ; aucun nouveau choix structurel dans cette phase |
| 12 | docs/deployment.md defines production, the trigger, the smoke test and the rollback | — | oui — procédure manuelle (PO guidé par l'IA), aucun point bloquant |
| 13 | Zone rules posed in .claude/rules/ | `./install.sh --check` | 6 zones : web-routes, api-routes, application, domain, migrations, tests — validées par le PO ; `--check` exit 0 « Claude (.claude): matches the method », index cohérent |

## Red items
- **#5 build Docker et #6 démarrage local** : Docker Desktop n'était pas lancé sur le poste. À relancer une fois Docker Desktop démarré. Aussi constaté : le disque **C:** n'a plus que quelques Mo libres — un build Docker y échouera tant qu'il n'est pas libéré. Décision du PO sur le caractère bloquant : en attente.
- Non lancé ici : la suite complète (`uv run pytest`, ~1 h 15, Docker requis) — elle reste exigée avant chaque livraison.

Foundation status: verified with accepted red items (en attente de la décision du PO)
