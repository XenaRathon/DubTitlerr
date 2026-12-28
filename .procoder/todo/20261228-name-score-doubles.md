# fix(tools): two caption tracks and singular/plural entries must count a name once (#229)

Status: open
Created: 2026-12-28
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer)
Reason: the accuracy baseline is frozen before glossary fixes are measured against it; these two faults distort it.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, /home/xena/work/dubtitlerr/.team/notes/name-run-4/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namedbl (worktree, branch `fix/name-score-doubles`, from origin/main)

## Description

Read the repo AGENTS.md first. The findings are under Escalations in `/home/xena/work/dubtitlerr/DubTitlerr/.procoder/todo/20261228-name-run-recheck.md` and in `.team/notes/name-run-3/handcheck.md`. Those files point at real dialogue: keep every line out of the repo, tests and this file.

1. A video with two English dialogue tracks gets both merged as reference, so a name counts twice (case variants survive the exact-duplicate dedupe). Count each spoken name once; say in the report which track or tracks were used.
2. When singular and plural forms are separate name-list entries, one occurrence matches both. Count it once.

Scoring changes must not alter any model request. Raise the scoring version. Then rescore the saved replies (`name-run-3/replies.jsonl`, `name-lists/sources.json`) into `name-run-4/` with no model call and no key set; this is the frozen baseline. One episode's mkv is on a slow share and may time out: if so, say how its rows were obtained. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each of the two faults has a test written first and is fixed.
- [ ] `name-run-4/` holds a report with no model calls, with pooled and per-episode figures stated in Result.

## Evidence
