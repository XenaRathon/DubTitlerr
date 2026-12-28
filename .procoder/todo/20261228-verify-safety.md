# fix(glossary): verify must not trust a dead model or an invented spelling (#383 #384 #396)

Status: closed 2026-12-28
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

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

Lead check 2026-12-28: reviewer PASS and critic PASS on 89e949df; CI green on PR #418. Residual is #417.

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

### Fix round after critic e70ffcdd

- **C1 (should-fix):** moved the `candidates` membership check in `write_decision` ahead of the `auto_writes` respelling check, so a high-confidence non-wiki respelling (`Zorvax` -> `Zorvaks`) and a same-token-count non-wiki expansion (`Zorvax` -> `Zorvaxus`) both return `not-a-wiki-candidate`; `apply_results` flags them with that reason and does not write them. Added tests for both shapes, including `blocked_kind` returning `respelling` for one-token terms so they stay queued.
- **C1 test expectation update:** `tests/test_glossary_blocked_expansions.py::test_the_report_counts_blocked_expansions_with_a_breakdown_only_when_off` now expects `D` (no wiki candidate) to be queued as `not-a-wiki-candidate` rather than counted/dropped as an expansion-guarded block; the remaining blocked expansion is Government's common-word flag.
- **C2 (nit):** `is_no_match` now normalises `canonical` with `_canonical_title` before testing it, matching `apply_results`; an empty-after-normalisation canonical such as `(anime)` is reported as `no_match` when `VERIFY_QUEUE_NO_MATCH=0`. Test added.
- **C3 (nit):** corrected the stale `unavailable` comments/docstrings in `parse_adjudication_checked` and `_adjudicate_llm` to say the term stays pending and is never passed to `apply_results`.
- **C4 (nit):** when `_fetch_aliases_checked` is incomplete, `fetch_titles` now hands the just-fetched partial aliases and page types to `wiki_metadata` for the current run (one-shot in-process handoff) instead of discarding them or reading stale cached metadata, while still leaving the disk cache unwritten so the next run retries. Tests added for a stale cache file and a partial alias map.
- **C6 (info):** `fetch_titles` ignores a non-dict JSON cache document (for example `[]`) and refetches instead of raising `AttributeError`. Test added.
- **C5/C7 (info):** left unchanged: the 80-page redirect cap is the intentional ceiling (One Piece's 31 pages stays below it), and the unavailable-all refusal keeps the documented exit-0 default unless `VERIFY_REFUSE_EXIT=1` and the note starts with `refused:`.
- **Existing data:** unchanged; no glossaries, processed episodes or subtitles are migrated or rewritten. The wiki cache on disk is still not written when aliases are incomplete; existing stale cache files are ignored by the fresh current-run handoff and refetched when expired.
- **Version:** still no bump.

#### Fix-round evidence

- Tests added first: `tests/test_verify_safety.py` initially showed 6 failures for the new C1/C2/C4/C6 cases, then passed after the code changes: `.venv/bin/python -m pytest tests/test_verify_safety.py -q` -> `16 passed`.
- Targeted suite: `.venv/bin/python -m pytest tests/test_verify_safety.py tests/test_glossary_verify.py tests/test_glossary_blocked_expansions.py tests/test_glossary_acquire.py tests/test_glossary_bakeoff.py tests/test_resumable_verify.py tests/test_write_json_atomic.py tests/test_glossary_hardening.py` -> `587 passed in 4.78s` (exit 0).
- Full Python suite: `.venv/bin/python -m pytest` -> `7518 passed, 1 skipped, 6 warnings in 88.44s` (exit 0).
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0, `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 91 hygiene finding(s) (0 blocking)`.
- `procoder format` on this task file via a temp file -> already formatted.
- **Residual escalation (outside Owns, `glossary_verify.py` scope):** `glossary_acquire.accept_effect` still treats a normal non-expansion canonical as `hard_fix` before looking at the reason, so a human `y` on the non-wiki respelling flag (`Zorvax` -> `Zorvaks`) would still write `hard_fixes['Zorvax'] = 'Zorvaks'`. The same-token-count non-wiki expansion (`Zorvax` -> `Zorvaxus`) is now refused because `is_expansion` is true and the reason is not in `WRITE_BLOCKED_REASONS`. Closing the remaining respelling case needs a guard in `glossary_acquire.py` (outside this task's Owns).

## Review

e70ffcd critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-verify-safety/critic-e70ffcd.json
criteria 3/3 met

1. [C1] `glossary_verify.py:911` — should-fix: write_decision checks auto_writes(term, canon) before checking candidates membership. For a high-confidence non-wiki respelling (Zorvax -> Zorvaks with candidates ['Zorvax', 'Zorvex']) or same-token-count non-wiki expansion (Zorvax -> Zorvaxus with candidates ['Zorvax']), write_decision returns 'respelling' instead of 'not-a-wiki-candidate'. apply_results flags it 'respelling-needs-review', hiding that it was not offered by the wiki, and glossary_acquire.accept_effect/record_decision (which trusts the flag per glossary_acquire.py:1080) turns a reviewer 'y' into a show-wide hard_fix (reproduced: hard_fixes={'Zorvax': 'Zorvaks'} and {'Zorvax': 'Zorvaxus'}). Contrast: a multi-word non-wiki expansion is flagged 'not-a-wiki-candidate' and refused on 'y'. Move the `if candidates is not None:` check before `if not auto_writes(term, canon):` and add tests for both cases (1-token non-candidates still stay queued via blocked_kind returning 'respelling').
2. [C2] `glossary_verify.py:2406` — nit: _verify computes no_match via is_no_match(a) on raw a['canonical'], while apply_results normalises via _canonical_title first. For canonical '(anime)' with confidence 'high', _canonical_title returns '': apply_results treats it as a no-match (flags 'no-match' when VERIFY_QUEUE_NO_MATCH=1), but with VERIFY_QUEUE_NO_MATCH=0 _verify reports no_match=0 (reproduced). Normalise canonical before checking is_no_match.
3. [C3] `glossary_verify.py:736` — nit: Stale docstring/comment at lines 602 and 736-738 still claim an 'unavailable' adjudication 'still reads as a no-match to apply_results, exactly as before; the flag only keeps it out of the journal'. Since #383, _verify leaves unavailable terms pending and never passes them to apply_results.
4. [C4] `glossary_verify.py:1925` — nit: When _fetch_aliases_checked returns complete=False, fetch_titles returns titles without caching, so _verify's follow-up wiki_metadata(api, show) (line 2315) either discards just-fetched page_types and partial aliases (no cache) or pairs fresh titles with an existing legacy/stale cache's metadata (reproduced: titles=['NewT'], meta=({}, {'OldT': 'entity'})).
5. [C5] `glossary_verify.py:1744` — info: _fetch_aliases_checked marks complete=False at the 80-page redirect cap, so any wiki with >80 redirect pages will never cache in fetch_titles and will re-fetch allpages, 80 redirect pages, and page_types on every run (One Piece is noted as 31 pages, well below 80).
6. [C6] `glossary_verify.py:893` — info: Sharp edge: candidates=None silently disables the wiki-candidate check (tools/glossary_consequences.py:77,170 already escalated by coder). Pre-existing: a non-dict JSON wiki cache (e.g. '[]') raises AttributeError at line 1892 (reproduced).
7. [C7] `glossary_verify.py:2364` — info: When all terms are unavailable, _verify returns note 'no adjudications (decision backend unavailable)' and refusal_exit(rep) exits 0 while leaving the glossary untouched on disk (verified with force=True as well).

e70ffcd reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-verify-safety/reviewer-e70ffcd.json
criteria 3/3 met

89e949d reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-verify-safety/reviewer-89e949d.json
criteria 3/3 met

1. [R1] `glossary_acquire.py:1035` — info: Residual outside Owns (already escalated by coder): accept_effect maps a human 'y' on the flagged non-wiki respelling Zorvax->Zorvaks (reason not-a-wiki-candidate) to 'hard_fix' because normal and not expansion are checked first, while the same-token-count non-wiki expansion Zorvax->Zorvaxus is 'refused'. Reproduced read-only. Nothing is auto-written and C1's requested check-order fix is complete; changing accept_effect needs glossary_acquire.py, which is outside Owns.
2. [R2] `tests/test_resumable_verify.py:279` — info: Removed/weakened-test audit: no test functions removed (def test_ counts unchanged in all four modified pre-existing test files). This test was renamed from test_an_undecodable_reply_gives_the_same_glossary_as_before_the_journal and its expectation updated from no-match flags to pending/unverified (flagged absent, verified empty, pending == len(TERMS), checked == 0). That change is required by #383, not a weakening. Other updates (cache fixtures gaining aliases in test_glossary_bakeoff.py and test_write_json_atomic.py) match the new complete-cache shape and keep exact cache assertions.
3. [R3] `tests/test_glossary_blocked_expansions.py:134` — info: Expectation update to note: with VERIFY_QUEUE_BLOCKED_EXPANSIONS=0, 'D' (mocked answer Monkey D. Luffy, which candidates() does not offer for single-letter D) is now queued as not-a-wiki-candidate instead of dropped as expansion-guarded, so blocked_expansions drops 2 -> 1 (common-word only). The test adds assertions on the flagged set and D's reason; queueing a non-offered canonical for review is consistent with #384 rather than a silent drop.

89e949d critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-verify-safety/critic-89e949d.json
criteria 3/3 met
prior findings: R1 confirmed, R2 confirmed, R3 confirmed, C1 fixed, C2 fixed, C3 fixed, C4 fixed, C5 confirmed, C6 confirmed, C7 confirmed

1. [C8] `glossary_verify.py:1879` — nit: When fetch_page_types returns {}, fetch_titles omits the 'page_types' key from the written cache (line 1936 'if page_types:'). wiki_metadata then logs 'wiki cache for <show> has no aliases/page_types yet; candidates rank by title alone until it refreshes' even on a freshly written complete cache (reproduced with empty page_types).
2. [C9] `tests/test_glossary_blocked_expansions.py:142` — info: Removed/weakened-test audit: 0 test functions removed (git grep -n 'def test_' counts are 196 on both origin/main and 89e949df across the 4 modified pre-existing test files). Updating test_the_report_counts_blocked_expansions_with_a_breakdown_only_when_off after C1 moved 'D' (candidates('D', titles) == []) from expansion-guarded to not-a-wiki-candidate, dropping blocked_expansions 2 -> 1 ({'common-word': 1}). That test no longer exercises the expansion-guarded bucket of _blocked_report end-to-end via verify(), though apply_results (candidates=None, line 63) and record_decision (line 150) still cover it. The rename/update in tests/test_resumable_verify.py:279 matches #383 and is not a weakening; cache fixture updates in test_glossary_bakeoff.py and test_write_json_atomic.py keep exact byte assertions.
3. [C10] `glossary_verify.py:1905` — info: The non-dict JSON cache crash from C6 is fixed (isinstance(c, dict) at line 1903; tested with '[]' and 'null'), while the candidates=None sharp edge remains (escalated separately for tools/glossary_consequences.py:77,170). Pre-existing: fetch_titles still catches only (OSError, ValueError), so a corrupt cache dict with non-numeric fetched_at (e.g. 'bad') raises TypeError and one missing 'titles' raises KeyError (reproduced).
4. [C11] `glossary_verify.py:1736` — info: _FRESH_WIKI_METADATA is one-shot: a caller that invokes fetch_titles on incomplete aliases without calling wiki_metadata (e.g. glossary_acquire.episode_admission_titles fallback at glossary_acquire.py:1231-1232) leaves an entry in module memory until the next call for that (api, cache) pair, and a second wiki_metadata call without re-calling fetch_titles falls back to any stale disk cache (reproduced: call #1 returned ({}, {'NewT': 'character'}), call #2 returned ({'OldA': 'OldT'}, {'OldT': 'entity'})).
