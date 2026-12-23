# feat(glossary): validate and merge shared community glossaries (#81, G1)

Status: open
Created: 2026-12-22
Type: code
Review: full
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
Reason: first build step of community glossary sharing (#81, design approved 2026-12-22). Downloaded files are untrusted and merged into hand-curated data, hence the full review.
Owns: community_glossary.py (new), tests/test_community_glossary.py (new), Dockerfile and Dockerfile.builder (only the line that copies Python modules, if the new module needs listing), changelog.d/ (one new fragment), .procoder/todo/20261222-community-glossary-merge.md (Result section only)
Checkout: worktree /home/xena/work/code/DubTitlerr-g1, branch `feat/community-glossary-merge`, from origin/main b41adcc

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first, then the brief `/home/xena/work/code/.team/briefs/20261222-community-build.md`. The repo is public: no personal names, local paths or keys.

Build a standard-library module with pure functions and no network code (downloading is a later task):

1. `validate_shared(raw: bytes)`: turn untrusted bytes into a shareable dict plus a list of what was rejected and why, or a clear error. Shareable keys only: `show`, `names`, `phrases`, `hard_fixes`, `wiki`, `wiki_scope` (without `deny`), `arc_aliases`, `arc_waived`, `initial_prompt`. Everything else is dropped and listed. Limits: 64 KiB, 2000 entries each for names, phrases and hard_fixes, term lengths 80/120/120 as `review_glossary.py` enforces them, prompt one line of at most 512 characters, wiki at most 300; no control or invisible characters; no backslash in names or phrases; no `hard_fixes` entry whose value equals its key ignoring case, and no two keys equal ignoring case. Wiki URLs pass the existing guards in `glossary_verify.py` (`normalize_api`, `_wiki_url_problem`, and the fetch guard for `wiki_scope.wiki`); reuse them, do not copy them, and make no network request.
2. `merge_into(local: dict, shared: dict)`: return the merged raw dict and a report (added, skipped, conflicts). It only adds. It never removes, renames or overwrites a non-empty local value or a local `hard_fixes` entry, keeps local order, keeps every local key it does not know, and does not mutate its inputs. `names`, `phrases`: append terms not already present ignoring case. `hard_fixes`: add keys not present ignoring case; a differing local value wins and is reported. `show`, `wiki`, `wiki_scope`, `initial_prompt`: fill only when the local one is absent or empty. `arc_aliases`, `arc_waived`: additive, local wins.
3. `share_copy(local: dict)`: the shareable form of a local glossary for publishing, with the number of names dropped. Drop a single-word name that is an ordinary English word (`glossary.is_ordinary_word`) unless it is in the file's `verified` list or the file is marked `_curated`; multi-word names stay. Never include review state, caches or any key starting with `_`. The output must pass `validate_shared`.

A past bug matters here: two writers once deleted curated entries (`glossary_verify.py:710-715`, `glossary_acquire.py:886-900`). Include a test with a local file holding curated fixes and terms where the shared file disagrees, and assert every local value survives exactly.

Check how Python modules reach the images (the Dockerfiles list them) and add the new one if it must be listed.

Gate, from the checkout: the new tests, then `PATH="$PWD/.venv/bin:$PATH" pytest`, then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Paste exit codes and last lines. Changelog fragment under `### Added`. One commit, no AI trailer, don't push. Format this task file. Leave the Evidence section empty and the boxes unticked.

## Acceptance criteria

- [ ] `validate_shared` enforces the shareable keys, limits, character rules and wiki URL guards, with a test per rejection and no network access.
- [ ] `merge_into` only adds, keeps unknown local keys and order, mutates nothing, and reports conflicts; a test shows curated local entries survive a disagreeing download unchanged.
- [ ] `share_copy` drops ordinary single-word names unless verified or curated, never includes review state, reports the count, and its output passes `validate_shared`.
- [ ] The module is standard library only and reaches the built images; one changelog fragment; the diff touches only Owns files.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

## Result

### What changed

- `community_glossary.py` (new): pure, network-free standard-library module. `validate_shared(raw)` enforces the shareable whitelist, 64 KiB body, 2000-entry caps, the editor's term limits through `review_glossary._text`/`_wiki`, control/invisible and backslash rules, `hard_fixes` duplicate/identity checks, `wiki_scope` rung/type validation and the existing `glossary_verify` URL guards, returning `(shared, rejected)` with field/reason records. `merge_into(local, shared)` deep-copies local, adds only missing entries and empty scalars, preserves local order and unknown keys, and reports `added`/`skipped`/`conflicts`. `share_copy(local)` whitelists shareable keys, drops ordinary single-word names unless `_curated` or in `verified`, returns `(shared, dropped_count)`, and self-validates its output.
- `tests/test_community_glossary.py` (new): 56 tests covering every rejection class, malformed/oversized input, wiki URL/fetch guards without network access, merge order/no-mutation/conflicts, the curated-glossary regression fixture, share-copy filtering/output validation, and the Dockerfile copy.
- `Dockerfile.builder`: added `community_glossary.py` to the `COPY` module list for the image. This checkout has no top-level `Dockerfile`.
- `changelog.d/community-glossary-merge.md` (new): `### Added` fragment.
- `.procoder/todo/20261222-community-glossary-merge.md`: this Result only; Evidence remains empty and boxes unticked.

### Evidence

- TDD RED: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_community_glossary.py -q` before implementation -> `ModuleNotFoundError: No module named 'community_glossary'`, exit 2.
- Acceptance criterion 1: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_community_glossary.py` -> `56 passed in 0.11s`, exit 0. Covers shareable keys, limits, character rules, hard-fix dedup/identity, both wiki guards (including no-network assertion and AST import check).
- Acceptance criterion 2: same run; `test_merge_only_adds_keeps_local_order_unknown_keys_and_reports_conflicts`, `test_merge_fills_empty_or_absent_scalars_and_containers`, and `test_merge_curated_local_glossary_survives_a_disagreeing_download_exactly` (uses the curated `glossaries/JUJUTSU KAISEN (2020) {tvdb-377543}.json` fixture) passed.
- Acceptance criterion 3: same run; share-copy tests passed, including `test_share_copy_drops_ordinary_single_words_and_review_state` and `validate_shared` round-trip with no rejections.
- Acceptance criterion 4: module imports only stdlib + local project modules (`test_module_imports_only_stdlib_and_local_project_modules`); `test_new_module_is_copied_into_the_builder_image` passed; one changelog fragment added; `git diff --stat origin/main...HEAD` lists only the Owns files listed above.
- Acceptance criterion 5: full suite `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6372 passed in 333.82s (0:05:33)`, exit 0. Gate: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0; last line: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 41 hygiene finding(s) (0 blocking)`.

### Escalations

None. No files outside `Owns:` were modified; `Dockerfile` does not exist in this checkout, so only `Dockerfile.builder` was updated. The unpushed branch was rebased onto current `origin/main` (2767cc1, dependabot merges) so the required `origin/main` gate covers only this task's files.

### Round 2

Fix pass on reviewer findings against `bc66faa`, branch `feat/community-glossary-merge` (not pushed). F9 was left alone as instructed (upstream `glossary_verify._wiki_url_problem`, outside Owns).

What changed:

- `community_glossary.py`: F1 `validate_shared` catches `RecursionError` and raises `ValueError("shared glossary nesting is too deep")`; F6 `json.loads(..., parse_constant=...)` rejects `NaN`/`Infinity`/`-Infinity`; F3 key labels in `rejected` go through `_safe_key` so lone surrogates are ASCII-sanitized; F2 `_wiki` now normalizes the URL and applies `_wiki_fetch_problem(..., ("https",))` regardless of `WIKI_ALLOW_HTTP` (shipped root URLs still validate through `normalize_api`); F4 `share_copy` compares `verified` with `_fold`; F5 `season_offsets` is bounded to `-10000..10000` and `uncovered_ok` episode numbers to `0..100000`; F8 merge matches `hard_fixes` values, `arc_aliases` keys and `arc_waived` entries after NFC/casefold folding while preserving local values/keys; F7 extracted shared bounded list/map helpers (`_bounded_items`, `_bounded_list`, `_bounded_map`), a cleaner dispatch table and shared list/map merge helpers (`_merge_target`, `_merge_unique_list`, `_merge_unique_map`), shrinking the module from 637 to 463 lines and removing all C901 complexity warnings without behavior changes beyond the fixes above.
- `tests/test_community_glossary.py`: added 15 Round 2 regression tests covering deep-list recursion, non-RFC constants, lone-surrogate rejected labels, `WIKI_ALLOW_HTTP=1` on `wiki`/`share_copy`, wiki fetch-guard hosts, case-differing `verified`, 4000-digit/boundary integers, and NFC/NFD merge comparisons.

Evidence:

- TDD pre-fix on `bc66faa` with the new tests: `PYTHONDONTWRITEBYTECODE=1 PATH="$PWD/.venv/bin:$PATH" pytest tests/test_community_glossary.py -q` -> 15 failed, 63 passed; one failure: `test_share_copy_verified_is_compared_case_insensitively` `assert 1 == 0`.
- Post-fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_community_glossary.py tests/test_dockerfile_copy.py` -> `79 passed in 0.39s`.
- All 15 shipped `glossaries/*.json` still pass `share_copy()` (probe script, no errors).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6387 passed in 336.18s (0:05:36)`.
- `/usr/bin/ruff format --check`/`check` and `/usr/bin/ruff check --select C901 community_glossary.py` -> all checks passed (no C901 findings).
- Gate on changed files: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 46 hygiene finding(s) (0 blocking)`, exit 0.

Escalations: none. F9 remains a follow-up on `glossary_verify._wiki_url_problem`, outside Owns.

## Review

bc66faa reviewer @ code-reviewer: REJECT, verdict file reviews/20261222-community-glossary-merge/reviewer-bc66faa.json

- **F1 (should-fix) `community_glossary.py:424`:** Deeply nested JSON well under the 64 KiB cap crashes `validate_shared()` with an unhandled `RecursionError`. Verified: a 20,007-byte nested list (`{"x":` + `[`*10000 + `1` + `]`*10000 + `}`) raises `RecursionError`. Catch `RecursionError` and raise `ValueError`.
- **F2 (should-fix) `community_glossary.py:66`:** `_wiki()` delegates to `review_glossary._wiki()`, which reads `WIKI_ALLOW_HTTP` (so `WIKI_ALLOW_HTTP=1` lets `wiki` accept `http://` in both `validate_shared()` and `share_copy()`, verified) and skips `_wiki_fetch_problem()` (so `https://evil.example/api.php`, `https://metadata.google.internal/api.php`, `https://test.local/api.php`, and `https://foo.home.arpa/api.php` pass `wiki` while failing `wiki_scope.wiki`). Enforce `("https",)` regardless of `WIKI_ALLOW_HTTP` and align or document the host guard difference.
- **F3 (should-fix) `community_glossary.py:424`:** Lone surrogates in JSON object keys (e.g. `b'{"\\ud800":1}'`, `b'{"hard_fixes":{"\\ud800":"val"}}'`) leak verbatim into `rejected[i]["field"]`; `json.dumps(rejected, ensure_ascii=False).encode("utf-8")` then raises `UnicodeEncodeError`. Sanitize keys in `rejected` labels or reject lone-surrogate keys during parsing.
- **F4 (should-fix) `community_glossary.py:610`:** `share_copy()` checks `verified` case-sensitively, so `names=["Castle", "castle2"]` with `verified=["castle"]` drops `"Castle"` (`dropped=1`). Compare with `_fold` (NFC + `casefold`).
- **F5 (should-fix) `community_glossary.py:216`:** `wiki_scope.season_offsets` and `wiki_scope.uncovered_ok` (line 244) accept 4000-digit integers (`rejected=[]`). Bound both ranges (e.g. `abs(offset) <= 10000`, `0 <= ep <= 100000`).
- **F6 (should-fix) `community_glossary.py:424`:** `json.loads()` accepts non-RFC-8259 constants `NaN`/`Infinity`/`-Infinity` (verified: `b'{"show":"A","x":NaN}'` returns `shared={'show': 'A'}` instead of raising `ValueError`). Pass `parse_constant` raising `ValueError`.
- **F7 (should-fix) `community_glossary.py:148`:** 637 lines with repeated `MAX_ENTRIES` loops (6x) and duplicated list/map merge helpers; `procoder check` reports three C901 complexity warnings (`_clean_wiki_scope` 36, `_validate_obj` 27, `share_copy` 11). Extract shared bounded-list/bounded-map helpers.
- **F8 (nit) `community_glossary.py:472`:** NFC/NFD mismatch in `merge_into()` creates duplicate `arc_waived`/`arc_aliases` entries and a spurious `hard_fixes` conflict (verified with `Cafe\u0301` vs `Caf\u00e9`).
- **F9 (nit) `community_glossary.py:409`:** Upstream `glossary_verify._wiki_url_problem` (outside Owns) allows double trailing dots, `:0443`/empty `:`, and `.internal`/`.local`/`.home.arpa` hosts; file as a follow-up hardening task.
- **F10 (nit) `tests/test_community_glossary.py:1`:** Add tests for deep-list `RecursionError`, `NaN`/`Infinity`, lone-surrogate keys in `rejected`, 4000-digit ints, `WIKI_ALLOW_HTTP=1` on `wiki`, and case-differing `verified` in `share_copy`.
- **F11 (info):** Targeted tests pass 64/64; all 15 shipped `glossaries/*.json` pass `share_copy()`; `Dockerfile.builder` is the only Dockerfile and copies `community_glossary.py`; diff touches only the 5 Owns files. Sandbox lacks `prettier`/`semgrep` and `procoder check`'s pytest run reported `FAILED (0 passed, 0 failed)`, so Result's full-suite and clean gate claims remain unverified here.

0add74e reviewer @ code-reviewer: PASS, verdict file reviews/20261222-community-glossary-merge/reviewer-0add74e.json

- **F1 (nit) `community_glossary.py:187`:** `_clean_uncovered_item()` calls `int(match.group(1))`/`int(match.group(2))` without guarding string length or catching `ValueError`. Verified: `"1-" + "9"*5000` in `wiki_scope.uncovered_ok` raises Python's `int_max_str_digits` `ValueError` instead of `_Reject` (still fails closed in `validate_shared()`, rejecting the whole file, and aborts `share_copy()` instead of dropping just that item). Reject oversized digit groups or catch `ValueError` to raise `_Reject`.
- **F2 (nit) `community_glossary.py:91`:** Upstream `glossary_verify._wiki_url_problem` (outside Owns, carried from round-1 F9) allows double trailing dots and `:0443`/empty `:` ports; keep tracked as a follow-up on `glossary_verify.py`.
- **F3 (info):** F1-F8 and F10 verified fixed with 15 new tests (79/79 passing with `test_dockerfile_copy.py`); `ruff check` and `ruff check --select C901` pass cleanly; differential fuzz vs `bc66faa` (400 `validate_shared` + 200 `merge_into` inputs) found 0 unexpected diffs. `procoder check` was not re-run in round 2 because round 1's sandbox run lacked `prettier`/`semgrep` and failed pytest inside the sandbox (`0 passed, 0 failed`); Result's full-suite (6387 passed) and clean gate claims remain unverified here.
