# fix: repair keeps a name fix on a dense card and offers the relevant names (#452, #451)

Status: open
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

- [ ] A test fails without the #452 fix, and no other wording change gets through the exception.
- [ ] A test fails without the #451 fix.
- [ ] Both are measured on the saved replies.

## Evidence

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
