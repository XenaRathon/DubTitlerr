# fix(publish): a killed export never leaves a plain .ass in the published tree

Status: open
Created: 2026-12-23
Type: code
Review: single
Route: none
Story: #242 (follow-up to #219)
Assigned: coder (code-coder)
Reason: found by homelab's critic; the public repo is now compressed, so every export extracts to the published path.
Owns: tools/export_subtitles.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-exkill, branch `fix/export-partial-ass-on-kill`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

`tools/export_subtitles.py` (around line 429) extracts straight to the published `<episode>.ass` path when no legacy `.ass` exists there. A hard kill leaves a partial plain `.ass` that `sweep_stale_temp_files` does not remove and the publish script commits. Always extract to a private temp name the sweep recognises.

Test first: a failing test in its own commit (kill simulated mid-extraction), then the fix. Gate: module tests and callers', full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/export-temp.done`.

## Acceptance criteria

- [ ] An export killed mid-extraction leaves no published-looking .ass file.
- [ ] Any leftover temp file is removed by the next run's sweep and never committed by the publisher.
- [ ] Published output for successful exports is unchanged.

## Evidence

## Result

Outcome: fixed #242 (critic N6 on #219). Extraction always goes to a private hidden temp path that `sweep_stale_temp_files` recognises, so a hard kill mid-extraction cannot leave a partial plain `.ass` at the published filename.

### What changed

- `tools/export_subtitles.py::export_episode` now always creates a sibling temp with `tempfile.mkstemp(dir=out_dir, prefix=".dubtitlerr-extract-", suffix=".ass")` and extracts there, for new and compressed episodes as well as when a legacy `.ass` exists. The previous branch that extracted directly to the published `<Episode>.ass` when no legacy file existed is removed. The `finally` cleanup and post-success legacy `.ass` removal are unchanged.
- `tests/test_export_subtitles.py::test_a_hard_kill_mid_extraction_leaves_no_published_ass_and_the_next_sweep_removes_the_temp` reproduces a hard kill in a child process (`os._exit(9)` after writing and fsyncing partial bytes) and checks the published tree and next run's sweep.
- `changelog.d/export-temp-ass.md` records the user-visible fix.

### Evidence per criterion

- **An export killed mid-extraction leaves no published-looking `.ass` file.** The new test ran RED before the fix (`1 failed, 52 deselected in 0.19s`, `/tmp/exkill-red.txt`: `One Pace - S31E01.ass` existed after the child exited 9), then GREEN (`53 passed in 0.36s`, `/tmp/exkill-green-target.txt`) after the fix; it asserts no `<Episode>.ass` exists and existing published `.ass.xz`/`.srt` bytes are untouched.
- **Any leftover temp file is removed by the next run's sweep and never committed by the publisher.** The same test asserts the child left only `.dubtitlerr-extract-*.ass` files recognised by `is_stale_temp_name`, then invokes `es.main(...)` and asserts the temp is gone while published files remain. Existing `test_main_sweeps_stale_temp_files_from_the_subtitles_tree` also passes; `main()` runs `sweep_stale_temp_files(args.out)` before export, so `publish_subtitles.sh`'s `git add -A` never sees a published-looking `.ass` or the hidden temp.
- **Published output for successful exports is unchanged.** Existing success/republish/determinism tests pass unchanged, and callers' tests pass: `pytest tests/test_export_subtitles.py tests/test_compress_subtitles.py tests/test_export_reviewed.py tests/test_mux_sub_source.py tests/test_render_readme_table.py` → `120 passed in 1.15s` (`/tmp/exkill-targeted.txt`).
- **Full suite:** `python -m pytest -q` → `6579 passed, 1 skipped in 340.43s` (`/tmp/exkill-full-suite.txt`), exit 0.
- **Lint/format:** `ruff check tools/export_subtitles.py tests/test_export_subtitles.py` → `All checks passed!`; `procoder format` clean on changed files.
- **Commits:** `612288d` tests-only failing test; `53ec188` implementation (`tools/export_subtitles.py`, `changelog.d/export-temp-ass.md`); merged `origin/main` to keep the branch current after another story merged; task Result committed separately. Not pushed.
- **Gate:** after merging `origin/main` so the diff contains only this branch's files, `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 44 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/exkill-gate2.txt`).

### Escalations

- None. No files outside `Owns:` were changed by this task (the `origin/main` merge brought in already-merged files from another story without conflicts).
