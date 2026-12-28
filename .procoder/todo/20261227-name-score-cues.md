# fix(tools): duplicated and offset caption cues must not count as missed names (#229)

Status: open
Created: 2026-12-27
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer)
Reason: a hand check of the rescored run found the figure still understated by scoring faults.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namecue (worktree, branch `fix/name-score-cues`, stacked on `fix/name-score-captions`)

## Description

Read the repo AGENTS.md first. The hand check is in `/home/xena/work/dubtitlerr/.team/notes/name-run-2/` (`handcheck.md`, `sample-classification.json`, `detail.jsonl`). Those files hold or point at real dialogue: keep every line out of the repo, tests and this file; use invented lines.

Fix:
1. A reference track with identical cues at the same times (one episode has 291 exact duplicates) counts each spoken name twice.
2. A reference track can sit a fixed time away from the video (one is about 11 s off). A source may state that offset; the report says which offset each source used. Do not guess it silently: if the script can detect that a track does not line up, it says so.
3. The sampled faults from spacing, plural and possessive forms of a listed name (not nicknames: those belong in the name list's aliases).

Scoring changes must not alter any model request: a rerun over saved replies calls nothing. Raise the scoring version. Before finishing, run `procoder format` on this task file via a temp file and confirm `procoder check` shows 0 unformatted. If `git commit` is refused by the gate time limit, leave the changes staged and say so.

## Acceptance criteria

- [ ] Identical duplicate cues count once, a stated offset is applied and reported, and the listed form variants match, each with a test written first.
- [ ] A rerun over the saved replies makes no model call; Result states the new pooled and per-episode figures and the offset used.

## Evidence
