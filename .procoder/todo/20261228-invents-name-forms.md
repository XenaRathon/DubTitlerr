# fix(repair): possessive and hyphenated forms of a known name are not new names (#228)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: the `invents_name` guard rejects good repairs that add a possessive or hyphenated form of a name the glossary already has.
Owns: repair.py, tests/, changelog.d/, /home/xena/work/dubtitlerr/.team/notes/name-run-5/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-possessive (worktree, branch `fix/invents-name-forms`, from origin/main)

## Description

Read the repo AGENTS.md first. The analysis is `/home/xena/work/dubtitlerr/.team/notes/name-miss-causes.md` (guard breakdown). Fix only the possessive and hyphenated forms in the `invents_name` guard. A truly unknown name must still be rejected, including inside a possessive or a hyphenated word (a hyphenated token with one unknown part is unknown). Do not touch `fits_card`, `length_ratio`, `ref_borrow` or any other guard. Tests first, with invented names.

Then rescore the saved replies with the current scorer and `.team/notes/name-lists/sources.json`, with no model call and no key set, into `.team/notes/name-run-5/`, and give the figures beside run-4 (same host conditions, so they compare). Those files hold real dialogue: quote no line. One episode's mkv is on a slow share: if it times out, say how its rows were obtained.

Say whether the change alters output for already processed episodes. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Possessive and hyphenated forms of a known name are accepted; an unknown name in either form is still rejected, with tests.
- [ ] No other guard changes.
- [ ] `name-run-5/` holds a rescore with no model calls, with pooled and per-episode figures against run-4.
- [ ] `procoder check` and the Python suite pass.

## Evidence
