# feat(glossary): mine creature, place and technique terms from the wikis

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/, the shipped glossary directory, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-wikinames, branch feat/wiki-terms. The shipped glossaries hold mostly character names; creature, place, item and technique terms are missing, so repair never learns them. Widen the general wiki mining used for #353 to those categories for every shipped show. Sources are the wikis only: never the test episodes, their captions or the frozen name lists. Every added term is exact-match only and must not rewrite ordinary words (the #353 whole-wordlist test must still pass for every tier). Keep the repair prompt's size limits in mind.

## Acceptance criteria

- [ ] Added terms come from wiki categories other than characters, with the source category recorded in the Result per show (counts).
- [ ] A test fails if any added term would rewrite a word-list word; `procoder check` has no blocking finding.

## Evidence

## Result

13 of the 15 shipped glossaries gained creature, place, item or technique terms from their wikis: 71 entries, all exact-only. One Pace and Reborn as a Vending Machine gained none. Commits `88efc0c9` and `ea8e26e9`, not pushed.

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
| Frieren                     | 6     | 1       | 0        | 6     | 1    | 0         | Items 1; Locations 6                                           | 357  |
| Jujutsu Kaisen              | 2     | 0       | 0        | 1     | 1    | 0         | Cursed Tools 1; Locations 1                                    | 900  |
| My Hero Academia Vigilantes | 2     | 0       | 0        | 0     | 0    | 2         | Vigilantes Original Quirks 2                                   | 425  |
| My Hero Academia            | 11    | 0       | 0        | 2     | 2    | 7         | Equipment & Weapons 2; Locations 2; Quirks 7                   | 900  |
| One Pace                    | 0     | 0       | 0        | 0     | 0    | 0         | none                                                           | 1310 |
| Reborn as a Vending Machine | 0     | 0       | 0        | 0     | 0    | 0         | none                                                           | 254  |
| Spy x Family                | 3     | 1       | 0        | 4     | 0    | 0         | Locations 4                                                    | 623  |
| Serial Experiments Lain     | 1     | 0       | 0        | 0     | 1    | 0         | Technology 1                                                   | 294  |
| Trigun Stampede             | 2     | 0       | 0        | 0     | 2    | 0         | Vehicles 1; Weapons 1                                          | 300  |
| Trigun (1998)               | 3     | 0       | 0        | 1     | 2    | 0         | Locations 1; Vehicles 1; Weapons 1                             | 459  |

### Checks

- **Criterion 2, rewrite test:** `tests/test_glossary_additions.py::test_additions_change_nothing_across_the_wordlist` covers the new terms. With their `exact_only` marks stripped, `pytest tests/test_glossary_additions.py -k change_nothing` gave `13 failed, 2 passed` (the 2 are the glossaries with no new term). Restored afterwards.
- **Red first:** `tests/test_wiki_terms.py` failed on the missing module; the generic-noun and excluded-page tests each failed on an earlier record.
- **Suite:** `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest` with the main checkout's `.venv`: `8699 passed, 2 skipped`.
- **Gate:** `procoder check --paths-from` over the files changed since `0a34cc45`: `17 clean, 0 unformatted, 1 unchecked, 0 out of scope, 26 hygiene finding(s) (0 blocking)`. It exits 1 only for the unchecked Frieren JSON, which a prettier ignore glob excludes.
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
