# feat(glossary): mine creature, place and technique terms from the wikis

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/, the shipped glossary directory, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-wikinames, branch feat/wiki-terms. The shipped glossaries hold mostly character names; creature, place, item and technique terms are missing, so repair never learns them. Widen the general wiki mining used for #353 to those categories for every shipped show. Sources are the wikis only: never the test episodes, their captions or the frozen name lists. Every added term is exact-match only and must not rewrite ordinary words (the #353 whole-wordlist test must still pass for every tier). Keep the repair prompt's size limits in mind.

## Acceptance criteria

- [x] Added terms come from wiki categories other than characters, with the source category recorded in the Result per show (counts).
- [x] A test fails if any added term would rewrite a word-list word; `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=8e6adfc65b2c71b7601cd77b05639de1783a66aadd80ba38794349d7e89759f4 -->

Head: 77ce8bb0dda42b08f0704b7998d7c7991794d019
Criteria sha256: 3f26ba8f94466c91d8d059a11f94846b9e16d4c7876e05bd4d3be89c073bfab1

- reviewer: dubtitlerr-reviewer; review_sha 77ce8bb0dda42b08f0704b7998d7c7991794d019; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-wiki-terms/reviewer-77ce8bb.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info
- critic: dubtitlerr-critic; review_sha 77ce8bb0dda42b08f0704b7998d7c7991794d019; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-wiki-terms/critic-77ce8bb.json; findings: 0 blocker, 0 should-fix, 1 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722422331/job/163171251342 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722422331/job/163171250783 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722422331/job/163171251374 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163171622586                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171256232 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171256242 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171255897 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171256155 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171256532 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52722425747/job/163171256324 |

<!-- close-gate:end -->

## Result

13 of the 15 shipped glossaries gained creature, place, item or technique terms from their wikis: 71 entries, all exact-only. One Pace and Reborn as a Vending Machine gained none. Not pushed. A follow-up commit after `a9e1ef8a` fixes Frieren's missing creature terms (below), so a review of `a9e1ef8a` is out of date.

### What changed

- `tools/wiki_terms.py` (new): mines the listed wiki categories, filters, fills the repair prompt budget, writes the glossaries and the record.
- `glossaries/*.json` (13 files): terms appended to `names` or `phrases` and to `exact_only`. `initial_prompt` is unchanged.
- `tests/fixtures/glossary_additions_wiki_terms.json` (new): per term, its wiki title, category and kind.
- `tests/test_glossary_additions.py`: merges the new record with the #353 one, so the whole-wordlist, loop-removal, prompt-size and generic-noun tests cover these terms. 11 generic nouns added to that last test.
- `tests/test_wiki_terms.py` (new): the miner's filters, a non-character category for every term, and the excluded pages.
- `changelog.d/wiki-terms.md` (new).

### Terms per show (criterion 1)

Character pages are dropped, including pages that are also in a listed category. "List" is the length of the repair prompt's name list before the 1000 cap.

| Glossary                    | Names | Phrases | Creature | Place | Item | Technique | Source categories (terms)                                      | List |
| --------------------------- | ----- | ------- | -------- | ----- | ---- | --------- | -------------------------------------------------------------- | ---- |
| Cowboy Bebop                | 6     | 0       | 0        | 3     | 3    | 0         | Food 1; Locations 3; Ships 1; Technology 1                     | 418  |
| Cyberpunk Edgerunners       | 10    | 4       | 0        | 8     | 6    | 0         | Edgerunners locations 8, Technology 3, cyberware 1, vehicles 2 | 565  |
| Darker Than Black           | 1     | 0       | 1        | 0     | 0    | 0         | Species 1                                                      | 411  |
| Delicious in Dungeon        | 2     | 1       | 1        | 1     | 1    | 0         | Dishes 1; Locations 1; Monsters 1                              | 404  |
| Fire Force                  | 7     | 3       | 0        | 2     | 0    | 8         | Locations 2; Techniques 8                                      | 800  |
| Frieren                     | 11    | 1       | 5        | 6     | 1    | 0         | Ecology 5; Items 1; Locations 6                                | 399  |
| Jujutsu Kaisen              | 2     | 0       | 0        | 1     | 1    | 0         | Cursed Tools 1; Locations 1                                    | 900  |
| My Hero Academia Vigilantes | 2     | 0       | 0        | 0     | 0    | 2         | Vigilantes Original Quirks 2                                   | 425  |
| My Hero Academia            | 11    | 0       | 0        | 2     | 2    | 7         | Equipment & Weapons 2; Locations 2; Quirks 7                   | 900  |
| One Pace                    | 0     | 0       | 0        | 0     | 0    | 0         | none                                                           | 1310 |
| Reborn as a Vending Machine | 0     | 0       | 0        | 0     | 0    | 0         | none                                                           | 254  |
| Spy x Family                | 3     | 1       | 0        | 4     | 0    | 0         | Locations 4                                                    | 623  |
| Serial Experiments Lain     | 1     | 0       | 0        | 0     | 1    | 0         | Technology 1                                                   | 294  |
| Trigun Stampede             | 2     | 0       | 0        | 0     | 2    | 0         | Vehicles 1; Weapons 1                                          | 300  |
| Trigun (1998)               | 3     | 0       | 0        | 1     | 2    | 0         | Locations 1; Vehicles 1; Weapons 1                             | 459  |

### Follow-up: Frieren had no creature terms

**Cause, two parts.** The Frieren wiki files monsters under `Ecology`, which was not a listed category. Its `Demons` and `Species` categories and subcategories were walked, but hold character pages (dropped) and ordinary words (`Demon`, `Elf`). Some creatures also have no page: they are only rows in the list templates on the `Ecology` page.

**Rule, for every mined show** (`tools/wiki_terms.py`):

- `CREATURE_CATEGORIES`, one shared list, is read after each show's own categories.
- A creature category holding a page of its own name has an overview page; the rows of the list templates on it are creatures too. Link markup, notes and any ": description" are stripped.
- Shared wikis stay scoped: a Cyberpunk page needs an Edgerunners category (its `Animals` has none), and Vigilantes takes only its own pages.

| Glossary             | Added by this fix                                                      | Removed |
| -------------------- | ---------------------------------------------------------------------- | ------- |
| Frieren              | 5: Geisel, Einsam, Stille, Spiegel (own page), Fresser (list row only) | 0       |
| Each of the other 14 | 0                                                                      | 0       |

- All page caches were deleted and re-mined from `0a34cc45`; the record differs from `a9e1ef8a` only by those 5.
- Still dropped from Frieren's `Ecology`: ordinary words (Mimic, Gargoyle, Chaos Flower, Seed Rats, Blue-Moon Weed, the named dragons and trees), the generic noun Kraken, and two names over four words or with a slash. None was dropped for being a capitalised proper noun in a word list.
- I did not open `.team/notes/names-nochange.md`, so whether the missed name is among the 5 is **unverified**: please compare. These are exact-only, so they help only through the repair prompt's name list, never by fuzzy correction.
- Fire Force's singular `Demon` category is not in the shared list: it holds characters and doppelgängers.

### Checks

- **Criterion 2, rewrite test:** `tests/test_glossary_additions.py::test_additions_change_nothing_across_the_wordlist` covers the new terms. With their `exact_only` marks stripped, `pytest tests/test_glossary_additions.py -k change_nothing` gave `13 failed, 2 passed` (the 2 are the glossaries with no new term). Restored afterwards.
- **Red first:** `tests/test_wiki_terms.py` failed on the missing module; the generic-noun and excluded-page tests each failed on an earlier record; the 3 creature-category, list-row and shared-wiki tests failed before the follow-up.
- **Suite:** `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest` with the main checkout's `.venv`: `8702 passed, 2 skipped`.
- **Gate:** `procoder check --paths-from` over the files changed since `0a34cc45`: `17 clean, 0 unformatted, 1 unchecked, 0 out of scope, 30 hygiene finding(s) (0 blocking)`. It exits 1 only for the unchecked Frieren JSON, which a prettier ignore glob excludes.
- **Sources:** the 13 fandom wikis only. No test episode, caption, miss list or anything under `.team/notes` was opened. Ordinary words were filtered with the repo's word files plus Debian `wamerican` 2020.12.07, downloaded to the scratchpad.
- **Page review:** I read the page text of the shipped terms and dropped film-only, live-action, sequel-manga and other-series ones (`NOT_SPOKEN` in the tool, with the reason).

### Unverified

- Spellings are the wikis'. What the dub says is **unverified**, as is any accuracy gain.
- Some terms have no anime appearance on their page yet (for example Weise, Eiseberg, Merini, Hiten, several Fire Force techniques). Same series, so kept.
- Cyberpunk terms rest on the wiki's `Cyberpunk Edgerunners` categories. Several pages list no Edgerunners appearance in their infobox (for example Japantown, Northside, Coastview, Chipware).

### Escalations

1. **One Pace got 0 terms:** its list is already 310 characters over the cap. Since #451 an over-cap list is ordered by relevance to the line, but the tests check the no-context order. Whether to relax them for One Pace is your call.
2. **Vending Machine got 0 terms:** its wiki has only a usable Locations category, and nothing in it passed the filters.
3. **Headroom was my choice:** the tool leaves 100 of the 1000 characters free for names a deployment mines later (`HEADROOM`). It is what stops Jujutsu Kaisen and My Hero Academia; Jujutsu Kaisen had only 17 usable characters.
4. **Generic creature names left out** (Cockatrice, Wyvern, Kelpie and the like), following the #353 rule, although this task names creatures.
5. **Many techniques left out:** a term that would newly exempt an ordinary word from loop removal is not added. Exempting only whole phrases would need `hallucination.repeat_loops` (outside `Owns:`).
6. **Existing installs:** a glossary already in a config volume does not pick these up by itself.
