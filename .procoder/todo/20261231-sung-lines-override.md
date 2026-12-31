# fix(export): one-time repair of 30 episodes with sung .srt lines

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/derive_published_srt.py, its tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-sung, branch fix/sung-lines-override. tools/derive_published_srt.py skips published episodes whose .srt has cues the .ass lacks. The user approved dropping those sung lines for exactly these 30 episodes, once: Sword Art Online S01E01-E14 and S01E25; One Piece "One Pace" S17E03-E06, S27E01-E06, S36E29-E32; JoJo's Bizarre Adventure S01E14. Add an explicit override that takes the episode list from a file (ship no default, no show-wide or pattern match): only a listed episode may lose uncovered cues; every other refusal (no dialogue, cut-short track) still applies to listed episodes too. The dry run prints each cue it would drop so they can be checked. Write the list file to /home/xena/work/dubtitlerr/.team/notes/sung-override-episodes.txt using the real episode keys from the public subtitle repo checkout you used before; dry run only, never --apply, no push. Report how many of the 30 would rebuild and whether any dropped cue does not look sung.

## Acceptance criteria

- [x] Without the override the tool behaves as before.
- [x] With it, only listed episodes may drop uncovered cues, and each dropped cue is printed.
- [x] A listed episode refused for another reason stays refused.
- [x] `procoder check` has no blocking finding and the suite passes.
- [x] A cue is dropped outside a song only when the approved-cue list names that exact episode, time and text; anything else in the episode still blocks it.

User decision 2026-12-31 (after the first reviews): also allow these cues, one by one, on top of the song rule. Add an approved-cue list (exact episode key, start time and text; no patterns, no show-wide entry) that lets exactly that cue be dropped, including after the last dialogue line. Entries: the 9 One Pace opening cues marked "Probably" in your table (S17E05, S17E06, S27E01, S27E02, S27E03 x2, S27E05 x2, S27E06), and every blocking tail cue of SAO S01E04, S01E05, S01E25 and One Pace S36E29, S36E31. NOT approved: JoJo S01E14, SAO S01E02 and S01E03, One Pace S36E30 and S36E32. Write it to the notes folder beside the episode list; the dry run should rebuild 25 of the 30.

## Evidence

<!-- close-gate:begin sha256=5d280a7124c1a9f70cd9bfc67da28edeb8a0b932ac1e9e980550f4f54c478869 -->

Head: 67bece93b04abb1ac6d9db4a3a25f326c28d5eb2
Criteria sha256: b0a5b7179424163129ccea428a4082c3294c70bdfa2aa90800528ae41971b0f8

- reviewer: dubtitlerr-reviewer; review_sha 3f395f9c819f2dca24c176f873603b51b06eb081; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-sung-lines-override/reviewer-3f395f9.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 3d944cd94a94a17c40e080b8c6829387431e4a47; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-sung-lines-override/critic-3d944cd.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011564987/job/164142430000 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011564987/job/164142429981 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011564987/job/164142429784 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164142659485                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437788 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437781 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437523 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437886 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437775 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53011568158/job/164142437706 |

<!-- close-gate:end -->

## Result

Done: with both lists the dry run rebuilds **25 of the 30** listed episodes. The 5 refused are the ones not approved. `--apply` was not run and nothing was pushed.

### What changed

- `tools/derive_published_srt.py`: `--drop-uncovered <file>` takes one `show/season/episode title` per line, exact match, no default. A listed episode may drop an uncovered cue only if at least half of it is inside a song event of the `.ass` and it does not end after the last dialogue line. `--approved-cues <file>` excuses single cues from those two rules: episode key, start in milliseconds and text, tab-separated, all three equal. Every other blocked cue still refuses the whole episode and is printed as `cannot drop:`. An approved drop is printed as `drop: ... (approved)`.
- Both files: unreadable or empty stops the run before any write, as does an unpublished listed episode, a malformed cue line, a cue for an unlisted episode, or `--approved-cues` without `--drop-uncovered`. A cue entry that matches nothing is ignored, so a killed `--apply` run can be run again.
- `tests/test_derive_published_srt.py`: tests for both flags; the tests from before this task are unedited.
- `changelog.d/derive-drop-uncovered.md`: describes both flags (the older fragment was folded into 0.5.6).
- `/home/xena/work/dubtitlerr/.team/notes/` (not in git): `sung-override-episodes.txt` (30 keys), `sung-override-cues.txt` (32 approved cues), `sung-override-dryrun.txt` (the run with both), `sung-override-refused.txt` (the 41 cues still blocking).

