# fix(review): never lose saved review work (#354 #355 #356)

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: the two critical audit items about losing review work, wanted before 0.6.0.
Owns: decisions.py, unresolved.py, review_server.py, review_apply.py, review_auth.py, review_record.py, common.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-reviewdata (worktree, from origin/main, which includes #270)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #354, #355 and #356 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. #270 just added card rulings, card removals and Apply records to the decision store: the same protection must cover them. Invariants: a store or queue that cannot be read is never treated as empty or overwritten (keep the damaged file and say so to the reviewer); no row appended by the pipeline is lost when the page saves. Fix at the shared read/write helpers, not per caller. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit (leave staged if the hook times out).

**User pre-approval (2026-11-20, standing):** extra review rounds are approved, past two rejections too.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether existing stores or queues are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=90812d57e1b014723eb90cddc4b8192bc7398b602571c1fb36d2f1bc45c1b9df -->

Head: 980937bb5c78c1af45277e4264fda5e8ee708f50
Criteria sha256: 854bf738e89251cb71cedd44f6ef005b6fd87d100282896071dbc3e24364c787

- reviewer: dubtitlerr-reviewer; review_sha 980937bb5c78c1af45277e4264fda5e8ee708f50; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-review-data/reviewer-980937b.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha 980937bb5c78c1af45277e4264fda5e8ee708f50; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-review-data/critic-980937b.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540175538/job/162555665118 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540175538/job/162555664614 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540175538/job/162555665201 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162555961943                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178719/job/162555657740 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657518 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657605 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657140 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657826 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657842 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52540178601/job/162555657567 |

<!-- close-gate:end -->

## Result

**Outcome:** #354, #355 and #356 are fixed on `fix/review-data`, each with regression tests that failed before the fix; the Python suite and the procoder gate pass. No version bump. Critic's findings F1 to F4 on `f8d21f7` are fixed; F5 needed no change and its leftover is under Escalations.

### What changed

- `decisions.py`
  - #355: added `StoreError` and `load_strict()`: an absent store still loads as `{}`, but a file that exists and cannot be read, parsed, recursed or shaped as a JSON object raises instead of returning `{}`. Tolerant `load()` keeps returning `{}` for readers and now logs the damaged path to stderr.
  - #355: `save()` fsyncs the temp file and directory before/around `os.replace` and keeps the previous file as `<show>.json.prev` on each successful overwrite; failed saves still leave the old store and no temp debris.
- `review_server.py`
  - #355: every decision-store write path now uses `load_strict()` and returns an error instead of saving over a damaged store: `handle_episode` refresh, `handle_decide_batch`, `handle_shared_decide`, `handle_lines` (card rulings and line removals), `handle_declare` (checked-lines record), `handle_restore` (removals/restores), `handle_discard`, and `handle_apply` (refuses before applying through `decisions_for(strict=True)`, and its Apply-record save is strict too).
- `review_apply.py`
  - #355: the Apply CLI loads through `decisions_for(strict=True)`, refuses an episode whose store cannot be read and leaves the store untouched, and its Apply-record/pending-restore write-back now uses `load_strict()` and reports the failure.
- `unresolved.py`
  - #354: `items()` reads the queue as bytes and decodes each line separately, catching `UnicodeDecodeError` per line, so a tail cut inside a multi-byte character skips only that line and never raises for file content; every intact row is returned and later `record()` appends on a fresh line.
  - #355: `unresolved.py --review` (`_record_verdict`) uses `decisions.load_strict()` under the show lock, prints `NOT SAVED: ...` and leaves the damaged store byte-for-byte unchanged and the queue row unresolved.
  - #356: added `locked(stem)` (one flock lock file beside the queue), and `record`, `resolve`, `reopen` and `resolve_many` hold it across their append or read-modify-replace.
- `docs/wiki/Reference.md`, `changelog.d/review-data.md`: documented strict write loading, `.prev`, per-line queue decoding and the queue lock; added Fixed changelog entries for the three issues.
- Tests: new coverage in `tests/test_decisions.py`, `tests/test_unresolved.py`, `tests/test_review_server.py`, `tests/test_review_all_lines.py`, `tests/test_review_apply.py` (invented names/lines only). `tests/test_export_subtitles.py`'s per-episode failure test now raises a simulated per-episode read failure instead of relying on a torn multi-byte queue, because #354 intentionally makes that queue tolerated.

### Critic findings

- **F1:** `decisions_for()` gained `strict=`; both Apply paths use it instead of gating on `os.path.exists`, so a symlink loop or unreadable directory now refuses and a truly absent store still applies. `load()` is now `load_strict()` plus the stderr log. The stub in `tests/test_review_all_lines.py` was made to honour `strict`; its assertions are unchanged.
- **F2:** `resolve_many(stem, [])` returns without rewriting the queue.
- **F3:** `save()` sets the store and `.prev` to `SIDECAR_MODE` (0664).
- **F4:** a queue lock that cannot be taken is logged to stderr, once per lock file per process; the write still happens.

### Existing data affected (per issue)

- **#354:** Upgrading rewrites no queue, but the first verdict saved on a queue with an already-torn line drops that line (see Escalations). A queue that already has a torn multi-byte line becomes readable: intact rows are returned, that damaged line is skipped, and later pipeline appends still land as new intact rows. `/api/episodes`, `/api/shared`, repair and publishing no longer fail the whole library/episode for that damaged line.
- **#355:** Existing stores need no migration. A store that exists but is damaged now blocks a write with an error and stays byte-for-byte unchanged (previously it was read as `{}` and overwritten). The first successful save after upgrade creates one `.prev` copy; older stores have none until then. Card rulings, removals, restores and Apply records live in the same store and get the same protection. Readers still load tolerant `{}` from a damaged store, now logging it.
- **#356:** Existing queue rows are unchanged; writers create a `<queue>.lock` sidecar beside the queue. Saves now preserve rows appended by the pipeline during the read-replace window; no migration is needed.
- **Version:** no bump (`pyproject.toml` unchanged).

### Evidence

- Criterion 1, first round: the selected new tests failed before implementation (`16 failed`), then passed (`16 passed`).
- Criterion 1, critic fixes: `tests/test_decisions.py`, `test_review_apply.py`, `test_review_server.py` and `test_unresolved.py`, run against an archive of `f8d21f7`, gave `7 failed, 295 passed` (the 7 new cases: store mode, CLI symlink x2, Apply symlink x2, empty `resolve_many`, lock warning). The truly-absent guard test passes on both.
- Criterion 2: see the per-issue section above; `git diff <merge-base> -- pyproject.toml web/package.json` is empty.
- Criterion 3, suite: `PYTEST_XDIST_AUTO_NUM_WORKERS=6 .venv/bin/python -m pytest -o addopts="" -n auto` -> `7710 passed, 1 skipped`. A later format-only edit to `tests/test_review_all_lines.py` was rechecked with that file alone (`60 passed`).
- Criterion 3, gate: every file changed since the merge base with `origin/main`, passed to `procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 0 out of scope, 216 hygiene finding(s) (0 blocking)`.

### Escalations

- **Torn queue lines are still dropped on rewrite** (critic F5, info, predates this task): `resolve`, `reopen` and `resolve_many` rewrite the queue from the rows that parse, so an already-torn line is removed. It was unreadable before, but this is short of the task's "keep the damaged file" invariant. Whether to preserve such lines (a follow-up issue) is the lead's call.
- **Pipeline readers stay tolerant:** `mux.py:703`, `mux.py:1109` and `repair.py:1637` call `decisions_for` without `strict`, so with a damaged store they log to stderr and carry on as if it were empty. The store is not written. They are outside `Owns:` and unchanged; whether they should refuse instead is the lead's call.
- **Branch is behind `origin/main`** (8 commits at the start of this round); not rebased or pushed.
