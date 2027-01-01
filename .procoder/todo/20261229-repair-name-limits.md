# fix: repair keeps a name fix on a dense card and offers the relevant names (#452, #451)

Status: closed 2026-12-30
Created: 2026-12-29
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: repair.py, card_fit.py, review_apply.py, tools/name_accuracy.py, tests/test_repair_name_limits.py, docs/wiki/Reference.md, changelog.d/repair-name-limits.md, .procoder/todo/20261229-repair-name-limits.md (Result only)
Checkout: worktree DubTitlerr-b452, branch `fix/repair-name-limits`, stacked on `fix/dashboard-title-names`

## Description

GitHub issue #452: the fits-card check refuses a repair that adds a letter or two to a card already over the reading-speed limit. Allow it when the only change is a glossary name correction; line length and line count limits still apply.

GitHub issue #451: the names sent to the repair model are capped at 1000 characters in list order. Offer the names relevant to the line and episode first.

## Acceptance criteria

- [x] A test fails without the #452 fix, and no other wording change gets through the exception.
- [x] A test fails without the #451 fix.
- [x] Both are measured on the saved replies.

## Evidence

<!-- close-gate:begin sha256=64bca49dffdfd74f4e02bc13d2d91c11d783969a2831cdf0fac135d60a5e9f20 -->

Head: a0a043d3fb857b6af1d1db1542c4518f83c40f5d
Criteria sha256: 767688258cb2a5d654f84398465d83912c54180b6fc1ca377bb70f52aa7ff1a2

- reviewer: dubtitlerr-reviewer; review_sha a0a043d3fb857b6af1d1db1542c4518f83c40f5d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-repair-name-limits/reviewer-a0a043d.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha a0a043d3fb857b6af1d1db1542c4518f83c40f5d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-repair-name-limits/critic-a0a043d.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693555774/job/163075842401 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693555774/job/163075841950 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693555774/job/163075842403 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163076028549                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557382/job/163084481004 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075841789 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075842133 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075842346 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075842391 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075842214 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52693557320/job/163075842347 |

<!-- close-gate:end -->

## Result

Both fixes are in and tested, but the measured gain is small: #452 recovers 2 names on the saved replies (the issue says 7 are lost), and #451 gets 1 more needed name into the prompt. I wrote this task file from the brief, because it did not exist.

### What changed

- `card_fit.py`: `name_only_fix` and a `name_gloss` argument to `fits_card`. A card already over 17 cps keeps a repair whose only change is a glossary name; line length and line count limits still apply. `REPAIR_PHONETIC_MIN` is now read here.
- `repair.py`: the gate and the human `accept` paths pass the glossary, so an accepted name fix is not refused as `decision_unfittable` on the next run. A name list over 1000 characters is ordered by relevance: named in the line or reference, then spelled like them, then seen in the episode, then the old order. A list that fits is unchanged.
- `review_apply.py`: the same allowance for `accept`, so both writers agree.
- `tools/name_accuracy.py`: passes the episode's seen words, as production does.
- `tests/test_repair_name_limits.py`, `docs/wiki/Reference.md`, `changelog.d/repair-name-limits.md`.

The exception is strict: same number of words, identical punctuation, spacing and possessives; each changed word belongs to a whole glossary name written as listed, sounds like what it replaced, and replaces neither a known name nor an ordinary word. It does nothing without the word list or `jellyfish`.

### Evidence per criterion

- **#452 test fails without the fix; nothing else gets through (verified).** The admit cases and the `accept` cases failed before the change. Some admit cases first used fixes that did not lengthen the line, so they passed either way; they now lengthen it. Removing the ordinary-word check fails its test. Refusal cases cover an extra changed, added or dropped word, punctuation, case, one known name for another, an unlike word, an ordinary word, a card under the limit, the length limits, and a missing word list or `jellyfish`.
- **#451 test fails without the fix (verified).** The ordering tests failed before the change.
- **Gate (verified):** `procoder check` on the last code edits: 0 blocking, 0 unformatted. `pytest -q` (8 workers): exit 0, run before the last line wrap in `review_apply.py`; the commit hook passed on the final code. `ruff check .`: clean. This file's test also passes with the Debian word list.
- **Both measured on the saved replies:** below.