Code commit: `c08b0821`.

"Falls during a song event" is read as at least half of the cue's duration, the same share the tool already uses to decide that a cue is covered.

### Evidence

Dry runs on a fresh clone of `DubTitlerr-subtitles` at `3e916bd`; the clone stayed clean.

| Run                            | would-rebuild | matches | incomplete | empty | drop lines | cannot-drop lines |
| ------------------------------ | ------------- | ------- | ---------- | ----- | ---------- | ----------------- |
| No flags                       | 1343          | 427     | 40         | 1     | 0          | 0                 |
| Episode list                   | 1356          | 427     | 27         | 1     | 202        | 73                |
| Episode list and approved cues | 1368          | 427     | 15         | 1     | 306        | 41                |

- The 32 lines marked `(approved)` are exactly the 32 entries of the cue file (compared by key, start and text): 9 One Pace opening cues and 23 tail cues (SAO S01E04 5, E05 8, E25 8; One Pace S36E29 1, E31 1). The other 72 added drops are the song-rule cues of those 12 episodes.
- Criterion 1: the no-flag totals are unchanged, and the earlier tests pass unedited.
- Criterion 2: the drop tests pass; the list runs add 13 and then 25 rebuilds.
- Criterion 3: cut-short, no-dialogue, unreadable-`.srt`, reviewed and hash-mismatch episodes stay refused when listed, and no-dialogue, reviewed and hash-mismatch also with an approved cue.
- Criterion 4: `python -m pytest -n auto`, 8 workers: 9544 passed, 2 skipped. `ruff check .` passes. `procoder check --paths-from` on the three changed files: 0 unformatted, 0 blocking.
- Added criterion: a start 1 ms off, different text, an approval for another listed episode, and an unapproved cue beside an approved one all stay blocked (tests); 19 new tests failed before the change.
- The run listing the 11 cut-short and empty episodes was not repeated. It last ran at `b310c45b` (all 11 refused); without `--approved-cues` the rules are unchanged, and the cue file names none of them.

### Still refused (5 of 30)

| Episode         | Blocking cues | What blocks it                                   |
| --------------- | ------------- | ------------------------------------------------ |
| JoJo S01E14     | 1             | "I don't know." at 149.2s, mostly outside a song |
| SAO S01E02      | 1             | "wait" at 1332.1s, mostly outside a song         |
| SAO S01E03      | 1             | "Let's go." at 1335.7s, mostly outside a song    |
| One Pace S36E30 | 19            | cues after the last dialogue line                |
| One Pace S36E32 | 19            | cues after the last dialogue line                |

No audio was listened to for any dropped cue.

### Escalations

- **Remaining limit.** Dialogue lost under an over-long song event before the last dialogue line would still be dropped for a listed episode.
- **Duplicate publications (outside `Owns:`).** One Pace S36E29 "Bonney and Kuma" and S36E31 have the same source fingerprint and file hashes, as do S36E30 "The Buster Call" and S36E32. S36E29 and E30 also each have a second entry under another title ("The Future Bonney Chooses", "Kuma's Life"), so the older two look left over from a renumbering (inferred). The list holds all four held-back entries.

## Review

678ec8d reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sung-lines-override/reviewer-678ec8d.json
criteria 4/4 met

