# feat(share): the per-episode checked-lines record (#326)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order; the format has to exist before the download and publishing pull requests (#271, #294) merge.
Owns: review_record.py (new), its tests, Dockerfile (only if modules are listed there), docs/ (one new page for the format), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-record (worktree, branch `feat/review-record`, from origin/main)

## Description

Read the repo AGENTS.md first. The design is `/home/xena/work/dubtitlerr/.team/research/checked-lines-format.md`; its "Lead corrections" section overrides the rest. Build only the record itself, as a pure module with no caller yet: the schema and strict validation; line ids (random, derived for split parts, deterministic bootstrap for a legacy file); reconciliation when subtitle cards change; declaring reviewed (marks every line checked in the same write); pending proposals on checked lines and their confirmation by a second, different install; the per-episode peer token; and the derived manifest status, including the rule that a change never silently loses checks. Spoken lines only. Do not wire it into export, download or the review page: that is #271, #294 and #270.

Public repo: use invented show names and dialogue in docs and tests, not the examples in the design. Tests first.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A record round-trips through validation; malformed, oversized, unknown-field and unsafe-path input is refused, with tests.
- [ ] Line ids survive split, word move and reconciliation as the design says, and two installs derive the same ids for the same split and the same legacy file.
- [ ] A change touching a checked line stays pending until a second distinct peer submits the identical change; the same peer twice does not confirm, and a stale base never applies.
- [ ] Declaring marks all lines checked; any later card change drops the declaration; status is derived only from the record.
- [ ] `procoder check` and the Python suite pass.

## Evidence
