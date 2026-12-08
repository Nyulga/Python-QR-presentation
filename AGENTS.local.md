# Python QR (apsys-qr-intranet) — settings and conventions

**This file is yours. `install.sh` never overwrites it, and `/ztp-setup` is its only creator.**
`AGENTS.md` belongs to the method and is rebuilt on every update — write nothing there.

Every value below is read by the pipeline commands. One setting per line, `Name: value`, nothing
else on the line: a command reads the value as everything after the colon, trimmed. Change any of
them at any time.

**After changing anything here, rerun `install.sh`** — it reassembles `AGENTS.md` from the method's
rules plus this file, and `AGENTS.md` is what an agent loads automatically. Settings are also read
straight from here, so those take effect immediately; the conventions at the bottom only reach an
agent through `AGENTS.md`, and stay stale until you reinstall.

## Pipeline settings

```
Merge mode:        pr
Target branch:     main
Plan validation:   human
Ship confirmation: human
Story track:       auto
Flow threshold:    2
Design source:     —
Design skill:      —
Design tool:       —
Design validation: human
Test budget:       25
Test validation:   agent
Fix level:         critical
Critical fix loops: 2
Major fix loops:   1
Verification mode: record
Full suite:        execute-end
E2E stage:         ship
E2E scope:         story
E2E smoke:         —
E2E targets:       chromium
Build stage:       ship-if-route
Issue tracker:     github
Worktree root:     .worktrees/
Sandbox port base: 8000
Sandbox vars:      APSYS_APP_BASE_URL, APSYS_PUBLIC_BASE_URL, APSYS_CORS_ORIGINS, APSYS_ALLOWED_HOSTS
Sandbox schema:    alembic/versions/, alembic/legacy/, alembic/mirror/, alembic/portal/
Sandbox reset:     —
Intent source:     repo
Intent read:       —
Intent write:      —
Ops days:          7
Ops window:        —
Ops rollback threshold: —
Protected paths:   []
Production commands: []
Merge commands:    []
Merge resolve:     —
Eval model:        —
Eval config paths: []
Eval timeout:      600
CI review:         no
CI evals:          no
```

