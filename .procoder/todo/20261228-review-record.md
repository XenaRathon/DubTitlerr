# feat(share): the per-episode checked-lines record (#326)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order; the format has to exist before the download and publishing pull requests (#271, #294) merge.
Owns: review_record.py (new), its tests, Dockerfile (only if modules are listed there), docs/ (one new page for the format), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-record (worktree, branch `feat/review-record`, from origin/main)

## Description

Read the repo AGENTS.md first. The design is `/home/xena/work/dubtitlerr/.team/research/checked-lines-format.md`; its "Lead corrections" section overrides the rest. Build only the record itself, as a pure module with no caller yet: the schema and strict validation; line ids (random, derived for split parts, deterministic bootstrap for a legacy file); reconciliation when subtitle cards change; declaring reviewed (marks every line checked in the same write); pending proposals on checked lines and their confirmation by a second, different install; the per-episode peer token; and the derived manifest status, including the rule that a change never silently loses checks. Spoken lines only. Do not wire it into export, download or the review page: that is #271, #294 and #270.

Public repo: use invented show names and dialogue in docs and tests, not the examples in the design. Tests first.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] A record round-trips through validation; malformed, oversized, unknown-field and unsafe-path input is refused, with tests.
- [x] Line ids survive split, word move and reconciliation as the design says, and two installs derive the same ids for the same split and the same legacy file.
- [x] A change touching a checked line stays pending until a second distinct peer submits the identical change; the same peer twice does not confirm, and a stale base never applies.
- [x] Declaring marks all lines checked; any later card change drops the declaration; status is derived only from the record.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=f809fe261ee17c41811c2d9a5672940b761f7f4338f19459923b73bd8fc7a4cc -->

Head: f8718392546cdc6d5a4a6a1ac2f18d8929c2dc4a
Criteria sha256: 2624212bb0ae7196c9875276f69e3804e4f8044811b2d5f375ad1620780bc4d9

- reviewer: dubtitlerr-reviewer; review_sha cf879f99a63dd99247154a12e0082a9a179870c6; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-review-record/reviewer-cf879f9.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha cf879f99a63dd99247154a12e0082a9a179870c6; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-review-record/critic-cf879f9.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320846496/job/161814971336 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320846496/job/161814970882 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320846496/job/161814971285 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161815339505                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850011/job/161814978424 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814979361 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814978923 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814979630 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814979403 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814979654 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52320850132/job/161814979337 |

<!-- close-gate:end -->

## Result

**Outcome:** Built the pure per-episode checked-lines record module and its format docs, with no export, download or review-page caller yet, as scoped.

### What changed

- `review_record.py` (new): strict bounded schema validation and serialization; random, split-derived and deterministic legacy line IDs; per-episode install peer derivation; reconciliation with declaration dropping; `declare_reviewed` marking every line checked; pending proposals on checked lines with second-distinct-peer confirmation and stale-base refusal; derived manifest status; replacement guard against losing checks; safe record path/pointer validation.
- `tests/test_review_record.py` (new): 38 tests for round-trip/strict validation, oversized/unknown/unsafe input, canonical text, line IDs, legacy bootstrap, peer tokens, reconciliation, declaration/status, replacement guard, pending/confirmation, stale base, and split/move/add/remove operations. Invented show and dialogue only.
- `docs/review-record-format.md` (new): one page documenting the record schema, limits, line identity, operations, peer token, status derivation and replacement rule.
- `changelog.d/review-record.md` (new): Added and Contract changes fragment.
- `Dockerfile.builder`: added `review_record.py` to the root-module COPY list required by `tests/test_dockerfile_copy.py`.
- `.procoder/todo/20261228-review-record.md`: this `## Result` only.

### Evidence

