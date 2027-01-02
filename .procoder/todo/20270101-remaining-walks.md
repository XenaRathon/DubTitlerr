# fix: the last four walks skip recycle and hidden folders (#525)

Status: closed 2027-01-02
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: review_server.py, review_apply.py, glossary_verify.py, dub_signs_merge.py, common.py, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-525, branch fix/remaining-walks. Read issue #525. Use main's common.skipped_dir / walk_library (#524) in the four remaining walks. A path the user names explicitly is still processed, and a review decision or queue row already stored for an episode must not be lost or orphaned silently because its folder is now skipped: check what reads those walks and say so in the Result.

## Acceptance criteria

- [x] None of the four walks enters a recycle or untagged hidden folder; a test per walk fails without the change.
- [x] Tagged dot and # shows are still processed.
- [x] `procoder check` has no blocking finding and the test suite passes.

## Evidence

<!-- close-gate:begin sha256=190bfe2974fd4b39c4613a5d670b885df833b2fae67bdba5d655e3d18e51686e -->

Head: f28aaf39816047e6094d6b4a170ba402f26f2aff
Criteria sha256: 88a107fb0c39fcf5c831a76424291ce9cf3e5f415670475fd31586c19120a821

- reviewer: dubtitlerr-reviewer2; review_sha 214824c5389d0271e068bedb057e32131f6a085d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-remaining-walks/reviewer-214824c.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info
- critic: dubtitlerr-critic; review_sha 214824c5389d0271e068bedb057e32131f6a085d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-remaining-walks/critic-214824c.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230259330/job/164841459016 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230259330/job/164841458714 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230259330/job/164841458976 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164841609512                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262549/job/164841462666 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463216 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463613 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463632 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463474 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463477 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53230262588/job/164841463749 |

<!-- close-gate:end -->

## Result

Done: the walks in all four files now use `common.walk_library` (six walk sites). Committed on `fix/remaining-walks`, not pushed.

### What changed

- `common.py`: `walk_library` takes `on_skip`; new `report_skipped` logs each skipped folder once per process, except `@eaDir`.
- `review_server.py`, `review_apply.py` (sweep and `--pickup-waiting`), `dub_signs_merge.py` (direct runs): walk through it and report skips.
- `glossary_verify.py` (`arcs_in_show`, `scopes_in_show`): walk through it. No per-episode review state is stored there, so nothing is reported.
- `docs/wiki/Reference.md`, `changelog.d/remaining-walks.md`, `tests/test_remaining_walks.py`.

### Evidence

- No recycle or untagged hidden folder is entered, a test per walk: six walk tests in `tests/test_remaining_walks.py` failed with only the `common.py` helper in place and pass with the walk changes (verified).
- Tagged dot and `#` shows are still processed: the same tests assert `.hack (2002) {tvdb-79099}` and `#Compass (2025) {tvdb-1}` are kept (verified).
- A path named explicitly is still processed: `test_a_file_or_folder_named_explicitly_is_still_processed` (verified).
- `pytest -n auto`: 9743 passed, 2 skipped. `ruff check .` clean. `procoder check`: exit 0, 0 blocking (verified).

### What reads these walks (stored decisions and queue rows)

Read from the code (verified). Nothing stored is deleted.

- Review page: the list is `known_stems()`, the allow-list for every episode route, the index, shared rows and the status page. An episode in a skipped folder drops from all of them, and its routes refuse it. Its queue file and the show's decision store stay on disk.
- `review_apply.py` sweep: stored decisions are not applied there; naming the episode or its folder still applies them.
- `review_apply.py --pickup-waiting`: a waiting episode there is no longer queued.
- `dub_signs_merge.py` direct run: a loose `.srt` there is left as it is; naming the file still merges it.
- Arc tagging: an arc or scope found only in a skipped folder keeps its titles and tags, but its coverage record is rewritten to `stale` (`glossary_verify.py:2255`), the same as a season that was removed. A later run that finds it again writes the normal record (`:2222` for arcs). With no arc and no scope left, nothing is written (`:2191`).

### Escalation

1. **A requested hidden show can no longer be reviewed.** A show you request is transcribed whatever its folder's name, but the review page now skips an untagged hidden one, so its queue rows cannot be reached there. Before this change it was listed. Criterion 1 requires the skip; the way out is a `{tvdb-N}` tag or a rename. Say if requested shows should be listed anyway.
2. The log names a skipped folder but not whether it holds review work, because finding out means entering it. Extras folders are skipped by the same rule, so an episode transcribed there by hand also leaves the review page.
3. Outside `Owns:`, walks that do not use the rule, not changed and not assessed: `unresolved.py:711`, `tools/export_reviewed.py:85`, `tools/reapply_glossary.py:110`, `tools/reopen_for_signs.py:78`.

## Review

214824c critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-remaining-walks/critic-214824c.json
criteria 3/3 met
prior findings: glossary-verify-quiet confirmed, requested-hidden-show confirmed, env-suite confirmed

1. [N1] `common.py:273` — info: Targeted pytest (34 passed) and `ruff check` ran green here; did not re-run the full ~9,743-test suite or `procoder check` in this sandbox. `reviewer-214824c.json`'s `/tmp/review-run.YIVIC9` log is not present here.
