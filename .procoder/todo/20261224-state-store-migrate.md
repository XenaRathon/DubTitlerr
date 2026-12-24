# feat(state): census, import, export and prune with byte-exact rollback

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #255 part 2 (sprint 017)
Assigned: coder2 (code-coder2)
Reason: moves every episode's state; must be reversible.
Owns: state_store.py (or a new CLI module), tests/, docs/wiki (one section), changelog.d/, Dockerfiles only if needed, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-state2, branch `feat/state-store-migrate`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, `/home/xena/work/code/.team/research/state-store-design.md` (Migration and story 2) and the critic nits comment on #255 (fix those that matter before anything writes through the store: dangling-symlink filesystem check, corruption surfacing, lexical containment). Off by default: the pipeline still reads and writes files. All destructive commands are dry-run unless told to apply. User decision: proven on a copy of a real library before any switch-over.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/state-migrate.done`.

## Acceptance criteria

- [ ] Import then export reproduces every file byte for byte, with modification times.
- [ ] An interrupted import resumes; deliverables, backups and recovery markers are never touched.
- [ ] After import and export, no episode is re-transcribed.

## Evidence

## Result
