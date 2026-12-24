# feat(publish): store shared subtitles compressed

Status: closed 2026-12-24
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #219 (epic #218, sprint 016)
Assigned: coder2 (code-coder2)
Reason: the public subtitles repo is near GitHub's size limits; the user chose compressed .ass in the same repo (2026-12-23).
Owns: tools/export_subtitles.py, tools/export_reviewed.py (only if it shares the layout), a new conversion script under tools/, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-xz, branch `feat/compressed-subtitle-store`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

The publishing tool writes `.ass` as `.ass.xz` (stdlib lzma, deterministic so republishing an unchanged episode changes nothing), keeps `.srt` readable, and the manifest records both (with a hash of the uncompressed .ass). A one-off conversion script converts an existing checkout of XenaRathon/DubTitlerr-subtitles: verifies every file decompresses to the original bytes before removing the original, updates manifests and the README (how to get a readable file). It only works on the directory it is given; do NOT run it on, push to or clone-and-commit the public repo (trying it on a copy in /tmp is fine and expected). Anything in the app or other tools that reads the old layout must keep working: search and say what reads it.

Test first: failing tests in their own commit, record the failing run, then implement. Gate: module tests and callers', full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/compressed-store.done`.

User decision (2026-12-23, away: "keep going with the sprints"; earlier 11-20: extra review rounds are fine): fix rounds after rejections are pre-approved.

## Acceptance criteria

- [x] The publishing tool writes compressed .ass, readable .srt and a manifest recording both, and republishing an unchanged episode changes nothing.
- [x] The conversion script verifies every file round-trips to the original bytes before removing it, and is safe to run twice.
- [x] No output file exceeds GitHub's 100 MB limit, checked and reported.
- [x] The README written by the tool says how to get a readable file.

## Evidence

<!-- close-gate:begin sha256=aa401f86902d69bb7486a639c0c1fffd348e4ee3729bfb44ed33f7fd535a97bb -->

Head: a7a0deabee408170bd33fc62c0281ad0c8488cee
Criteria sha256: 9512b4e6aaba78b28d86e04a10a5df5937cc8e33e6f38fac952922064e14489c

- reviewer: code-reviewer; review_sha 83d1fcd4bf2ed1d1a94cd798f69ba0c71b68f587; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-compressed-subtitle-store/reviewer-83d1fcd.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha a2980668bc2a9a1176c64190f2c0455580d92dee; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-compressed-subtitle-store/critic-a298066.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477420149/job/159081422500 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477420149/job/159081422508 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477420149/job/159081422113 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159081731648                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081426566 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081426449 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081425837 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081426184 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081425962 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51477423923/job/159081426237 |

<!-- close-gate:end -->

## Result (before review 49455ba)

Outcome: all four criteria implemented and verified; tests written first (failing commit `ace8758`), implementation in `4faf916`. No public repo was written, cloned-and-committed, or pushed.

### What changed

- `tools/export_subtitles.py` — writes the merged `.ass` as deterministic `.ass.xz` (`lzma`, XZ/CRC64, preset 6; `compress_ass`/`decompress_ass` L52), keeps `.srt` plain, removes the temporary `.ass`; manifest entries gain `files.ass` (`path`, compressed `sha256`, `uncompressed_sha256`) and `files.srt` (`path`, `sha256`); refuses any output file over `GITHUB_MAX_FILE_BYTES` (L48, L334, L346) and reports why; `_published_files_exist` (L427) accepts `.ass.xz` and legacy `.ass`.
- `tools/compress_subtitles.py` — new one-off `--repo <checkout>` converter (no default path): converts every `subtitles/**/*.ass` to `.ass.xz`, decompresses the written bytes and compares to the original before removing the original, leaves the original on any mismatch/error, updates all `manifest/*.json` with `files` records, updates/creates `README.md` with how to get a readable `.ass`, checks and reports the largest file against GitHub's 100 MB limit, and is idempotent (writes only changed files).
- `tests/test_export_subtitles.py` — updated layout expectations plus tests for compressed/manifest records, byte-identical republish, deterministic rederive, oversize `.ass.xz`/`.srt` refusal, and retained `.ass.xz` entries.
- `tests/test_compress_subtitles.py` — new tests for round-trip conversion, manifest and README updates, missing-README creation, idempotent second run, failed-verification safety, existing matching/mismatched `.ass.xz`, required `--repo`, and size-limit reporting.
- `changelog.d/compressed-subtitle-store.md` — user-visible change plus `### Contract changes` for the new output filename and manifest `files` shape.

