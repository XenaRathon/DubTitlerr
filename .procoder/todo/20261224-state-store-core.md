# feat(state): core SQLite state store and CLI skeleton (not wired in)

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #255 part 1 (sprint 017)
Assigned: coder3 (code-coder3)
Reason: data store that will hold every episode's state.
Owns: state_store.py, tests/test_state_store*.py, docs/wiki (one short section), changelog.d/, Dockerfiles only if the new module needs a COPY line, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-state, branch `feat/state-store-core`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `/home/xena/work/code/.team/research/state-store-design.md` (story 1 and the schema). Stdlib sqlite3, no new dependency. Nothing in the pipeline imports it yet: no behaviour change. Keys are library-root-relative (NFC, no absolute paths or `..`). WAL on local disk only; refuse network or FUSE filesystems with a clear error naming STATE_DB. Credit SaxxyToo/DubTitlerr (GPL-3.0) in the module docstring and changelog fragment.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave `## Evidence` empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/state-core.done`.

## Acceptance criteria

- [ ] Schema has a version; paths that escape the library are rejected.
- [ ] Park and unpark are single transactions; two processes can write at once without losing data.
- [ ] A corrupt database or a network filesystem fails closed with a clear error.
- [ ] Nothing in the pipeline behaves differently.

## Evidence

## Result
