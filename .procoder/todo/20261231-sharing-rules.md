# fix(share): count deletions, require two flag reports

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_content.py, the glossary flag and publisher comparison code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-rules, branch fix/sharing-rules. Two decisions by the user. (1) A deletion of a wrong line counts as a correction: wherever contributed and published files are compared by the number of human-checked or corrected lines (submission job and publisher), a removal counts, so a contribution that only deletes a wrong line is no longer a refused tie. Guard against abuse the existing way: a contribution that drops much of the episode is still refused. (2) A flagged shared-glossary entry is removed only on two reports from different networks; the show's wiki not listing the term no longer counts as the second signal. Verified and curated entries still stay. Publishing stays off by default. No real network, no push.

## Acceptance criteria

- [x] A contribution that only removes a wrong line is accepted over an otherwise equal published file, and the publisher does not overwrite it with the unremoved line.
- [x] A mass deletion is still refused.
- [x] One flag report never removes an entry; two from different networks do.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=770314d5d0fae09c8e9d1f8c5d0038306b7ebad8f6b11ce486033ade6c107345 -->

Head: 71e8ac8dd920287c994445d6cba439c9f2e2e76b
Criteria sha256: 7a8ff70f6f25c47c6b22e703d9e5dd072317aa14882cbb66305a315bb145b383

- reviewer: dubtitlerr-reviewer; review_sha 71e8ac8dd920287c994445d6cba439c9f2e2e76b; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-sharing-rules/reviewer-71e8ac8.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 71e8ac8dd920287c994445d6cba439c9f2e2e76b; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-sharing-rules/critic-71e8ac8.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007627084/job/164129195649 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007627084/job/164129196024 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007627084/job/164129195929 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164129379653                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007632053/job/164135035763 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129206970 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129207295 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129207401 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129207134 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129207421 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53007631872/job/164129207308 |

<!-- close-gate:end -->

## Result

Done on `fix/sharing-rules`, not pushed. The critic's F1 to F3 on 8690b47 are fixed; F4 stays, as the user's rule, and the docs now say so.

### What changed

- `tools/submission_content.py`: published and new lines are paired before scoring. The same text pairs first; otherwise a worded cue of at least 200 ms (or half of a line that is itself shorter) stands for the one line it overlaps most and keeps it only by covering half of it. Earlier removals are matched the same way, so one cue stands for one line. Matching does not grow with the square of the lines. Removals count in the score (`corrections.removed`). The `mass_removal` cap is measured against a stored `corrections.baseline`, counts unscored drops too (`corrections.dropped`), and refuses a net loss of lines.
- `tools/export_subtitles.py`: the publisher counts earlier removals against an export that still has the line, and credits it for lines removed by a person here.
- `tools/glossary_flags.py`, `tools/submission_job.py`: the wiki signal is gone; only a second network removes an entry.
- `docs/submission-job.md` (new "What counts" section), `docs/wiki/How-To-Guides.md`, three `changelog.d/` fragments.
- Tests in `tests/test_submission_content.py`, `tests/test_publisher_contributed.py` and `tests/test_glossary_flags.py`.

### Checks run

`pytest`: 9529 passed, 2 skipped. `procoder check`: 0 blocking. The attack tests failed on 8690b47 before the fix.

1. **Deletion only (verified):** `test_a_contribution_that_only_removes_a_line_is_accepted`, `test_an_export_that_still_has_a_removed_line_does_not_replace_the_file`.
2. **Mass deletion (verified):**
   - F1: `test_placeholder_cues_cannot_hide_a_mass_deletion`, `test_padding_the_file_first_does_not_raise_the_allowance`.
   - F2: `test_placeholders_in_place_of_lines_are_removals`, `test_filling_removed_slots_does_not_reset_the_allowance`, `test_stretching_lines_over_removed_ones_is_still_removal`, `test_repeated_merges_cannot_erode_the_file`, `test_dropping_corrected_lines_counts_towards_the_allowance`.
   - Found on re-check: `test_stretching_and_padding_in_rounds_cannot_erode_the_file`, `test_short_same_text_cues_do_not_bring_removed_lines_back`, `test_putting_part_of_a_removed_line_back_earns_nothing`, `test_tiny_cues_cannot_stand_for_a_line`, `test_thousands_of_identical_lines_are_matched_quickly`, `test_thousands_of_replaced_lines_of_one_text_are_searched_quickly`, `test_shrinking_lines_step_by_step_cannot_uncount_them`.
   - F3: `test_a_removed_line_put_back_one_millisecond_late_earns_nothing`, `test_retiming_by_a_millisecond_corrects_nothing`, `test_a_replaced_line_put_back_a_millisecond_late_earns_nothing`.
   - Still accepted: one removal, an edit, a split, a merge, a whole-file shift of 1 s, a removed slot filled again with a full line.
3. **Flags (verified):** `test_one_report_changes_nothing_shared`, `test_a_second_report_applies_it_and_answers_every_reporter`, `test_a_wiki_that_does_not_list_the_term_is_no_second_report`.
4. **Gate and suite (verified):** as above.

### Escalations (judgement calls)

