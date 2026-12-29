# fix: rejected names, publisher and acquire speed, status labels

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossary_acquire.py, tools/export_subtitles.py, tools/publish_subtitles.sh, the status page labelling code, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchg, branch fix/gloss-perf-status. Fix GitHub issues #385, #392, #390 and #401 (read each with gh issue view). Do not edit glossary.py, decisions.py, review_server.py, mux.py, repair.py or web/: other open branches change them. Each bug fix lands with a test that fails without it; performance fixes report a before/after timing on a small input.

## Acceptance criteria

- [ ] The four issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

**Outcome:** all four issues are fixed and tested on this branch. #390 and #401 are this branch's own changes. #385 and #392 had meanwhile landed on `main` through PR #435 (`dbd352b0`, `98aad5d5`); `origin/main` (`1e2d7b12`) is merged in here (`5e7345bb`, no conflicts) and no second fix was written.

### What changed

- `tools/export_subtitles.py`: `completed_episodes` walks only the show's own folder (#390).
- `review_status.py`: under a `MERGE_ROOTS` entry the show is the first folder, and a flat episode has an empty season (#401).
- `tests/test_export_subtitles.py`, `tests/test_review_status.py`: tests for both.
- `tests/test_glossary_acquire.py`: the merged #392 timing test now uses rare terms. As merged it failed on the old code by 3.9 s against a 3.0 s limit; it now fails at 16.9 s and passes in 0.16 s.
- `changelog.d/publish-walk-status-label.md`: two Fixed entries (outside `Owns:`; the agent guide requires a fragment). #385 and #392 have theirs in `changelog.d/glossary-tools.md`.

### Verification

- **#385 and #392 fail without the fix:** a copy of the merged tree with `glossary_acquire.py`, `mine_glossary.py` and `review_glossary.py` taken from `999e58e6` (just before the fix): 7 failed, 401 passed over the four glossary test files. They pass on the branch.
  - #385: a rejected term was flagged again (`test_acquire_tier_b_skips_a_rejected_settled_term`), another producer's flag was replaced (`..._does_not_replace_another_producers_flag`), and a deleted name was mined again (`test_a_name_deleted_on_the_glossary_page_is_not_re_mined`).
  - #392: `test_context_lines_scales_with_lines_plus_terms`.
- **#392 timing**, `context_lines` on 20,000 synthetic lines, before and after: 100 terms 0.072 s and 0.011 s; 1,000 terms 1.217 s and 0.035 s; 4,000 terms 12.669 s and 0.252 s (50x). Both returned the same number of context lines.
- **#390:** `test_completed_episodes_visits_only_the_shows_own_folder` failed before the fix. Synthetic library of 100 shows, one call per show: 0.217 s and 30100 directory visits before, 0.003 s and 300 after (measured before the merge; the merge does not touch this file).
- **#401:** the flat-episode, longest-root and loose-film tests failed before the fix.
- **Suite** on the merged tree: `python -m pytest -n 8`: 7789 passed, 1 skipped, 19 warnings.
- **Gate:** `procoder check --paths-from` over the 7 files that differ from `origin/main`: exit 0, 7 clean, 0 unformatted, 0 unchecked, 267 hygiene findings, 0 blocking.

### Behaviour notes

- **Deeper layouts (#401):** for `<root>/<category>/<Show>/<Season>/<episode>` the status page names the category as the show, as the issue proposes. The documented `MERGE_ROOTS` values point at the folder that holds the shows (`compose.yaml:46`, `.env.example:23-24`, `docs/wiki/Your-First-Show.md:113`).
- **Nested shows (#390):** `--show X` no longer finds a folder `X` nested below another top-level folder. The publish script lists only top-level folders.
- **Episode reads (#392):** an `--apply` run now reads episode texts twice (harvest, then one shared read for context), not once per context call.

### Escalations

- **Outside `Owns:`, seen in the full run:** `tests/test_repair_transport_retry.py:267` raises `IndexError` in its server thread and pytest reports it as a warning.
- **This seat's `gh` login is rejected** (HTTP 401); the issues were read from the public API.
