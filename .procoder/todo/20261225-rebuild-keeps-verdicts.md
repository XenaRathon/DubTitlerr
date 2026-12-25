# repair: a rebuild keeps human review decisions

Status: open
Created: 2026-12-25
Type: code
Review: full
Route: none
Assigned: coder (code-coder3), reviewer (code-critic), critic (freebuff)
Reason: live bug (#305); data: a rebuild overwrites a human's review decisions.
Owns: repair.py, decisions.py, review_apply.py (docstrings), their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-verdicts, branch `fix/rebuild-keeps-verdicts`

## Description

Read ~/work/code/.team/roles/coder.md and the repo AGENTS.md. Your diagnosis /home/xena/work/code/.team/research/apply-rerepair.md is the spec. When a line has any human ruling and the exact (original, proposed) lookup misses, the rebuild ships the human outcome, decided before accept_repair runs: correct = the human text; force and accept = the stored approved wording; reject = the original text. The model's new proposal never ships on a ruled line; it is still recorded so the reviewer can see it and rule on it. Latest dated ruling wins when one original has several; an unresolvable case keeps the original text and is queued, never a guess. This replaces the current "superseded reject lets the new proposal through" contract: update that test. TDD. Changelog fragment (fix) in plain words for users. Commit, don't push, then: echo done > /home/xena/work/code/.team/notes/rebuild-verdicts.done

## Acceptance criteria

- [ ] With a model that proposes different wording than at review time, accept, force and correct lines ship the human-approved wording and reject lines ship the original text; the tests fail on origin/main.
- [ ] The new proposal is not shipped on any ruled line and is visible in the review queue.
- [ ] A local offline replay of S35E50 (files in /home/xena/work/code/.team/notes/s35e50/: conf, the 64 decisions, the 2026-12-25 proposals from repair.csv and unresolved.jsonl stubbed as the model output, no model call) ends every ruled line with the human outcome; each line that does not is listed in Result by card index with the reason. Episode text is never committed: the replay script and its data stay under .team/notes, Result gives counts.
- [ ] Lines with no ruling behave as before; the repo tests for the touched files and procoder check pass.

## Evidence

## Result

Implemented and committed on `fix/rebuild-keeps-verdicts` (not pushed). Offline replay script and results stay outside the repo in `.team/notes/s35e50/`; no episode text was committed.

### What changed

- `decisions.py:406` adds `ruling_for(store, orig)`: resolves a line's newest dated human ruling across every proposal ever stored for that original, independent of the proposal wording. It returns unresolved (no guess) for undated conflicts, a tie at the newest date, unknown verdicts, or `accept`/`force`/`correct` missing verbatim `text`; `reject` needs no wording. `lookup` stays pair-only and now points line-level callers to `ruling_for`.
- `repair.py:1733` keeps the exact-pair `decisions.lookup` consult for eligibility/audit, but `ruling_for` decides the outcome before `accept_repair`: unresolved -> original text kept, `verdict_owed` + `verdict_stale_proposal` queued; `reject` -> original text kept, `verdict_reject`; `correct`/`force`/`accept` -> stored verbatim human text shipped (still checked by `fits_card`/legal split, never `accept_repair`). Every differing new proposal is recorded through `record_stale_proposal` (`repair.py:1387`) as `verdict_stale_proposal` with `original_text`, `proposed_text`, `approved_text`; it is never queued as `repair_applied` or shipped.
- `repair.py:1570` also fixes a second ruling-drop path found by the replay: cards a human ruled on that are no longer model targets (`is_target == False`) were skipped. They are now collected into `ruled_non_targets`, suppress the early `clean` return, and are applied after the target loop (`repair.py:1943`): unresolved -> `verdict_owed`; `reject` -> original stands; `correct`/`force`/`accept` -> fits/legal split or `decision_unfittable`.
- `apply_human_text` (`repair.py:1335`) now uses `ruling_for`; on a skipped card with no proposal only `correct`/`force` wording ships, `accept`/`reject`/unresolved stay owed (existing pinned test preserved).
- Replaced the old superseded-rejection test with `test_a_superseded_rejection_ships_the_original_text_and_queues_the_new_proposal`; updated `review_apply.py` docstrings (`review_apply.py:15-35`, `:226-233`) and added `changelog.d/rebuild-keeps-verdicts.md`.

### Evidence

- TDD: tests were committed first in `b352c431`, plus the non-target regression test in `7627770d`; `2706c665` is procoder-formatting only of the touched tests, `3584bd07` is the fix, `90f2d226` the changelog. On an `origin/main` archive (`fcabc714`) carrying the new tests: `tests/test_decisions.py -k ruling_for` -> **4 failed** (AttributeError: no `ruling_for`); selected new `tests/test_repair.py` tests -> **8 failed** (AssertionError, e.g. new proposal `I saw Spandine` shipped instead of human text/original).
- Fixed branch targeted: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" pytest -o addopts="" -q tests/test_repair.py tests/test_decisions.py tests/test_review_apply.py` -> **377 passed in 3.29s**.
- Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" pytest -o addopts="" -q -p no:warnings` -> **7053 passed, 1 skipped in 353.19s**, exit 0.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 136 hygiene finding(s) (0 blocking)`.
- Offline replay: `.team/notes/s35e50/replay_verdicts.py` uses `conf.json`, the 64 exported decisions (expected outcomes resolved independently in the script, not via production `ruling_for`), the 2026-12-25 proposals from `repair.csv`/`unresolved.jsonl` stubbed as model output, repo `glossaries/One Pace.json`, and the real `repair.process` in a temp dir with no model call. Fixed branch result saved to `.team/notes/s35e50/replay-result.json`: **67 ruled cards -> accept 17, correct 33, reject 16; 1 failure: card index 265**. Card 265's `correct` human wording (38 chars on a 1.797s card) fails `fits_card` and has no legal split, so it is kept at the original text and queued with reasons `decision_unfittable,verdict_stale_proposal` (not silent). Queue reasons overall: `accepted` 9, `decision_unfittable` 1, `rejected_guard` 6, `rejected_name_invented` 12, `verdict_stale_proposal` 45; proposals origins: `repair.csv` 26, `default_original` 103, `verdict_stale_proposal` 29, `rejected_guard` 4, `rejected_name_invented` 10. Ruled cards: 55 targets + 12 non-targets.
- Lead question ("anything besides the exact pair match drops rulings?"): yes. Replay of the same data on `origin/main` (`.team/notes/s35e50/replay-result-origin-main.json`) gives **37 failures**, outcomes accept 9 / correct 6 / reject 15. Of those, 5 ruled non-target cards with accepted/correct wording were dropped solely by target selection (`is_target == False`; indices 61, 144, 286, 297, 373; 7 non-target rejects happened to keep the original text by chance), and the other 32 target failures came through the pair-miss/superseded-reject path (including two where human wording also failed `fits_card`; the fix's legal split rescues index 22, leaving only 265 unfittable). After the fix only card 265 is listed by card index.

### Escalations

- **Card 265** (replay failure): the human correction cannot be rendered by `fits_card` and has no legal split; the code correctly keeps the original and queues `decision_unfittable`. Shortening the wording is a human decision.
- **Stale-proposal visibility (`unresolved.py`, outside Owns):** `verdict_stale_proposal` is recorded in the unresolved queue and OFFERED supports `accept`/`force`/`reject`/`correct` (`review_server.py:172`), so it is reachable in the all-reasons view (`?all=1`, CLI `--all`), but `unresolved.PRIMARY` (`unresolved.py:114-124`) omits it, so the default primary review page hides it. If default-page visibility is required, a follow-up should add `("repair", "verdict_stale_proposal")` to `PRIMARY`.
- **Replay fidelity (unverified):** the replay uses repo `One Pace.json` and default thresholds and selects 172 targets, while the live S35E50 builder log reported `targets=108`; the replay does not reproduce the lead's exact pre-rebuild `12/30` corrections figure (origin/main replay preserved 6/34 correct cards). I did not establish the cause (live env/glossary vs replay stubs); the identified additional ruling-drop paths (target selection, fits_card/split) are code-level verified.
- **Formatting:** running required `procoder format` over the touched test files (`2706c665`) also reformatted pre-existing unrelated lines in `tests/test_decisions.py` and `tests/test_repair.py`; no test semantics changed.

## Review
