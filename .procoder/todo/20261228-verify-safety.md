# fix(glossary): verify must not trust a dead model or an invented spelling (#383 #384 #396)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: glossary_verify.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-verify (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix audit items 31 (#383, names marked verified while the model server is down), 32 (#384, text that was not a wiki candidate is auto-written, with raw disambiguators) and 45 (#396, one failed alias request disables alias ranking for 30 days). The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

**Outcome:** all three audit items are fixed in `glossary_verify.py`, with failing-before tests in `tests/test_verify_safety.py`; the full Python suite and the procoder gate pass on the worktree. No version bump.

### What changed

- `glossary_verify.py`
  - `_verify`: an adjudication carrying `unavailable: True` (backend unreachable, empty reply, or no decodable JSON) is now left pending instead of entering `done`/`apply_results`; it is counted in `pending` and the next run retries it. A mixed run still writes only the terms that actually received an answer.
  - `_canonical_title`: reuses `glossary_acquire.normalize_title` to strip a wiki disambiguator or subpage from every canonical.
  - `write_decision(..., candidates=None)`: returns `not-a-wiki-candidate` when a supplied candidate list does not contain the normalised canonical; `apply_results` passes each term's offered candidates from `_verify`. `_verify`'s report uses the same candidate-aware decision and normalised canonical, so `applied`/`escalated` match what is written.
  - `_fetch_aliases_checked` / `fetch_titles`: an incomplete redirect index or failed alias chunk still returns titles for the current run but is not cached; a cache read also requires a complete `aliases` map, so an old alias-less cache is refreshed.
- `tests/test_verify_safety.py` (new): invented names/lines covering #383 (dead/non-JSON model stays pending, mixed run keeps only the failed term pending), #384 (invented canonical flagged, disambiguated candidate written normalised, disambiguator that equals the term is a no-op, both through `apply_results` and `verify`), #396 (failed alias index, partial alias map, legacy cache without aliases).
- `tests/test_resumable_verify.py`: updated the old undecodable-reply expectation from no-match to pending (#383).
- `tests/test_glossary_bakeoff.py` and `tests/test_write_json_atomic.py`: cache fixtures updated to the complete cache shape with `aliases`; the byte-assertion now expects `aliases`.
- `changelog.d/verify-safety.md`: user-visible Fixed entries for #383, #384, #396.

### Existing data affected

- **#383:** Already processed episodes/subtitles are untouched; existing glossaries that were wrongly marked `verified` during a past outage are not auto-cleaned (re-run verify with `--force` to re-check them). Unavailable answers were never journaled, so no stale journal entries.
- **#384:** Existing `names`/`phrases` entries that already hold a raw disambiguator or invented canonical are not repaired or removed; processed episodes/subtitles are untouched.
- **#396:** Existing glossary files are untouched. Old wiki-cache files with no `aliases` map are ignored and refetched on the next `fetch_titles`; an incomplete fetch leaves no new cache file and is retried next run.
- **Version:** no version bump (`pyproject.toml` unchanged).

### Evidence

- Before the fix, `tests/test_verify_safety.py` failed on all 11 tests (dead model returned `checked == 2`; `apply_results` had no `candidates` keyword; invented canonical applied; alias-failed cache file existed; partial alias map cached). After the fix:
  - `.venv/bin/python -m pytest tests/test_verify_safety.py -q` -> `11 passed`
  - `.venv/bin/python -m pytest -q` -> exit 0, full Python suite passed (one skipped test, no failures; thread-trace warnings from existing `test_repair_transport_retry.py` only)
  - `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0: `7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 273 hygiene finding(s) (0 blocking)`
  - `procoder format .procoder/todo/20261228-verify-safety.md` via temp file -> already formatted (re-run after adding this Result; see command output in session)
  - `git diff --check` -> clean
- Criterion review: each issue has a test that failed before and passes now (`tests/test_verify_safety.py`); Result states per-issue changes and existing-data effects; no version bumped.

### Escalations

- **Outside Owns:** `tools/glossary_consequences.py` calls `write_decision` without a candidate list, so its production-policy scoring can still classify a non-candidate canonical as a write; it needs the candidate data threaded in to mirror #384 fully. No production write path is affected.
- **Outside Owns:** the new flag reason `not-a-wiki-candidate` is not in `glossary_acquire.REVIEW_PRIORITY` or `WRITE_BLOCKED_REASONS`; it still appears in the review queue (sorted after known reasons), and a human `y` on a non-candidate expansion is currently refused by `accept_effect` rather than applied as an additive write. That default is safe; the maintainer can decide whether to add the reason to those lists.
