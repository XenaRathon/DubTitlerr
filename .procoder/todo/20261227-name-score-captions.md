# fix(tools): caption labels and neighbouring lines must not count as missed names (#229)

Status: open
Created: 2026-12-27
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer)
Reason: the first real run of tools/name_accuracy.py scores caption artefacts as missed names, so its figure cannot set a target.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namefix (worktree, branch `fix/name-score-captions`, from origin/main)

## Description

Read the repo AGENTS.md first. The first run's output is in `/home/xena/work/dubtitlerr/.team/notes/name-run-1/` (`detail.jsonl`, one row per card). It holds real dialogue: read it, and keep every line of it out of the repo, tests and this file. Use invented lines in tests.

Two causes of false misses:
1. Caption reference tracks carry speaker labels and sound cues (`[NAME]`, `[NAME laughing]`, `(sighs)`, `NAME:` at the start of a line). They are not spoken and must not count. About a third of the first run's misses are names that appear only inside brackets.
2. A card is scored against every reference line that overlaps it in time, so a name from the previous or next line counts against it. Count each spoken name in the reference once, against the cards that could hold it taken together; it is right if any of them has it. "Added but not spoken" needs the same care: a name the card has and a neighbouring reference line has is not invented.

Also make the reference-spelling mismatch check quiet enough to read: it currently pairs ordinary words with unrelated names (`Damn` with a short name, `HOME` with another), flagging every source.

Scoring changes must not alter any model request, so a rerun with the same saved replies calls nothing. Reports from before and after are not comparable; the report says which scoring version made it, and `compare` refuses two different versions.

Before finishing, run `procoder format` on this task file via a temp file, then confirm `procoder check` shows 0 unformatted. If `git commit` is refused by the gate time limit, leave the changes staged and say so.

## Acceptance criteria

- [ ] Speaker labels and sound cues never count as spoken names, with tests written first.
- [ ] A name spoken once counts once, not against each overlapping card; a neighbouring line's name is neither a miss nor an invention.
- [ ] A rerun over saved replies makes no model call, the report carries a scoring version, and `compare` refuses mixed versions.
- [ ] Result gives the before and after figures recomputed from the first run's `detail.jsonl` where possible, without quoting any line.

## Evidence
