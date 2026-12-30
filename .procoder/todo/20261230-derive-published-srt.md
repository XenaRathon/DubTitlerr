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

Done. `tools/derive_published_srt.py` rebuilds each published `.srt` from its `.ass.xz` and updates `files.srt.sha256` and the entry `sha256`. On the published set it would rebuild 1,373 of 1,811 episodes and skip the 11 truncated or empty ones. No published file was changed. Code commit `e69c9ca0`, not pushed.

### What changed

- `tools/derive_published_srt.py`: the tool. `--repo <checkout>` is a dry run; `--apply` writes each `.srt` and its manifest atomically, one episode at a time.
- `tests/test_derive_published_srt.py`: 20 tests, written first (they failed on the missing module).
- `changelog.d/derive-published-srt.md`: Added entry.

`tools/export_subtitles.py` is unchanged.

### Behaviour the reviewer should check

- **Truncation rule:** more than 5 `.srt` cues with no dialogue under them and no song over them. An `.ass` with no dialogue is always skipped.
- **Unchanged episodes:** cues are compared by words and times (10 ms), so line wrapping and centisecond rounding rewrite nothing.
- **`partially_reviewed`** (One Pace S35E50, no record): rebuilt, status kept, named in the output. A `reviewed` entry, or one with a checked-lines record, is left alone and reported, because the record holds the `.srt` hash.
- **Hash mismatch:** reported and left alone, except an `.srt` already equal to the derived one, so a killed run can finish.

### Evidence per criterion

- **Pre-repair `.srt` + repaired `.ass`:** `test_rebuilds_the_srt_from_the_ass_dialogue_with_correct_hashes` (also `test_crlf_ass_is_hashed_the_way_the_exporter_hashes_it`).
- **Truncated `.ass` untouched and reported:** `test_an_incomplete_ass_leaves_both_files_untouched_and_is_reported[truncated]`.
- **Gate:** `procoder check` exit 0, 0 blocking findings.
- **Suite:** `python -m pytest -q -n auto` (8 workers) exit 0, no `FAILED` lines. The output carries thread-exception warnings from `tests/test_repair_transport_retry.py`, which this change does not touch.
- **Lint:** `ruff check .` passes. `ruff format --check` passes on the new files; over the whole repo it lists 8 files this change does not touch.

### Dry run

Run on a read-only extract of the subtitles repository's `origin/master` `3e916bd`. The local checkout is two commits behind and lacks the `partially_reviewed` entry, so it was not used or pulled.

`dry run: empty=1 matches=427 truncated=10 would-rebuild=1373` (exit 0)

- The 11 skipped (10 truncated, 1 empty) are the 11 in the #475 note.
- 1,373 is the note's 1,384 differing episodes minus those 11.
- `--apply` on a throwaway copy: 1,373 `.srt` changed, 0 bad hashes afterwards, 0 community-pack files changed; a second run changed nothing (`matches=1800`).
- Cues: 372 fewer overall, the note's song-span total, and 2 more.
- Five rebuilt episodes each have one `.srt` cue with no dialogue and no song, which the rebuild drops without a per-episode message: One Pace S27E01 and S30E05, JoJo (2012) S04E23, JUJUTSU KAISEN S03E05, Digimon (1999) S01E50. No accepted episode has more than one.

### Escalations (none blocks this task)

- **Order of the real run:** use an up-to-date checkout with the publisher stopped, after the exporter fix is deployed. Before that, a re-muxed episode gets its `.srt` rebuilt from `conf.json` again.
- **The 11 skipped episodes** need a forced re-export.
- **pysubs2 format detection** fails on an `.ass` with a long Aegisub header (Life With an Ordinary Guy S01E04). The new tool works around it; `dub_events` (`tools/recover_dub_srt.py`) and `_published_cards` (`tools/export_subtitles.py`) still rely on detection.
- **Digimon (1999) S01E10** may be cut short in both published files; comparing them cannot show it.