678ec8d critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261231-sung-lines-override/critic-678ec8d.json
criteria 3/4 met; not met: 3 (No-dialogue, unreadable-srt, reviewed, hash-mismatch, late-sign (ATTACK 3 refused, rc=0, 2 cues kept) and trailing-truncation refusals apply to listed episodes, but plan_entry's only cut-short/damage check for may_drop=True is any(end > last for _, end in lost) (tools/derive_published_srt.py:138). Reproduced F1 live: a listed episode missing 98/100 middle dialogue lines (ATTACK 1) or 74/100 lines before the final cue (ATTACK 2), with zero song events in the .ass, returned rc=0 and dropped all those spoken lines.)

1. [F1] `tools/derive_published_srt.py:138` — should-fix: The cut-short/damage guard for listed episodes checks only any(end > last for _, end in lost), so a listed episode whose .ass lost dialogue before the final dialogue event (front or middle damage) has those spoken lines silently dropped even when there are zero song events. Verified live against derive.main(..., --drop-uncovered, --apply): (1) ATTACK 1: 100-cue .srt with .ass keeping only cue 0 (0-2s) and cue 99 (396-398s), no songs -> rc=0, applied: rebuilt=1, 98 spoken lines dropped, 2 cues remaining; (2) ATTACK 2: 100-cue .srt with .ass keeping cues 0-24 and cue 99, no songs -> rc=0, 74 spoken lines dropped, 26 cues remaining. Fix: also require dropped cues to overlap a song event (e.g., export_subtitles._song_spans) or refuse when non-song cues / a large share of cues are missing before last.
2. [F2] `tools/derive_published_srt.py:138` — info: Because may_drop=True does not check song-event overlap, the dry run also drops the three doubtful cues the coder flagged (JoJo S01E14 149.2-155.3s 'I don't know.' over a 2.4s opening credit, SAO S01E02 1332.1-1339.1s 'wait', SAO S01E03 1335.7-1338.5s 'Let's go.'). A song-overlap requirement (see F1) would protect these too.
3. [F3] `tools/derive_published_srt.py:225` — info: Verified unlisted-episode and sign protections: exact string match refuses case mismatches (ATTACK 5: rc=1, 3 cues kept), late Signs-style events do not advance last (ATTACK 3: refused, 2 cues kept), and 0 of the 302 drop: lines in sung-override-dryrun.txt belong to unlisted episodes.

deee17e reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sung-lines-override/reviewer-deee17e.json
criteria 4/4 met

deee17e critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-sung-lines-override/critic-deee17e.json
criteria 4/4 met
prior findings: F1 fixed, F2 fixed, F3 confirmed

a766baa reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sung-lines-override/reviewer-a766baa.json
criteria 5/5 met

1. [R1] `.procoder/todo/20261231-sung-lines-override.md:24` — info: The heading 'Acceptance criteria (addition)' makes `close-gate --criteria-hash` exit 2 ('more than one Acceptance criteria heading'), so the task cannot be closed by close-gate until the lead folds that criterion into the original criteria checklist (or renames the heading to h3). Not a code defect: the code itself is PASS. Evidence for criterion 5 cites close-gate --criteria-hash failing for the same reason.

a766baa critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-sung-lines-override/critic-a766baa.json
criteria 5/5 met
prior findings: R1 confirmed

1. [N1] `tools/derive_published_srt.py:110` — info: read_approved() uses str.isdecimal() so non-ASCII Unicode digits parse to int (probe T6: Arabic-Indic 100 matched start_ms 100), and blocked_cues() matches (cue.start, cue_words(cue)) without end_ms (probe T4: same start+text with 60s end dropped). Neither violates the task spec (episode, start time, text); noting for completeness.

3d944cd critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-sung-lines-override/critic-3d944cd.json
criteria 5/5 met
prior findings: R1 fixed

1. [N1] `tools/derive_published_srt.py:110` — info: Unchanged from a766baa: read_approved() uses str.isdecimal() (accepting non-ASCII Unicode digits) and blocked_cues() matches (cue.start, cue_words(cue)) without end_ms, matching the task spec (episode, start time, text).

3f395f9 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sung-lines-override/reviewer-3f395f9.json
criteria 5/5 met
