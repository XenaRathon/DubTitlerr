# feat(tools): score repair and decision models against review verdicts, counts only (#238)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/verdict_bakeoff.py, its tests, docs/, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-238, branch fix/verdict-scoring, from main. Issue #238 (text and acceptance points in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Triage says: tools/verdict_bakeoff.py:71-90 has verdict-kind buckets only with no change-kind summary, :157-167 writes subtitle text into rows and JSON although the issue wants counts only, and only the llamacpp prompt path exists. Verify each against the issue text and close what is missing. A developer tool: no user-visible feature. No real or paid model calls (stub them), no library data in the repo, no push.

## Acceptance criteria

- [x] Every acceptance point of #238 is met, or named as not met with the reason.
- [x] No output file or console line carries subtitle text.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=105f8579dd51b4a0747a04d8c98ca8f30e1d66b39efe9a5e43ff4890238f19d8 -->

Head: 684e7908593fe373682983531f5420b0ad372d26
Criteria sha256: 3acdd4147a3b9ccbc5009909ef443fc15d7d444ae1ca05bdfda6644c6689022f

- reviewer: dubtitlerr-reviewer; review_sha 101a1596b6a58a67e35db719561939f7024f421d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-verdict-scoring/reviewer-101a159.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028457069/job/164198687721 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028457069/job/164198687440 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028457069/job/164198687746 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164198971545                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461151/job/164198694290 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694018 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694518 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694310 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694307 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694253 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53028461059/job/164198694305 |

<!-- close-gate:end -->

## Result

Done. All three triage points were true and are closed in `tools/verdict_bakeoff.py`. No real model was called and nothing was pushed.

### #238 acceptance points

- **Accepted, rejected or corrected by kind of change:** met. Kinds are case only, punctuation only, name (needs `--glossary`) and wording; forced and removed lines are counted too.
- **How often a turned-down repair was wanted:** met with `--queue SHOW_FOLDER`. The store records a forced verdict but not whether a rejected or corrected repair had been refused, so without the review queue files only the forced count is shown, and it says so.
- **Another repair or decision model, or prompt, on the same lines:** met. `--models`, `--prompt-variant`, `--prompt-file`, `--decision-models`.
- **Counts only:** met. The JSON no longer holds rows and the console no longer prints model replies.

### What changed

- `tools/verdict_bakeoff.py`: the above. It now also sends models the original line where the store kept it, not the lowercased key, and includes one-card rulings. `--model` and `--llamacpp-chat URL` became `--models` and `--llamacpp-chat NAME=URL`, as in `tools/bakeoff.py`. An unreadable store, or one with no verdict, exits with an error.
- `tests/test_verdict_bakeoff.py`: new tests. `docs/AGENT-GUIDE.md`: one row. No changelog fragment (developer tool).

### Evidence

- Points 1 and 2 of #238: `test_report_without_a_model_counts_each_verdict_by_kind`, `test_queue_files_say_how_often_a_refused_repair_was_wanted`, `test_models_and_prompts_are_compared_on_the_same_lines_with_counts_only`, `test_a_decision_model_is_asked_yes_or_no_on_folded_text`.
- No subtitle text: tests mark subtitle strings, model replies and error messages, and every test that runs `main` with a readable or damaged store checks stdout, stderr and the JSON. A scratch copy that prints one line in the report and puts it in the queue JSON fails those tests.
- Real writers: `test_rows_and_verdicts_as_the_pipeline_writes_them_still_match_once_resolved` builds the store with `decisions.record` and the queue with `unresolved.record`, resolves the rows, and the counts still match. Resolved rows stay in the file: the three `_rewrite` callers (`unresolved.py:532`, `547`, `572`) only change flags.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -n auto`: 9594 passed, 2 skipped. `ruff check .` passes; `procoder check --paths-from` on the changed files: 0 unformatted, 0 blocking.
- TDD: with the old tool, checked in a scratch copy, the 15 first new test cases fail and the 10 old ones pass. The real-writers test and the added leak checks came after the code.

### Limits

- The store keeps no neighbouring lines or fansub reference, so prompts carry less context than production and scores are not production scores.
- A repair that differs only by case is skipped in model runs.
- Decision models get case-folded text, so they do not judge capitalisation. Their question wording is new and untried on a real model.
- An entry with no saved original goes to models lowercased; the run prints how many.
- Queue rows are matched by text pair across the whole folder given. A pair both refused and applied counts as refused.
- With `OUTPUT_ROOT` set the queue files are under that folder, so `--queue` must point there.
- The wanted rate covers refused repairs that have a verdict, not those still pending.
- "Name" counts any changed word that appears in a glossary name, so ordinary words inside multi-word names inflate it.
- Failed model calls are only counted; the cause, such as an unset key variable, is not printed.
- Not run on a real decision store.

## Review

101a159 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-verdict-scoring/reviewer-101a159.json
criteria 3/3 met
