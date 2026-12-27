# feat(tools): measure names right in the finished subtitle, rerunnably (#229)

Status: open
Created: 2026-12-27
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer)
Reason: user 2026-12-27: start the #229 measurement now, on LongCat; its figure sets the 0.6.0 glossary target.
Owns: tools/repair_name_score.py, tools/bakeoff.py, a new tools/name_accuracy.py if a separate script is cleaner, their tests, docs/AGENT-GUIDE.md (its tools lines), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namescore (worktree, branch `feat/name-accuracy-measure`, from origin/main 2938738d)

## Description

Read the repo AGENTS.md first. Issue #229 asks: "Measure the finished-subtitle name accuracy of the current pipeline on the test set, so later glossary fixes are compared against it. Names right, wrong names and names added by repair that were not spoken are reported per source and pooled. The measurement is a script that can be rerun after each fix."

`tools/repair_name_score.py` and `tools/bakeoff.py --name-score` already score repair targets by glossary names against a reference subtitle track; build on them. Two differences matter here: the figure is for the finished subtitle, so it counts every card of the episode, not only repair targets; and it scores the text that would ship (production's accept gate and glossary corrections applied), not the model's raw output.

One command takes a list of sources (an episode's `conf.json`, its glossary, the video or file holding the reference track) and the repair model settings, and writes a report that can be compared with an earlier one. The first run uses LongCat (`LongCat-2.6-Flash-Preview`, OpenAI-compatible, key from an environment variable named on the command line, never printed or written). Keep finished model replies as each source completes, so a rerun after a failure or a scoring change does not call the model again. Report wall time, tokens and estimated cost per 22-minute episode. You have no media and no key: tests use invented data and no network. The lead has the real run done on the server.

Gate before Result: `procoder check` 0 BLOCKING and `python -m pytest -q` with `.venv/bin` first on PATH. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [ ] Names right, wrong names and names added that were not spoken are reported per source and pooled, for the finished text of every card, with tests written first.
- [ ] One command reruns the measurement and reuses saved model replies; two reports can be compared.
- [ ] Each report states wall time, tokens and estimated cost per 22-minute episode, and no key appears in output or files.
- [ ] Result gives the exact command for the run on the server and what each input must be.
