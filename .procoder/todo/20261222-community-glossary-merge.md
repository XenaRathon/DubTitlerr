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
