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

(worker fills)
