# fix(export): publish .srt from the delivered track and refuse truncated exports

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/export_subtitles.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b475x, branch fix/export-srt-source (stacked on fix/published-format). GitHub #475; read /home/xena/work/dubtitlerr/.team/notes/srt-ass.md, "Recommendation" steps 1 and 2: (1) extract_ass fails on a premature-end or read error in ffmpeg's stderr, and export_episode refuses when conf.json has more than a handful of non-song cards after the last .ass cue, keeping published files or publishing nothing; (2) derive the published .srt from the .ass (Dubtitles events, or all events when every style is Default), failing closed when empty. The one-off repair of already published files is another task (do not add it here). Sidecar-mode delivery of real bytes stays as is.

## Acceptance criteria

- [x] conf.json text differing from the track yields a published .srt equal to the .ass dialogue.
- [x] A track ending far before conf.json leaves published files untouched and reports it.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=2b52fa80e3500d900eb1f95b449a3ad07871886ed6d34405ad1d562f1ef8524d -->

Head: 137a3a64a25bddeeeb66a8c2b45ce19078305e1c
Criteria sha256: 43aa12a366d260036ff69414fd007a571284e07cdef2fe78ea0240ab876e02e0

- reviewer: dubtitlerr-reviewer; review_sha 137a3a64a25bddeeeb66a8c2b45ce19078305e1c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-export-srt-source/reviewer-137a3a6.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info
- critic: dubtitlerr-critic; review_sha 137a3a64a25bddeeeb66a8c2b45ce19078305e1c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-export-srt-source/critic-137a3a6.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842929154/job/163580890994 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842929154/job/163580890632 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842929154/job/163580891062 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163581288977                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899710 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899679 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899091 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899642 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899613 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52842933657/job/163580899534 |

<!-- close-gate:end -->

## Result

Done: the published `.srt` now comes from the delivered `.ass`, and a truncated track no longer replaces published files. The reviewer's F1 and F2 on e1e2ea0 are fixed (`dd859ff3`, `61427627`). Committed on `fix/export-srt-source`, not pushed.

### What changed

- `tools/export_subtitles.py`: `extract_ass` fails on ffmpeg's premature-end and read errors; `export_episode` derives the `.srt` from the `.ass` dialogue, publishes nothing when there is none, and refuses a track that the completeness rule below shows may be cut short; `dialogue_srt` is removed.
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
- The dialogue-selection rule now exists in both `tools/export_subtitles.py` and `tools/recover_dub_srt.py:40-69`. The latter is outside `Owns:` and takes a path with format autodetection, so it was not reused.

### Fixes after the e1e2ea0 review

- F1 (verified): a conf.json that exists but cannot be read, or is not a list, refuses the export. Timed cards with blank text count as trailing cards. When conf.json cannot vouch for the track (absent, empty, or a card with no text or no usable time), the track is compared with every published file (`.ass.xz`, `.ass`, `.srt`) and refused if it has fewer lines or ends more than 1 s earlier than any of them, or one cannot be read.
- F2 (verified): `_published_cards` selects lines with `_dialogue_events`, so the `.srt` and the checked-lines record hold the same lines.
- TDD (verified): the first 12 new fix cases failed before `dd859ff3`; the 2 complete-`.srt`-beside-a-short-`.ass` cases failed before `61427627`.
- Suite (verified): `pytest` gives 8761 passed, 2 skipped. One earlier run had `test_wiki_url_guard.py::test_a_real_redirect_to_ftp_is_never_attempted` fail once; it passed alone and on the full rerun.
- Gate (verified): `procoder check` on the changed files reports 0 blocking.

Effects to know:

