# fix(glossary): wiki candidates for multi-word pages and aliases (#166, #167)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder (code-coder), reviewer: (code-critic), critic: (code-critic2)
Reason: user approved the 0.5.x backlog batch (2026-12-27).
Owns: the glossary mining, acquisition and verification code, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-wiki (worktree, branch `fix/wiki-candidates`)

## Description

Read the repo AGENTS.md first. First check whether current main already does any of this; if a part is done, change nothing for it and show the evidence. A first attempt was rejected three times; read /home/xena/work/code/.team/reviews/20261226-glossary-match/reviewer-2baad42.json (S1) before designing, and you may read the worktree /home/xena/work/code/DubTitlerr-glossmatch for reference without changing it. Ranking titles by share of words fails on the real One Piece wiki. Use real wiki page titles as test fixtures (fetch them read-only, then store them in the test so tests make no network call), and use the page type from categories or infobox where ranking by words is not enough.

### Issue #166: fix(glossary): wiki candidates miss multi-word pages and aliases containing the heard term

Found while hand-judging 42 glossary decisions where two decision models disagreed (2026-12-17). For several heard terms the wiki candidate list did not contain the page the term actually refers to, so no decision model could pick it:

- "Black" → the Black Cat Pirates
- "Mont" → Mont Blanc Cricket
- "Nobles" → World Noble
- "Sunday" → Miss All Sunday (an alias of a main character)
- "Knight" → the Sky Knight

The candidates come from fuzzy title matches on the single heard token. Multi-word pages where the token is one word of the title (or of a known alias) are missed or ranked out of the top candidates.

Fix: when building candidates, also look up wiki titles and redirects/aliases that contain the heard token as a whole word, and rank those alongside the fuzzy matches. Add tests with invented titles.

### Issue #167: fix(glossary): a wiki title that only contains the heard name is offered as that name's entity

Found while hand-judging glossary decisions (2026-12-17). The wiki page "Luffy, Law" is an animated short, not a character, but it was offered (and picked by one decision model) as the entity for the heard name "Luffy". A title that merely contains the heard name is not the same named entity.

Fix: down-rank or filter candidates whose page is not a character/place/organisation entry (use the wiki's categories or infobox type where available), and never treat a title that only contains the term as a match for a bare name when a page for the name itself exists. Tests with invented titles.


## Acceptance criteria

- [ ] A whole-word match in a multi-word title or alias is offered as a candidate (#166).
- [ ] A title that only contains a bare name is not chosen over the page for the name itself, shown on real wiki titles including the S1 cases (#167).
- [ ] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence
