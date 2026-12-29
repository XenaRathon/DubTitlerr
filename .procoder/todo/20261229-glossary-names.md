# feat: complete the glossaries of shows that already have one

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossaries/, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-gnames, branch feat/glossary-names. GitHub issue #353 (read it with gh issue view 353). For every glossary under glossaries/, add missing character, place and term names from general sources (the show's wiki cast and term lists), using the dub spellings, through the repo's normal acquire/verification tools where possible. NEVER take names from the name-accuracy miss lists, test episodes or their references under .team/notes (that would inflate the score); do not open those files. Do not add ordinary English words as names. Record per show: names added, the source, and how each was verified. Do not change what existing entries mean.

## Acceptance criteria

- [ ] Every existing glossary has been checked against a named general source and missing names added.
- [ ] Glossary audit tool and `procoder check` report no blocking finding.

## Evidence

## Result

Added 378 names and 159 phrases across all 15 glossaries, appended to `names` and `phrases`. Commit `c732a8a8` on `feat/glossary-names`, not pushed. Criterion 2 is only partly met: the audit still exits 1 on findings that were there before. Dub spellings are not checked against dub subtitles (**unverified**).

### What changed

- `glossaries/*.json` (15 files): new entries appended.
- `tests/fixtures/glossary_additions_353.json`: per glossary, the wiki API used and every added term with the wiki title or redirect that matched it. This is the full per-show record.
- `tests/test_glossary_additions.py`: additions are shipped, reach the repair prompt, are not ordinary words, and `correct()` leaves listed spellings alone.

### Per show

Verification for every row: the term appears as whole words in a main-namespace title or redirect of that wiki. A match shows the wiki uses the spelling, not that the dub does. A single token can match on a page that is not the character's own (a fight page, for example).

| Glossary                    | Names | Phrases | Source (`*.fandom.com`)                                         |
| --------------------------- | ----- | ------- | --------------------------------------------------------------- |
| Cowboy Bebop                | 24    | 10      | cowboybebop                                                     |
| Cyberpunk Edgerunners       | 20    | 11      | cyberpunk (Edgerunners categories)                              |
| Darker Than Black           | 29    | 10      | darkerthanblack                                                 |
| Delicious in Dungeon        | 36    | 7       | delicious-in-dungeon                                            |
| Fire Force                  | 42    | 15      | fireforce                                                       |
| Frieren                     | 32    | 6       | frieren                                                         |
| Jujutsu Kaisen              | 19    | 19      | jujutsu-kaisen                                                  |
| My Hero Academia Vigilantes | 27    | 10      | myheroacademia                                                  |
| My Hero Academia            | 29    | 21      | myheroacademia                                                  |
| One Pace                    | 5     | 0       | onepiece                                                        |
| Reborn as a Vending Machine | 27    | 4       | reborn-as-a-vending-machine, plus the English Wikipedia article |
| Spy x Family                | 28    | 12      | spy-x-family                                                    |
| Serial Experiments Lain     | 13    | 10      | lain                                                            |
| Trigun (1998)               | 33    | 14      | trigun (manga-only and movie-only names removed)                |
| Trigun Stampede             | 14    | 10      | trigun                                                          |

Candidates were picked by hand from the wiki category lists. No file under `.team/notes`, no test episode and no reference was opened.

Left out: names the wiki does not carry, ordinary words, names that would make `correct()` rewrite another wiki word (for example Yamato would rewrite Yamada; Denki would rewrite Tenko), and, for JJK and MHA, candidates that did not fit the 1000-character repair prompt cap.

### Checks

Criterion 1 (every glossary checked, names added):

- The fixture has 15 keys, matching `glossaries/*.json` (`test_record_covers_every_shipped_glossary`).
- Comparison against `4ac0bef4`: old `names` and `phrases` are an unchanged prefix and every other key, `initial_prompt` included, is identical: `altered existing: []`.

Criterion 2 (no blocking finding):

- `procoder check` with `.venv/bin` on `PATH`: `6 hygiene finding(s) (0 blocking)`.
- `python -m pytest -n auto`: `7913 passed, 1 skipped`. One earlier run failed once on `test_bakeoff.py::test_openai_does_not_follow_a_redirect_and_never_forwards_the_key`, and passed 3/3 alone and in the next full run. It looks flaky.
- `glossary_audit.py glossaries/*.json` (with wamerican and freshly fetched wiki titles): **exit 1, before and after**. No new findings. Existing ones remain, all split words of longer names or curated prompt words:
  - Bebop: Black, Spike, Swordfish, Syndicate, Valentine
  - Darker Than Black: Contractor. Fire Force: pyrokinetic
  - MHA: Endeavor, Hawks, Iida, Toga
  - One Pace: Chopper, Cobra, Cricket, Robin, Roger, Wiper
  - Vending Machine: Association, Hunters. Lain: Knights, Lain, Wired
  - Spy x Family: Academy, Bond, Briar, Forger, Princess, Thorn, Twilight
  - Trigun: Knives, Legato, Millions, Plant, Stampede. Stampede: Knives, Millions, Plant, Stampede
- `glossary_verify.py` was not run: no LLM backend answered on the local Ollama port. The new terms are not in `verified`, so a deployment's next verify run will adjudicate them.

### Escalations

1. **Audit exit 1:** decide whether "no new findings" meets criterion 2. Removing the existing entries would change the glossaries' current behaviour, so I left them.
2. **One Pace prompt cap:** it was already over 1000 characters. The five new names (Mihawk, Akainu, Shirahoshi, Fujitora, Koby) push `Mont Blanc Family` and `Mont Blanc Noland` out of the repair prompt. `Montblanc Noland` stays. A larger or smarter cap is in `repair.py`, outside `Owns:`.
3. **Gain check from issue #353** (episodes outside the measurement set): not done. I don't know which episodes are in the set without opening files this task forbids.
4. **Existing bug:** One Pace `correct()` already rewrites `Baroque Works` to `Brook Works` and `Thriller Bark` to `Thriller Brook`. The test exempts both. The fix is in `glossary.py`, outside `Owns:`.
5. **Hosts without `wamerican`:** the collision check used the real word list. On the 228-word fallback, more of the new names could rewrite ordinary words; only the listed spellings are tested there.
6. **Live libraries:** a deployment's glossary in its config volume does not pick these up from the repo by itself.
7. `gh issue view` was unavailable (403 on the GitHub token for this seat). I read #353 from the public API.
