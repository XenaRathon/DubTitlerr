# feat(share): the per-episode checked-lines record (#326)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order; the format has to exist before the download and publishing pull requests (#271, #294) merge.
Owns: review_record.py (new), its tests, Dockerfile (only if modules are listed there), docs/ (one new page for the format), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-record (worktree, branch `feat/review-record`, from origin/main)

## Description

Read the repo AGENTS.md first. The design is `/home/xena/work/dubtitlerr/.team/research/checked-lines-format.md`; its "Lead corrections" section overrides the rest. Build only the record itself, as a pure module with no caller yet: the schema and strict validation; line ids (random, derived for split parts, deterministic bootstrap for a legacy file); reconciliation when subtitle cards change; declaring reviewed (marks every line checked in the same write); pending proposals on checked lines and their confirmation by a second, different install; the per-episode peer token; and the derived manifest status, including the rule that a change never silently loses checks. Spoken lines only. Do not wire it into export, download or the review page: that is #271, #294 and #270.

Public repo: use invented show names and dialogue in docs and tests, not the examples in the design. Tests first.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A record round-trips through validation; malformed, oversized, unknown-field and unsafe-path input is refused, with tests.
- [ ] Line ids survive split, word move and reconciliation as the design says, and two installs derive the same ids for the same split and the same legacy file.
- [ ] A change touching a checked line stays pending until a second distinct peer submits the identical change; the same peer twice does not confirm, and a stale base never applies.
- [ ] Declaring marks all lines checked; any later card change drops the declaration; status is derived only from the record.
- [ ] `procoder check` and the Python suite pass.

## Evidence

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
