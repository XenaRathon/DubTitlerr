# fix: a person's wording is not refused for reading speed (#309)

Status: closed 2026-12-26
Created: 2026-12-25
Type: code
Review: full
Route: liaison
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-critic), critic: (code-critic2)
Reason: core coder, fresh since the 18:40 restart. Full review: it changes what the unattended repair run writes into subtitles. Ships as 0.5.2; merge only after the v0.5.1 tag exists.
Owns: repair.py, card_split.py, review_apply.py, reflow.py, generate.py, review_server.py, decisions.py (comments only), their tests, docs/wiki/Reference.md, docs/wiki/How-To-Guides.md, docs/AGENT-GUIDE.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cps (worktree, branch `fix/human-reading-speed` from origin/main)

## Description

Issue #309. The user's decision (2026-12-25): wording a person typed or forced (`correct`, `force`) may exceed the reading-speed limit (`reflow.MAX_CPS`). A correction has to say what the audio says, so it cannot be shortened. The line length, line count and card character limits stay.

Today `repair.fits_card` refuses such wording, `card_split.find_legal_split` cannot help (splitting does not lower reading speed), and the original, wrong text stays on screen flagged `decision_unfittable` or `verdict_unfittable`.

Real case, to mirror with your own sentence in the test: a 1.797 s card holding 34 characters (already over the limit, 18.9 cps) gets a `correct` wording of 38 characters on one line (21.1 cps). The next card starts at the minimum gap.

Start from the callers of `fits_card`, `find_legal_split` and `reflow.layout_faults` (`repair.py`, `review_apply.py`, `generate.py`, `review_server.py`). Edit only the files the trace shows need it. Open PRs #291 and #294 also touch `review_apply.py` / `review_server.py`, so keep the change there small.

Untouched: card timing, machine proposals, `accept` and `reject` handling, `TEXT_VERSION`, `TRANSCRIBE_VERSION`.

## Acceptance criteria

- [x] A `correct` or `force` wording that fails only on reading speed ships verbatim on its card, without a split, from every writer of the shipped subtitle (`repair.process` verdict path, both `apply_human_text` paths, `review_apply.apply_episode`), and no unfittable entry is recorded for it. A test for this fails without the fix.
- [x] Line length, line count and card character limits still apply: a too-long wording is split in two, the halves are not refused for reading speed, a split that passes every limit is still preferred (cards that split today produce the same output), and with no split passing length and `MIN_DUR` the original stays and is flagged as before.
- [x] Machine proposals, `accept` and `reject` behave as before, shown by tests.
- [x] Nothing downstream refuses, retimes or drops a card shipped this way (publish gate, QC, mux, publisher), and a second rebuild writes the same output. Result names what was traced.
- [x] The wiki, agent guide and code comments that say nothing overrides the card fit are corrected, and a `changelog.d/` fragment is added.
- [x] `procoder check` and the test suite pass.

## Evidence

<!-- close-gate:begin sha256=1a5bc0a708a2b7c7a6799aad7fef4af1ab8c0ad5ac10af02591e39f0af2215c0 -->

Head: adfc4159e7d6b13aee6641a696132139f44b7ba1
Criteria sha256: 160b5f87ed01691a01693ff12d3e5a4560d13f2fa07b26438eabc5b5dd1b05d2

- reviewer: code-reviewer; review_sha 46cc6877123052689fb5e84a7bd6a7a7572f4500; verdict PASS; file /home/xena/work/code/.team/reviews/20261225-human-reading-speed/reviewer-46cc687.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: code-critic2; review_sha 59c99d3e7a2c0c00fb3cc2fc3d0c6b67c9f996eb; verdict PASS; file /home/xena/work/code/.team/reviews/20261225-human-reading-speed/critic-59c99d3.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983548469/job/160725322132 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983548469/job/160725322465 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983548469/job/160725322486 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/160725534200                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983550979/job/160725325992 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326375 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326117 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326378 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326335 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326308 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51983551011/job/160725326333 |

<!-- close-gate:end -->

## Result

### What changed

