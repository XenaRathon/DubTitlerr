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

Implemented the state-store migration CLI in `state_store.py` (commits `a4d3b79` tests, `3c3582a` implementation, `1caf85d` docs/changelog, `7b71886` literal busy_timeout fix), still off by default and not imported by the pipeline.

- `census ROOT [--json]` inventories the twelve sidecar kinds and parked `.stale` sidecars without creating or touching `STATE_DB`.
- `import ROOT [--apply] [--json]` is dry-run by default; with `--apply` it imports each episode's dependencies first and `.dubtitles.done` last, commits each row before unlinking its verified legacy file, resumes an interrupted import from committed rows, and stops with a conflict error instead of overwriting a newer or different file. Deliverables, mux backups, recovery markers and foreign `.bak`/`.tmp` files are never touched.
- `export ROOT [--apply] [--kind K] [--json]` is dry-run by default and restores rows byte for byte with their recorded mtime and mode; `--kind` limits the export to one kind.
- `prune ROOT [--apply] [--json]` is dry-run by default and drops episodes whose video is gone.
- Critic safety nits fixed: dangling `STATE_DB` symlinks resolving onto network/FUSE are refused, SQLite page corruption is surfaced with `STATE_DB` at connect time without enabling WAL, and `resolve_path` refuses symlinks escaping the library root while allowing internal symlinks.
- `docs/wiki/Reference.md` state-store section and `changelog.d/state-store-migrate.md` updated.

### Evidence

- `tests/test_state_store_migrate.py` (new, committed first at `a4d3b79`): round trip byte/mtime/mode, safety files untouched, no re-transcription after export (`common.stamp_valid` + `generate.partition_todo`), dry-run no-write for census/import/export/prune, `--kind words` export, idempotency and conflict, interrupted import resume with `.done` imported last, prune candidates/apply, dangling symlink, page corruption, missing-table WAL refusal, symlink containment. Initially failed on the missing `census`/`import`/`export`/`prune` commands.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_state_store.py tests/test_state_store_migrate.py`: 56 passed.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q`: exit 0 (`/tmp/state-migrate-full2.log`; only the pre-existing `tests/test_repair_transport_retry.py:267` thread `IndexError` warning).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.
- `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`: exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 20 hygiene finding(s) (0 blocking)` (`/tmp/state-migrate-gate-final.txt`).

## Review
