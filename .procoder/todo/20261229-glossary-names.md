# feat: complete the glossaries of shows that already have one

Status: closed 2026-12-30
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossaries/, tests/, glossary.py (added after the critic REJECT on `1af5c8de`: exact-only matching for the added names needs the loader and the correction tiers to read the mark), community_glossary.py (added after the reviewer REJECT on `b5bc71e8`, so sharing keeps the mark), and for `exact_only` validation before a write only: glossary_acquire.py, glossary_audit.py, mine_glossary.py, review_glossary.py, tools/glossary_doctor.py (dispatch: "every writer")
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-gnames, branch feat/glossary-names. GitHub issue #353 (read it with gh issue view 353). For every glossary under glossaries/, add missing character, place and term names from general sources (the show's wiki cast and term lists), using the dub spellings, through the repo's normal acquire/verification tools where possible. NEVER take names from the name-accuracy miss lists, test episodes or their references under .team/notes (that would inflate the score); do not open those files. Do not add ordinary English words as names. Record per show: names added, the source, and how each was verified. Do not change what existing entries mean.

## Acceptance criteria

- [x] Every existing glossary has been checked against a named general source and missing names added.
- [x] The glossary audit reports no finding except entries listed in Result as real names it wrongly flags, each with its source; `procoder check` over the repository has no blocking finding.

Criterion corrected by the lead 2026-12-29: the first wording required a clean audit exit, which cannot be met without deleting real names the audit flags.

## Evidence

<!-- close-gate:begin sha256=20306f98805b0feed640b56f53ef047d009e46e3f73a2bc6c2362f77cbaa494b -->

Head: 4397c55f6d793f64cc964a67312649c169cf0d8f
Criteria sha256: 2efe2f29bb6b0674c59f8088027ae7da61860fca49b971bd7275563375afff11

- reviewer: dubtitlerr-reviewer; review_sha 4397c55f6d793f64cc964a67312649c169cf0d8f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-glossary-names/reviewer-4397c55.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: dubtitlerr-critic; review_sha 4397c55f6d793f64cc964a67312649c169cf0d8f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-glossary-names/critic-4397c55.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643674151/job/162911446774 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643674151/job/162911447211 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643674151/job/162911447099 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162911690302                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911455570 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911456083 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911456001 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911455819 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911455921 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52643678392/job/162911455963 |

<!-- close-gate:end -->

## Result

The critic's REJECT on `1af5c8de` (C1) is fixed at its cause: the 250 names and 98 phrases this task added are now exact-only, so they are never a fuzzy or phonetic target. Across 386,225 English words they change neither `correct()` nor `name_suspect()`. The price is that `correct()` no longer repairs misspellings of them. Not pushed.

Earlier rounds removed 9 ordinary-word names that predate this task (`49e9e5c8`) and kept the other 11 the audit reported, listed below with sources.

### Reviewer REJECT on `b5bc71e8` (R1, first item of R2)

- **R1, load:** `glossary.exact_only_names` keeps the string entries and prints a warning for any other shape or element. Absent or null is silent. `f6b911d4` had already stopped the crashes, but silently. `_near_targets` is unchanged: the callers of `correct()` and `name_suspect()` get their glossary from `load` or `load_dict` (`generate.py:226`, `repair.py:311`, `tools/reapply_glossary.py:137`, `tools/bakeoff.py:1071`, `tools/name_accuracy.py:853`).
- **R1, writers:** `glossary.clean_exact_only` runs before each glossary write: acquire and verify (`glossary_acquire._write_json`), miner, audit fix, doctor fix, web editor, and community merge. A malformed value is replaced by its string entries, and the warning prints the old value (first 200 characters). A string value such as `"Frieren"` becomes empty, not a one-name list.
- **R2, sharing:** `exact_only` is shareable and validated. `share_copy` sends marks only for names and phrases it sends. `merge_into` adds marks only for terms it adds, so a name the local file already had unmarked stays fuzzy.
- **Tests:** `tests/test_exact_only.py` (new). Copied onto a `b5bc71e8` tree and run with a `-k` selection of the load, writer, share and merge cases, it gave `31 failed, 5 passed`. All pass now. The round trip covers all 15 shipped glossaries.

### Exact-only fix (critic C1-C6)