- `reflow.py` — `layout_faults(..., check_cps=True)` keeps the single display-profile definition and can omit `over_cps` for a human's own wording; line length, line count and card characters are still reported.
- `card_split.py` — `find_legal_split(..., allow_over_cps=False)`; when enabled, prefers a split passing every limit and falls back to a split whose halves pass length/characters and `MIN_DUR` even if over `MAX_CPS`. Machine/`accept` callers keep the strict default.
- `repair.py` — `fits_card(..., allow_over_cps=False)`; `correct` and `force` wording use reading-speed relief on all writers in this module (verdict path, own-episode `apply_human_text`, legacy skipped-card rescue, and ruled non-targets), while `accept` and machine proposals still enforce the full profile. With `allow_over_cps=True` the orig non-worsening allowance still compares line count, longest line and visible chars (only cps is dropped). `force` now ships its stored verbatim wording in the exact-pair lookup path too. Comments/docs updated.
- `review_apply.py` — write-back applies `corrected_text` or `forced_text` with reading-speed relief; comment updated. Kept the change small for open PRs #291/#294.
- `decisions.py`, `docs/wiki/Reference.md`, `docs/wiki/How-To-Guides.md`, `docs/AGENT-GUIDE.md` — stale statements that nothing overrides the card fit corrected; documented the `correct`/`force` reading-speed exception and line/card limits.
- `changelog.d/human-reading-speed.md` — Fixed fragment for #309 (no contract change).
- `tests/test_card_split.py`, `tests/test_repair.py`, `tests/test_review_apply.py` — added failing-first tests for over-reading-speed `correct`/`force` across every writer, line/card-limit splitting, relaxed split halves, strict-split preference, refusal when no legal split exists, unchanged `accept`/machine paths, and byte-identical second rebuilds; updated old refusal fixtures that had relied on reading speed alone.

### Evidence (per acceptance criterion)

- [x] **Criterion 1 — over-reading-speed correct/force ships verbatim on every writer, no unfittable entry.**
  - Tests written first and observed failing before the code change: `tests/test_repair.py::test_a_correct_over_reading_speed_ships_verbatim_without_a_split`, `...::test_a_force_over_reading_speed_ships_verbatim_without_a_split`, `...::test_a_rescued_correction_over_reading_speed_ships_verbatim`, `...::test_a_skipped_card_own_episode_ruling_over_reading_speed_ships_verbatim`; `tests/test_review_apply.py::test_a_correct_over_reading_speed_ships_verbatim_from_the_write_back`, `...::test_a_force_over_reading_speed_ships_verbatim_from_the_write_back`. Real-case fixture: 1.797s card, 34-char original (18.9 cps), 38-char wording (21.1 cps), next card at `MIN_GAP`; asserts one cue for the line (no split), verbatim text, no `decision_unfittable`/`verdict_unfittable`, `verdict_unfittable == 0`.
  - Focused run after fix: `pytest -o addopts='' -q tests/test_card_split.py tests/test_review_apply.py tests/test_repair.py` → `382 passed in 3.08s` (`PATH` using repo `.venv` Python with `pysubs2`/`jellyfish`).
- [x] **Criterion 2 — line length, line count, card characters, MIN_DUR and split preference.**
  - `tests/test_repair.py::test_a_too_long_human_correction_splits_even_when_the_halves_are_fast` and `tests/test_review_apply.py::test_a_correct_too_wide_whose_halves_are_fast_still_splits_in_the_write_back`: 84-char wording at 2.0s splits into two cues whose halves are over cps (strict split returns none; relaxed split succeeds). `tests/test_card_split.py` covers both that and strict-preferred split equality. Existing 10s split test still emits the same two cues.
  - Refusal when no split fits: `test_a_human_correction_over_the_card_character_limit_stays_refused` (200+ chars), `test_a_correct_that_does_not_fit_the_card_is_refused_and_recorded`, `test_a_forced_repair_that_cannot_be_rendered_is_still_refused`, `test_a_rescued_correction_that_cannot_be_rendered_is_still_refused`, `tests/test_review_apply.py::test_a_correct_verdict_supplies_the_humans_text_and_still_obeys_fits_card` all keep the original and record the refusal.
- [x] **Criterion 3 — machine proposals, `accept`, `reject` unchanged.**
  - `tests/test_card_split.py::test_find_legal_split_can_allow_reading_speed_for_human_wording` asserts default `find_legal_split` still returns `None` for the relaxed-only case; `fits_card` default path unchanged (`test_repair_that_improves_an_already_over_cps_card_is_accepted`, `test_repair_that_worsens_an_already_over_cps_card_is_rejected`, `test_a_clean_card_is_still_gated_absolutely`, `test_fits_card_without_orig_stays_absolute`); `test_accept_repair_never_splits_a_machine_proposal` and all existing `accept`/`reject` tests pass in the 382-test focused run and full suite.
- [x] **Criterion 4 — downstream behaviour and second rebuild.**
  - Traced: `repair.py` `_render_srt` writes every card from conf plus transient `_split`; `publish_gate.py::evaluate` checks coverage, cards/min, line/card chars, duration, punctuation, orphans and mishears, with no CPS check (enforce only refuses on those findings); `qc.py::count`/`generate.py::_record_qc` only record `over_cps`/cps metrics/events and never drop or retime; `mux.py::process_one` gates on publish gate and embeds the sidecar, no CPS refusal; `dub_signs_merge.py` drops only song-span/duplicate/sign cases; `tools/export_subtitles.py` publishes the stamp-owned sidecar or extracts the muxed track and rebuilds dialogue `.srt` from conf without CPS refusal. Second rebuild byte-identical assertions added to both the over-cps single-card test and the relaxed-split test, and pass.
