# fix(repair): name_suspect treats contractions such as "It's" as unknown names

Status: closed 2026-12-22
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

- [x] The listed contractions and a glossary name's possessive are not flagged by `name_suspect`, each shown by a test that fails on origin/main.
- [x] `O'Brien` and an unknown name's possessive are still flagged, shown by tests, including one that would fail for a stem-is-English rule.
- [x] Behaviour for tokens without an apostrophe is unchanged: existing tests pass unmodified.
- [x] One changelog fragment is added and the diff touches only files listed under Owns.
- [x] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- close-gate:begin sha256=cffab869bd2e1bd7ed5d4f803e382acb02f634bf7a2df36f9da97048274e2ad1 -->

Head: ea1b68097f18b47a8f6b614fbf9dc1d8ced02128
Criteria sha256: 7fbb1c951929cfd85e60a21de98db3efcb501b40552f53366524f8f54c3765c2

- reviewer: code-reviewer2; review_sha 76a64b117f10b6d5879ca0af50a1e33d54418704; verdict PASS; file /home/xena/work/code/.team/reviews/20261221-name-suspect-contractions/reviewer-76a64b1.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262130 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262543 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262595 |
| test (3.10) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262538 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262575 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50966182626/job/157340262607 |

<!-- close-gate:end -->

## Result

**What changed**

- `glossary.py`: added `_is_english_contraction_or_possessive` and skipped such tokens in `name_suspect` before the capitalized-token and near-match checks. The helper strips only the straight-apostrophe suffixes `'s`, `'re`, `'ve`, `'ll`, `'d`, `'m`, and `n't`, accepts English bases, exact glossary-name stems for `'s`, and `won't`/`can't`; apostrophe names and unknown-name possessives continue through the old checks.
- `tests/test_glossary.py`: added controlled-wordlist tests for all listed contractions, glossary-name and English-word possessives, `O'Brien` with `o` in the word list, `Zorblax's`, and unchanged non-apostrophe behavior.
- `changelog.d/name-suspect-contractions.md`: added the `### Fixed` fragment in user terms.
- `.procoder/todo/20261221-name-suspect-contractions.md`: filled this Result only; Status, criteria boxes and Evidence were left untouched.

**Evidence**

- Criterion 1, tests fail before the fix on origin/main code: with the new tests added to the `origin/main` `glossary.py`, `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary.py -q` exited 1 with 13 failed: `test_name_suspect_ignores_glossary_name_possessive`, the 11 parameterized `test_name_suspect_ignores_english_contractions[...]` cases, and `test_name_suspect_ignores_english_word_possessive`. Last lines: `FAILED tests/test_glossary.py::test_name_suspect_ignores_english_contractions[It's]` through `[Can't]`, plus the glossary and English-word possessive tests.
- Criterion 1 after the fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary.py -q` exited 0 with all tests passing (100%).
- Criterion 2, `O'Brien` and unknown possessive: `test_name_suspect_flags_apostrophe_name_not_in_glossary` sets the loaded words to `{"o"}` and asserts `O'Brien` is flagged, so a stem-is-English implementation would fail it; `test_name_suspect_flags_unknown_name_possessive` asserts `Zorblax's` is flagged. Both pass, exit 0 as part of the file run above.
- Criterion 3, unchanged non-apostrophe behavior: existing `tests/test_glossary.py` tests were not edited; the new `test_name_suspect_non_apostrophe_behaviour_unchanged` also passes for an unknown capitalized token and a near-match token without an apostrophe.
- Criterion 4, changelog and scope: `changelog.d/name-suspect-contractions.md` is under `### Fixed`; `git status --short` shows only `glossary.py`, `tests/test_glossary.py`, `changelog.d/name-suspect-contractions.md` and this task file. `git diff --name-only origin/main` lists those same four Owns paths.
- Criterion 5, full suite: `PATH="$PWD/.venv/bin:$PATH" pytest` exited 0; final line: `6271 passed in 318.29s (0:05:18)`.
- Criterion 5, gate: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` exited 0; first line `gate scope: adopted (.procoder/ is here)`; final line `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 49 hygiene finding(s) (0 blocking)`. The 49 findings are non-blocking docstring hygiene info lines, mostly existing public tests.
- Formatting: `procoder format .procoder/todo/20261221-name-suspect-contractions.md` was applied before the final check; `PATH="$PWD/.venv/bin:$PATH" ruff format --check glossary.py tests/test_glossary.py` exited 0 with `2 files already formatted`; `ruff check glossary.py tests/test_glossary.py` exited 0 with `All checks passed!`.

**Study replay (report only, not a gate)**

Ran the study harness's card loading and base low-probability rules with the new `glossary.name_suspect` from this checkout, read-only, without writing or changing any study output. Out of 3645 cards the full trigger now selects **664** cards (447 already selected by the low-probability rules, 289 by the new name check). The study's rougher possessive-only variant selected 677 and the previous code selected 1150. Existing study outputs were not modified.

**Escalations**

None.

## Review

76a64b1 reviewer @ code-reviewer2: PASS, verdict file reviews/20261221-name-suspect-contractions/reviewer-76a64b1.json
criteria 5/5 met

1. [F1] `glossary.py:48` — nit: With only the bundled list (common_words.txt, 228 words) the short-stem contractions are still flagged: the bundled list has no 'i', 'let' or 'are', so I'll, I'm, I'd, Let's and Aren't reach the capitalised-token branch and name_suspect returns True. Verified directly: with glossary._WORDS = _read_words(_BUNDLED), I'll/Let's/Aren't are flagged while It's/That's/You're/He's/We've/Don't/Won't/Can't are not. The tests set glossary._WORDS (including i/let/are) so they do not cover this, and the production image installs wamerican (Dockerfile.builder:30) so production is unaffected; this is the same degraded mode the guard already warns about (ordinary_words prints the unreadable-list line). Fix: if the bundled-only host matters, add the short bases (i, let, are) to common_words.txt, or note the limitation in the README.
