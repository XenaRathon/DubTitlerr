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

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/state-core.done`.

## Acceptance criteria

- [ ] Schema has a version; paths that escape the library are rejected.
- [ ] Park and unpark are single transactions; two processes can write at once without losing data.
- [ ] A corrupt database or a network filesystem fails closed with a clear error.
- [ ] Nothing in the pipeline behaves differently.

## Evidence

## Result

1. **What changed (review fix round).** All three should-fix findings and both nits from reviewer `6850b3a` are addressed; the core store is still not imported by the pipeline.
   - `state_store.py`: later `/proc/self/mountinfo` entries at the same mount point now shadow earlier ones (`>=`), so an overmounted network/FUSE path is refused; `connect()` now re-checks `user_version` under `BEGIN IMMEDIATE` and retries transient busy/locked errors on the initial WAL switch, making simultaneous first connects safe; the `file:` exemption is gone (only `:memory:` is exempt and memory databases skip the WAL requirement), and `file:` URIs are refused explicitly with `STATE_DB` named; `backup()` unlinks a destination it created when the copy or `integrity_check` fails, leaving a pre-existing destination in place.
   - `tests/test_state_store.py`: 45 tests now, including an overmount shadow test, a 5-trial 4-thread simultaneous first-connect test, a file-URI local-FS test and explicit refusal, and failed-backup cleanup tests; the two-process test now uses one `dirname` so the child finds `state_store.py` and runs with its cwd in tmp, passing from any directory.
   - `docs/wiki/Reference.md`, `changelog.d/state-store-core.md`: unchanged in this round (still carry the one short State store section and SaxxyToo/DubTitlerr GPL-3.0 credit). Dockerfiles remain untouched because no entrypoint imports the module.
   - Commits: `c327294` (failing tests first), `6549e89` (fixes), `0e62c25` (merge `origin/main` PR #257 to keep the gate diff scoped to this task). Branch not pushed.

2. **Evidence.**
   - Failing tests first: after `c327294`, `pytest tests/test_state_store.py -q -o addopts="" --disable-warnings` -> `5 failed, 40 passed`; the old two-process test run from outside the repo root failed with `ModuleNotFoundError: No module named 'state_store'`.
   - Fixed module tests: `pytest tests/test_state_store.py -q -o addopts="" --disable-warnings` -> `45 passed in 0.56s`; run from the parent directory (`cd .. && ... pytest code/DubTitlerr-state/tests/test_state_store.py ...`) -> `45 passed in 0.60s`.
   - Concurrency stress: 20 trials of 4 threads calling `connect()` on a fresh database -> `errors 0 []`.
   - Full suite on final HEAD: `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6797 passed, 1 skipped, 3 warnings in 354.06s (0:05:54)` (exit 0).
   - Gate over this task's files: `git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 41 hygiene finding(s) (0 blocking)`; files are `state_store.py`, `tests/test_state_store.py`, `docs/wiki/Reference.md`, `changelog.d/state-store-core.md`, and this task file.

3. **Escalations.**
   - `STATE_DB` is still read through `STATE_DB_ENV` and not added to `settings_registry.REGISTRY`, because `settings_registry.py` is outside this task's `Owns:`; registering it remains a lead/story-8 follow-up.
   - Non-blocking advisory gate findings on this code: missing test docstrings and `connect`/`backup` complexity C901 (>10). No blocking findings.
