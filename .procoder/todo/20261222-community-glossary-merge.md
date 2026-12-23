# feat(glossary): validate and merge shared community glossaries (#81, G1)

Status: closed 2026-12-23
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

- [x] `validate_shared` enforces the shareable keys, limits, character rules and wiki URL guards, with a test per rejection and no network access.
- [x] `merge_into` only adds, keeps unknown local keys and order, mutates nothing, and reports conflicts; a test shows curated local entries survive a disagreeing download unchanged.
- [x] `share_copy` drops ordinary single-word names unless verified or curated, never includes review state, reports the count, and its output passes `validate_shared`.
- [x] The module is standard library only and reaches the built images; one changelog fragment; the diff touches only Owns files.
- [x] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- close-gate:begin sha256=3589564a5a6f7da5d658be1d065013b5de840b3ec1b63547ad199ea0987ada2a -->

Head: 430ca4d5132c6dee0a6faab12fb7d6e5c7236997
Criteria sha256: a24eaee2940b241ebdee8ef7ccb79916d4a23a751e30ce5cbdf5f22f00af3ba1

- reviewer: code-reviewer; review_sha 0add74e8ec13bc0edd0e8a05d6e53d6d6a7a2880; verdict PASS; file /home/xena/work/code/.team/reviews/20261222-community-glossary-merge/reviewer-0add74e.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info
- critic: critic (Freebuff); review_sha 0add74e8ec13bc0edd0e8a05d6e53d6d6a7a2880; verdict PASS; file /home/xena/work/code/.team/reviews/20261222-community-glossary-merge/critic-0add74e.json; findings: 0 blocker, 0 should-fix, 3 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216467415/job/158195590050 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216467415/job/158195589330 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216467415/job/158195590932 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158195900287                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195593229 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195591890 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195592736 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195593349 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195592423 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51216470980/job/158195592418 |

<!-- close-gate:end -->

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

0add74e critic @ critic (Freebuff): PASS, verdict file reviews/20261222-community-glossary-merge/critic-0add74e.json
criteria 5/5 met
prior findings: F1 confirmed, F2 confirmed, F3 confirmed

1. [F1] `community_glossary.py:395` — nit: _merge_scalars (community_glossary.py:395-408) deep-copies a shared wiki_scope verbatim when local wiki_scope is absent or empty and does not strip the local-only deny key. Verified: merge_into({"show":"S"}, {"wiki_scope":{"rung":"whole_wiki","wiki":"https://example.fandom.com/api.php","deny":[".*"]}}) returns merged['wiki_scope'] with deny included. Normal flow validates first (validate_shared rejects deny), and validate_shared strips it, but merge_into is public, its tests already pass unvalidated shared dicts containing non-shareable keys, and a caller that skips validate_shared hands a shared regex to glossary_verify.title filtering (deny is documented local-only). Fix: strip deny (and any non-shareable nested wiki_scope key) from a merged shared wiki_scope, or reject unvalidated shared input. Defense in depth only; not a blocker.
2. [F2] `community_glossary.py:420` — nit: Additive merges can crowd local entries out of the repair prompt reference list. repair._glossary_terms (repair.py:377-398) builds the list as names + phrases + hard_fix values and stops at 1000 characters in order; merge_into appends shared names after local names (community_glossary.py:417-425), and all names precede phrases and hard-fix values. Verified: local names [Luffy, Zoro], phrase [Gear Five], hard_fixes {sanji: Vinsmoke Sanji, nami: Nami}; after merging a validated shared file with 60 names, repair._glossary_terms(glossary.load_dict(merged)) no longer contains 'Gear Five', 'Vinsmoke Sanji' or 'Nami'. Local deterministic hard_fixes still apply through glossary.correct(); what is lost is their reference spelling in the LLM repair prompt. Design expects shared lists of 600+ names, so this occurs with real files, not only hostile ones. G1 cannot fix this within Owns (merge order is its spec); track a follow-up on repair._glossary_terms (prioritise hard-fix values or keep local terms inside the 1000-char budget) before G3/G5 turns downloads on, and document the cap in G6.
3. [F3] `community_glossary.py:420` — nit: A shared hard_fix addition can change how an existing local hard_fix behaves. glossary.correct (glossary.py:410-419) applies phrase fixes longest-key-first and all phrase fixes before token fixes; merge_into adds any shared key not equal ignoring case (community_glossary.py:420). Verified: local hard_fixes {"monkey d luffy":"Monkey D. Luffy"} plus validated shared {"monkey d luffy is":"WRONG"} gives glossary.correct("monkey d luffy is here") -> "WRONG here"; local {"zoro":"Roronoa Zoro"} plus shared {"zoro is":"BAD"} gives "BAD here". The local stored value survives the merge unchanged (merge rule met) and the design accepts hostile values with preview/PR as the trust boundary; mention this interaction in the preview warning and G6 docs, or harden ordering upstream.
4. [F4] `community_glossary.py:442` — info: share_copy privacy check: output contains only show, names, phrases, hard_fixes, wiki, wiki_scope (deny dropped), arc_aliases, arc_waived and initial_prompt. Verified through tests and probes that review state (verified/flagged/known/acquired/_curated), arc_tags/episode_tags/arc_* caches, unanchored_repair, _community and every underscore key are absent, and an invalid local wiki is dropped rather than published under WIKI_ALLOW_HTTP=1 plus a custom host. No private or review data is published; shareable fields are published by design. One usability gap: fields rejected while building the copy are silently omitted (only the dropped-name count is returned), so G2/G4 should surface the rejected list in the preview.
5. [F5] `community_glossary.py:395` — info: Steering via empty local fields (brief question): a shared initial_prompt fills only an absent or empty local prompt, then becomes the whole Whisper prompt through glossary.prompt_for (glossary.py:286-300; generate.py:204) and makes stored transcripts transcribe-stale (glossary.stale_tier). Shared wiki fills only an empty local wiki and sets the verify fetch target, guarded to an https api.php URL on the WIKI_HOST_ALLOW list; shared wiki_scope requires rung and wiki and drops deny. These are bounded per design (single-line 512-char prompt, wiki 300 chars, fetch guard) and design section 3 gates UI apply to the admin role; nothing in G1 bypasses the guards, and no download can inject deny through validate_shared.