- When conf.json cannot vouch for a track, a healthy one can also be kept back: a rebuild that dropped a line, or an old `.srt` holding sung lines the `.ass` omits. This follows "never overwrite with a shorter one".
- A delivered `.srt` sidecar is published as before, with no completeness check ("sidecar-mode delivery stays as is").
- Escalation: `contribution_checks._cards` and `_dialogue_style` (branch of #474/#477, outside `Owns:`) copy the old `DIALOGUE_STYLE in subs.styles` rule. Once both branches merge they will disagree with the exporter; `_dialogue_events` is the rule to reuse.

### Shared completeness rule (lead's addition, `da2698ad`)

- `uncovered_cues(subs, cues)` in `tools/export_subtitles.py` takes the parsed `.ass` and `(start_ms, end_ms)` pairs, and returns those starting at or after the last dialogue line that no song span covers. There is no tolerance count; the five-card threshold is gone.
- The exporter applies it to conf.json cards and to the published `.srt`, and keeps the files and reports the episode when it returns anything. An unreadable published `.srt` also refuses.
- TDD (verified): 6 new cases failed before the change. Suite: `pytest` gives 8767 passed, 2 skipped. `procoder check`: 0 blocking.
- Five older tests had a one-line track against two conf.json lines, which the rule rightly refuses; their tracks now hold both lines.
- For coder4: `tools/derive_published_srt.py` (branch `feat/derive-published-srt`) still has its own "more than 5" rule. Its branch needs this commit before it can import `uncovered_cues`.
- A healthy track that drops a closing card outside a song (a removed hallucination, or a card the merge drops as a duplicate of a sign) is now kept back and reported.

### Fixes after the critic's 50e4905 REJECT (C1, C2, C3)

This replaces the phrase list, the after-the-last-line rule for published files and the "unverified only" comparison described above.

- C1: any line ffmpeg prints at `-v error` fails the extraction, whatever it returns. `FFMPEG_CUT_INPUT` is gone.
- C2: every `.ass` export is compared with every published file (`.srt`, `.ass.xz`, `.ass`): each published cue has to be covered by a dialogue line (more than 50 ms, or half a shorter cue) or a song, and the track may not have fewer lines or end more than 1 s earlier. Sung cues and lines removed by a reviewer are left out. The conf.json check still counts only cards after the last line, because conf.json also holds cards the merge or repair dropped on purpose.
- C3: `.srt` cues are in start order, hold no blank line, and never end before they start.

Evidence:

- TDD (verified): 25 new cases failed before the change, among them real MKVs with the critic's three kinds of damage (junk tail, zero hole of 1024 bytes where the critic used 4096, 0xff overwrite).
- Suite (verified): `pytest` exit 0, 8794 passed, 2 skipped. `procoder check` on the changed files: 0 blocking.
- Published set (verified, read-only, `DubTitlerr-subtitles` at ab67fdc): the new rule run on each `.ass.xz` against its `.srt` holds back 10 of 1785 episodes (all with 10 or more cues missing) and finds 1 more with no dialogue; these are the known truncated ones. These are pairs that were published together, so this shows the rule finds truncation without flagging healthy pairs. How often it would hold back a legitimate rebuild is not measured.
- Healthy videos (verified): `extract_ass` returned True with no error output on the Dubtitles track of 19 library videos from 19 folders.

Effects for the lead:

- A published `.ass.xz` or `.ass` that cannot be read now blocks replacement even when conf.json is good; before, it was overwritten. Three older tests used junk bytes as published files, and their fixtures now hold real `.ass` content.
- A rebuild that merges or re-splits lines, or re-transcribes into fewer lines, is now kept back and reported, and stays so until the published files are dealt with by hand.
- A removal is excused only when it still matches its conf.json card; after a re-transcription it may not, and the episode is kept back.
- `uncovered_cues` now returns missing cues from the whole timeline, not only after the last line. coder4's `tools/derive_published_srt.py` needs to expect this.

### Fixes after the reviewer's 8ac3208 REJECT (R1, R2)

Done: one coverage rule now decides whether a published file may be replaced (`d549d1d5` and the commit after it, not pushed). It supersedes the earlier statements above about song exemptions, the line-count and end-time checks, the 50 ms overlap and the "10 of 1785" count.

- `uncovered_cues(subs, cues)` (same signature, for the repair tool): a published cue is held only when the union of the new track's dialogue covers at least half of the cue's own duration. It has no song or sign exemption.
- Every published file (`.srt`, `.ass.xz`, `.ass`) is compared with it. A published file that cannot be read or has no dialogue refuses. Lines a reviewer removed are still excused.
- Deleted: `_covers`, `MIN_COVER_MS`, `SAME_END_MS`, the line-count and end-time checks, and the candidate's song exemption in the published comparison.
- `changelog.d/export-srt-from-track.md` and `tests/test_export_srt_source.py` follow.

Evidence:

- TDD (verified): 11 tests failed before `d549d1d5`, among them R1 with and without conf.json, R2, and the over-long song published first and then a cut track. Unchanged and text-corrected re-exports are accepted; one more test, for a track with a backwards line re-exported unchanged, failed before its fix.
- Suite (verified): `python -m pytest -n auto` with 8 workers, using `../DubTitlerr-b475/.venv` (this checkout has none): 8809 passed, 2 skipped.
- Gate (verified): `procoder check --paths-from` on the three changed files and this task file: 0 blocking.
- Published set (verified, read-only, ab67fdc, real functions): 40 of 1785 pairs would be kept back on re-export of the same `.ass`, and 1 has no dialogue.

Escalation (a user or lead decision):

- 30 of those 40 are kept back only because the published `.srt` has cues under songs that its `.ass` does not carry as dialogue (measured in a side script: with published song spans excused, 10 remain). They are Sword Art Online S01E01-E14 and E25, One Pace S17E03-E06, S27E01-E06 and S36E29-E32, and JoJo S01E14. They stay frozen, later text corrections included: the exporter refuses them, and the repair tool skips them too. The decision: may those sung `.srt` cues be dropped? Excusing them inside the rule would let an over-long published song mask the next cut track.
- The one episode whose published `.ass.xz` has no dialogue now refuses even a healthy replacement, so it needs a manual repair.

Judgement calls for the lead:

- The conf.json check still needs to know which cards are sung. It takes this from the published `.ass`; on a first publish, when nothing is published, it takes it from the new track. So a first publish with an over-long song event can still publish a cut track, but cannot overwrite anything.
- Removed test `test_a_dropped_line_between_contiguous_neighbours_is_noticed`: under the half-coverage rule, a neighbouring line stretched over a lost line's time passes. Time coverage cannot tell it from a legitimate merge.
- coder4's `tools/derive_published_srt.py` (outside `Owns:`) imports `uncovered_cues`, so it will now skip episodes whose `.srt` has sung cues.

## Review

e1e2ea0 reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261230-export-srt-source/reviewer-e1e2ea0.json
criteria 2/3 met; not met: 2 (Refused on a readable, well-populated conf.json (test_a_track_ending_far_before_conf_leaves_the_published_files_untouched passes), but a cut-short track still overwrites complete published files when conf.json is unreadable or its cards have blank text (finding F1).)

1. [F1] `tools/export_subtitles.py:1058` — blocker: A cut-short track overwrites complete published files whenever _cards_after_track_end returns None (lines 387-389, 1058-1059) or skips the trailing cards (line 395). Failure scenario, reproduced via export_episode in mux mode with plan fingerprint change: first publish a 20-line track; then replace conf.json with truncated JSON ('{"cards": [{"start": 0') or a valid 20-item JSON list whose cards have text: "" (or missing text / end <= start), and re-export a track with only the first 4 dialogue lines ending at 11s. Both calls return an entry and overwrite the published .srt (now 4 cues, ending at 00:00:11,000) and .ass.xz, printing only 'no conf.json cards; completeness not checked' (or nothing) for the blank-text case. Unreadable-but-present conf.json should fail closed rather than skip the check, and timed cards with blank text should still count toward trailing cards.
2. [F2] `tools/export_subtitles.py:375` — should-fix: _dialogue_events and _published_cards (line 753) disagree on which .ass events are dialogue. When 'Dubtitles' is declared in [V4+ Styles] (as in tests/ass_fixtures.py) but every event has style 'Default', _dialogue_events returns the Default events while _published_cards sets merged=True from 'DIALOGUE_STYLE in subs.styles' and filters them all out. Reproduced with ass((0.0, 1.0, 'Default', 'one'), (2.0, 3.0, 'Default', 'two')) (the input of test_a_track_whose_every_style_is_default_contributes_every_event): export_episode publishes a 2-cue .srt together with a .review.json containing 0 lines and _published_cards(ass, srt) == 0, so the checked-lines record and contribution line IDs built from the .ass do not match the published .srt. Share one dialogue-selection rule between _dialogue_events and _published_cards.

50e4905 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-export-srt-source/reviewer-50e4905.json
criteria 3/3 met
