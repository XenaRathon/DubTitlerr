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

Fixed the reviewer's R1, R2, R3 and R5 in commits `4062ef19` and `354db346` (not pushed): 250 names and 98 phrases remain added (were 378 and 159). Criterion 2 is still not met: the glossary audit exits 1 on findings that predate this task (R4). Dub spellings are not checked against dub subtitles (**unverified**).

### Escalations

1. **R4, criterion 2:** decide: revise it to "no new findings", or authorise cleaning the 20 existing audit entries. I did not touch them, since the task says not to change what existing entries mean.
2. **`hallucination.repeat_loops` (outside `Owns:`):** it exempts every word of a listed phrase from loop removal. Exempting only whole names would let the removed phrases return (`All Might`, `The Wired`, `Demon King`, `Vash the Stampede` and others).
3. **Repair prompt cap (`repair.py`, outside `Owns:`):** of the five One Pace names only `Koby` fits without pushing out an older term. `Mihawk`, `Shirahoshi`, `Fujitora` are left out; `Akainu` is left out too (R5).
4. **Short names and `correct()` (`glossary.py`, outside `Owns:`):** many removed names are real dub names (`Andy`, `Enji`, `Shinso`, `Viktor`). Fuzzy and phonetic matching rewrites ordinary words towards them. A names list that is prompt-only would keep them.
5. **Limit of the check:** it covers words above a frequency floor. Under the full word list, 58 (word, glossary) rewrites remain across the 113,864 lowercase `wamerican-large` words, on rare ones such as `quadroon` -> `Katerina` and `soothsay` -> `Cithis`.
6. **Gain check from issue #353:** not done. I don't know which episodes are in the measurement set without opening files this task forbids.
7. **Existing bug:** One Pace `correct()` rewrites `Baroque Works` to `Brook Works` and `Thriller Bark` to `Thriller Brook`. The test exempts both.
8. **Live libraries:** a deployment's glossary in its config volume does not pick these up by itself.
9. **Licence, your call:** the two corpus files are about 29,000 lines derived from `wordfreq` (CC BY-SA 4.0) and SCOWL, committed to a public repo. They are unfiltered and contain slurs.
10. `gh issue view` was unavailable to the first pass (403); #353 was read from the public API.

### What changed

- `glossaries/*.json` (15 files): against `4ac0bef4`, entries are only appended.
- `tests/fixtures/glossary_additions_353.json`: per glossary, the wiki API and each added term with the wiki title or redirect that carries it.
- `tests/fixtures/english_common_words.txt`, `english_asr_forms.txt`: the test corpus, from `wordfreq` (CC BY-SA 4.0) filtered by SCOWL. 21,870 common words, and 6,994 forms `wamerican` lacks, including apostrophe-less contractions, slang and British spellings.
- `tests/test_glossary_additions.py`: new tests for rewrites, loop-removal exemption, prompt eviction and generic nouns.

### Removed, and why

- A single name that, on its own, rewrote a corpus word (`aint` -> `Andy`, `enjoy` -> `Enji`), with only the bundled word list as the gate. This is stricter than, and includes, hosts with `wamerican`.
- Creature kinds and epithets (`Basilisk`, `Cockatrice`, `Cyclops`, `Longshot` and the like).
- Phrases that newly exempted an ordinary word from loop removal (`Black Flash`, `The Wired`).
- Where the wiki title of a removed name is a full name that passes the same checks, I added it to `phrases` (`Enji Todoroki`, `Vincent Volaju`).

The exact removed terms are the diff `c732a8a8..354db346` of the record fixture.

### Per show

Verification is unchanged: the term appears as whole words in a main-namespace title or redirect of the wiki. That shows the wiki's spelling, not the dub's.

| Glossary                    | Names | Phrases | Source (`*.fandom.com`)                             |
| --------------------------- | ----- | ------- | --------------------------------------------------- |
| Cowboy Bebop                | 14    | 3       | cowboybebop                                         |
| Cyberpunk Edgerunners       | 14    | 6       | cyberpunk (Edgerunners categories)                  |
| Darker Than Black           | 23    | 6       | darkerthanblack                                     |
| Delicious in Dungeon        | 23    | 1       | delicious-in-dungeon                                |
| Fire Force                  | 18    | 14      | fireforce                                           |
| Frieren                     | 19    | 2       | frieren                                             |
| Jujutsu Kaisen              | 14    | 14      | jujutsu-kaisen                                      |
| My Hero Academia Vigilantes | 22    | 8       | myheroacademia                                      |
| My Hero Academia            | 21    | 13      | myheroacademia                                      |
| One Pace                    | 1     | 0       | onepiece                                            |
| Reborn as a Vending Machine | 17    | 0       | reborn-as-a-vending-machine, plus English Wikipedia |
| Spy x Family                | 17    | 12      | spy-x-family                                        |
| Serial Experiments Lain     | 12    | 8       | lain                                                |
| Trigun (1998)               | 24    | 6       | trigun                                              |
| Trigun Stampede             | 11    | 5       | trigun                                              |

### Checks

- **Red first:** the new tests against the previous glossaries: `37 failed, 61 passed`. After the change: all pass.
- **Words no list carries:** of the 60,000 most frequent `wordfreq` words, 9,412 are in neither list. Of the rewrites among them, `dishonour`, `asshat` and `shemale` were slang or British spellings (fixed: `Toshinori`, `Ashido`, `Shimelai` removed); the rest are proper names or foreign words.
- **Reviewer's R1 examples:** all 22 words give the same output with and without the additions, under both the full and the bundled word list.
- **Criterion 1:** the record has 15 keys matching `glossaries/*.json` (`test_record_covers_every_shipped_glossary`).
- **Criterion 2, `procoder check`:** `--paths-from` over every file changed since `4ac0bef4`: `17 clean, 0 unformatted, 1 unchecked, 2 out of scope, 11 hygiene finding(s) (0 blocking)`. The unchecked file is the Frieren JSON, which a prettier ignore glob excludes.
- **Criterion 2, audit:** `glossary_audit.py --titles` (fresh ns=0 titles, `wamerican` as `WORDLIST_PATH`) gives the same exit code and junk names before and after for all 15 files. Exit 1 on 8: Bebop (Black, Swordfish, Syndicate, Valentine), Fire Force (pyrokinetic), MHA (Toga), Vending Machine (Association, Hunters), Spy x Family (Academy, Bond, Briar, Forger, Princess, Thorn), Lain (Knights, Wired), both Trigun files (Millions, Stampede).
- **Tests:** `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -n auto`: `7965 passed, 1 skipped`.
- `glossary_verify.py` was not run (no local LLM backend), so the new terms are not in `verified`.
