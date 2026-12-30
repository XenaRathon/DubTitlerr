# fix(export): publish .srt from the delivered track and refuse truncated exports

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/export_subtitles.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b475x, branch fix/export-srt-source (stacked on fix/published-format). GitHub #475; read /home/xena/work/dubtitlerr/.team/notes/srt-ass.md, "Recommendation" steps 1 and 2: (1) extract_ass fails on a premature-end or read error in ffmpeg's stderr, and export_episode refuses when conf.json has more than a handful of non-song cards after the last .ass cue, keeping published files or publishing nothing; (2) derive the published .srt from the .ass (Dubtitles events, or all events when every style is Default), failing closed when empty. The one-off repair of already published files is another task (do not add it here). Sidecar-mode delivery of real bytes stays as is.

## Acceptance criteria

- [ ] conf.json text differing from the track yields a published .srt equal to the .ass dialogue.
- [ ] A track ending far before conf.json leaves published files untouched and reports it.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

Done: the published `.srt` now comes from the delivered `.ass`, and a truncated track no longer replaces published files. Committed on `fix/export-srt-source`, not pushed.

### What changed

- `tools/export_subtitles.py`: `extract_ass` fails on ffmpeg's premature-end and read errors; `export_episode` derives the `.srt` from the `.ass` dialogue, publishes nothing when there is none, and refuses a track with more than five non-song conf.json cards after its last dialogue line; `dialogue_srt` is removed.
- `tests/test_export_srt_source.py`, `tests/ass_fixtures.py`: new tests and a minimal real `.ass` builder.
- `tests/test_export_subtitles.py`, `tests/test_mux_sub_source.py`: stub `.ass` files had no dialogue, so they now use real ones; the `dialogue_srt` tests are gone. Two setups changed in substance: the every-queued-line-decided test now has the ruled line in conf.json and the track, and the failing-episode test re-delivers both episodes and patches `_next_record` (its old patch was never reached: an unparseable stub produced the asserted message).
- `changelog.d/export-srt-from-track.md`: changelog fragment.

### Evidence

- Criterion 1 (verified): `test_the_srt_is_the_track_dialogue_not_the_conf_text` passes.
- Criterion 2 (verified): `test_a_track_ending_far_before_conf_leaves_the_published_files_untouched` checks bytes, manifest entry and the stderr report; `test_a_late_sign_does_not_hide_cut_short_dialogue` also passes.
- Criterion 3 (verified): `procoder check` reports `6 clean, 0 unformatted, ... (0 blocking)`.
- TDD (verified): the new file gave 13 failed, 2 passed before the change (the 2 guard against over-refusing), and 15 passed after it.
- Suite (verified): `pytest` gives 8745 passed, 2 skipped.
- Real ffmpeg 9.1 (verified): `extract_ass` returns True for a healthy mkv, and False for a truncated one (`File ended prematurely`) and one with a junk tail (`exceeds containing master element`), both of which ffmpeg exits 0 on. The read-error patterns are tested with stubbed stderr only.
- Song spans (verified): the merge keeps sign and song style names (`dub_signs_merge.py:808-882`), so the exporter finds the same spans in the final `.ass`.

### Notes for the lead

- Published files change only when an episode's fingerprint changes, because `plan_export` skips unchanged ones. The mismatched `.srt` files and the 11 truncated episodes still need the separate repair task or a forced re-export.
- A re-exported `reviewed` entry keeps its old files when the new `.srt` differs (keep-published rule); so does a `partially_reviewed` one with no line known to be checked.
- With no usable conf.json the export continues and logs that completeness was not checked.
- The dialogue-selection rule now exists in both `tools/export_subtitles.py` and `tools/recover_dub_srt.py:40-69`. The latter is outside `Owns:` and takes a path with format autodetection, so it was not reused.
