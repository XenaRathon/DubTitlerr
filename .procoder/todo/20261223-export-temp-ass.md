# fix(publish): a killed export never leaves a plain .ass in the published tree

Status: closed 2026-12-24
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

- [x] An export killed mid-extraction leaves no published-looking .ass file.
- [x] Any leftover temp file is removed by the next run's sweep and never committed by the publisher.
- [x] Published output for successful exports is unchanged.

## Evidence

<!-- close-gate:begin sha256=a1760222c3015a021888b3a7b06d668f6ebf938df5b2afcef9ebbbe7cdd15d32 -->

Head: 560d23568de3aee8670d14a73beb383a112469d6
Criteria sha256: b93b214c318b67904c5e0d6565b33842101cd9a38331c6acea62b00f662a2800

- reviewer: code-reviewer; review_sha b148d38fcfad9869dae7f1e58a4931d8e4b0485c; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-export-temp-ass/reviewer-b148d38.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505186155/job/159173101269 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505186155/job/159173100876 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505186155/job/159173101098 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159173402656                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100376 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100494 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100031 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100305 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100756 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51505188144/job/159173100449 |

<!-- close-gate:end -->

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

### Result (reviewer a805c69 fix round)

Outcome: fixed reviewer F1 and F2 from `reviewer-a805c69.json`. Extraction now runs in a private temporary directory in the OS temp area, outside the output repository, so a hard kill mid-extraction leaves the output tree completely unchanged and `publish_subtitles.sh`'s `git add -A` has nothing to stage. Final `.ass.xz`/`.srt` writes remain atomic.

### What changed

- `tools/export_subtitles.py::export_episode` replaces the sibling `mkstemp(dir=out_dir, prefix=".dubtitlerr-extract-", suffix=".ass")` + unlink with `tempfile.TemporaryDirectory(prefix="dubtitlerr-extract-", ignore_cleanup_errors=True)` in the OS temp area; extraction writes to `<tempdir>/extract.ass`, is read into memory, and the temp directory is cleaned in `finally`. The final `.ass.xz`/`.srt` sibling temp-and-`os.replace` atomic publish is unchanged, and `sweep_stale_temp_files` still clears older leftovers in `out_root`.
- `tests/test_export_subtitles.py::test_a_hard_kill_mid_extraction_leaves_the_output_tree_unchanged` (replaces the previous N6 test) snapshots the whole output tree before and after a child process writes partial bytes and calls `os._exit(9)`; it has the child record its extraction path, sets `TMPDIR` to a directory outside `out_root`, asserts the output tree has no new file or content change, asserts the extraction path is outside `out_root`, and asserts a following `es.main(...)` leaves the tree identical.
- `changelog.d/export-temp-ass.md` now describes the private temp directory outside the output checkout.

### Evidence per criterion