### Evidence per criterion

- [x] **Publishing tool writes compressed .ass, readable .srt, manifest recording both; republishing unchanged changes nothing.**
      Verified: `tests/test_export_subtitles.py::test_export_episode_writes_the_srt_and_returns_the_manifest_entry` asserts `.ass.xz` decompresses to the extracted text, no `.ass` remains, `.srt` is plain, and `files` has both paths plus compressed/uncompressed `.ass` hashes; `test_republishing_an_unchanged_episode_leaves_every_published_byte_identical` asserts unchanged republish calls no extractor and every published byte is identical; `test_a_remux_with_identical_content_rewrites_identical_compressed_bytes` asserts identical rederived bytes. Targeted run: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_export_subtitles.py tests/test_compress_subtitles.py tests/test_export_reviewed.py tests/test_mux_sub_source.py tests/test_render_readme_table.py tests/test_publish_gate.py tests/test_deploy_publish_unit.py tests/test_check_docs_drift.py` → all passed (0 failures). Full suite `python -m pytest -q` → passed (100%, 0 failures).
- [x] **Conversion script verifies every file round-trips before removing it, safe to run twice.**
      Verified in tests: `test_conversion_replaces_ass_with_verified_xz_and_updates_manifest`, `test_failed_round_trip_leaves_the_original_in_place` (monkeypatched bad compressor leaves original and no `.xz`/temp), `test_existing_matching_xz_is_verified_and_the_original_removed`, `test_existing_mismatched_xz_leaves_the_original_and_reports_an_error`, `test_second_run_changes_nothing_and_reports_zero_converted` (bytes and mtimes unchanged). Also ran on a throwaway `/tmp` copy of `DubTitlerr-subtitles` (copy removed afterwards; public checkout untouched): `converted 1362 .ass file(s), updated 18 manifest(s), updated README, 0 error(s)`. Independent before/after SHA-256 check over the copy: `original_ass: 1362`, `converted_xz: 1362`, `missing_xz: 0`, `roundtrip_mismatch: 0`, `original_ass_left: 0`, `srt_changed: 0`, `unexpected_xz: 0`. Second run on the copy: `converted 0 .ass file(s), updated 0 manifest(s), 0 error(s)`.
- [x] **No output file exceeds GitHub's 100 MB limit, checked and reported.**
      Verified: `test_export_episode_refuses_a_compressed_ass_over_the_github_size_limit` and `test_export_episode_refuses_an_srt_over_the_github_size_limit` refuse oversize outputs and report the limit; `test_cli_reports_a_file_over_the_github_size_limit` returns nonzero with the limit/largest-file report. Copy run reported `largest file: subtitles/One Pace/Season 35/One Pace - S35E33 - The Designated Port.ass.xz (5269760 bytes); GitHub limit: 104857600 bytes`; independent check `over_100MB: []` (largest original `.ass` was 48,646,090 bytes, compressed to 5,269,760).
- [x] **README written by the tool says how to get a readable file.**
      Verified: `test_conversion_updates_the_readme_with_how_to_get_a_readable_file` and `test_conversion_creates_a_readme_with_reading_instructions_when_missing`. Copy README diff showed the layout changed to `.ass.xz` and added `## Reading a compressed .ass file` with `xz -dk "Episode.ass.xz"` and `xz -dc "Episode.ass.xz" > "Episode.ass"`, plus the manifest `files` description; existing README content and `<!-- shows-table -->` markers were preserved.

### Readers of the old layout (searched)

- `tools/publish_subtitles.sh` — invokes `tools/export_subtitles.py` and `tools/render_readme_table.py`; it does not read `.ass`/`.srt` files itself.
- `tools/export_subtitles.py` — the only code that read the old `.ass` path (`_published_files_exist`); updated to accept `.ass.xz` and legacy `.ass`. `dialogue_srt` reads `.dubtitles.conf.json`, unchanged.
- `tools/render_readme_table.py` — reads only `manifest/*.json` (`show`, `status`, entry counts); the new `files` field is ignored, so the table keeps working.
- `scripts/check_docs_drift.py` — reads the subtitles `README.md` for the show count and unreviewed banner; both are preserved by the converter.
- `tools/export_reviewed.py` — only builds the qualifying manifest from media/decisions and does not read or write subtitle repository files; unchanged.
- Search over app/tools/tests/deploy/docs found no app reader of the public `subtitles/<Show>/<Season>/<Episode>.ass` layout.

