# fix(share): count deletions, require two flag reports

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_content.py, the glossary flag and publisher comparison code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-rules, branch fix/sharing-rules. Two decisions by the user. (1) A deletion of a wrong line counts as a correction: wherever contributed and published files are compared by the number of human-checked or corrected lines (submission job and publisher), a removal counts, so a contribution that only deletes a wrong line is no longer a refused tie. Guard against abuse the existing way: a contribution that drops much of the episode is still refused. (2) A flagged shared-glossary entry is removed only on two reports from different networks; the show's wiki not listing the term no longer counts as the second signal. Verified and curated entries still stay. Publishing stays off by default. No real network, no push.

## Acceptance criteria

- [ ] A contribution that only removes a wrong line is accepted over an otherwise equal published file, and the publisher does not overwrite it with the unremoved line.
- [ ] A mass deletion is still refused.
- [ ] One flag report never removes an entry; two from different networks do.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

## Result

Done on `fix/sharing-rules`, not pushed. Both decisions are in, and all four criteria are met.

### What changed

- `tools/submission_content.py`: a dropped line with nothing changed or new in its time counts toward the score and is kept in `corrections.removed`. Lines back in its time end the removal. New `mass_removal` refusal and `publisher_scores`.
- `tools/export_subtitles.py`: the publisher counts earlier removals against an export that still has the line, and credits it for lines removed by a person here.
- `tools/glossary_flags.py`, `tools/submission_job.py`: the wiki signal is gone; only a second network removes an entry.
- `docs/submission-job.md`, `docs/wiki/How-To-Guides.md`, three `changelog.d/` fragments: updated to match.
- Tests: new cases in `tests/test_submission_content.py`, `tests/test_publisher_contributed.py` and `tests/test_glossary_flags.py`; the wiki tests are removed.

### Checks run

The new tests failed on the old code (13 failures), then passed.

1. **Deletion only (verified):** `test_a_contribution_that_only_removes_a_line_is_accepted`, `test_an_export_that_still_has_a_removed_line_does_not_replace_the_file`, `test_putting_a_removed_line_back_is_refused`.
2. **Mass deletion (verified):** `test_a_mass_deletion_is_refused`, `test_repeated_small_deletions_cannot_add_up_to_a_mass_deletion`.
3. **Flags (verified):** `test_one_report_changes_nothing_shared`, `test_a_second_report_applies_it_and_answers_every_reporter`, `test_a_wiki_that_does_not_list_the_term_is_no_second_report`.
4. **Gate and suite (verified):** `pytest` gives 9498 passed, 2 skipped; `procoder check` has 0 blocking.

### Escalations (judgement calls)

- **The 20% cap** (`MAX_REMOVED_SHARE`) is my number. The old absolute floors alone let half of a dense episode go. It counts removals over all contributions, so an episode with more than 20% junk lines needs the maintainer.
- **The publisher still compares counts.** An export with more checked, corrected or removed lines than the contributed file replaces it, and that can bring a removed line back.
- **Known limit:** a sender who deletes lines and stretches the neighbouring lines over the gaps is counted as editing, so the cap does not see it. The old rule accepted this too.
- **Undoing others:** removing a line an earlier contribution corrected earns no point.
