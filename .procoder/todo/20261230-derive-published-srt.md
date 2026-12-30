# feat(tools): one-off rebuild of published .srt files from the published .ass

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new tool under tools/, its tests, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b478, branch feat/derive-published-srt. GitHub #475, step 3 of /home/xena/work/dubtitlerr/.team/notes/srt-ass.md (read it): a one-off offline tool that derives each published .srt from its .ass.xz (reuse the dub-event and SRT writer code in tools/recover_dub_srt.py; fail closed when it yields nothing) and updates files.srt.sha256 and the entry sha256. Dry run by default; writing needs an explicit flag and writes atomically. It must skip the 11 truncated or empty episodes listed in that note (detect them by rule, not by name) and report them, and handle a partially_reviewed entry explicitly (never silently). Do NOT change tools/export_subtitles.py (another task owns it). Run the dry run on a read-only copy of /home/xena/work/dubtitlerr/DubTitlerr-subtitles and report counts; change no published file.

## Acceptance criteria

- [ ] A test with a pre-repair .srt and a repaired .ass ends with the .srt matching the .ass dialogue and correct hashes.
- [ ] A truncated .ass leaves both published files untouched and is reported.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

Done, after the REJECT on `607b59dd`. Any uncovered trailing cue now keeps both files and reports the episode. A dry run would still rebuild 1,373 of 1,811 episodes and skip the same 11. No published file was changed. Code commit `fff8550e` on `feat/derive-published-srt`, not pushed. The branch sits directly on `fix/export-srt-source` (`50e4905d`) with five commits of its own; it does not include #472, which arrives on merging with `main`.

### What changed

- `tools/derive_published_srt.py`: the "more than 5" guard is gone. It uses `uncovered_cues` from `tools/export_subtitles.py`; one cue is enough to skip.
- `tools/derive_published_srt.py`: selects and writes lines with the exporter's `_dialogue_events` and `_srt_from_events`, in place of the `tools/recover_dub_srt.py` pair the Description names, so the guard and the output share one dialogue rule. On the published set the output is cue for cue the same as the old writer's.
- `tests/test_derive_published_srt.py`: 34 tests. `changelog.d/derive-published-srt.md` is unchanged. `tools/export_subtitles.py` is unchanged.

### Review finding F1

- **1 to 5 missing tail cues:** fixed. `test_an_ass_that_stops_even_one_cue_early_never_shortens_the_srt` (1 to 6) failed on the old guard and passes.
- **Spoken cue after a song:** fixed, `test_a_spoken_cue_after_a_song_still_counts_as_cut_short`.
- **Cues lost under a song span:** not changed. The shared rule exempts song-covered cues, so dialogue lost under one cannot be detected.
- **Also fixed:** an `.ass` end time rounded up to the centisecond hid an abutting last cue (test at 10003 to 10009 ms; the tool adds 10 ms to cue starts). An `.srt` with no readable cues is now `unparseable`, not rebuilt.

### Behaviour the reviewer should check

- **Gaps before the last dialogue line** do not block a rebuild under the shared rule. Each such episode is now named in the output.
- **A missing last cue that overlaps the line before it in time** counts as covered and is not named.
- Unchanged: cues are compared by words and times (10 ms); a reviewed or recorded entry, or a hash mismatch, is left alone and reported.

### Evidence per criterion

- **Pre-repair `.srt` + repaired `.ass`:** `test_rebuilds_the_srt_from_the_ass_dialogue_with_correct_hashes`, `test_the_rebuilt_srt_is_the_one_the_exporter_would_publish`.
- **Truncated `.ass` untouched and reported:** the two tail tests above and `test_an_incomplete_ass_leaves_both_files_untouched_and_is_reported[truncated]`.
- **Gate:** `procoder check` exit 0, 0 blocking. It needs the worktree's `.venv` on `PATH`; system Python has no `xdist` and reports the tests as failed.
- **Suite:** `python -m pytest -q -n auto` (8 workers, `.venv`) exit 0, no `FAILED` lines.
- **Lint:** `ruff check .` passes. `ruff format --check .` lists 8 files this change does not touch.

### Dry run

Temporary clone of the subtitles repository at `3e916bd`, the same revision as before.

`dry run: empty=1 matches=427 truncated=10 would-rebuild=1373` (the tool's own exit code 0; `--apply` also 0)

- No episode's outcome differs from the old tool's. The 11 skipped are the 11 in the #475 note.
- `--apply` on a copy: 1,373 `.srt` changed, 0 bad hashes over 1,811 entries, 0 community-pack files changed. A second run: `matches=1800 truncated=10 empty=1`, nothing changed.
- Cues: 707,631 before, 707,261 after, 370 fewer. This replaces my earlier "372 fewer, and 2 more".
- Five rebuilt episodes drop one cue before the last line, each named: One Pace S27E01 and S30E05, JoJo (2012) S04E23, JUJUTSU KAISEN S03E05, Digimon (1999) S01E50.

### Escalations (none blocks this task)

- **Exporter has the same rounding gap (owner of `tools/export_subtitles.py`):** `uncovered_cues` tests `start >= last`. With an `.ass` written by pysubs2, a line ending at 10005 to 10009 ms is stored as 10010, and a missing cue starting there is not flagged (checked directly). Whether ffmpeg-written `.ass` files round the same way is unverified.
- **Order of the real run:** use an up-to-date checkout with the publisher stopped, after the exporter fix is deployed.
- **The 11 skipped episodes** need a forced re-export.
- **pysubs2 format detection** fails on an `.ass` with a long Aegisub header; `dub_events` (`tools/recover_dub_srt.py`) still relies on it. This tool no longer does.
- **Digimon (1999) S01E10** may be cut short in both published files; comparing them cannot show it.
