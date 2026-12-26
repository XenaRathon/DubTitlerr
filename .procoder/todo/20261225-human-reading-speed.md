# fix: a person's wording is not refused for reading speed (#309)

Status: open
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

- [ ] A `correct` or `force` wording that fails only on reading speed ships verbatim on its card, without a split, from every writer of the shipped subtitle (`repair.process` verdict path, both `apply_human_text` paths, `review_apply.apply_episode`), and no unfittable entry is recorded for it. A test for this fails without the fix.
- [ ] Line length, line count and card character limits still apply: a too-long wording is split in two, the halves are not refused for reading speed, a split that passes every limit is still preferred (cards that split today produce the same output), and with no split passing length and `MIN_DUR` the original stays and is flagged as before.
- [ ] Machine proposals, `accept` and `reject` behave as before, shown by tests.
- [ ] Nothing downstream refuses, retimes or drops a card shipped this way (publish gate, QC, mux, publisher), and a second rebuild writes the same output. Result names what was traced.
- [ ] The wiki, agent guide and code comments that say nothing overrides the card fit are corrected, and a `changelog.d/` fragment is added.
- [ ] `procoder check` and the test suite pass.

## Evidence

## Result

## Result

### What changed

- `reflow.py` — `layout_faults(..., check_cps=True)` keeps the single display-profile definition and can omit `over_cps` for a human's own wording; line length, line count and card characters are still reported.
- `card_split.py` — `find_legal_split(..., allow_over_cps=False)`; when enabled, prefers a split passing every limit and falls back to a split whose halves pass length/characters and `MIN_DUR` even if over `MAX_CPS`. Machine/`accept` callers keep the strict default.
- `repair.py` — `fits_card(..., allow_over_cps=False)`; `correct` and `force` wording use reading-speed relief on all writers in this module (verdict path, own-episode `apply_human_text`, legacy skipped-card rescue, and ruled non-targets), while `accept` and machine proposals still enforce the full profile. `force` now ships its stored verbatim wording in the exact-pair lookup path too. Comments/docs updated.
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
