# Review — Story s17-fix-double-soumission

> Fresh-context review. Each issue classified: critical / major / minor.
> Diff reviewed: `git diff main...feature/s17-fix-double-soumission` (main = `bb4bc66`, head = `bf862d0`), story scope.

Review status: complete
Reviewed head: bf862d0
Review scope: story

## Fix history

| Attempt | Trigger | Before | After | Status | Duration / evidence |
| --- | --- | --- | --- | --- | --- |

Critical fixes used: 0 / 2
Major fixes used: 0 / 1
Fix action: none

## Plan compliance
- [x] The code does what the plan specifies, nothing more — tasks 1-5 present (outillage, tests gelés, verrou `app.js`, `live-forms.js` sans resoumission, `?v=`). Task 6 ticked while the full suite was not run (F3).
- [x] Run interdicts respected — nothing under `app/web|api|application|domain`, `alembic/`; `Dockerfile` unchanged; `playwright` in `[project.optional-dependencies].dev` (`pyproject.toml:47-49`), absent from `[dependency-groups].dev`; no CSS changed, no class created (`ds-alert ds-alert-error` exist, `components.css:397,409`); only `base.html` `?v=` touched; no GET lock; `.claude/` and `AGENTS.md` untouched; frozen file untouched.
- Declared deviations, judged acceptable: (1) `pageshow` re-enables only buttons marked `data-verrou-desactive` — stricter than the plan, avoids re-enabling buttons disabled on purpose; (2) GET `data-live` forms no longer fall back to `submit()` on failure — no GET `data-live` form exists (`grep`: only 3 POST forms in `settings/_clients_body.html:47,62,82`), so theoretical; (3) the "already sending" check precedes `defaultPrevented` (`app.js:410-415`) — harmless, it only adds a `preventDefault` on an already-locked form.

## Anti-hallucination
- [x] No invented API/function/import — `event.submitter`, `HTMLFormElement`, `form.elements`, `isConnected`, `pageshow`/`event.persisted`, `route.abort("connectionfailed")`, `sync_api.sync_playwright` exist; `playwright 1.65.3` installed, requires `greenlet` only (metadata read), `uv lock --check` consistent.
- [x] No plausible-but-wrong value or logic — disabling at the next tick keeps the submitter pair (entry list built synchronously during submit; proven by M3 below). `formmethod` honoured. Downloads: every `Content-Disposition` response in `app/web/routes/` sits on a GET route (checked), so no POST leaves the page locked after a download.
- [x] The code matches what it claims to do.

## Rules compliance
- [x] Repo conventions followed (French comments, no god file, `Test` / `E2E` settings edited as the plan decided).
- [x] `docs/review-rules.md` absent — no project rule applied.
- [x] ADR 001 respected (Playwright Python, minimal page, extra `dev`, marker `browser`, CI `playwright install`).
- [x] Tools: `E2E tool: playwright` is introduced by this story on PO decision (ticket, ADR 001) — the profile is updated, not bypassed.
- [x] Design system: only existing alert classes; message rendered (`.ztp/evidence/…/ac2.png`, looked at: red alert above the form, button usable). No `docs/designs/` (no new screen).

## Tests
- [x] `docs/verif/` holds only `.md` records (`find … ` printed nothing).
- [x] Verification record: `Tree: ded065f…` = HEAD tree (`git diff --quiet <Tree> HEAD -- . ':(exclude)docs'` → 0), but `Verification status: incomplete` (full suite stopped on PO order). Typecheck and ruff taken from the record (exit 0, after last edit). Re-run here, per caller scope: `uv run pytest tests/test_web_formulaires_double_soumission_browser.py tests/test_easter_egg_isolation.py tests/test_rbac_role_names_guard.py` → **39 passed**. Full suite (`uv run pytest`) **not run — PO decision 2026-12-08**.
- [x] Freeze held (`ztp-gate` absent, by hand): anchor `ef7b2cd` as supplied (French titles); `git diff --quiet ef7b2cd HEAD -- tests/test_web_formulaires_double_soumission_browser.py` → 0, blob `bccf55e3…` at HEAD.
- [x] One test per criterion, AC1-AC4, named and documented by id; 4/25 budget; selectors `data-testid` / role.
- [x] Spot checks (each on the frozen file only, restored from a copy, `git diff --exit-code -- app/static/js` clean):
  - M1 drop `preventDefault` on locked form (`app.js:412`) → 0 red; M2 drop button disabling (`app.js:421`) → 0 red; **M1+M2 (whole classic lock off) → 3 red (AC1, AC3, AC4)**. The two mechanisms back each other; together they are tested.
  - M3 disable the submitter synchronously → 1 red (AC4).
  - M4 alert shown on network failure only, silent on HTTP → 1 red (AC2) — `send()` clears the previous alert, so the HTTP-500 message is proven (closes tests-review finding B).
  - M5 restore `trigger.submit()` in `.catch` → 1 red (AC2). M6 keep the lock after failure → 1 red (AC2).
  - M7 remove the `data-live` in-flight lock (`live-forms.js:152,167`) → **0 red** (F1).
  - M8 neutralize `pageshow` → 0 red (expected: no test by plan, read in review).