- **Round-trip, malformed, oversized, unknown-field and unsafe-path input refused:** `tests/test_review_record.py` tests `test_a_record_round_trips_through_serialized_validation`, `test_malformed_json_and_malformed_record_types_are_refused`, `test_unknown_fields_are_refused_at_every_level`, `test_oversized_input_is_refused`, `test_unsafe_paths_and_unknown_pointer_fields_are_refused`; `.venv/bin/pytest -o addopts="" tests/test_review_record.py tests/test_dockerfile_copy.py` -> `47 passed in 1.37s`.
- **Line IDs across split, move, reconciliation and legacy bootstrap:** tests `test_child_ids_are_derived_from_the_parent_and_can_nest`, `test_legacy_bootstrap_ids_are_deterministic_and_unchecked`, `test_bootstrap_ids_change_with_episode_ordinal_and_line_fingerprint`, `test_reconciliation_keeps_ids_and_checks_for_unchanged_lines_and_freshens_changed_ones`, `test_two_installs_derive_the_same_child_ids_for_the_same_split`, `test_two_installs_bootstrapping_the_same_legacy_file_derive_the_same_split_ids`, `test_a_word_move_keeps_both_ids_and_on_checked_lines_needs_confirmation` -> passed in the same run.
- **Checked-line changes need a second distinct peer; same peer twice does not confirm; stale base refuses:** tests `test_first_submission_on_a_checked_line_only_records_a_pending_proposal`, `test_the_same_peer_twice_does_not_confirm`, `test_a_second_distinct_peer_confirms_the_identical_change_atomically`, `test_a_different_change_on_the_same_checked_line_is_refused_while_one_is_pending`, `test_a_stale_base_is_refused_for_both_new_and_pending_submissions`, `test_a_proposal_built_against_an_earlier_checked_line_is_stale`, `test_explicit_stale_base_argument_is_refused` -> passed in the same run.
- **Declaring marks all lines checked; later card change drops declaration; status derived only from record:** tests `test_declaring_marks_every_line_checked_in_the_same_write`, `test_reconciliation_keeps_ids_and_checks_for_unchanged_lines_and_freshens_changed_ones`, `test_a_declaration_with_mismatched_hashes_or_unchecked_lines_is_dropped_on_validation`, `test_status_is_derived_only_from_the_record_and_uses_the_three_existing_values`, `test_a_checked_line_lost_by_reconciliation_is_refused_by_the_replacement_guard`, `test_guard_refuses_a_checked_line_whose_content_changed_under_the_same_id`, `test_guard_refuses_losing_a_declaration_or_downgrading_a_checked_file` -> passed in the same run.
- **Suite:** `.venv/bin/pytest -q` -> exit 0, 100% dots, one skipped test, warnings only (existing `test_repair_transport_retry.py` background-thread tracebacks and fork deprecation warnings, no failures). `procoder test` reported `ok python pass (0 test(s))`; the direct `.venv/bin/pytest -q` run is the suite evidence.
- **Lint:** `procoder lint review_record.py tests/test_review_record.py` -> `0 finding(s) (0 blocking)`; `ruff check review_record.py tests/test_review_record.py` -> `All checks passed!`; `ruff format --check review_record.py tests/test_review_record.py` -> `2 files already formatted`.
- **Gate and formatting:** `procoder format` run on this task file via a temp file (`already formatted`) and written back; `procoder check review_record.py tests/test_review_record.py docs/review-record-format.md changelog.d/review-record.md Dockerfile.builder` -> `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 50 hygiene finding(s) (0 blocking)`, exit 0. Final gate including this task file: `PATH="$PWD/.venv/bin:$PATH" procoder check review_record.py tests/test_review_record.py docs/review-record-format.md changelog.d/review-record.md Dockerfile.builder .procoder/todo/20261228-review-record.md` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 1 out of scope, 50 hygiene finding(s) (0 blocking)`, exit 0, 70.3s (hygiene infos only: missing test docstrings and maintain complexity advisories).

### Escalations

None. The Linux worktree's `procoder check` runs the Python suite serially unless `.venv/bin` is prepended to `PATH`; with `PATH="$PWD/.venv/bin:$PATH"` the gate completed in 62.8s.

### Critic fix round (eb3d518)

Addressed all six findings (S1, S2, S3, N1, N2, N3), each with a test written first that failed before the fix:

- S1: `_apply_to_record()` now preserves unrelated pending proposals instead of wiping `pending`; test `test_an_immediate_change_preserves_unrelated_pending_proposals`.
- S2: `_referenced_existing_ids()` now counts an add's anchor (`after_line_id`, or the last line when null), so an add after a checked line or on a reviewed episode is held for a second distinct peer; tests `test_an_add_on_a_reviewed_episode_waits_for_a_second_distinct_peer`, `test_an_append_on_a_reviewed_episode_waits_for_confirmation`, `test_an_add_after_a_checked_line_waits_but_after_an_unchecked_line_applies`.
- S3: removed the stale-pending poison check in `submit_proposal()` (stale explicit bases still raise `StaleBaseError`), added `prune_stale_pending()`, and updated the stale-base test; tests `test_a_stale_pending_entry_does_not_block_resubmitting_after_a_sibling_confirmation`, `test_a_stale_pending_entry_does_not_block_resubmitting_after_reconciliation`, `test_prune_stale_pending_drops_entries_built_on_an_old_base`.
- N1: add ops reject dotted line IDs; test `test_an_add_with_a_dotted_child_line_id_is_refused`.
- N2: `is_safe_record_path()` and `_episode_key()` reject Unicode Cc/Cf characters and whitespace-only segments; test `test_record_paths_refuse_bidi_controls_and_whitespace_only_segments`.
- N3: empty records refuse declaration and drop a hand-written declaration, staying `unreviewed`; test `test_an_empty_record_cannot_be_declared_reviewed`. Chosen behaviour is refusal; flagged for confirmation before wiring #270/#294.
- Docs updated: `docs/review-record-format.md`.

Evidence: `.venv/bin/pytest -o addopts="" tests/test_review_record.py tests/test_dockerfile_copy.py -q` -> `57 passed in 1.04s`; `.venv/bin/pytest -q` -> exit 0. `PATH="$PWD/.venv/bin:$PATH" procoder check review_record.py tests/test_review_record.py docs/review-record-format.md` -> `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 62 hygiene finding(s) (0 blocking)`, exit 0 (hygiene infos only: missing test docstrings and maintain complexity advisories). Final gate including this task file is run after formatting.

## Review

eb3d518 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-review-record/reviewer-eb3d518.json
criteria 5/5 met

eb3d518 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-review-record/critic-eb3d518.json
criteria 4/5 met; not met: 3 (Core edit/split/move_words confirmation and stale explicit-base refusal work, but three bugs break real pending/confirmation flows: S1 (_apply_to_record wipes unrelated pending proposals on checked lines), S2 (a single peer submitting an add op on a reviewed episode bypasses confirmation, drops declared_reviewed, wipes pending, and downgrades status to partially_reviewed), and S3 (a stale pending entry permanently blocks re-submitting the same ops on a new current base after sibling confirmation or reconcile).)

1. [S1] `review_record.py:1003` — should-fix: _apply_to_record() hard-codes pending=[], so any immediate edit/split/add/remove on an unchecked line silently wipes all unrelated pending proposals on checked lines (inconsistent with the confirm path at line 1061 and reconcile() at line 525, which preserve pending). Reproduced: L0 checked with 1 pending edit, L1 unchecked edited by peer 2 -> len(pending) == 0. Notably tests/test_review_record.py:530 had to manually splice once['pending'] back onto moved to test stale pending handling. Preserve pending (or explicitly document and test pruning stale entries).
2. [S2] `review_record.py:692` — should-fix: _referenced_existing_ids() inspects only edit, split, remove, and move_words, ignoring add (and after_line_id). Reproduced on a fully reviewed 2-line episode: a single peer submitting an add op after L0 applied immediately (pending=0, lines=3), dropped declared_reviewed, wiped pending, and downgraded manifest_status from reviewed to partially_reviewed. An add on a reviewed episode (or after a checked line) should require a second distinct peer or be held in pending; also note check_loss(rec, after_add) reports 'the reviewed declaration is gone'.
3. [S3] `review_record.py:1042` — should-fix: submit_proposal() raises StaleBaseError whenever any entry in rec['pending'] has entry['base'] != current_base and entry['ops'] == normalized_ops, even when the caller submits against the NEW current_base (base=None or explicit current_base). Reproduced both after confirming a sibling pending edit on L1 and after reconcile() changed L1: the leftover stale pending entry for L0 permanently blocks re-submitting L0's edit on the new base, and the module exposes no helper to clear stale pending entries. Only a submission carrying a stale explicit base (or trying to confirm a stale pending entry) should fail; stale pending entries should not permanently poison fresh submissions on the current base.
4. [N1] `review_record.py:610` — nit: For add ops, _validate_ops() checks only line_id.startswith('l_'), allowing dotted split-child IDs. Reproduced: an add op on a reviewed episode created line '<checked_id>.1', colliding with the deterministic split-child ID namespace. Reject '.' in newly added line IDs.
5. [N2] `review_record.py:340` — nit: is_safe_record_path() checks only ord(char) < 0x20 or ord(char) == 0x7F and only trims the final segment. Reproduced: 'subtitles/Show/S1/Ep\u202e.review.json' and 'subtitles/ /S1/Ep.review.json' both return True. Reject Unicode Cf/bidi controls and whitespace-only segments.
6. [N3] `review_record.py:1116` — nit: declare_reviewed() on a 0-line record yields manifest_status() == 'reviewed' because all([]) is True (reproduced). Confirm whether an empty subtitle should be refused for declaration before wiring #270/#294.
7. [I1] `review_record.py:1` — info: Reviewer verdict reviewer-eb3d518.json confirmed against REVIEW_SHA eb3d518c56a83f7677a4107458bfd635d78c3a3b and criteria_sha256; it carried 0 findings so prior is empty.

cf879f9 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-review-record/reviewer-cf879f9.json
criteria 5/5 met

cf879f9 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-review-record/critic-cf879f9.json
criteria 5/5 met

1. [N1] `review_record.py:680` — nit: Asymmetric conflict check for add with after_line_id=None: _referenced_existing_ids() treats the last line as the anchor (so S2 holds the add in pending), but _op_line_ids() records only op['id'] when after_line_id is None. Reproduced: submitting add(after_line_id=None) first and then edit(last_line) puts both entries in pending on the same base (whereas edit-first then add-null raises PendingConflictError). Neither applies until confirmed, and confirming one makes the other stale, so this is non-blocking; docs/review-record-format.md already states this behavior.
2. [I1] `review_record.py:1` — info: Reviewer verdict reviewer-cf879f9.json confirmed against REVIEW_SHA cf879f99a63dd99247154a12e0082a9a179870c6 and criteria_sha256; it carried 0 findings so prior is empty. All six prior critic-eb3d518 findings (S1, S2, S3, N1, N2, N3) are verified fixed.
