# chore: remove unreferenced code

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: common.py, decisions.py, generate.py, glossary_acquire.py, settings_connections.py, review_users.py, review_auth.py, publish_gate.py, review_requests.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b409, branch chore/unreferenced-code from origin/main. Fix GitHub issue #409 (remove unreferenced code). Recheck every name against current main, and keep anything used by the branches feat/subtitle-download (#271), the community glossary work (#293) or feat/publish-backfill (#294). Do not push. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] High-confidence items with no caller on main or on those branches are removed, and the test suite passes.
- [ ] Each medium item is removed or annotated.
- [ ] `review_users.py reset-admin` still works.

## Evidence

## Result

Done on `470e02e0`, not pushed. Two names in issue #409 have gained callers and stay; the rest of the high-confidence list is removed. No behaviour change is intended.

### What changed

- `common.py`: removed `built_subtitle_exists` and `stale_version_stamp`; dropped the mention of the latter in `superseded_stamp`.
- `generate.py`: removed `_stored_words_usable`; a docstring now points at `common.stale_tiers`.
- `settings_connections.py`: removed `NAT64_PREFIX` (`NAT64_PREFIXES` stays).
- `review_users.py`: removed the unreachable fallback in `_set_password`.
- `review_auth.py`: removed `Forbidden`.
- `decisions.py`, `glossary_acquire.py`: removed `promote` and its mention in `_is_curated`.
- `publish_gate.py`: kept `_FAIL_RULES` / `_finding` / `fail_findings` / `regressions`, with a comment that they are for a re-pass stage and only tests call them.
- `review_requests.py`: kept `request_shows` and `shows`, with a comment that it is an operator command.
- `tests/test_common.py`, `tests/test_decisions.py`: removed the tests of the removed functions; the `record(promoted=...)` test now passes literal values.

### Kept, against the issue's list (**verified** by `git grep -w`)

- `decisions.removal_matches_card`: called at `review_server.py:1624` on main.
- `generate.parked_sidecars`: called at `generate.py:1258` on `origin/feat/subtitle-download` (#271). Its tests stay.

### Why `promote` went rather than being annotated

No code calls it, and no code passes `promoted=` to `decisions.record` (**verified** by grep). Show-wide fixes are edited on the Glossary page (`review_glossary.py:201`). That this supersedes the planned promotion is my judgement.

### Evidence

- Callers: whole-word grep of main, `feat/subtitle-download` and `feat/publish-backfill` (local and origin), `feat/glossary-download`, `feat/glossary-names`, `research/community-sharing-design`, `plan/epic-community-sharing`; then the added lines of every unmerged local and origin branch for the removed names. No other caller.
- Project venv (Python 3.13), `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q`: exit 0.
- `python -m pytest -q tests/test_review_users_cli.py` (`reset-admin`): 10 passed.
- `ruff check .` passed; `ruff format --check` passed on the changed files.
- `procoder check --paths-from <(git diff --name-only origin/main -- '*.py')`: 11 clean, 0 blocking, exit 0.
- Committed with hooks on.

### Escalations

1. My seat has no grant for `GITHUB_PAT` (403). I read #409 and #293 from the public API without a token.
2. `decisions.record` still takes `promoted`, which now has no producer. Left in place: stored decisions carry the field, and removing the parameter is beyond #409.
3. The full run prints a thread warning from `tests/test_repair_transport_retry.py:267` (`IndexError` in the test's fake server). The run still passes; this change does not touch that file.
4. No `changelog.d` fragment: nothing a user would see changes.