### Measurement

Replay of the saved replies of name-run-6 (5 episodes, LongCat 2.6), no new model calls. "Before" is this branch's base with the exception off. Word list: Debian `wamerican` 2020.12.07-4, as this machine has none.

| #452             | fixed | broken | inserted | missed |
| ---------------- | ----- | ------ | -------- | ------ |
| without the rule | 19    | 0      | 1        | 78     |
| with the rule    | 21    | 0      | 1        | 76     |

- Newly admitted, both pure name fixes: Frieren S01E19 card 265 (`Kana` -> `Kanne`) and Fire Force S02E01 card 216 (`Hinoa's` -> `Hinawa's`).
- Missed names still in a `fits_card`-refused reply: Frieren 61 and Fire Force 189 are pure name fixes on a card at 16.9 and 17.0 cps, so not "already over" the limit. Fire Force 19 and 152 also change other words or capitals.
- I could not match the issue's count of 7.
- With the bundled 228-word list (as run-6 was scored) the rule changes nothing: fixed 23, missed 74 both ways.

#451 is a coverage result only; its effect on model replies is **unmeasured**. Of the 78 missed names, 30 are not in the glossary, 38 are on lines never sent to the model, and of the other 10 the name was in the prompt 9 times before and 10 times now. Only JoJo (598 terms) and Marriagetoxin (126) are over the cap.

### Escalations

1. **Should a name-only fix also be allowed to push a card over the limit?** The rule as decided (card already over) keeps refusing Frieren 61 and Fire Force 189. Not changed.
2. **#451 costs prompt cache.** The name list sits near the start of the prompt and now differs per line for over-cap glossaries, so a shared prefix cache no longer reaches past it. Estimate (**unverified**, from the average 366 cached tokens per saved request and LongCat list prices): under $0.02 more per episode for JoJo and Marriagetoxin. Changed prompts can also give new wording, so more stored verdicts may go stale.
3. **`tools/bakeoff.py` does not pass the seen words**, so its prompts differ slightly from production for over-cap glossaries. Outside `Owns:`.
4. **Overlap:** open PRs touching the same files: #455 (the base branch), #410 and #293 (`repair.py`), #411, #428, #429 (`docs/wiki/Reference.md`).

Not pushed.

### Result (reviewer fix round)

Reviewer F1 fixed in `ec2a8a10`: `docs/wiki/Reference.md` was reformatted with the repo formatter (`procoder format`), re-padding the review-queue table rows after the widened `rejected_guard` row. No code changed.

- `procoder check docs/wiki/Reference.md`: 1 clean, 0 unformatted, 0 blocking.
- `procoder check --paths-from` the branch-changed files: 8 clean, 0 unformatted, 0 blocking.
- Full suite, `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q`: exit 0 (known `test_repair_transport_retry.py` thread warning from an untouched test).
- Committed with the hooks enabled; not pushed.

### Result (critic fix round, on `9fc8f5d6`)

All eight findings are fixed. The measured gain is unchanged on the saved replies: 21 fixed, 76 missed, with both admitted name fixes kept.

C1 to C3 had one cause: eligibility was judged per glossary entry, not per changed word. `card_fit.name_only_fix` now judges each changed word and refuses when in doubt:

- **Replaced word:** capitalised, at least 4 characters, not an English word, contraction or informal spelling ("Gonna", "Dont"), and not a name the glossary knows. A word with an apostrophe is replaced only by a name that has one.
- **New word:** capitalised. A one-word entry of `names` is trusted. In phrases, hard-fix values and longer names, only a word that is not English counts.

| Finding | Fix                                                                                                               |
| ------- | ----------------------------------------------------------------------------------------------------------------- |
| C1      | Contractions are never replaced. A sweep of contractions against every name in every shipped glossary admits none |
| C2      | `guinea pigs` (hard fix, phrase or name) is ordinary wording and is refused                                       |
| C3      | The ordinary word of a phrase no longer counts. This reverses part of `075bc57f`, see below                       |
| C4      | A glossary that vanishes before `getmtime` gives the full profile                                                 |
| C5      | Both `Reference.md` passages name the exception                                                                   |
| C6      | The name check is skipped when reading speed is already waived                                                    |
| C7      | A phrase of only ordinary words counts as seen when all its words were seen                                       |
| C8      | `REPAIR_PHONETIC_MIN` outside (0, 1], or not a number, falls back to 0.75 and prints that it did                  |

