# feat: send a line to repair when a glossary name is in its reference but not in the line

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: repair.py, tools/name_accuracy.py, tests/test_repair_reference_name.py, tests/test_name_accuracy.py, tests/test_merge_pass_runtime_env.py, docs/AGENT-GUIDE.md, docs/wiki/Reference.md, docs/wiki/Why-It-Works-This-Way.md, changelog.d/repair-reference-name.md
Review: full
Route: none

## Description

GitHub issue #459. Checkout /home/xena/work/dubtitlerr/DubTitlerr-refrule, branch feat/reference-name-rule. Add a second way to become a repair target: a glossary name is in the line's overlapping reference cues, is not in the line, and a token of the line is similar to a token of the name (difflib ratio >= 0.5). Build the variant that was measured. Production uses the reference as it is; the name measurement tool passes cues shifted by the stated reference offset. The tool must fail loudly when the word list is missing. No transcript text or library names in the repo.

## Acceptance criteria

- [x] A line with high confidence whose reference has a glossary name, spelled similarly in the line, is sent to repair; a test fails without the change.
- [x] Not selected: ratio under 0.5, name already or partly present, name made only of ordinary words, name only in a caption label, high no_speech_prob, bad source window, word list missing (logged).
- [x] The name measurement tool selects with the production function, applies the reference offset to it, and stops when the word list is missing unless told otherwise.
- [x] A replay of the five measured sources selects the same extra lines as the measurement, with no new model call.
- [x] Docs and a changelog fragment describe the rule.

## Evidence

<!-- close-gate:begin sha256=ebfc81cd7557c0444844d36fe2425c16c57c0c57747a8e2feaeb378f23d6684d -->

Head: 6149342efcf74f90a92fdc6cfaf4c641a221465c
Criteria sha256: 3cc507ca46dd9eb5762ece0221e26ca25c4b5568cc05e11a8ebf478be97f61b2

- reviewer: dubtitlerr-reviewer; review_sha 6149342efcf74f90a92fdc6cfaf4c641a221465c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-reference-rule/reviewer-6149342.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 6149342efcf74f90a92fdc6cfaf4c641a221465c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-reference-rule/critic-6149342.json; findings: 0 blocker, 0 should-fix, 3 nit, 4 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698312634/job/163091322726 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698312634/job/163091322456 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698312634/job/163091322798 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163091553325                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311556 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311667 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311270 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311509 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311631 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52698310592/job/163091311837 |

<!-- close-gate:end -->

## Result

The measured 0.5 rule is built into repair target selection, and replaying the five measured sources selects the same 33 extra lines. The branch is **stacked on `fix/repair-name-limits` (`d1dd20ef`)**, which has to merge first. Nothing is pushed.

### What changed

- `repair.py`: `reference_name_entries` and `is_reference_target`; an episode's targets are `is_target` or `is_reference_target`, and the reference is now read whenever the glossary has an eligible name, even if no line is a target otherwise. `is_target` is unchanged.
- `tools/name_accuracy.py`: selects with the same function, gives it the reference shifted by the stated offset, and stops when the word list is missing (`--allow-missing-wordlist` runs anyway and marks the report).
- `tests/test_repair_reference_name.py` (new), `tests/test_name_accuracy.py`: invented data.
- `tests/test_merge_pass_runtime_env.py`: the stand-in app directory now holds `tools/`, as the image does, because `repair.py` imports from it.
- `docs/AGENT-GUIDE.md`, `docs/wiki/Reference.md`, `docs/wiki/Why-It-Works-This-Way.md`, `changelog.d/repair-reference-name.md`.

### Commits

- `bb63aed8`: this task, on `origin/main`.
- `cb439960`: merge of `d1dd20ef`. One conflict in `repair.py`, two hunks: both sets of functions kept, and the `seen = ...` line of the other branch kept after the earlier reference read. `git show cb439960` shows the resolution.
- `f211ccab` and after: this Result, and one test renamed its invented ordinary-word name.
- **Review range:** `git show bb63aed8`, then `git show cb439960`, then the later commits. A diff against `origin/main` mixes in the other branch's `card_fit.py` and `review_apply.py` changes. If `fix/repair-name-limits` changes in review, this branch needs that merge again.

