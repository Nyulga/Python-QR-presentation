# Review — Story s16-fix-backup-retry

> Fresh-context review. Each issue classified: critical / major / minor.
> Diff reviewed: `git diff main...feature/s16-fix-backup-retry` (4c115f1 frozen acceptance tests, 6f0f81f fix)

Review status: complete
Reviewed head: 6f0f81f215732435401eba1361c76234a48e2c30
Review scope: story

Work source: `docs/tickets/s16-fix-backup-retry.md` (GitHub #96). Plan: `docs/plans/s16-fix-backup-retry.md` (track: flow, "Verified facts" = research).

## Fix history

| Attempt | Trigger | Before | After | Status | Duration / evidence |
| --- | --- | --- | --- | --- | --- |

Fix level: critical
Critical fixes used: 0 / 2
Major fixes used: 0 / 1
Fix action: none

## Plan compliance
- [x] The code does what the plan specifies — task 2: consecutive-failure counter, `errors > 0` and counter < 12 → `sleep 300`, otherwise counter reset + `sleep 86400`; task 3: one paragraph in `docs/PROD_CHECKLIST.md` §backup. Two deliberate deviations, see m1.
- [x] Run interdicts respected — image, `read_only`, `cap_drop`/`cap_add`, volumes, fail-fast probe, dumps, retention, offsite copy unchanged (the diff touches only lines after the probe and the final `sleep`); no other compose service touched; `app/` and `tests/test_backup_compose.py` untouched; every new shell `$` written `$$` (names inside `$$((...))` need none).

## Anti-hallucination
- [x] No invented API/function/import — only shell builtins (`[`, `$((...))`, `echo`, `sleep`); the test uses `yaml`, `gzip`, `subprocess`, already used by `tests/test_backup_compose.py`.
- [x] No plausible-but-wrong value or logic — the retry condition depends on the global `errors` (incremented by any of the 5 databases, `docker-compose.yml:363-436`), not only on main: the test reviewer's partial-failure note is closed by reading `docker-compose.yml:474`. Success resets the counter (`:477`); the cap resets it (`:486`). 300 s / 12 match the ticket. Persistent partial failure has a cost, see m2.
- [x] The code matches what it claims (comment and PROD_CHECKLIST text consistent with the behavior: 11 retries, `n/11`, then 24 h).

## Rules compliance
- [x] Repo conventions followed (French comments, no secret, no real IP/domain, compose escaping).
- [x] `docs/review-rules.md` absent — no project rule applied.
- [x] No accepted ADR contradicted — `docs/decisions/` is empty.
- [x] Only the tools the project profile names — no E2E (`E2E tool: —`), no screen.
- [x] Design system — not applicable (no UI).

## Tests
- [x] `ztp-gate verif-clean s16-fix-backup-retry` exit 0 — `docs/verif/` holds only `s16-fix-backup-retry.md`.
- [x] Verification record checked: `ztp-gate verif-current` exit 0, `Tree: 17f4ab48…` = tree of HEAD, `Verification status: complete`, all exit codes 0 → taken as proof (`Verification mode: record`), not re-run: focused `uv run pytest tests/test_backup_compose_retry.py tests/test_backup_compose.py` 7 passed; `Test` (`uv run pytest -m "unit and not slow"`) 1875 passed; `Typecheck` (`uv run mypy --strict --ignore-missing-imports --follow-imports=silent …`, 6 files) no issues. `E2E: —` not run; Build not run (`Build stage: ship-if-route`, no route/manifest/packaging moved).
- [x] Freeze held: `ztp-gate tests-frozen` exit 0; `ztp-gate acceptance-tests` exit 0.
- [x] One test per acceptance criterion, named by its id (AC1, AC2); 2 / 25. AC2 marked `slow` (~10 s) per the tests zone rule — it runs in `-m unit` and the full suite, not in the `Test` grid.
- [x] Spot check (only `tests/test_backup_compose_retry.py`, via `Test focused`):
  - retry condition neutralized (`docker-compose.yml:474` `-gt 0` → `-gt 99`) → 2 red (AC1, AC2);
  - post-cap reset neutralized (`docker-compose.yml:486` counter reset replaced by a no-op) → 1 red (AC2).
  Restored each time, `git diff --exit-code` clean.
- [x] No test made redundant; the 5 existing YAML tests stay relevant.

## Regressions
- [x] No impact on existing code paths — only the loop tail of `apsys-backup` changes; a successful cycle still sleeps 86400 as before; offsite branch unchanged; watchdog (`app/main.py` `_check_backup_freshness`, 26 h) untouched and only sees fresh dumps sooner.

## Findings
- m1 — minor — `docs/plans/s16-fix-backup-retry.md` (task 2) — the plan still says log `BACKUP RETRY n/12`; the code logs `n/11` (plan owner's AC2 reading, intentional) and adds an unplanned `BACKUP RETRY ABANDON` line (`docker-compose.yml:484`). Harmless; the plan wording travels in the PR out of sync with the code. — open
- m2 — minor — `docker-compose.yml:474` — per the ticket ("au moins une base en ECHEC"), a persistent partial failure (e.g. remote mirror `MYSQL_MIRROR_HOST` down for days) now yields up to 12 full dump sets per day instead of 1 (distinct `%H%M` timestamps, 7-day retention): about 12x local backup volume and 12 error cycles per day during such an incident. Bounded and per spec; informational before deploy. — open
- t1 — minor (tests-mode note) — `tests/test_backup_compose_retry.py:130` partial-failure coverage — closed: the code conditions on `errors`, verified at `docker-compose.yml:474`. The frozen test still does not exercise a non-main failure (accepted).

## Not verified
- The real container: compose's `$$` interpolation was proven only by the test harness's `$$`→`$` emulation, not by `docker compose config` nor a running `apsys-backup`. Human gesture on the NAS after `sudo docker compose up -d apsys-backup`: `sudo docker compose logs apsys-backup` shows `main OK`; to prove the retry, stop `db`, restart `apsys-backup`, observe `BACKUP MAIN ECHEC` then `BACKUP RETRY 1/11 dans 300 s`, start `db` again, and within 5 min see `main OK`.
- The NAS-restart scenario itself (backup starting before MariaDB) — only simulated by the stubbed `mariadb-dump`.
- Real `mariadb-dump`, `gzip`, `sleep` from the container image — stubs and Git Bash on Windows were used.
- Disk headroom on the `app-backups` volume for the m2 worst case — not measured.

## Verdict
Max severity: minor
Ship allowed: yes
