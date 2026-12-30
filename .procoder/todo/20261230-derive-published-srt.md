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

**Not finished: F1 and F2 are still open, and two older tests now fail.** Scope changed by the lead mid-task: coder5 is replacing the shared keep-check in `tools/export_subtitles.py`, so this task adds only the F1 and F2 regression tests. The tool will be finished on coder5's rule once it passes review. Do not run `--apply` before then. No published file was changed; nothing pushed.

### What changed

- Merged the exporter branch head `8ac3208c` (merge commit `c26e7b76`).
- `tests/test_derive_published_srt.py`: two tests marked `xfail(strict=True)`, commit `f5762f6f`. F1: a tail under a song event. F2: a last cue overlapping the only line. Strict means they fail the suite as soon as the new rule fixes them, so the marks get removed then.
- `tools/derive_published_srt.py`, `tools/export_subtitles.py`: no edit of mine.

### Evidence

- **F1, F2 reproduce (verified):** `pytest tests/test_derive_published_srt.py -n0 --runxfail -k "f1_ or f2_"` gave 2 failures; without `--runxfail`, 2 XFAIL.
- **Suite:** `python -m pytest -q -n auto -rxf` exit 1. Two XFAIL (the new tests) and two FAILED:
  - `test_a_single_dropped_cue_before_the_last_dialogue_line_is_not_truncation`
  - `test_cues_dropped_from_the_middle_are_named`
- **Cause of the two failures:** the tool calls the exporter's `uncovered_cues`, which since `8ac3208c` counts an uncovered cue anywhere, so both episodes now report `truncated` and are kept. The same file passes on `9a9d8b0f`, before the merge (34 tests, exit 0).
- **Gate:** `procoder check tests/test_derive_published_srt.py` has 1 blocking finding, `python tests: FAILED` (the two above). Criterion 3 is therefore **not met**.
- **Lint:** `ruff check .` passes.

### For whoever finishes it (does not block coder5)

- **F1 and F2 need more than a song or overlap tweak (verified on the old code):** F1 is the song exemption; F2 is a 100 ms overlap counting as cover (`MIN_COVER_MS` = 50).
- **Time tolerance:** in a trial one-to-one pairing on the published clone `ab67fdc`, many `.ass` times sat 7 to 16 ms from the `.srt` times (483 episodes held back at 10 ms, mostly for this). A rule that pairs cues by time needs about 20 ms.
- **The two failing tests** assert behaviour the new rule may forbid; update them with it.
- **A third silent loss (verified with pysubs2):** an `.srt` block with a malformed timing line is folded into the cue before it, so no check over parsed cues sees it. Comparing the number of `-->` lines with the number of parsed cues catches it.
- **My unused tool-side check** is saved, uncommitted, at `/tmp/claude-1000/s/086187779272/scratchpad/b478-own-check.patch`; a reboot can clear it.
