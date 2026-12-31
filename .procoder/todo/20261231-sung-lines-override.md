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

## Evidence

## Result

Done, with one shortfall: the dry run rebuilds 23 of the 30 listed episodes. The other 7 stay refused because lost cues end after the track's last dialogue line, which this override treats as a cut-short track. `--apply` was not run and nothing was pushed.

### What changed

- `tools/derive_published_srt.py`: `--drop-uncovered <file>` takes one `show/season/episode title` per line, exact match, no default. A listed episode may lose uncovered cues and each is printed as `drop:`. It is still refused if a lost cue ends after its last dialogue line. A list that is unreadable, empty or names an unpublished episode stops the run before any write.
- `tests/test_derive_published_srt.py`: tests for the override; the existing tests are unedited.
- `changelog.d/derive-published-srt.md`: describes the flag.
- `/home/xena/work/dubtitlerr/.team/notes/sung-override-episodes.txt` (not in git): the 30 keys.
- `/home/xena/work/dubtitlerr/.team/notes/sung-override-dryrun.txt` (not in git): the dry-run output, with all 302 `drop:` lines.

Commit `8bb0a6fb`.

### Evidence

Dry runs on a fresh clone of `DubTitlerr-subtitles` at `3e916bd`; the clone stayed clean.

| Run                                 | would-rebuild | matches | incomplete | empty | drop lines |
| ----------------------------------- | ------------- | ------- | ---------- | ----- | ---------- |
| No flag                             | 1343          | 427     | 40         | 1     | 0          |
| The 30-episode list                 | 1366          | 427     | 17         | 1     | 302        |
| The 11 cut-short and empty, as list | 1343          | 427     | 40         | 1     | 0          |

- Criterion 1: the no-flag totals equal the previous task's, and the existing tests pass unedited.
- Criterion 2: `test_only_a_listed_episode_drops_its_uncovered_cues_and_each_is_printed` passes; the list run adds exactly 23 rebuilds.
- Criterion 3: the cut-short, no-dialogue, unreadable-`.srt`, reviewed and hash-mismatch tests pass with the episode listed; the run listing the 11 bad episodes refused all of them.
- Criterion 4: `python -m pytest -n auto`, 8 workers: 9517 passed, 2 skipped. After that run one test decorator was reformatted and the 53 tool tests rerun: all pass. `ruff check .` passes. `procoder check --paths-from` on the three changed files: 0 unformatted, 0 blocking.
- TDD: the new tests failed before the flag existed (`unrecognized arguments: --drop-uncovered`).

### Dropped cues that may not be sung

All 372 lost cues in the 30 episodes overlap a song event in the `.ass`. That does not prove each is sung, and I did not listen to any audio. Most read as speech recognition of lyrics, some as invented filler ("Thank you", "much for watching"). Check these before `--apply`:

| Episode     | Time           | Text            | Why doubtful                                       |
| ----------- | -------------- | --------------- | -------------------------------------------------- |
| JoJo S01E14 | 149.2-155.3s   | "I don't know." | The only song event there is a 2.4s opening credit |
| SAO S01E02  | 1332.1-1339.1s | "wait"          | Mostly before the ending song                      |
| SAO S01E03  | 1335.7-1338.5s | "Let's go."     | Mostly before the ending song                      |

Also under half inside a song event, and probably sung: One Pace S17E05 (60.7s), S17E06 (231.8s), S27E01 (30.3s), S27E02 (31.1s), S27E03 (30.0s, 143.9s), S27E05 (352.1s, 409.0s) and S27E06 (30.2s). They sit at the edges of or gaps between opening-song events, and similar lines recur across episodes.

### Escalations

- **The 7 refused episodes (decision).** Each lost tail cue starts after the last dialogue line and lies around an ending song:

  | Episode              | Last dialogue | Song events   | Tail cue text                                  |
  | -------------------- | ------------- | ------------- | ---------------------------------------------- |
  | SAO S01E04           | 1323.5s       | 1337.7-1414.2 | "I'm in front of the heart of my heart" etc.   |
  | SAO S01E05           | 1326.0s       | 1337.7-1414.2 | "Thank you so much for watching."              |
  | SAO S01E25           | 1406.4s       | 1418.5-1505.8 | "I want to always be with you" etc.            |
  | One Pace S36E29, E31 | 1465.0s       | 1471.7-1556.2 | "Thank you."                                   |
  | One Pace S36E30, E32 | 1305.2s       | 1313.9-1401.0 | "No, I'm ready to go. Oh, my God." and similar |

  The S36E30/E32 tail (1332-1401s) does not read clearly as lyrics and may hold speech. All lost cues of these 7 are in `/home/xena/work/dubtitlerr/.team/notes/sung-override-refused.txt` (lines under each `refused=True` episode). Should a listed episode also drop tail cues that overlap a song event? That should rebuild all 30 (unverified: the 7 have not been through the later hash and reviewed checks). None of the 10 cut-short episodes has a lost cue under a song event, and the 11th has no dialogue, so it is refused earlier. But a future cut track under an over-long song event would pass unnoticed for a listed episode.

- **Duplicate publications (outside `Owns:`).** One Pace S36E29 "Bonney and Kuma" and S36E31 have the same source fingerprint and file hashes, as do S36E30 "The Buster Call" and S36E32. S36E29 and E30 also each have a second entry under another title ("The Future Bonney Chooses", "Kuma's Life"), so the older two look left over from a renumbering (inferred). The list holds all four held-back entries.