### Evidence

- Selection, test fails without the change: 14 new tests failed before the implementation (missing functions and flag) and pass after.
- Not selected cases: `tests/test_repair_reference_name.py` covers each one in the criterion, and `process` with and without a glossary name.
- Tool: three tests in `tests/test_name_accuracy.py` cover the offset, the stop, and the marked report.
- Replay on `bb63aed8`'s code, measurement word list, saved replies, model calls stubbed: extra lines per source 0/17/4/7/5, the same lines as measured; target flags and finished text identical on all 1779 cards; 126 names right, 69 wrong; no model call attempted.
- Replay after the stack: the same selected lines. 106 prompts miss the saved replies, so that run's name scores mean nothing. With the other branch's name reordering (`_by_relevance`) patched out: no model call attempted, the same lines, and one card of 1779 differs (a name fix on a dense card that is now accepted, #452; 127 right, 68 wrong).
- Selection time: 0.32 s for 400 cards against the largest repo glossary (97 names).
- `pytest` on the stacked branch: 8641 passed, 1 skipped.
- `procoder check --paths-from <files changed since origin/main>`: **exit 1**, with 0 blocking findings and 1 unformatted file, the other branch's task file `.procoder/todo/20261229-repair-name-limits.md`, left as is.
- No git pre-commit hook is installed (the hooks directory holds only samples, `core.hooksPath` is unset), so the commits were not gated by one; the runs above are the gate evidence.
- Docs and fragment: listed above.

### Escalations

- Not measured: names right with both this rule and `fix/repair-name-limits`. It needs new model calls for the reordered prompts.
- With a word list at `WORDLIST_PATH`, about 30 tests fail on plain `origin/main` too (glossary arcs, resumable acquire and others); none fails only on this branch. This host has no system list, so local runs and the hook do not see them.
- Production has no reference offset: the measured 11 s offset was on a separate subtitle file, which production does not read. A video whose own track is that far out would be missed by this rule, as it already gets the wrong reference today.
- `merge_pass.sh` runs `repair.py` from the media root, so `mine_glossary.COMMON` loads its built-in fallback set there. It holds the same 209 words as `data/common_proper_noun_deny.txt` today.
- If ffprobe cannot read a video, an episode with no ordinary targets now records repair `crashed` and is held, where it used to end `clean`: it now reads the reference. Episodes with targets already behaved this way (`repair.main` does not catch `SubtitleProbeError`).
- The rule has no setting; it is on for every show. It adds about 6 repair calls per 22 minutes.
- `tools/bakeoff.py` still picks targets with `is_target` alone, so its sample leaves out the new lines.
- Open PR #458 (v0.5.5 docs) also edits `docs/AGENT-GUIDE.md` and `docs/wiki/Reference.md`; expect a docs conflict with whichever merges second.

### Merge of `origin/main` after #460 (commit `471390ca`)

`origin/main` (`376764c4`: #460 repair name limits, v0.5.5 docs) is merged into the branch. Git resolved every file without a conflict. Both behaviours are kept: against `origin/main`, the only code changes are this task's. Nothing is pushed.

- Repair, name accuracy and merge-pass runtime tests: 999 passed, 1 skipped. Full `pytest -n auto`, with `.venv/bin` on `PATH`: 8660 passed, 2 skipped.
- One earlier targeted run failed once, on `test_default_backends_keep_outage_like_statuses_unreachable[408-ollama]` (a leftover reject status 413). It passed in the four later runs that included it, and with the other status tests in one process (`-n 0`).
- `procoder check --paths-from <files that differ from origin/main>`: exit 0, 0 blocking.
- The close-gate block above is for `6149342e` and does not cover this merge commit.
- Superseded above: `fix/repair-name-limits` no longer has to merge first, and #458 is no longer open.
- Escalation: `tests/test_repair.py` (outside `Owns:`) looks order-dependent. `repair._last_reject` left set by an earlier test in the same worker would explain the 413 (**unverified**).