- **Numbers I chose:** at most 20% of lines gone; a line needs 200 ms (`MIN_CUE_MS`); a move of up to 250 ms (the existing `REMOVED_CUE_MS`) is no correction; a cue keeps a line by covering half of it.
- **Undoing others:** removing a line an earlier contribution corrected earns no point. That includes worded cues someone added: removing them also counts towards the 20% cap, so cleaning up a padded file may need the maintainer.
- **Cue without a letter or digit:** it keeps and corrects nothing, so removing a published `...` or `♪` line earns no point.
- **Known limit:** replacing lines with wrong but worded text of the same length counts as editing, and worded cues of 200 ms or more added where nothing was published, or splitting a line into several, still add to the score. A line can still be shortened step by step to 200 ms and count as kept. No count can tell these apart.
- **Publisher (F4, kept by the user's rule):** an export with more checked, corrected or removed lines replaces the contributed file, even when it brings a removed line back.

## Review

8690b47 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sharing-rules/reviewer-8690b47.json
criteria 4/4 met

8690b47 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261231-sharing-rules/critic-8690b47.json
criteria 3/4 met; not met: 2 (Reproduced three mass-deletion bypasses against apply_lines() on DENSE (30 lines, 61 s): (a) F1: dropping 20 of 30 real lines (66.7%) and adding 80 non-overlapping 20 ms '.' cues in the gaps was ACCEPTED even though _dropped detected all 20 removals (removed=20, new_len=90, denominator inflated to 110); (b) F2: dropping 15 of 30 lines with 20 ms '.' cues at their starts (removed=0, corrected=15), dropping 6 more after hitting the 20% cap by filling the first 6 gaps (12/30 real lines gone, removed=6), and stretch-deleting 20/30 lines (removed=0) were all ACCEPTED.)

1. [F1] `tools/submission_content.py:308` — blocker: mass_removal uses len(new) + len(gone) as its denominator instead of the original/published line count, so an attacker can pad new with tiny 20 ms '.' cues in gaps to delete most of an episode even when _dropped() detects every removal. Verified live against apply_lines() on DENSE (30 lines, 61 s): keeping 10 lines, dropping 20 (66.7%), and placing 80 non-overlapping 20 ms '.' cues in the 500 ms gaps (none overlapping any dropped line) was ACCEPTED with len(corrections['removed'])==20, new_len==90 (20/110=18.2% <= 20%). Fix: base the cap on the published/original baseline (or record baseline count), not attacker-controlled len(new).
2. [F2] `tools/submission_content.py:255` — should-fix: Because _dropped() and _check_mass_removal() treat any 1 ms overlap with any fresh cue as 'edited or merged', 20 ms '.' placeholder cues reset cumulative removals and convert deletions into corrected points (in addition to the coder-noted stretched-line limit). Verified live on DENSE (30 lines, 61 s): (1) after removing 6/30 lines (at the 20% limit), dropping 6 more real lines while inserting six 20 ms '.' cues in the first 6 gaps was ACCEPTED (12/30 real lines gone, removed==6); (2) dropping 15/30 lines with 20 ms '.' cues at their start times was ACCEPTED (removed==0, corrected==15); (3) stretch-deleting 20/30 lines into 10 kept lines was ACCEPTED (removed==0).
3. [F3] `tools/submission_content.py:281` — should-fix: Retiming a removed line by 1 ms evades replaced and earns a corrected point, contradicting docs/submission-job.md:71 ('Putting back a line an earlier contribution replaced or removed does not count, even retimed'). Verified live: after removing line 2 (5000..6500) from CARDS, restoring it exact plus editing line 0 was REFUSED (before=1, after=1), whereas restoring it at 5001..6500 plus editing line 0 was ACCEPTED (before=1, after=2, line 2 back in .srt and added to corrections['lines']). Restoring it at 5001..6500 plus dropping line 3 (zero edits) was also ACCEPTED (before=1, after=2, line 2 back in .srt). Check overlap with was_removed (or normalized text/time window in replaced) before crediting a line in corrected.
4. [F4] `tools/submission_content.py:293` — info: Confirmed escalation: publisher_scores() still compares counts, so an export with 2+ local checked/corrected lines overwrites a contributed file with 1 removed line and restores it. Verified live: contributed file with line 2 removed (theirs=1) vs local export keeping line 2 plus 2 checked lines (mine=2) returns (1, 2) and overwrites.

a589603 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sharing-rules/reviewer-a589603.json
criteria 4/4 met

a589603 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-sharing-rules/critic-a589603.json
criteria 4/4 met
prior findings: F1 fixed, F2 fixed, F3 fixed, F4 confirmed

1. [N1] `tools/submission_content.py:414` — nit: _remembered() rejects non-int baseline (including bool) but does not check baseline < 0; low risk because only the job writes corrections.baseline.
2. [F4] `tools/submission_content.py:480` — info: Confirmed escalation (unchanged): publisher_scores() compares counts, so a local export with 2+ checked/corrected lines can still overwrite a contributed file with 1 removed line; now explicitly documented in docs/submission-job.md.

71e8ac8 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-sharing-rules/reviewer-71e8ac8.json
criteria 4/4 met

71e8ac8 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-sharing-rules/critic-71e8ac8.json
criteria 4/4 met
prior findings: F1 fixed, F2 fixed, F3 fixed, F4 confirmed, N1 confirmed