- [x] **Criterion 5 — docs/comments/changelog.**
  - `grep` over `*.py`/`*.md` (excluding historical `.procoder/` and CHANGELOG) finds no remaining "NOTHING overrides fits_card"/"never the card-fit"/"out of scope" statement in touched code/docs; stale wording updated in `repair.py`, `decisions.py`, `card_split.py`, `review_apply.py`, `docs/wiki/Reference.md`, `docs/wiki/How-To-Guides.md`, `docs/AGENT-GUIDE.md`; `changelog.d/human-reading-speed.md` added.
- [x] **Criterion 6 — gate and suite.**
  - Full suite: `PATH="<repo .venv>/bin:$PATH" pytest -q` → exit 0, 5m46s, 1 skipped, warnings only (pre-existing thread-exception warnings in `test_review_routes_invalid_json.py`).
  - `procoder check` (with repo `.venv` on PATH so its pytest sees `pysubs2`): exit 0 — `procoder gate: 12 clean, 0 unformatted, 0 unchecked, 0 out of scope, 402 hygiene finding(s) (0 blocking)`.
  - `procoder format` was run on changed files; tests/docs reformatted and re-checked; all changed files clean.

### Escalation

- **Commit blocked by the Pi procoder commit hook's 120s ceiling, not by a finding.** Every `git commit` in this Python repo runs the gate, whose suite takes 5m46s here (the earlier `procoder check` took several minutes); the Pi hook aborts at 2m before the shell runs (`procoder gate: the gate did not finish within 2m0s`). This is the same host limitation recorded on 2026-12-16 in the sandbox session. Changes are staged/ready on `fix/human-reading-speed` for the lead to commit; no `.procoder/config.toml` weakening was made.

### Review follow-up (reviewer-4fa1597: S1, S2, N1)

- [x] **S1 — `fits_card(..., allow_over_cps=True)` keeps the orig non-worsening allowance on non-CPS dimensions.** `repair.py:633-643` now checks `layout_faults(wrapped, dur, check_cps=not allow_over_cps)` and, when `orig` is present and faults remain, compares `before[:3]`/`after[:3]` (line count, longest line, visible chars), dropping only cps. Docstring updated. Failing test written first: `tests/test_repair.py::test_a_human_edit_on_an_already_over_length_card_keeps_the_non_worsening_allowance` failed at `dur=1.0` and `dur=10.0` (`assert False is True`) before the fix; passes after.
- [x] **S2 — strict split preference test now exercises the strict first pass.** `tests/test_card_split.py::test_find_legal_split_prefers_a_split_that_passes_every_limit` uses a word-timed fixture where the top-ranked sentence split has a 25-char half in 0.89s (over `MAX_CPS`, above `MIN_DUR`) and the lower-ranked clause split passes `MAX_CPS` on both halves. Mutation check: removing the `check_cps=True` first pass from `find_legal_split` makes the test fail (`allowed[0]` becomes `"First sentence goes here."`), then `card_split.py` was restored unchanged and the test passes.
- [x] **N1 — stale docstring corrected.** `tests/test_repair.py::test_a_correct_too_wide_for_one_line_but_splittable_ships_as_two_cues` no longer says over-cps stays out of scope; it points to `test_a_human_correction_over_the_card_character_limit_stays_refused` for the still-refused case.
- I1 (info only) left unchanged as instructed.

Review evidence: `../DubTitlerr/.venv/bin/python -m pytest -o addopts='' -q tests/test_card_split.py tests/test_review_apply.py tests/test_repair.py` → `384 passed in 2.93s`. Full suite with `../DubTitlerr/.venv/bin/python -m pytest -q` (Python 3.13 with `pysubs2`/`jellyfish`) → exit 0, only pre-existing thread-exception warnings. `procoder check` → `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 278 hygiene finding(s) (0 blocking)`. `procoder test` → `ok python pass (0 test(s))`. A system Python 3.14 run had 3 unrelated failures (missing `pysubs2` and 3.14 deep-JSON behavior); all 3 pass under the Python 3.13 venv.

Merge resolution: docs/AGENT-GUIDE.md kept main's 0.5.1 Timing sentence and added main's Human rulings bullet, with #309 wording qualified "since 0.5.2"; docs/wiki/Reference.md kept main's 0.5.1 reason table and added a #309 note qualified "since 0.5.2" (0.5.1 refused reading speed); touched tests after merge: 384 passed, docs tests 73 passed.

## Review

