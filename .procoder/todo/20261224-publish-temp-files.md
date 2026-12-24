# fix(export): never commit a temp file from a killed export

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #242 (reopened)
Assigned: coder (code-coder)
Reason: unattended publishing script writing to a public repo.
Owns: tools/publish_subtitles.sh, tools/export_subtitles.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-exkill2, branch `fix/publish-temp-files`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, and the rejection `/home/xena/work/code/.team/reviews/20261223-export-temp-ass/critic-retro.json` (both cases, reproduced there). The publish step must not commit any temp file: guard right before `git add`, whatever failed earlier, including the README's atomic-write temp name. Do not delete anything that is not one of our temp files. Test first with scratch git repos. Full gate (venv /home/xena/work/code/DubTitlerr/.venv), one `## Result` heading, leave the evidence section empty, Conventional Commits, don't push, then `touch /home/xena/work/code/.team/notes/publish-temp.done`.

## Acceptance criteria

- [ ] A temp file left by a killed export is never committed by the publish script.
- [ ] Real published files and unrelated files are untouched.

## Evidence

## Result

### What changed

- `tools/export_subtitles.py`: `is_stale_temp_name` now matches only our exporter/README writer temps (extraction temp, hidden `.ass.xz.` / `.srt.` / `.json.` mkstemp names, legacy `*.ass.xz.tmp`, `.README.md.*.tmp`, non-hidden `README.md.*.tmp`) and leaves other `.tmp` files alone; `main` also sweeps the manifest directory as well as `--out`.
- `tools/publish_subtitles.sh`: added a guard right before staging that sweeps those temp names across the whole checkout (including `manifest/` and the README atomic-write name) and leaves unrelated files on disk; staging now excludes any `*.tmp` and `.dubtitlerr-extract-*` paths as defense in depth, and exits as nothing changed if no staged files remain.
- `tests/test_export_subtitles.py`: added scratch-git-repo tests for a killed exporter and failing README renderer, manifest/README temp sweep, unrelated `.tmp`/hidden files untouched, and temp-name classification.
- `changelog.d/publish-temp-files.md`: changelog fragment.

### Evidence

- **Temp file left by a killed export is never committed:** test-first commit `39bd6c4` added `test_publish_sweeps_temp_files_left_by_a_killed_export_before_staging` (scratch bare remote + clone, fake exporter writes temp files then exits 9); it failed before the fix (`/tmp/publish-red.txt`: temps were pushed) and passes after `6bc4699`: the real published `.srt` is committed, no `.tmp` is in the commit or remote, and all temp paths are gone.
- **Real published files and unrelated files untouched:** `test_publish_sweeps_manifest_and_readme_temps_without_touching_unrelated_files` (scratch repo, pre-existing manifest/subtitles/README temps plus failing README renderer temp, tracked unrelated `keep.tmp`, `.keep.tmp`, `docs/notes.txt`) failed before the fix (`/tmp/publish-red.txt`: `pushed 1 file(s)`) and passes after: no temp is committed or left on disk, HEAD is unchanged (`nothing changed`), and unrelated files exist with original bytes. Temp-name classification tests fail on the old broad `.*.tmp` pattern and pass now.
- `tests/test_export_subtitles.py tests/test_render_readme_table.py tests/test_compress_subtitles.py`: 106 passed (`/tmp/publish-targeted2.txt`); `ruff check tools/export_subtitles.py tests/test_export_subtitles.py`: `All checks passed!`; full suite: 6744 collected, exit 0 (`/tmp/publish-full-suite.txt`); gate: `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 47 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/publish-gate.txt`).

### Escalations

None.