- **Mark:** each glossary has an `exact_only` list of exactly the entries this task added. `glossary.load_dict` carries it; `correct()` and the near-name test in `name_suspect()` leave those names out of their targets. An exactly spelled name is still known and protected, and older entries behave as before. `correct()` never read `phrases`, so marking them changes no behaviour.
- **Do the misses still get repaired?** Not by `correct()`: a misspelled added name now stays as written. What remains: every added term is still in the repair prompt; a capitalised unknown word still flags its line for repair; a lowercase near-miss of an added name no longer does. How many of the original misses the repair LLM recovers is **unverified** (the miss lists are off limits).
- **Tests:** the old rewrite test filtered words through the added names alone, which would have passed vacuously with the mark, so it now compares with and without the additions for every word: the two committed word files, dropped-g forms ('makin') and every word C1 names. The new tests failed before the change. One-off run over `dwyl/english-words` `words_alpha.txt` plus the committed files, dropped-g and apostrophe-less forms: 386,225 words, 0 differences in all 15 glossaries, on the merged head (bundled word gate only, the strictest; not committed).
- **C2** (`Dullahan`, `Chessmaster`): kept. They can no longer rewrite anything; `Dullahan` and `Chessmaster` stay exempt from loop removal and listed as names.
- **C3:** not changed. Loop-removal exemption is separate from `correct()`: `kaka`, `flam`, `gran`, `mina`, `franklin` remain exempt through added names, and `thorn`, `millions` through added phrases.
- **C4:** stale sentence replaced and sources added to the kept table. `Syndicate` stays in Darker Than Black, where it alone names the organisation, and stays removed from Cowboy Bebop.
- **Merge:** `origin/main` merged; one conflict in `glossary.py`, resolved so the fuzzy targets come from `main`'s sanitised names.
- **What changed in that round:** `glossary.py` (load, skip and ignore a malformed `exact_only`), an `exact_only` list in each of the 15 `glossaries/*.json`, and `tests/test_glossary_additions.py`.

### Cleanup of pre-existing names (R4, part of #230)

The calls are my judgement from the audit's wiki title matches, the glossary's phrases and two wiki pages; what dub dialogue says is **unverified**. The Red Dragon Crime Syndicate page writes a standalone "the syndicate" in lowercase 9 times and capitalised 3 times, so `Syndicate` is the closest call. The Hunter Association page (a stub) never writes "the Association" alone.

| Glossary                    | Removed                  | Why                                                                                                                                                         | Still carried by                                                   |
| --------------------------- | ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------ |
| Cowboy Bebop                | Black, Syndicate         | `Black`: a surname like the kept ones, but also a very common adjective that the name exempted from loop removal. `Syndicate`: mostly a common noun (below) | Jet Black, European syndicate, Red Dragon Crime Syndicate          |
| Reborn as a Vending Machine | Association, Hunters     | only part of Hunter Association; plain plural noun                                                                                                          | Hunter Association; `initial_prompt` still has Hunters Association |
| Spy x Family                | Academy, Princess, Thorn | wiki titles give only the full terms (Eden Academy, Princess Lorelei); `Thorn` has no title match and is part of the Thorn Princess phrase                  | Eden Academy, Princess Lorelei, Thorn Princess                     |
| Trigun, Trigun Stampede     | Millions                 | only part of the listed phrase Millions Knives                                                                                                              | Millions Knives                                                    |

| Glossary         | Kept (audit still reports it) | Why                                        | Source (`*.fandom.com` pages)                                                   |
| ---------------- | ----------------------------- | ------------------------------------------ | ------------------------------------------------------------------------------- |
| Cowboy Bebop     | Swordfish, Valentine          | Spike's ship; Faye's surname               | cowboybebop: Swordfish II, Faye Valentine                                       |
| Fire Force       | pyrokinetic                   | setting term, lowercase curated vocabulary | fireforce: search hits Third Generation, Ignition Ability (no title of its own) |
| My Hero Academia | Toga                          | character                                  | myheroacademia: Himiko Toga                                                     |
| Spy x Family     | Bond, Briar, Forger           | the dog; two family names                  | spy-x-family: Bond Forger, Briar Family, Forger Family                          |
| Lain             | Wired, Knights                | the network and the hacker group           | lain: The Wired, The Knights                                                    |
| Both Trigun      | Stampede                      | Vash's epithet; no phrase carries it       | trigun: Vash the Stampede                                                       |

- The five removed names that were in `verified` and not yet flagged (Black, Syndicate, Association, Academy, Princess) are now in `flagged` as `common-word`. Without that, `test_the_committed_glossaries_hold_the_invariant` fails.
- `tests/test_glossary_cleanup.py` (new) pins the removed and kept names. It failed on 5 glossaries before the removal.
- `test_additions_do_not_exempt_common_words_from_loop_removal` now counts the removed names in its baseline. `millions` and `thorn` are still exempt from loop removal through Millions Knives and Thorn Princess, as they were before this task.
- `correct()` gives the same output with and without the removed names, on each removed word and its full terms, under both word lists.

### Escalations