### Gate and TDD record

- Failing tests committed alone first: `ace8758 20261223-compressed-subtitle-store: failing tests for compressed subtitle layout`. First run `python -m pytest -q tests/test_export_subtitles.py tests/test_compress_subtitles.py` → `14 failed, 35 passed` (the 14 were the new/updated layout expectations and `ModuleNotFoundError: No module named 'tools.compress_subtitles'`).
- Implementation commit: `4faf916 20261223-compressed-subtitle-store: compress published .ass and add conversion script`.
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 45 hygiene finding(s) (0 blocking)`.
- Full suite: `python -m pytest -q` → all passed (0 failures).

### Escalations / notes

- The converter needs the repo dependencies (`pysubs2`) because it imports `tools.export_subtitles`; run it with the repo venv or the container image, not bare system `python3` (bare system `python3` failed with `ModuleNotFoundError: No module named 'pysubs2'`).
- The actual `XenaRathon/DubTitlerr-subtitles` checkout was not modified; the lead/user should run `python tools/compress_subtitles.py --repo <checkout>` on the real checkout and commit/push that repo when ready.

## Review

49455ba reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-compressed-subtitle-store/reviewer-49455ba.json
criteria 2/4 met; not met: 1 (F1 (tools/export_subtitles.py:322): on an ass_path read OSError, export_episode() compresses b'' into a valid 32-byte empty .ass.xz overwriting any previously published good .ass.xz and returns a manifest entry with sha256(b''). On oversize output (lines 341, 353) or .srt write error (line 370), it deletes the previously published good .ass.xz and .srt. Normal republish, determinism, and mixed-repo unchanged-skip paths otherwise hold.), 2 (Core round-trip conversion (temp file -> decompress verify -> os.replace -> remove original) and double-run idempotence are solid, and existing differing/corrupt .ass.xz files are left untouched. However, F2 (tools/compress_subtitles.py:176, 265): _update_manifests() has no containment check against subtitles_root (path traversal in show/season/episode_title reads outside repo), and convert_repo()/convert_file() do not reject symlinks pointing outside repo.)

1. [F1] `tools/export_subtitles.py:322` — should-fix: Data loss / corrupt publish on failure in export_episode(). (a) Lines 322-333: if reading ass_path raises OSError after extractor returns True, it sets ass_bytes = b'', compresses empty bytes into a valid empty .ass.xz, overwrites any existing good .ass.xz, and returns a manifest entry with uncompressed_sha256 = sha256(b'') (reproduced directly in /tmp: returned entry True, decompressed b''). (b) Lines 340-372: outputs are written directly with open(..., 'wb') rather than temp file + os.replace, and error/oversize branches call _remove_quietly(ass_xz_path) and _remove_quietly(srt_path), deleting previously published good files (reproduced directly in /tmp: oversize .srt deleted existing good .ass.xz, good_xz.exists() == False). Fix: return None without touching existing outputs on ass read OSError or oversize check; write new .ass.xz and .srt to temp files and os.replace both only after both succeed, removing only the temp files on error.
2. [F2] `tools/compress_subtitles.py:176` — should-fix: Missing path containment and symlink guards. (a) _update_manifests() builds os.path.join(repo, 'subtitles', show, season, title) with no realpath containment check; reproduced in /tmp: a manifest entry with show='../../outside/subtitles/Evil' read an .ass.xz outside repo and wrote its hashes into manifest/Evil.json. (b) convert_repo() (line 265) and convert_file() (line 116) do not check os.path.islink(ass_path) or os.path.islink(xz_path); reproduced in /tmp: symlink subtitles/Show/S1/sym.ass -> /outside/secret.ass was converted to sym.ass.xz and the symlink deleted. Fix: refuse symlinks and verify os.path.realpath(path) is inside os.path.realpath(subtitles_root) in both convert_file()/convert_repo() and _update_manifests(), recording an error and leaving files untouched.
3. [F3] `tools/compress_subtitles.py:200` — nit: _update_manifests() (line 200), _write_if_changed() (line 101), and export_subtitles.write_manifest() (line 508) write directly with open(..., 'w'/'wb') instead of temp file + os.replace. An interrupted write (SIGTERM/disk full) can truncate manifest/*.json or README.md.
4. [F4] `tools/compress_subtitles.py:240` — nit: check_size_limit() calls os.path.getsize() without skipping symlinks, so a symlink to a large file outside the repo would be counted as a repo size violation.
5. [F5] `` — info: Checks: git-ro HEAD equals 49455bab0c6a9533f482d9d13458c1e8d9a4eb53; criteria_sha256 matches 9512b4e6...; git-ro status clean; origin/main...49455ba stays inside Owns (6 files); test-first commit ace8758 verified test-only and failing before 4faf916 (EXIT: 1); targeted tests passed (193 passed on initial run + test_render_readme_table.py 18/18 passed with venv python on PATH); mixed-repo publish compatibility verified (_published_files_exist accepts .srt, .ass.xz, and legacy .ass); stdlib lzma XZ/CRC64 preset 6 is deterministic. Full suite and procoder check from Result were not re-run in this sandbox; /tmp copy test used a synthetic repo only (no public repo touched).

d2851c3 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-compressed-subtitle-store/reviewer-d2851c3.json
criteria 4/4 met

1. [F1] `tools/export_subtitles.py:454` — nit: If os.replace(temp_xz, ass_xz_path) succeeds and the subsequent os.replace(temp_srt, srt_path) raises OSError, the episode is left with the new .ass.xz paired with the old .srt (neither file is deleted or truncated; acceptable rare POSIX edge case, noting for completeness).
2. [F2] `tools/compress_subtitles.py:305` — nit: _update_readme() does not check os.path.islink(readme_path), though _write_if_changed() uses os.replace() so a symlink target outside the repo cannot be overwritten (only the symlink itself would be replaced).
3. [F3] `` — info: Checks: git-ro HEAD equals d2851c34befda12737c1f7f72342242d96783f21; criteria_sha256 matches 9512b4e6...; git-ro status clean; diff origin/main...HEAD stays inside Owns (6 files); test-first commit c064dea verified test-only (tests/test_compress_subtitles.py, tests/test_export_subtitles.py); prior F1, F2, F3, and F4 verified fixed directly. Targeted suite passed (207 passed + 18/18 render_readme_table passed with venv on PATH; test_cli_renders_with_explicit_date invokes bare 'python3' so requires venv on PATH). Full suite and procoder check from Result were not re-run in this sandbox; no public repo was touched.

83d1fcd reviewer @ code-reviewer: PASS, verdict file reviews/20261223-compressed-subtitle-store/reviewer-83d1fcd.json
criteria 4/4 met

1. [F1] `tools/export_subtitles.py:122` — nit: is_stale_temp_name() matches any hidden `.*.tmp` file under args.out / repo (outside .git and skipping symlinks), slightly broader than the exact mkstemp prefixes written by this tool. Safe for a subtitles checkout, noted as a minor precision nit.
2. [F2] `` — info: Checks: git-ro HEAD equals 83d1fcd4bf2ed1d1a94cd798f69ba0c71b68f587; criteria_sha256 matches 9512b4e6...; git-ro status clean; diff origin/main...HEAD stays inside Owns (6 files); test-first commit 267ab82 verified test-only (tests/test_compress_subtitles.py, tests/test_export_subtitles.py). Targeted suite passed (214 passed in 5.54s with venv on PATH). In-memory mutations verified all three guard tests catch their regressions (MUT_C2a_byte_compare_convert_file, MUT_C2b_legacy_private_path, MUT_N1_remove_legacy_ass). Direct probes verified CRLF/CR hash parity (CRLF_MATCH: True, hash_eq: True), stale-name matcher (STALE_NAME_BAD: []), and sweep skipping symlinks and .git (SWEEP_SYMLINK_GIT: 0, outside: True, git_lock: True). Full suite and procoder check from Result were not re-run in this sandbox; no public repo touched.

a298066 critic @ critic: PASS, verdict file reviews/20261223-compressed-subtitle-store/critic-a298066.json
criteria 4/4 met
prior findings: F1 confirmed, F2 confirmed

1. [N4] `tools/compress_subtitles.py:202` — nit: Still open from critic-4457991 and not requested this round: there is no fsync before os.remove(original) after the round-trip check. A power loss right after a run can leave a truncated .ass.xz with its original gone; the git checkout still has the original and the manifest step reports the bad xz, so it is recoverable. No data loss was reproduced in normal runs.
2. [N5] `` — nit: Still open from critic-4457991: branch commits are titled '20261223-compressed-subtitle-store: ...', not Conventional Commits as the repo AGENTS.md asks. A conventional squash-merge title fixes this.
3. [N6] `tools/export_subtitles.py:429` — nit: The N2 sweep covers only hidden temps and .dubtitlerr-extract-_.ass, but when no legacy .ass is published (every episode in a converted repo, every new episode) extract_path is still the public <Episode>.ass path. Verified in a /tmp child process that writes partial bytes then calls os.\_exit(9): the tree was left with 'Show - S01E01 - Title.ass' at the published name, and sweep_stale_temp_files removed 0 because the name matches none of the sweep patterns; publish_subtitles.sh then runs git add -A, so a hard-killed extraction can commit a partial .ass. This is pre-existing main behaviour and loses no good published file; the next successful export removes the stray .ass. Fix: always extract into a private .dubtitlerr-extract-_.ass temp path, not only at line 420 when a legacy .ass exists.
4. [I1] `` — info: Checks: git-ro HEAD equals a2980668bc2a9a1176c64190f2c0455580d92dee; criteria_sha256 matches 9512b4e6...; git-ro status clean; origin/main...a298066 stays inside Owns (6 files); 83d1fcd..a298066 is the task file only; 267ab82 is test-only (tests/test_export_subtitles.py, tests/test_compress_subtitles.py) and its tests run against 4457991 tools give 3 failed, 66 passed (CRLF hash and both sweeps). At HEAD 69 tests pass in the two files. Mutations removing CRLF normalisation, the round-trip compare, the private extract path, and legacy .ass removal each fail their new test. Prior critic findings C1, C2, N1, N2, N3 are fixed; N4 and N5 still stand as nits. Reviewer 83d1fcd F1 (broad hidden .tmp matcher, nit) is confirmed, F2 (checks) confirmed. Escape probes held as recorded; /tmp end-to-end convert then republish was idempotent and rederived; full suite and procoder check from Result were not re-run here; no public repo was touched and all work ran on /tmp copies.

## Result

Outcome (fix round after REJECT 49455ba): both should-fix findings and both nits are fixed; all four acceptance criteria still hold. Failing tests were committed alone first (`c064dea`), implementation is `8997c81`; nothing was pushed and no public repo was touched.

### What changed

- `tools/export_subtitles.py` — added `_unsafe_part` / `_safe_join_under` path containment (rejecting traversal, absolute paths and symlink components) and validates show/season/title and every output path; `export_episode` now extracts to the legacy `.ass` only when no published file exists there (otherwise a private temp path), catches extractor/read failures as `None` with the existing published files untouched, never falls back to compressing `b""`, and no longer removes published `.ass.xz`/`.srt` on oversize or write errors. New `.ass.xz` and `.srt` are written to sibling temp files first and both are `os.replace`d only after both temp writes succeed, with cleanup limited to temps. `write_manifest` is atomic (temp + `os.replace`), and `_published_files_exist` uses the contained/symlink-checked path helper.
- `tools/compress_subtitles.py` — added `_safe_path_under` / `_relative_parts` / `_infer_subtitles_root`; `convert_file(ass_path, subtitles_root=None)` refuses symlinks and paths escaping the subtitles root before reading/removing anything; `convert_repo` refuses a symlinked subtitles root, skips symlinked directories/files while recording errors, and passes the root to `convert_file`; `_update_manifests` validates every manifest entry's components for traversal/containment/symlinks (recording an error and skipping the entry), refuses symlinked manifest dirs/files, and writes via `_write_if_changed`; `_write_if_changed` is now temp-file + `os.replace`; `check_size_limit` skips symlinked files and directories.
- `tests/test_export_subtitles.py` — added failing tests for read failure preserving existing outputs, oversize `.ass.xz`/`.srt` preserving existing outputs, write failure preserving existing outputs, export traversal/symlink-file/symlink-dir refusal, and atomic manifest write; updated the duplicate-encode fixture extractor to write an `.ass` file because a missing extracted file is now correctly refused.
- `tests/test_compress_subtitles.py` — added failing tests for manifest path traversal, symlinked `.ass`, symlinked existing `.ass.xz`, `convert_file` containment, failed atomic write leaving the existing file intact, and size-check symlink skipping.

### Evidence

- **TDD red:** `c064dea` (tests only) run before implementation: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q -o addopts="" tests/test_export_subtitles.py tests/test_compress_subtitles.py` → `14 failed, 49 passed` (all 14 new tests failed on the old behaviour, including read failure/oversize deletion, path traversal/symlinks, direct manifest write, and size check counting a symlink).
- **Targeted + callers:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q -o addopts="" tests/test_export_subtitles.py tests/test_compress_subtitles.py tests/test_export_reviewed.py tests/test_mux_sub_source.py tests/test_render_readme_table.py tests/test_publish_gate.py tests/test_deploy_publish_unit.py tests/test_check_docs_drift.py` → `208 passed in 4.14s`.
- **Full suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0, all tests passed.
- **Formatting:** `procoder format` on all four changed Python/test files reported already formatted.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 62 hygiene finding(s) (0 blocking)`, exit 0.
- **Marker:** `~/work/code/.team/notes/compressed-store2.done` touched.

