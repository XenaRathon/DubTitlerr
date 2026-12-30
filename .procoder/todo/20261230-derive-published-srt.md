# feat(tools): one-off rebuild of published .srt files from the published .ass

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new tool under tools/, its tests, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b478, branch feat/derive-published-srt. GitHub #475, step 3 of /home/xena/work/dubtitlerr/.team/notes/srt-ass.md (read it): a one-off offline tool that derives each published .srt from its .ass.xz (reuse the dub-event and SRT writer code in tools/recover_dub_srt.py; fail closed when it yields nothing) and updates files.srt.sha256 and the entry sha256. Dry run by default; writing needs an explicit flag and writes atomically. It must skip the 11 truncated or empty episodes listed in that note (detect them by rule, not by name) and report them, and handle a partially_reviewed entry explicitly (never silently). Do NOT change tools/export_subtitles.py (another task owns it). Run the dry run on a read-only copy of /home/xena/work/dubtitlerr/DubTitlerr-subtitles and report counts; change no published file.

## Acceptance criteria

- [x] A test with a pre-repair .srt and a repaired .ass ends with the .srt matching the .ass dialogue and correct hashes.
- [x] A truncated .ass leaves both published files untouched and is reported.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=1fa98edb6e3b017379b78eca547b99798b15392a54131ee30de2267796e5ec1c -->

Head: ec0960a5ae324c74d7069279e84ada81b4352af1
Criteria sha256: 8285937324c468efc7c036bbac2a94079f13f59db0e5ccb0c04a9ba5071ed99b

- reviewer: dubtitlerr-reviewer; review_sha ec0960a5ae324c74d7069279e84ada81b4352af1; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-derive-published-srt/reviewer-ec0960a.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha ec0960a5ae324c74d7069279e84ada81b4352af1; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-derive-published-srt/critic-ec0960a.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847747938/job/163597353646 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847747938/job/163597354216 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847747938/job/163597353293 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163597589399                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597361693 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597362057 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597362092 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597362139 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597362078 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52847752484/job/163597362173 |

<!-- close-gate:end -->

## Result

Done: the tool now refuses an episode on the exporter's shared keep-rule (`uncovered_cues`) alone, and the F1 and F2 tests pass as normal tests. The dry run on the current published set would rebuild 1343 of 1811 episodes, leave 427 that already match and skip 41 (two decisions under Escalations). `--apply` was not run, no published file was changed, nothing pushed.

### What changed

- Merged `137a3a6` (merge commit `642687d3`).
- `tools/derive_published_srt.py` (`40b94fae`): any `.srt` cue the `.ass` dialogue does not hold, anywhere in the episode, keeps both files and lists it as `incomplete` with the count and first time. Its own song-aware `dropped_cues` check and its 10 ms shift of cue times are gone. No override flag.
- `tests/test_derive_published_srt.py`: xfail marks removed; three tests that asserted rebuilding over lost or sung cues now assert that both files are untouched.
- `changelog.d/derive-published-srt.md`: wording follows the new rule.
- `tools/export_subtitles.py`: no edit; `git diff 137a3a6` on it is empty.

### Evidence

- Criterion 1 (verified): `test_rebuilds_the_srt_from_the_ass_dialogue_with_correct_hashes` passes.
- Criterion 2 (verified): `test_an_incomplete_ass_leaves_both_files_untouched_and_is_reported` and the cut-short, F1, F2, middle-cue and sung-cue tests pass.
- Criterion 3 (verified): see the gate line below.
- TDD (verified): after the merge and before any edit, 5 tool tests failed (F1 and F2 as strict XPASS, 3 asserting the old rule). With the updated tests and the old tool, the new refusal assertions failed. After the change all 36 pass.
- Suite (verified): `python -m pytest -n auto`, 8 workers, this checkout's `.venv`: exit 0, 8845 passed, 2 skipped. `ruff check .` passes.
- Gate (verified): `procoder check --paths-from` on the three changed files and this task file: 4 clean, 0 unformatted, 0 unchecked, 0 blocking (info findings only).

### Dry run (verified)

On a fresh clone of `DubTitlerr-subtitles` in the scratchpad: exit 0, the clone stayed clean.

| Commit                                  | Episodes | would-rebuild | matches | incomplete | empty |
| --------------------------------------- | -------- | ------------- | ------- | ---------- | ----- |
| `3e916bd` (`origin/master`, 2026-12-28) | 1811     | 1343          | 427     | 40         | 1     |
| `ab67fdc` (the local checkout's HEAD)   | 1785     | 1317          | 427     | 40         | 1     |

The 41 skipped episodes are the same at both commits. The 40 and 1 are also the totals the exporter task measured at `ab67fdc`.

- Cut-short tracks, 10: Digimon S01E22; JUJUTSU KAISEN S03E04; JoJo (2012) S01E17; One Pace S13E02, S13E08, S14E11, S19E04, S36E28; Vending Machine S01E04, S02E08.
- No dialogue, 1: One Piece (1999) S23E03.
- Other `incomplete`, 30: Sword Art Online S01E01-E14 and E25; One Pace S17E03-E06, S27E01-E06, S36E29-E32; JoJo (2012) S01E14. The exporter task traced these to `.srt` cues under songs; I did not re-check that.
- `partially_reviewed`: at `3e916bd`, One Pace S35E50 is named in a note, keeps its status and would be rebuilt. At `ab67fdc` it was still `unreviewed`.

### Limits

- The tool has no decision store, so it cannot excuse lines a reviewer removed, as the exporter does. Such an episode would be skipped, not rewritten.
- A malformed timing line in an `.srt` is folded into the cue before it, which no cue check sees. In the published set this occurs 0 times: in all 1811 `.srt` files at `3e916bd` the number of `-->` lines equals the number of parsed cues (verified).

### Escalations

- **30 sung-cue episodes (decision):** may the `.srt` cues that the `.ass` lacks under songs be dropped? Until someone decides, the exporter and this tool both refuse these episodes, so they keep their pre-repair text.
- **11 cut-short or empty episodes:** this tool cannot repair them. `notes/srt-ass.md` recommends a forced re-export, then a rebuild of the video's track or an earlier `.ass` from git history. The exporter task reports that the episode with no dialogue will refuse even a healthy replacement, so it needs a manual repair.

### Noticed outside `Owns:`

- `tests/test_repair_transport_retry.py:267`: the test server thread raises `IndexError` on a request with no `content-length`. The suite passes; pytest reports it as `PytestUnhandledThreadExceptionWarning`.