1. **Criterion 2:** the corrected wording allows the 11 kept findings, listed above with sources. The gate still exits 1 on the `unchecked` Frieren JSON, with 0 blocking findings.
2. **#230 conflicts with this cleanup:** its criterion says verified and curated names are kept, and `share_copy` keeps them. These glossaries are curated, so I removed names on the dispatch instruction instead. Only the shipped glossaries changed; the contribution-cleaning criterion of #230 is untouched.
3. **Spelling mismatch:** the Vending Machine `initial_prompt` says "Hunters Association" while `phrases` says `Hunter Association`. I changed neither; which one the dub uses is **unverified**.
4. **`hallucination.repeat_loops` (outside `Owns:`):** it exempts every word of a listed phrase from loop removal. Exempting only whole names would let the removed phrases return (`All Might`, `The Wired`, `Demon King`, `Vash the Stampede` and others).
5. **Repair prompt cap (`repair.py`, outside `Owns:`):** of the five One Pace names only `Koby` fits without pushing out an older term. `Mihawk`, `Shirahoshi`, `Fujitora` are left out; `Akainu` is left out too (R5).
6. **Marks still lost in two places (not in this dispatch):** `glossary_verify.py` can add the wiki spelling of an added name it adjudicates, and that new spelling is unmarked (second item of R2). Renaming a marked name on the glossary page also leaves the new spelling unmarked. A name deleted there and added again stays exact-only. Sharing now keeps the mark; an install older than this change rejects the `exact_only` key and would fuzzy-match an imported copy.
7. **Older names still rewrite ordinary words:** `correct()` with the bundled list alone changes hundreds of words per glossary through names that predate this task. Not changed here. The names removed in earlier rounds for colliding (`Andy`, `Enji` and others) would now be safe to restore as exact-only; your call.
8. **Repair guard (`repair.py`, outside `Owns:`):** added names count as known names there, so the LLM may still write one where it judges the sound close. Unchanged by this fix.
9. **Docs (outside `Owns:`):** `exact_only` is not described in the glossary documentation. No `changelog.d` entry either.
10. **Gain check from issue #353:** not done. I don't know which episodes are in the measurement set without opening files this task forbids.
11. **Existing bug:** One Pace `correct()` rewrites `Baroque Works` to `Brook Works` and `Thriller Bark` to `Thriller Brook`. The test exempts both.
12. **Live libraries:** a deployment's glossary in its config volume does not pick these up by itself.
13. **Licence, your call:** the two corpus files are about 29,000 lines derived from `wordfreq` (CC BY-SA 4.0) and SCOWL, committed to a public repo. They are unfiltered and contain slurs.
14. `gh issue view` returns 403 or 401 from this seat; #353 and #230 were read from the public API.

### What changed

- `glossaries/*.json` (15 files): against `4ac0bef4`, entries are appended, except the 9 removals and their `flagged` records above.
- `tests/fixtures/glossary_additions_353.json`: per glossary, the wiki API and each added term with the wiki title or redirect that carries it.
- `tests/fixtures/english_common_words.txt`, `english_asr_forms.txt`: the test corpus, from `wordfreq` (CC BY-SA 4.0) filtered by SCOWL. 21,870 common words, and 6,994 forms `wamerican` lacks, including apostrophe-less contractions, slang and British spellings.
- `tests/test_glossary_additions.py`: new tests for rewrites, loop-removal exemption, prompt eviction and generic nouns.

### Removed, and why

- A single name that, on its own, rewrote a corpus word (`aint` -> `Andy`, `enjoy` -> `Enji`), with only the bundled word list as the gate. This is stricter than, and includes, hosts with `wamerican`.
- Creature kinds and epithets (`Basilisk`, `Cockatrice`, `Cyclops`, `Longshot` and the like).
- Phrases that newly exempted an ordinary word from loop removal (`Black Flash`, `The Wired`).
- Where the wiki title of a removed name is a full name that passes the same checks, I added it to `phrases` (`Enji Todoroki`, `Vincent Volaju`).

The exact removed terms are the diff `c732a8a8..354db346` of the record fixture.

Changed after the reviewer REJECT: `glossary.py`, `community_glossary.py`, `glossary_acquire.py`, `glossary_audit.py`, `mine_glossary.py`, `review_glossary.py`, `tools/glossary_doctor.py` and `tests/test_exact_only.py`.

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
- **Criterion 2, `procoder check`:** `--paths-from` over `git diff --name-only origin/main` on the merged head: `19 clean, 0 unformatted, 1 unchecked, 2 out of scope, 19 hygiene finding(s) (0 blocking)`, exit 1. The unchecked file is the Frieren JSON, which a prettier ignore glob excludes; I did not change tool config.
- **Criterion 2, audit:** `glossary_audit.audit()` on all 15 files, with `wamerican` 2020.12.07 as `WORDLIST_PATH` and each wiki's ns=0 titles including redirects: 20 findings before (matching the earlier count), 11 after, all listed as kept above. No added name is reported. Not rerun for the exact-only change, which leaves `names` as they were.
- **Tests:** full suite on the merged head with `PYTEST_XDIST_AUTO_NUM_WORKERS=8`: `8292 passed, 1 skipped`.
- **After the `b5bc71e8` fixes:** full suite with `.venv` and `PYTEST_XDIST_AUTO_NUM_WORKERS=8`: `8331 passed, 1 skipped`. `procoder check` on the 8 changed files with `.venv/bin` first on `PATH`: `8 clean, 0 unformatted, 0 unchecked, 35 hygiene finding(s) (0 blocking)`, exit 0. Under system Python 3.14, three tests (two deep-nesting, one ffmpeg-stdin) fail here and also on a `b5bc71e8` tree.
- `glossary_verify.py` was not run (no local LLM backend), so the new terms are not in `verified`.
