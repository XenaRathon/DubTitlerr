# fix(publish): keep the checked-lines record for shows with # or ? (#520), and check the other walkers (#521)

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: review_record.py, tools/export_subtitles.py, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-520, branch fix/hash-show-record. Read issues #520 and #521. (1) The publisher logs "publishing with no checked-lines record: episode_key is not a safe public path" for show folders with # or ? in the name, because review_record.py rejects them; let those shows keep their record without weakening the path-safety checks (no traversal, no escaping the repository; the record's path and any link to it must work on GitHub). (2) Read-only part: find out whether mine_glossary.py, glossary_acquire.py, mux.py and repair.py walk recycle or other hidden folders, and report what you find in the Result; change none of them.

## Acceptance criteria

- [x] A show with # or ? in its folder name is published with its checked-lines record; a test fails without the change.
- [x] Unsafe keys are still refused; tests cover them.
- [x] The Result says, per walker, whether it enters hidden folders, with the line that shows it.
- [x] `procoder check` has no blocking finding and the test suite passes.

## Evidence

<!-- close-gate:begin sha256=18d460d227af7d5d9cc9b7fe38d85dc2955471451d9bdc97c4b7e306dbf2c024 -->

Head: a88290043e30ea458d7e45f517bf4896073ad0d1
Criteria sha256: 811f535026071da18b4ba8bf93b58be4f8da0c673514bbc918baa80a59240b74

- reviewer: dubtitlerr-reviewer2; review_sha f72937afe6b4365fa5f0e11d7e019ee95e3f184a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-hash-show-record/reviewer-f72937a.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: dubtitlerr-critic; review_sha f72937afe6b4365fa5f0e11d7e019ee95e3f184a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-hash-show-record/critic-f72937a.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211320822/job/164780617175 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211320822/job/164780617293 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211320822/job/164780616960 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164780784287                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323195/job/164780620008 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620445 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620544 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620459 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620585 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620506 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53211323181/job/164780620205 |

<!-- close-gate:end -->

## Result

Done: a show with `#` or `?` in its name now keeps its checked-lines record. The walkers (#521) were read only: all four enter hidden folders. Committed on `fix/hash-show-record`, not pushed.

### What changed (#520)

- `review_record.py`: `#` and `?` are now ordinary characters in a record path. Traversal, absolute paths, backslashes, NUL, encoded traversal and invisible characters are still refused. The same rule now lets the submission intake take contributions for these shows.
- The manifest pointer holds the file's repository name as written, as `files.*.path` already does. The one link built from it, `contribute.py` line 343, percent-encodes each part (read, not run against GitHub). The subtitle repository's README table names shows as plain text, with no links (`tools/render_readme_table.py`).
- `docs/wiki/Reference.md`, `changelog.d/hash-show-record.md`, tests. One older test used `#` as its example of a name with no record; it now uses an emoji variation selector.
- An episode already published gets its record when it is next rebuilt, or on the next export run if a saved verdict checks one of its lines (`tools/export_subtitles.py`, `_check_published_lines`; read, not run). An unchanged episode with no verdict stays without one.

### Evidence

- `#` / `?` show published with its record (verified): `test_a_show_with_a_hash_or_question_mark_keeps_its_checked_lines_record` (3 names). With the old `review_record.py`, it and `test_a_hash_or_question_mark_is_part_of_a_name` fail (5 cases).
- Unsafe keys refused (verified): `test_a_hash_or_question_mark_does_not_carry_an_unsafe_key_through` and `test_a_key_with_a_hash_or_question_mark_still_has_three_parts`, beside the older unsafe-path tests.
- Gate and tests (verified): `pytest -n auto` with 8 workers: 9697 passed, 2 skipped, four runs in a row on the final code. `ruff check .` passes. `procoder check` on the whole change: 0 blocking in five runs in a row.
- One earlier `procoder check` run reported `python tests: FAILED` with a test failure it did not name, and my command committed past it. It did not come back in the runs above or in a full run with 16 workers. Which test failed is unknown (unverified: a flaky test).

### Walkers (#521, read only, nothing run)

- `mine_glossary.py`: **enters**. Line 501 prunes only the names in `data/extras.txt`, none of which is hidden, so `.recycle` or `#recycle` inside a show folder is walked and its videos are mined.
- `glossary_acquire.py`: **enters**. Line 233 walks with no pruning at all (`_dns` is unused), so subtitle and conf text in a hidden folder is read.
- `mux.py`: **enters**. Line 1866 (videos, when run with no paths) and lines 244 and 301 (backup pruning) do not prune. The backup walks act only on the program's own hidden backup files.
- `repair.py`: **enters**. Line 2474 walks with no pruning (when run with no paths).
- In the normal merge pass, `mux.py` and `repair.py` get explicit paths, but those come from `merge_pass.sh` lines 294 and 298, which `find` sidecars with no pruning. So a recycled episode that kept its sidecar would still be processed.

- What a walk starts from matters for a recycle folder at the top of the library (the #276 case): `mux.py` and `repair.py` walk from the library roots, so they enter it. `mine_glossary.py` and `glossary_acquire.py` are given one show folder, so they enter hidden folders inside that show, and a top-level one only if it is passed as the show.

### Escalations

- **Whether the walkers should skip hidden and recycle folders** is a follow-up for #521. A dot-name rule would miss `#recycle`, which is not hidden to the system, so the names would need listing too.

## Review

f72937a critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-hash-show-record/critic-f72937a.json
criteria 4/4 met
prior findings: env-suite confirmed, gate-note confirmed

1. [N1] `review_record.py:376` — info: Targeted pytest (386 passed) and `ruff check` ran green here; did not re-run the full ~9,697-test suite or `procoder check` in this sandbox. `reviewer-f72937a.json`'s `/tmp/review-run.yfOCGl` log is not present here.
