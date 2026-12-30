# fix: review store and state tool leftovers

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: the files named in #432 and #427, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b432, branch fix/review-state-leftovers. GitHub issues #432 and #427 (read both). The unmerged split editor branches (feat/split-editor-api, feat/split-editor-page) also touch the review files: keep edits there minimal and report any item you skip because it would conflict.

## Acceptance criteria

- [x] Each fixed item has a test that fails without it.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=0f39da5fab13212588a8f02916d5ffbeca4f7c0ce521899ff356f4954ede03eb -->

Head: 42988fa31a9dceb1e60be21bb7c3275126353cb2
Criteria sha256: 4dde5cc959443ccd01184ce0defbd272b0a309c6002f2e1c56f21c11d2f4f158

- reviewer: reviewer; review_sha 42988fa31a9dceb1e60be21bb7c3275126353cb2; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-review-state-leftovers/reviewer-42988fa.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797264920/job/163425496666 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797264920/job/163425496777 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797264920/job/163425496432 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163425836360                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497778 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497671 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497681 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497593 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497261 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52797267865/job/163425497655 |

<!-- close-gate:end -->

## Result

Done: all the items in #432 and #427 are fixed, none skipped. Code commit e5d8256b on fix/review-state-leftovers, not pushed.

What changed:

- `decisions.py`: `locked()` raises `StoreError`, naming the lock file, when the directory or lock cannot be opened; errors from inside the block pass through (#432).
- `review_server.py`: `route_full` answers that `StoreError` as `{"error": ...}`; the shared page keeps it per show; `handle_episode` returns it, and the classic `/` page now prints a document's error line (it printed none before, for any error).
- `unresolved.py`: the queue `.lock` file gets `SIDECAR_MODE` whatever the umask; a non-owner still takes the lock (#432, critic nit N2 on 980937bb, `unresolved.py:148`).
- `state_store.py`: the export dry run skips the same `different` and `unreadable` destinations as `--apply` and counts both as mismatched, so `different` is no longer also counted in `would_write`; `_has_state_rows` includes `spend_entries` (#427).
- `common.py`, `tools/reapply_glossary.py`, `tools/reopen_for_signs.py`: one `common.vouched_path` in place of two copies (#427).
- `tests/test_review_state_leftovers.py`, `changelog.d/review-state-leftovers.md`: new.

Evidence (verified; venv = `../DubTitlerr/.venv/bin` first on PATH, `PYTEST_XDIST_AUTO_NUM_WORKERS=8`):

- Criterion 1: the new test file run on a `git archive origin/main` export: 15 failed, 2 passed. The 2 that pass guard the new code (a caller's own OSError is not relabelled; a non-owner still locks).
- `python3 -m pytest -n auto -p no:cacheprovider`: 8742 passed, 2 skipped (run before the squash; the code is the same).
- Criterion 2: `git diff --name-only origin/main...HEAD | procoder check --paths-from -`: exit 0, "61 hygiene finding(s) (0 blocking)". An earlier run blocked on an f-string query in `_has_state_rows`; replaced with literal queries.
- Split editor branches: `git merge-tree --write-tree` of HEAD with `feat/split-editor-api` and `feat/split-editor-page` (on the tree before the squash) lists the same conflicted files as `origin/main` with each (`repair.py`, `docs/review-api-v1.md`, and `docs/wiki/Reference.md` for the page branch). This task adds none.

Escalations (not changed, no issue item names them):

- `decisions.locked()` still creates its lock file 0o644, so a second UID in the group cannot take it; it now gets a refusal instead of a traceback.
- Critic nit N3: the warning `print` in `unresolved.locked` is still unguarded.
- Without the venv on PATH, three `publish_backfill` tests fail (`ModuleNotFoundError: pysubs2`), also on `origin/main`: `publish_subtitles.sh` uses the PATH `python3`.
- A dry run with `export --force` over a differing or unreadable destination still exits 1, though `--apply --force` exits 0 (already so for differing files; the new test pins it).
