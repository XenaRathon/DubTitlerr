# fix(repair): name_suspect treats contractions such as "It's" as unknown names

Status: open
Created: 2026-12-21
Type: code
Review: single
Route: none
Assigned: coder2 (code-coder2, pi OpenDesign 1214), reviewer: (code-reviewer2)
Reason: an offline study on 11 sources found `glossary.name_suspect` flags capitalised contractions (`It's`, `That's`, `You're`, `Let's`) as unknown proper nouns, because the word list drops every word with an apostrophe. On those sources that alone selected about 40 percent of the cards the repair stage is sent, and the cards it selected were no more likely to be wrong than any other card. coder2 ran the study.
Owns: glossary.py, tests/test_glossary.py, changelog.d/name-suspect-contractions.md, .procoder/todo/20261221-name-suspect-contractions.md
Checkout: worktree /home/xena/work/code/DubTitlerr-apostrophe, branch `fix/name-suspect-contractions`, from origin/main 2d1524a (`.venv` is linked)

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Then read `glossary.py`: `name_suspect` (line 425), `is_english` and the word-list loading (lines 43 to 101), `MIN_FUZZY_LEN`, `_TOKEN_RE` and the comment above `_POSSESSIVE_RE` (lines 334 to 340). The one production caller is `repair.py:335`. The repo is public: no personal names, local paths or keys.

Fix: a token that is an English contraction, or a possessive of an English word or of an exact glossary name, is not a name suspect. Behaviour wanted, with a test for each line:

- Not flagged: `It's`, `That's`, `You're`, `I'll`, `Let's`, `He's`, `We've`, `Don't`, `Aren't`, `Won't`, `Can't`, and a glossary name's possessive (a glossary with `Gyro`, text `Gyro's`).
- Still flagged: an apostrophe name such as `O'Brien` that is not in the glossary, and the possessive of an unknown name such as `Zorblax's`. Note the trap: the system word list contains the single letter `o`, so "the part before the apostrophe is an English word" is the wrong test. Decide by the suffix (`'s`, `'re`, `'ve`, `'ll`, `'d`, `'m`, and the `n't` contractions, where `won't` and `can't` do not have an English base).
- Unchanged: every token without an apostrophe, and the near-match branch for tokens without an apostrophe (existing tests must pass unchanged).

Scope limits: straight apostrophes only. Do not widen `_TOKEN_RE` (curly apostrophes do not reach `name_suspect` today, see the comment above `_POSSESSIVE_RE`). Do not add the sentence-start capital rule from the study: it was measured and rejected. No new dependency, no new setting.

Tests must not depend on the host having a system word list: CI and dev machines differ. Follow the way existing tests in `tests/test_glossary.py` control `WORDLIST_PATH` or the loaded words, and make sure the `O'Brien` test would fail for a "stem is English" implementation (give the test word list the letter `o`).

Also report, not as a gate: run the study's replay with your new function and say how many of the 3645 cards the full trigger selects (the study's rougher version selected 677, today's code 1150). The script and word list are under `/home/xena/work/code/.team/research/asr-disagreement/` (`names2-analysis.py`); do not change its existing outputs.

Changelog: one fragment `changelog.d/name-suspect-contractions.md` under `### Fixed`, in user terms.

Gate, from the checkout: the new tests first and show at least one failing on origin/main, then `PATH="$PWD/.venv/bin:$PATH" pytest`, then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Paste exit codes and last summary lines. No em dashes. One `fix(repair): ...` commit with no AI trailer; do not push. Format this task file with `procoder format`. Write only in the Result section; leave the Evidence section, Status and criteria boxes untouched. If you need a file outside Owns, stop and report it.

## Acceptance criteria

- [ ] The listed contractions and a glossary name's possessive are not flagged by `name_suspect`, each shown by a test that fails on origin/main.
- [ ] `O'Brien` and an unknown name's possessive are still flagged, shown by tests, including one that would fail for a stem-is-English rule.
- [ ] Behaviour for tokens without an apostrophe is unchanged: existing tests pass unmodified.
- [ ] One changelog fragment is added and the diff touches only files listed under Owns.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- Filled at close time: the commands run and what their output proved,
     one line per criterion. Empty evidence keeps the task open. -->

## Result

(coder fills)