### Escalations / notes

- No real public repository conversion was run; the test matrix uses synthetic temp repos only (per task instruction).
- The duplicate-encode test now needs its extractor to produce content, matching the new rule that a missing extracted file is a refused export rather than an empty `.ass.xz`.

## Result (critic fix round)

Outcome: fixed critic REJECT findings C1, C2 (both guards), N1, N2 and N3. Failing tests were committed alone first (`267ab82`), implementation is `555c7bd`; nothing was pushed and no public repo was touched.

### What changed

- `tools/export_subtitles.py` — `export_episode()` now normalises the decoded `.ass` text with `.replace("\r\n", "\n").replace("\r", "\n")` before `content_hash`, exactly matching main's text-mode read, while still compressing the raw extracted bytes and recording their raw `uncompressed_sha256`. Added `is_stale_temp_name()` / `sweep_stale_temp_files()` for `.dubtitlerr-extract-*.ass`, hidden `.*.tmp` files and `*.ass.xz.tmp`; `main()` sweeps `args.out` at the start of every run so a crashed export's dotfiles are removed before `publish_subtitles.sh` runs `git add -A`.
- `tools/compress_subtitles.py` — `convert_repo()` calls `sweep_stale_temp_files(repo)` at the start, cleaning leftover `.ass.xz.tmp` and atomic-write temp files from an interrupted conversion.
- `tests/test_export_subtitles.py` — added `test_a_crlf_ass_hashes_like_the_lf_text_main_read` (CRLF `.ass` + old-style LF prior hash lands in `rederived`, not `updated`), `test_export_episode_extracts_to_a_private_path_when_a_legacy_ass_is_published` (failed extraction preserves the legacy `.ass`), `test_export_episode_removes_a_legacy_ass_after_a_successful_export` (no `.ass` left beside `.ass.xz`), and `test_main_sweeps_stale_temp_files_from_the_subtitles_tree`; `_ass_writer` now accepts bytes.
- `tests/test_compress_subtitles.py` — added `test_a_valid_xz_of_wrong_bytes_is_not_accepted_as_verified` (valid xz of wrong bytes must fail the compare and keep the original) and `test_conversion_sweeps_stale_temp_files`.
- `changelog.d/compressed-subtitle-store.md` — says to run the converter on the server's subtitles checkout when upgrading an existing publisher (before the next publish) so the repository does not mix `.ass.xz` and legacy `.ass` under an outdated README; notes the stale-temp sweep.

### Evidence

- **TDD red:** `267ab82` (tests only) run before the implementation: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_export_subtitles.py tests/test_compress_subtitles.py` -> `3 failed, 66 passed`. The failures were the CRLF hash test (entry hash was over CRLF, not the old LF hash), the exporter stale-temp sweep test, and the converter stale-temp sweep test. The C2 guard tests and the legacy `.ass` removal test passed against the existing guards (they were present but untested, as the critic said).
- **Fix commit:** `555c7bd 20261223-compressed-subtitle-store: normalise ass hash and sweep stale temps`.
- **Targeted after fix:** `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_export_subtitles.py tests/test_compress_subtitles.py` -> `69 passed`.
- **Full suite:** `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0, all tests passed (1 skip as before).
- **Gate:** `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 66 hygiene finding(s) (0 blocking)`.
- **Marker:** `~/work/code/.team/notes/compressed-store3.done` touched.

### Escalations / notes

- The real public `DubTitlerr-subtitles` checkout was not modified. The lead/user must run `tools/compress_subtitles.py --repo <server checkout>` with the repo venv or container (it needs `pysubs2`) when upgrading the publisher, as the changelog now says.
- N4 (fsync before removing the original) was a nit not requested for this round and was left unchanged.