- [x] No test made redundant.

## Regressions
- [x] Other submit handlers checked (`app.js` confirmations `:619-633`, `nameplate-editor.js:84`, inline `onsubmit` in `shortcuts/manage.html:130`, `live-forms` capture): all run before the document-level bubble listener; no other document-level submit listener registered after it; no other JS posts forms via `fetch`.
- [x] Full-suite omission judged: the diff touches only static JS, two `?v=` strings, the dev extra, CI and settings. No test asserts the `?v=` values; the tests reading `app.js`/`base.html` were run. The new browser tests do join the full suite (marked `unit` by `conftest.py:53-59`) and need Chromium — CI installs it; locally it is present. **No real risk from the omission**, beyond F2.

## Findings
- F1 — minor — `app/static/js/live-forms.js:152,167` — the in-flight lock of `data-live` forms (AC1 on the very forms of the ticket) is exercised by no test: M7 removes it, 4 green. Code read correct (submitter read before `verrouiller`, released on failure and on survival after swap). Frozen tests cannot change now; a human double-click on the clients screen covers it (see Not verified). — open
- F2 — minor — `README.md:218-219`, `tests/conftest.py:53-59` — browser tests are auto-marked `unit`, so the documented fast loop `uv run pytest -m "unit and not slow"` and `-m unit` now launch Chromium (errors where it is missing), contrary to the marker description "exclus de la boucle rapide". Only the `Test` setting excludes them. Residual of tests-review finding 3 (CI and `Test` parts closed). — open
- F3 — minor — `docs/plans/s17-fix-double-soumission.md:45,89` — task 6 ticked `[x]` and DoD says "suite complète verte", but the full suite was not run (PO decision; the record says so honestly). — open
- F4 — minor — `app/static/js/app.js:416-424` — a classic POST whose navigation is cancelled without leaving the page (Esc / Stop on a slow server) keeps the form locked until reload; only bfcache restore unlocks. Unplanned edge, UX only. — open
- Tests-review A (freeze anchor) — closed: explicit anchor `ef7b2cd` supplied, blob identical. Tests-review B — closed by M4.

## Not verified
- Full suite (`uv run pytest`): not run, PO decision 2026-12-08. CI will run it with Chromium.
- bfcache / `pageshow` re-enable: read only, no test. Gesture: submit a POST form, press "Précédent", the buttons must be clickable.
- Firefox: whether it restores a button's `disabled` state on Back without bfcache (known historical quirk) was not checked — unknown; only Chromium ran. Gesture: same "Précédent" check in Firefox if users use it.
- Real templates never rendered (minimal page, ADR 001): no `formaction` form (`product/attributes.html`, `manufacturing/finish.html`) submitted for real. Gesture: on the local Docker stack, use a `formaction` button and a named button (e.g. a status button) and confirm the right action runs once.
- Clients settings screen (`/settings/clients`): double-click "Ajouter" must create one client (F1); stop the app container then submit: the red message appears, nothing resent.
- Android app untouched by this diff.
- E2E (`uv run pytest -m browser`) and Build (`docker build --target intranet -t apsys-qr-intranet .`): at ship per `E2E stage: ship` / `Build stage: ship-if-route`. `Deploy`, `Smoke test`, `Rollback`: `—`, not run.

## Verdict
Max severity: minor
Ship allowed: yes