- **An export killed mid-extraction leaves no published-looking `.ass` file / output tree unchanged:** tests-first commit `2e94e78` (test-only, `tests/test_export_subtitles.py` +39/-14) failed RED `1 failed, 52 deselected in 0.42s` (`/tmp/exkill2-red.txt`) with the new entry `One Pace/Season 31/.dubtitlerr-extract-hn6zsx6f.ass` inside the output tree; implementation commit `4f152d1` passed `53 passed in 0.61s` (`/tmp/exkill2-green-target.txt`). The test asserts the complete tree snapshot is `==` before/after the kill, the child's extraction path is outside `out_root`, no `<Episode>.ass` exists, and existing published `.ass.xz`/`.srt` bytes are untouched.
- **Any leftover temp file is never committed by the publisher; old leftovers are still swept:** the temp directory is outside `out_root`, so the killed child leaves nothing in the output tree for `git add -A`; existing `test_main_sweeps_stale_temp_files_from_the_subtitles_tree` still passes and `main()` still sweeps older leftovers in `args.out`.
- **Published output for successful exports is unchanged:** module tests `53 passed in 0.61s`; callers' tests `pytest tests/test_export_subtitles.py tests/test_compress_subtitles.py tests/test_export_reviewed.py tests/test_mux_sub_source.py tests/test_render_readme_table.py` → `120 passed in 1.03s` (`/tmp/exkill2-targeted.txt`). Atomic final write (`_write_temp_bytes` + `os.replace`) is unchanged.
- **Full suite:** `python -m pytest -q` → `6579 passed, 1 skipped, 3 warnings in 326.64s` (`/tmp/exkill2-full-suite.txt`), exit 0. The 3 warnings come from a pre-existing background-thread `IndexError` in `tests/test_repair_transport_retry.py:267`, unrelated to this change.
- **Lint/format:** `ruff check tools/export_subtitles.py tests/test_export_subtitles.py` → `All checks passed!`; `procoder format` clean on changed files.
- **Commits:** `2e94e78` tests-only failing test; `4f152d1` implementation (`tools/export_subtitles.py`, `changelog.d/export-temp-ass.md`); task Result committed separately. Not pushed.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 45 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/exkill2-gate2.txt`).

### Escalations

- None. All changes stay inside `Owns:`. Reviewer noted `_write_temp_bytes()` must remain inside `out_dir` for atomic `os.replace`, so a kill during final write could still leave a hidden `.*.tmp` sibling; that is a separate `publish_subtitles.sh` concern outside this task, unchanged from reviewer F3.

## Review

a805c69 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-export-temp-ass/reviewer-a805c69.json
criteria 2/3 met; not met: 2 (F1 (tools/export_subtitles.py:422, tools/publish_subtitles.sh:91): the next export_subtitles.py run sweeps the hidden temp, but because extract_path is still created inside out_dir (inside $SUBS_REPO) and publish_subtitles.sh continues after a failed/killed show straight into `git add -A`, a hard kill during the last (or only) show commits and pushes the leftover .dubtitlerr-extract-*.ass file to the public repo. Reproduced directly in /tmp: STAGED_BY_GIT_ADD_A='subtitles/Show/Season 1/.dubtitlerr-extract-x9v6pwdz.ass'.)

1. [F1] `tools/export_subtitles.py:422` — should-fix: extract_path is still created inside out_dir (the published git checkout). publish_subtitles.sh:64-72 catches a killed/failed export with `|| { ...; continue; }` and then immediately runs `git add -A` (line 91) with no sweep or pathspec exclusion. If the last show (or only show, e.g. SHOWS='One Pace') is killed mid-extraction, no later export_subtitles.py run executes before `git add -A`, so the partial .dubtitlerr-extract-*.ass file is committed and pushed to the public repo. Reproduced directly in a throwaway git repo: child exited 9, then `git add -A` staged 'subtitles/Show/Season 1/.dubtitlerr-extract-x9v6pwdz.ass'. Fix: extract into the OS temp directory (drop dir=out_dir — extract_path is only read into memory and never os.replace'd, so it does not need to sit inside the git checkout), keeping sweep_stale_temp_files(args.out) to clean up older leftovers. (Optionally also exclude/sweep stale temp names before `git add -A` in publish_subtitles.sh if Owns is expanded.)
2. [F2] `tools/export_subtitles.py:424` — nit: mkstemp() creates a file, closes it, and immediately unlinks it so the extractor can recreate it at that path. Using a private TemporaryDirectory (outside out_dir) avoids the unlink race as well as keeping the git checkout completely clean.
3. [F3] `` — info: Checks: git-ro HEAD equals a805c69e3ff46cbba1cac5c4178b775ca36406b2; criteria_sha256 matches b93b214c...; git-ro status clean; diff origin/main...HEAD stays inside Owns (4 files); test-first commit 612288d verified test-only (tests/test_export_subtitles.py, +71 lines); targeted suite passed (120 passed in 1.31s with venv on PATH). Full suite and procoder check from Result were not re-run in this sandbox. Note: _write_temp_bytes() at line 151 must stay inside out_dir for atomic os.replace, so publish_subtitles.sh could also leave a .*.tmp file if killed during write — separate concern from extraction, worth noting for a follow-up in publish_subtitles.sh.

b148d38 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-export-temp-ass/reviewer-b148d38.json
criteria 3/3 met

1. [F1] `` — info: Checks: git-ro HEAD equals b148d38fcfad9869dae7f1e58a4931d8e4b0485c; criteria_sha256 matches b93b214c...; git-ro status clean; round-1 F1 and F2 nit both fixed (TemporaryDirectory outside out_dir also eliminates the mkstemp+unlink race); test-first commit 2e94e78 verified test-only (tests/test_export_subtitles.py, +39/-14); targeted suite passed (120 passed in 1.42s with venv on PATH); direct throwaway git probe confirmed STAGED_BY_GIT_ADD_A=''. Full suite and procoder check were not re-run in this sandbox.

b148d38 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-export-temp-ass/reviewer-b148d38.json
criteria 3/3 met

1. [F1] `` — info: Checks: git-ro HEAD equals b148d38fcfad9869dae7f1e58a4931d8e4b0485c; criteria_sha256 matches b93b214c...; git-ro status clean; round-1 F1 and F2 nit both fixed (TemporaryDirectory outside out_dir also eliminates the mkstemp+unlink race); test-first commit 2e94e78 verified test-only (tests/test_export_subtitles.py, +39/-14); targeted suite passed (120 passed in 1.42s with venv on PATH); direct throwaway git probe confirmed STAGED_BY_GIT_ADD_A=''. Full suite and procoder check were not re-run in this sandbox.