4fa1597 reviewer @ code-reviewer: REJECT, verdict file reviews/20261225-human-reading-speed/reviewer-4fa1597.json
criteria 5/6 met; not met: 2 (Too-long human wording splits with relaxed-CPS halves (card_split.py:136-153, tests/test_repair.py:2096-2119, tests/test_review_apply.py:206-218) and stays refused when no legal split fits. Not met because (S1) repair.py:633-634 drops orig non-worsening when allow_over_cps=True so correct/force is stricter than accept/machine proposals on already-over-length cards, and (S2) tests/test_card_split.py:146-154 does not actually test strict-split preference.)

1. [S1] `repair.py:633` — should-fix: When allow_over_cps=True, fits_card returns `not reflow.layout_faults(wrapped, dur, check_cps=False)` and bypasses the orig non-worsening check on lines 639-645. Concrete failure: with orig='a'*42+' '+'b'*43 (86 chars, over_line_len+over_chars+over_cps) and typo fix new='a'*42+' '+'c'*43 (same dimensions), verified via python3 that fits_card(new, 1.0, orig, allow_over_cps=False) is True while fits_card(new, 1.0, orig, allow_over_cps=True) is False (same inversion at dur=10.0). On a card shorter than 2*MIN_DUR+MIN_GAP, correct/force is refused as decision_unfittable, and on a longer card it is split into two cues, whereas accept or a machine proposal for the exact same edit stays on one cue. Fix: check layout_faults(wrapped, dur, check_cps=not allow_over_cps), and when orig is not None compare before[:3] vs after[:3] for allow_over_cps=True (all four dimensions otherwise).
2. [S2] `tests/test_card_split.py:146` — should-fix: test_find_legal_split_prefers_a_split_that_passes_every_limit does not test the preference pass. Its fixture's first candidate ('The captain ordered everyone to abandon ship at once.' / 'Nobody thought twice about it.' over 100.0..110.0s) already passes check_cps=True; verified via python3 that card_split._first_legal_split(t, 100.0, 110.0, None, check_cps=True) == card_split._first_legal_split(t, 100.0, 110.0, None, check_cps=False). Deleting the check_cps=True first pass in find_legal_split leaves this test green. Add a fixture (e.g. with words timings) where a higher-ranked candidate has a half over MAX_CPS (still >= MIN_DUR) and a lower-ranked candidate passes MAX_CPS on both halves, asserting allow_over_cps=True returns the lower-ranked strict split.
3. [N1] `tests/test_repair.py:1931` — nit: Stale docstring in test_a_correct_too_wide_for_one_line_but_splittable_ships_as_two_cues still states 'NOT over_cps -- that stays out of scope and unsplittable, see test_a_correct_that_does_not_fit_the_card_is_refused_and_recorded', which contradicts both #309 and the updated test it cites.
4. [I1] `review_apply.py:281` — info: decisions.corrected_text(store, orig) or decisions.forced_text(store, orig) prefers an older correct over a newer force for the same orig. This mirrors repair.py:1398 verbatim so both writers stay consistent; if precedence should follow `at` timestamp across both verdicts, change both sites together in a follow-up.

1458b3e reviewer @ code-reviewer: PASS, verdict file reviews/20261225-human-reading-speed/reviewer-1458b3e.json
criteria 6/6 met

1. [I1] `review_apply.py:281` — info: Unchanged from 4fa1597: decisions.corrected_text(store, orig) or decisions.forced_text(store, orig) prefers an older correct over a newer force for the same orig, matching repair.py:1398 verbatim for writer parity. Follow up on both sites together if verdict precedence should follow `at` timestamp.

39f54e5 critic @ code-critic2: PASS, verdict file reviews/20261225-human-reading-speed/critic-39f54e5.json
criteria 6/6 met
prior findings: S1 fixed, S2 fixed, N1 fixed, I1 confirmed

46cc687 reviewer @ code-reviewer: PASS, verdict file reviews/20261225-human-reading-speed/reviewer-46cc687.json
criteria 6/6 met

1. [I1] `review_apply.py:281` — info: Unchanged from 4fa1597/1458b3e: decisions.corrected_text(store, orig) or decisions.forced_text(store, orig) prefers an older correct over a newer force for the same orig, matching repair.py:1398 verbatim for writer parity. Follow up on both sites together if verdict precedence should follow `at` timestamp.
2. [I2] `docs/wiki/Reference.md:321` — info: Line reference merged from origin/main (v0.5.1) says `apply_human_text` is at `repair.py:1329`; after this branch's docstring additions `def apply_human_text` is at `repair.py:1342`.

59c99d3 critic @ code-critic2: PASS, verdict file reviews/20261225-human-reading-speed/critic-59c99d3.json
criteria 6/6 met
prior findings: I1 confirmed, I2 confirmed
