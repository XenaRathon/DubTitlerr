# fix(export): one-time repair of 30 episodes with sung .srt lines

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/derive_published_srt.py, its tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-sung, branch fix/sung-lines-override. tools/derive_published_srt.py skips published episodes whose .srt has cues the .ass lacks. The user approved dropping those sung lines for exactly these 30 episodes, once: Sword Art Online S01E01-E14 and S01E25; One Piece "One Pace" S17E03-E06, S27E01-E06, S36E29-E32; JoJo's Bizarre Adventure S01E14. Add an explicit override that takes the episode list from a file (ship no default, no show-wide or pattern match): only a listed episode may lose uncovered cues; every other refusal (no dialogue, cut-short track) still applies to listed episodes too. The dry run prints each cue it would drop so they can be checked. Write the list file to /home/xena/work/dubtitlerr/.team/notes/sung-override-episodes.txt using the real episode keys from the public subtitle repo checkout you used before; dry run only, never --apply, no push. Report how many of the 30 would rebuild and whether any dropped cue does not look sung.

## Acceptance criteria

- [ ] Without the override the tool behaves as before.
- [ ] With it, only listed episodes may drop uncovered cues, and each dropped cue is printed.
- [ ] A listed episode refused for another reason stays refused.
- [ ] `procoder check` has no blocking finding and the suite passes.

User decision 2026-12-31 (after the first reviews): also allow these cues, one by one, on top of the song rule. Add an approved-cue list (exact episode key, start time and text; no patterns, no show-wide entry) that lets exactly that cue be dropped, including after the last dialogue line. Entries: the 9 One Pace opening cues marked "Probably" in your table (S17E05, S17E06, S27E01, S27E02, S27E03 x2, S27E05 x2, S27E06), and every blocking tail cue of SAO S01E04, S01E05, S01E25 and One Pace S36E29, S36E31. NOT approved: JoJo S01E14, SAO S01E02 and S01E03, One Pace S36E30 and S36E32. Write it to the notes folder beside the episode list; the dry run should rebuild 25 of the 30.

## Acceptance criteria (addition)

- [ ] A cue is dropped outside a song only when the approved-cue list names that exact episode, time and text; anything else in the episode still blocks it.

## Evidence

## Result

Done, critic F1 fixed. The dry run now rebuilds **13 of the 30** listed episodes. The other 17 stay refused and each names the cues that block it. `--apply` was not run and nothing was pushed.

### What changed

- `tools/derive_published_srt.py`: `--drop-uncovered <file>` takes one `show/season/episode title` per line, exact match, no default. A listed episode may drop an uncovered cue only if at least half of it is inside a song event of the `.ass` and it does not end after the last dialogue line. Any other uncovered cue keeps the whole episode refused, printed as `cannot drop:` with its time, text and reason. A list that is unreadable, empty or names an unpublished episode stops the run before any write.
- `tests/test_derive_published_srt.py`: the critic's front-loss and middle-loss cases, one spoken cue among sung ones, under and exactly half, a sign that is not a song, and both tail reasons. The tests from before this task are unedited.
- `changelog.d/derive-published-srt.md`: describes the flag.
- `/home/xena/work/dubtitlerr/.team/notes/` (not in git): `sung-override-episodes.txt` (the 30 keys, unchanged), `sung-override-dryrun.txt` (new run), `sung-override-refused.txt` (the 73 blocking cues).

Code commits: `8bb0a6fb`, `b310c45b`.

"Falls during a song event" is read as at least half of the cue's duration, the same share the tool already uses to decide that a cue is covered. Any overlap at all would have blocked nothing new.

### Evidence

Dry runs on a fresh clone of `DubTitlerr-subtitles` at `3e916bd`; the clone stayed clean.

| Run                                 | would-rebuild | matches | incomplete | empty | drop lines | cannot-drop lines |
| ----------------------------------- | ------------- | ------- | ---------- | ----- | ---------- | ----------------- |
| No flag                             | 1343          | 427     | 40         | 1     | 0          | 0                 |
| The 30-episode list                 | 1356          | 427     | 27         | 1     | 202        | 73                |
| The 11 cut-short and empty, as list | 1343          | 427     | 40         | 1     | 0          | 2635              |

- Criterion 1: the no-flag totals are unchanged, and the earlier tests pass unedited.
- Criterion 2: the drop and refusal tests pass; the list run adds exactly 13 rebuilds.
- Criterion 3: the cut-short, no-dialogue, unreadable-`.srt`, reviewed, hash-mismatch, front-loss and middle-loss tests pass with the episode listed; the 11 bad episodes are all refused.
- Criterion 4: `python -m pytest -n auto`, 8 workers: 9525 passed, 2 skipped. `ruff check .` passes. `procoder check --paths-from` on the three changed files: 0 unformatted, 0 blocking.
- TDD: 11 tool tests failed before the change.

Rebuild (13): SAO S01E01 and E06-E14; One Pace S17E03, S17E04, S27E04.

### What blocks the other 17

Under half inside a song event (10 episodes, 12 cues):

| Episode         | Cue start (s) | Text                                                                          | Looks sung?           |
| --------------- | ------------- | ----------------------------------------------------------------------------- | --------------------- |
| JoJo S01E14     | 149.2         | "I don't know."                                                               | Unsure, may be speech |
| SAO S01E02      | 1332.1        | "wait"                                                                        | Unsure, may be speech |
| SAO S01E03      | 1335.7        | "Let's go."                                                                   | Unsure, may be speech |
| One Pace S17E05 | 60.7          | "a place where there is If you're alive,"                                     | Probably              |
| One Pace S17E06 | 231.8         | "If you want to die, I will protect you from the moment"                      | Probably              |
| One Pace S27E01 | 30.3          | "Oh I know what I'm supposed to do!"                                          | Probably              |
| One Pace S27E02 | 31.1          | "I know what I'm supposed to do to Don't let"                                 | Probably              |
| One Pace S27E03 | 30.0, 143.9   | "Oh, I know what I'm supposed to do..." and "Don't forget to fight together?" | Probably              |
| One Pace S27E05 | 352.1, 409.0  | "We fight together." and "Don't forget, we fight together."                   | Probably              |
| One Pace S27E06 | 30.2          | "All I know what I'm supposed to do?"                                         | Probably              |

After the last dialogue line, all of them during a song event (7 episodes, 61 cues): SAO S01E04 (5), E05 (8), E25 (8); One Pace S36E29 (1), E30 (19), E31 (1), E32 (19).

"Probably" rests on text and position: these lines sit at the edges of or gaps between opening-song events, and similar lines recur across episodes. No audio was listened to, for these or for the 202 dropped cues.

### Escalations

- **The 7 tail episodes (decision).** May a listed episode drop cues after its last dialogue line when they fall during a song? That would give 20 of 30 (unverified: those 7 have not been through the later hash and reviewed checks). The S36E30 and E32 tails do not read clearly as lyrics and may hold speech.
- **The 12 under-half cues (decision).** May the nine One Pace cues marked "Probably" go? The tool has no per-cue allowance, so that would need a change.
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