| Setting | Accepted values |
| --- | --- |
| Merge mode | `local` (squash-merged locally, no review platform) · `pr` (a pull request against the target branch) |
| Plan validation | `human` (a checkpoint blocks until you validate) · `autonomous` (the agent validates its own plan) |
| Ship confirmation | `human` (asked before any merge) · `automatic` |
| Design source | `internal` (the agent draws, using `Design skill`) · `external` (a brief goes to `Design tool`). Still `—` on a product with a user interface → `/ztp-design-system` sets it from the tool chosen there |
| Design validation | who approves a story's design before it is planned: `human` (a checkpoint blocks until you validate) · `agent` (the agent checks it against the story's criteria and the design system, and validates it itself) |
| Story track | `auto` (the story's complexity picks the lane) · `full` (always the six-phase pipeline) · `flow` (always `/ztp-flow`) |
| Flow threshold | complexity at or below which `auto` picks `/ztp-flow` |
| Test budget | tests per story, the only budget — a plan cannot raise it; a story that needs more stops |
| Test validation | who reviews the acceptance tests before any code: `agent` (the reviewer, fresh context) · `human` (a checkpoint blocks) |
| Fix level | `critical` (only blocking reviews trigger correction) · `major` (also correct majors); absent → `critical` |
| Critical fix loops | non-negative integer, maximum correction/review attempts triggered by a critical or blocked review per story; absent → `2`. `0` stops at the first blocking review |
| Major fix loops | non-negative integer, maximum correction/review attempts triggered by majors per story with `Fix level: major`; absent → `1`. `0` leaves majors in the report and proceeds to Ship |
| Verification mode | `record` (the implementer records what it ran; the reviewer checks the record instead of re-running) · `rerun` (the reviewer runs everything itself) |
| Full suite | when the whole unit suite runs: `execute-end` · `ship` · `both` |
| E2E stage | when the end-to-end suite runs: `execute-end` · `ship` · `ci` · `—` |
| E2E scope | what the ship's single run covers: `story` (the spec files the story's diff adds or changes, plus `E2E smoke`; an older `nominal` reads as `story`) · `full` (the whole suite — normally CI's job) |
| E2E smoke | the few spec files every ship also runs, comma-separated — sign-in and the core loop, nothing more. `—` means none |
| E2E targets | where the end-to-end suite runs during the story cycle — browsers (e.g. `chromium`), devices or simulators, platforms; `—` means the project's own default. Ship always runs them all |
| Sandbox port base | a story's port or instance number is this plus its story number (`s04` → 3004) — see the `story-sandbox` skill. `—` when the product listens on nothing |
| Sandbox vars | the configuration values that must point at the story's own resources (a web app's own URLs, a mobile app's API base URL…), comma-separated |
| Sandbox schema | paths whose change means a schema or storage-format change, so the story gets its own data, comma-separated |
| Sandbox reset | the command that resets and seeds the local data |
| Build stage | when the release build runs: `ship-if-route` (only when a route, a manifest or the packaging configuration moved) · `ship` · `review` · `ci` · `—`. In a compiled language the test command already compiles; this setting governs the release build (optimized binary, package, bundle) |
| Intent source | `repo` (`docs/intents/`) or `tracker` (canonical external record, local pointer); applies only to new changes on an existing product |
| Intent read / Intent write | exact commands for the chosen tracker; environment: `ZTP_INTENT_REF`, `ZTP_INTENT_FILE`. `—` disables that access |
| Ops days | positive number of days for a periodic report; a caller may supply N explicitly |
| Ops window | positive number of minutes after deployment to observe; `—` means undecided |
| Ops rollback threshold | explicit metric, comparator, value, unit and window; `—` means the rollback assessment is unavailable |
| Protected paths | JSON array of repo-relative glob patterns; a trailing `/` protects its subtree. `[]` explicitly protects none |
| Production commands | JSON array of regular expressions for commands that must be blocked under Claude Code; `[]` declares none |
| Merge commands | JSON array of regular expressions for merge commands. Capture the target as `(?P<branch>...)` or declare `Merge resolve`; an unresolved target blocks |
| Merge resolve | exact read-only command returning the target `feature/<id>` or `chore/<id>`; receives `ZTP_GUARD_COMMAND`. `—` requires a branch capture |
| Eval model | exact model chosen by the declared headless runner; `—` disables evals |
| Eval config paths | JSON array of existing repo-relative current rules/skills/hooks to overlay on each pinned task base; must be nonempty to run |
| Eval timeout | positive maximum seconds for each headless/check command |
| CI review / CI evals | `yes` or `no`; optional jobs disabled by default |

## Project profile

Settled once by `/ztp-architect`, read by every agent. What is written here is never asked
again, and a tool it does not name is never proposed — no browser test on a product that has
no browser.

```
Product type:       internal tool
Target environment: browser + android device
UI check:           browser via the built-in browser, on the local Docker stack (deploy-local.ps1); Android screens on a device, checked by the PO
E2E tool:           playwright
```

| Setting | What it says |
| --- | --- |
| Product type | from the PRD: `web app` · `mobile app` · `desktop app` · `api` · `cli` · `library` · `internal tool` · `system` · … |
| Target environment | where the product runs and is checked: `browser` · `ios simulator` · `android emulator` · `desktop` · `terminal` · `server` · `device` · … |
| UI check | how a screen is opened and looked at, e.g. `browser via <tool>`, `ios simulator + screenshot`. `—`: the product has no user interface — no screen is opened, no mockup is drawn |
| E2E tool | the end-to-end tool the `E2E` command runs, e.g. `playwright`, `detox`, `maestro`, `ctest`, `pytest`. `—`: none |

## Project commands

```
Package manager:   uv
Test:              uv run pytest -m "unit and not slow and not browser"
Test focused:      uv run pytest {files}
Typecheck:         uv run mypy --strict --ignore-missing-imports --follow-imports=silent app/application/idempotence/__init__.py app/application/mobile_batch/__init__.py app/domain/services/mobile_cursor.py app/domain/repositories/idempotency.py app/core/production_config_validation.py app/domain/repositories/document_counter.py
E2E:               uv run pytest -m browser
Build:             docker build --target intranet -t apsys-qr-intranet .
Deploy:            —
Smoke test:        —
Rollback:          —
Deployment logs:   —
Error tracking:    —
Performance signals: —
Usage signals:     —
Secret scan:       —
Review history:    —
Eval runner:       —
Eval check:        —
CI review runner:  —
```

A command left at `—` is one the agents cannot run: they say so rather than guess one.
`Test focused` runs only the given test files: `{files}` is replaced by their paths
(e.g. `pnpm vitest run {files}`). Left at `—`, the agents run `Test` followed by the paths.
`Deploy`, `Smoke test` and `Rollback` are filled by `/ztp-architect` when they are commands; a
manual step stays `—` here and is described in `docs/deployment.md`.

Observability is optional: `/ztp-setup` offers deployment logs and error tracking without
requiring them. `/ztp-ops` supplies its UTC windows/release as `ZTP_OPS_*` environment values
(see the command); the declared wrappers must support them or return filterable evidence.
With `--hooks`, `Secret scan` is required to commit: it must scan the exported staged blobs
at `ZTP_SCAN_DIR` and exit nonzero on a secret or an error. The hook runs it from the repo
root and never prints scanner output. `—` blocks commits rather than skipping the scan.
Guard arrays are declarations, not guessed defaults; review them before enabling hooks.

Headless contracts and CI activation are documented in DOC.md. `Eval runner` receives
`ZTP_EVAL_TASK`, `ZTP_EVAL_RESULT`, `ZTP_EVAL_MODEL`; `Eval check` also receives
`ZTP_EVAL_WORKTREE` and `ZTP_EVAL_ACCEPTED`. Both run with the replay as cwd. The checker
command/script must be trusted and outside the replay; use `ZTP_EVAL_SOURCE` to locate it.

## Project conventions

Produit existant (v1.2.1), cartographié le 2026-11-30 : on s'y conforme, on ne le réécrit pas. Détail : `docs/architecture.md`.

- **Stack** : Python ≥ 3.11, FastAPI + Jinja2, SQLAlchemy 2, MariaDB 11.4, Alembic, uv ; app Android Kotlin dans `mobile-android/` (construite et signée par le propriétaire seul).
- **Couches, dépendance à sens unique** : présentation (`app/web/routes/`, `app/api/routes/`) → application (`app/application/<domaine>/`) → domaine (`app/domain/`). `app/core/` = configuration, sécurité, session, base, `uow.transaction`. Jamais de `commit()` dans une route ni dans un repository : le cas d'usage applicatif possède la transaction.
- **Une règle métier, un seul endroit** : web et mobile appellent la même règle du domaine ; une variante `_mobile` d'un cas d'usage ne recopie pas la règle.
- **Permissions côté serveur**, déclarées dans `app/domain/permissions.py`, vérifiées par `require_web_user` / `require_api_user`.
- **Contrats figés** : les valeurs de `app/domain/constants.py` et les champs JSON des routes mobiles et portail sont comparés par l'APK installée — on ajoute, on ne renomme ni ne supprime.
- **Schéma** : Alembic est la seule source ; migrations additives uniquement ; jamais au démarrage de l'app.
- **Pas de god file ni de god route** : un nouveau domaine = un nouveau module ; ne pas faire grossir `rma.py`, `settings.py`, `product.py` (routes), `MainActivity.kt` ou `mirror_sync.py`.
- **Langue** : code en anglais ou français selon le module existant ; noms de cas d'usage, commentaires, docstrings et documentation en français.
- **Secrets** : jamais dans un fichier versionné ; les `.env*` réels sont gitignorés, seuls les `*.example` sont suivis. Jamais d'IP ni de domaine réel dans un fichier suivi.
- **Versioning** : un bump touche 4 fichiers — `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md`, `uv.lock` ; la version s'attribue au merge.
- **Commits** : `type(scope): résumé en français` (`feat`, `fix`, `test`, `docs`, `chore`) ; bump : `chore(version): X.Y.Z — …`.
- **Tests** : dossier plat `tests/`, voir la règle de zone ; la suite complète (`uv run pytest`, ~1 h 15) exige Docker Desktop démarré, et ne se lance jamais en parallèle d'une autre suite testcontainers.

### Zone rules

| Zone | Paths | Rule | Summary |
|---|---|---|---|
| web-routes | `**/app/web/routes/**` | .claude/rules/web-routes.md | CSRF puis permission, un seul cas d'usage, redirection après POST, jamais de commit |
| api-routes | `**/app/api/routes/**` | .claude/rules/api-routes.md | Contrat JSON de l'APK figé, `ApiError`, idempotence des écritures rejouables |
| application | `**/app/application/**` | .claude/rules/application.md | Verbe français, variante `_mobile` qui partage la règle, `Resultat*`, un seul commit, journal `status_changed` |
| domain | `**/app/domain/**` | .claude/rules/domain.md | Libellés figés de `constants.py`, règles pures, repositories sans commit |
| migrations | `**/alembic/**` | .claude/rules/migrations.md | 4 arbres, additif uniquement, piège de la base archive |
| tests | `**/tests/**` | .claude/rules/tests.md | Nommage, fixtures `conftest`, MariaDB via `conftest_mariadb`, marqueurs, `AC1 — …` |
