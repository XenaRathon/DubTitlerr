# fix(export): never commit a temp file from a killed export

Status: closed 2026-12-24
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

- [x] A temp file left by a killed export is never committed by the publish script.
- [x] Real published files and unrelated files are untouched.

## Evidence

<!-- close-gate:begin sha256=91951f802c6744169ef71730792dcd20a5106374c85626218f753398bbb09a1c -->

Head: 675cab9d877ebf3fd03776d802d20541c6e7c631
Criteria sha256: 6cc56efdf82c44e46dd92333a7c08553285aa24c844e6c1bf08d72026afb33f4

- reviewer: code-reviewer; review_sha 5375a8b5332e4f4b2217c2118ce9fc7a99d10c90; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-publish-temp-files/reviewer-5375a8b.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 5375a8b5332e4f4b2217c2118ce9fc7a99d10c90; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-publish-temp-files/critic-5375a8b.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610000355/job/159519679431 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610000355/job/159519679864 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610000355/job/159519680138 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159520002819                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519680981 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519680801 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519680581 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519680884 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519681036 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51610002631/job/159519680851 |

<!-- close-gate:end -->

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

## Review

5375a8b reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publish-temp-files/reviewer-5375a8b.json
criteria 2/2 met

1. [I1] `` — info: Checks: git-ro HEAD equals 5375a8b5332e4f4b2217c2118ce9fc7a99d10c90; criteria_sha256 matches 6cc56efd...; git-ro status clean; test-first commit 39bd6c4 verified test-only (tests/test_export_subtitles.py +142); all changed files within Owns. Verified writer temp-file naming in export_subtitles.py:157/482/484/652 (_write_temp_bytes uses '.' prefix) and common.py:546 (atomic_write uses 'README.md.' prefix). Verified origin/main fails (old is_stale_temp_name wrongly matched .keep.tmp and missed README.md.AbCd1234.tmp; old publish_subtitles.sh lacked sweep and exclude pathspecs). Verified git add exclude pathspecs exclude all 11 temp patterns while staging all real files + sub/keep.tmp.txt. Targeted pytest passed (106 passed with venv PATH; note bare pytest failed test_cli_renders_with_explicit_date only because subprocess invoked system python3). Full suite and procoder check were not re-run in this sandbox.

5375a8b reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publish-temp-files/reviewer-5375a8b.json
criteria 2/2 met

1. [I1] `` — info: Checks: git-ro HEAD equals 5375a8b5332e4f4b2217c2118ce9fc7a99d10c90; criteria_sha256 matches 6cc56efd...; git-ro status clean; test-first commit 39bd6c4 verified test-only (tests/test_export_subtitles.py +142); all changed files within Owns. Verified writer temp-file naming in export_subtitles.py:157/482/484/652 (_write_temp_bytes uses '.' prefix) and common.py:546 (atomic_write uses 'README.md.' prefix). Verified origin/main fails (old is_stale_temp_name wrongly matched .keep.tmp and missed README.md.AbCd1234.tmp; old publish_subtitles.sh lacked sweep and exclude pathspecs). Verified git add exclude pathspecs exclude all 11 temp patterns while staging all real files + sub/keep.tmp.txt. Targeted pytest passed (106 passed with venv PATH; note bare pytest failed test_cli_renders_with_explicit_date only because subprocess invoked system python3). Full suite and procoder check were not re-run in this sandbox.

5375a8b critic @ critic: PASS, verdict file reviews/20261224-publish-temp-files/critic-5375a8b.json
criteria 2/2 met
prior findings: critic-retro/S1 fixed, critic-retro/N1 fixed, reviewer-5375a8b/I1 confirmed

1. [N1] `tools/publish_subtitles.sh:105` — nit: The pathspec exclusion of every _.tmp means unrelated .tmp files are never published, and deleting a tracked .tmp file is never committed. Probe: tracked subtitles/Old/S1/tracked.tmp was removed from disk, but the dry run listed 5 additions and no deletion. If an earlier publish (before #242) ever committed a temp, this guard deletes it from disk but its removal from the repo is never committed, so it stays in the public repo. Suggest a one-time check of the subtitle repo with 'git ls-files "_.tmp" "_dubtitlerr-extract_"', and narrowing the exclude to our name patterns, as the find already does.
2. [N2] `tools/publish_subtitles.sh:111` — nit: Untested parts. The pathspec exclude survives removal (the find covers the same cases in tests). The new 'n -eq 0' exit survives too: it is only reached when the only changes are excluded .tmp files, and without it a PUBLISH_APPLY run would call 'git commit' with nothing staged and fail under set -e. The extra manifest-directory sweep in export_subtitles.py:673 is redundant with the publish guard and survives as well. That sweep walks the whole parent directory of --manifest; the only caller passes $SUBS_REPO/manifest/<show>.json, but a manual run with a broad manifest path would walk and clean matching names everywhere under it.
3. [I1] `` — info: Checks: git-ro HEAD = 5375a8b5332e4f4b2217c2118ce9fc7a99d10c90; criteria hash matches. The checkout has an uncommitted change to the task file that is not mine (likely the reviewer's rendered verdict); I left it alone. Killed mutants (test_export_subtitles + test_deploy_publish_unit, 77 tests): find delete removed (2), README name dropped from is_stale_temp_name (2), matching every hidden .tmp (2), README pattern dropped from find (2). Survivors: pathspec exclude, the n -eq 0 exit and the manifest sweep (N2). No other writer puts files in SUBS_REPO: export writes via _write_temp_bytes, extraction goes to the OS temp area, README via common.atomic_write; all are covered. Full suite on a git-archive copy: 6743 passed, 1 skipped, 2 warnings in 335.26s. Probes and mutants ran in mktemp -d copies; nothing was deleted.
