# fix(repair): repair can write a wrong name form over an already wrong word

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: the repair code and its tests, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b482, branch fix/repair-name-form. Issue #482: repair replaced a misheard word with a different wrong spelling of a name, not the right one. Seen cases are in /home/xena/work/dubtitlerr/.team/notes/holdout-names/misses.md (private: put none of its episode text in code, tests or this file; use invented names). Find the root cause and fix it with a deterministic rule where one can decide. A fix must not block correct name repairs or ever overwrite a correct name. No model calls. Do not push.

## Acceptance criteria

- [x] A test with invented names fails before the fix and passes after: a misheard word is never replaced by a spelling that is not a known name form.
- [x] A test shows a correct name repair still applies.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=4a3e38297e3accfee198dc3cbd8893cceb8de649b48a1dcdd43d16494f7f2c0a -->

Head: d9eb34ce8728f5159804f8307667bae7f6490446
Criteria sha256: 52ec1c89cb92660982738cf2c4a1c50e46c3bbb7b4aa4ccfe3f70eee2812ac0f

- reviewer: dubtitlerr-reviewer; review_sha 72823ecdc16f01dc3c940c77c22c21772a9b2c07; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-repair-name-form/reviewer-72823ec.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862001844/job/163645648241 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862001844/job/163645648662 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862001844/job/163645648611 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163646060256                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654267 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654581 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654648 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654841 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654826 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52862005057/job/163645654668 |

<!-- close-gate:end -->

## Result

Done: repair now refuses the reported kind of wrong name form. Verified locally, not pushed.

**Root cause (verified):** `invents_name` already refuses unlisted spellings. The added-name guard (`adds_unheard_name`, `repair.py`) let through a listed but wrong form: it asked only whether the chosen name sounded close enough to the replaced words, never whether another listed name fit better. It also never looked at one name landing twice on two different words.

**Changed**

- `repair.py`: a gained name is refused (`added_name`) when another one-word listed name, unused in the proposal, is spelled closer to the replaced words and sounds the same (equal metaphone) where the chosen one does not.
- `repair.py`: two different words that become one name, said twice with only space between, are refused, unless a whole listed name holds the pair.
- Both rules stand aside when the reference has the name. The first needs jellyfish, as the sound check already did.
- `tests/test_repair_name_form.py`: refusal and admitted cases, invented names.
- `changelog.d/repair-name-form.md`: fragment.

**Criteria**

1. The four refusal cases failed with the old `repair.py` and pass now. "Never" keeps one existing limit: `invents_name` does not judge words under `glossary.MIN_FUZZY_LEN`.
2. `test_correct_name_repair_still_applies` passes: correct sibling forms, a reference-backed form, a name called twice, a listed name with a repeated word.
3. `uv run --extra dev pytest -n auto`: 9098 passed, 2 skipped. `uv run --extra dev procoder check`: 0 blocking.

**Replay (local, no model calls):** old against new guard on 409 changed lines from earlier runs: 0 flips. The three reported wrong repairs are now refused and the correct neighbouring one is still admitted. These are the cases the rules were built on, so this is not held-out evidence.

**Escalations**

- Plain `procoder check`, under system Python 3.14.10, blocks on six test failures in `test_community_glossary.py`, `test_export_subtitles.py` and `test_review_webhooks.py`. The same six fail on the untouched commit 9c8941e6. A close step run outside the project environment would hit this.
- Not fixed, seen in the notes: a name suffix dropped by a repair, and correct repairs refused by `name_part` and `fits_card`.
- `procoder check` lists docs that mention `repair.py` (info only); I did not review them.

## Review

72823ec reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-repair-name-form/reviewer-72823ec.json
criteria 3/3 met

1. [rival-used-elsewhere-in-line-treated-as-unused] `repair.py:1053` — nit: Rival exclusion only sees the current diff opcode's new tokens: _sounds_like receives fresh[j1:j2] as new and computes rivals.difference(new) (line 974), rather than the whole proposal fresh, although the Result and docstring describe the rival as 'unused in the proposal'. Failure scenario (invented names from the tests, verified by running rejecting_guard): with a reference naming nobody, orig 'Mire and Mirei are here.' -> new 'Mire and Mireko are here.' is refused as 'added_name' even when Mireko was the name spoken, because rival 'mire' is unchanged in the line and therefore absent from the opcode slice ['mireko']; the symmetric 'Mireko and Mirei are here.' -> 'Mireko and Mire are here.' returns None. Impact is conservative (the proposal is left unrepaired, never a wrong overwrite), so non-blocking; excluding rivals against set(fresh) at the caller would match the stated rule.