**Behaviour now refused:** `Nico Robn` -> `Nico Robin` is admitted only when `Robin` is itself a listed name, because it looks exactly like `Captin Kuro` -> `Captain Kuro`. A name heard as a lowercase word, a dictionary word or a word under 4 characters also stays refused on an over-limit card.

**Informal speech:** contractions without their apostrophe, common informal spellings and dropped-g words ("Lookin") are never replaced. With Debian `wamerican`, a sweep of about 100 such words against every shipped glossary name admitted 72 changes before this and admits none now.

**Remaining risk:** the informal-speech list is hand-written, so an informal spelling it lacks is stopped only by the other rules.

Evidence (verified):

- The tests for each fix failed before it, including the critic's cases on the shipped glossaries. The `phrases` case of the `guinea pigs` test and the two `Kin'emon` cases passed before too: they are regression guards. The `deamon` -> `Demon` case was first written so that it proved nothing; corrected, the `9fc8f5d6` code admits it and this code refuses it.
- `python -m pytest -q`, 8 workers, project venv on `PATH`: exit 0. Without the venv on `PATH`, three `publish_backfill` tests fail because the shell script's `python3` lacks `pysubs2`.
- `procoder check --paths-from` the 7 branch-changed code and doc files: 7 clean, 0 unformatted, 0 blocking. `ruff check .`: clean.
- Replay of name-run-6 with Debian `wamerican`: 19 -> 21 fixed, 78 -> 76 missed, 0 broken; newly admitted `Kana` -> `Kanne` and `Hinoa's` -> `Hinawa's`. Bundled list: unchanged. #451 coverage: 9 -> 10, as before.

Not pushed.

Escalation: `docs/wiki/How-To-Guides.md` (outside `Owns:`) says "Machine proposals and `accept` still obey the reading-speed limit." Suggested wording: "Machine proposals and `accept` obey the reading-speed limit, except that a card already over it takes a change that only corrects a glossary name."

### Result (second reviewer fix round, on `d1dd20ef`)

R1 is fixed: "Maam" and the other contraction spellings are no longer replaced by a name. This supersedes the "hand-written list" note under remaining risk above.

`card_fit.py` now decides "ordinary word" by rule, not by listing cases:

- The replaced word and every word-list entry are compared without apostrophes, so `ma'am` in the list covers "Maam". The list's apostrophe entries are read in `card_fit.py`; `glossary.py` is unchanged.
- An ordinary word followed by one or more of `ve`, `of`, `nt`, `ll`, `re` or `d` is never replaced ("Mightve", "Wouldof", "Kindof", "Mightntve").
- A `t` followed by an ordinary word is never replaced ("Twas" and "Twould", whose leading apostrophe is outside the word).
- The informal list now holds only slang; the contraction spellings in it are covered by the two rules.

The cost is that a mangled name that happens to read as an ordinary word plus one of those endings, as `t` plus an ordinary word, or as a possessive without its apostrophe, stays refused on an over-limit card.

**Remaining risk:** contraction cover now depends on the installed word list having apostrophe entries (`wamerican` does). Slang that the list lacks is still a hand-written list.

Evidence (verified):

- New tests failed before the change (the reviewer's five cases, the other spoken forms, and the sweeps over apostrophe entries), and pass after it.
- Sweep over every apostrophe entry of Debian `wamerican` 2020.12.07-4, with and without the apostrophe: none is replaceable. Run with `WORDLIST_PATH` set to the saved copy; this machine has no installed list, so that one test skips by default and a sweep over the 92 non-possessive entries always runs.
- name-run-6: all 2636 distinct words of the 1779 cards get the same replaceable-or-not answer as at `d1dd20ef`, so the measurement is unchanged (21 fixed, 76 missed).
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q`: exit 0 (the thread warning from `test_repair_transport_retry.py` remains). `ruff check .`: clean. `procoder check` on the two changed files: 0 blocking, 0 unformatted.

Not pushed.
