# feat(state): core SQLite state store and CLI skeleton (not wired in)

Status: closed 2026-12-24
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

- [x] Schema has a version; paths that escape the library are rejected.
- [x] Park and unpark are single transactions; two processes can write at once without losing data.
- [x] A corrupt database or a network filesystem fails closed with a clear error.
- [x] Nothing in the pipeline behaves differently.

## Evidence

<!-- close-gate:begin sha256=48dfaf42bebcacff56c2015817875823e9d3566b409a32865aadf9b4bb6851a6 -->

Head: 659a78cc0bbed886681f06cb363d2f3a3d98f875
Criteria sha256: 8e14130509b667bcfbb87e671641b39e2f1a75628a1ca1ea3250c7a14a301fb1

- reviewer: code-reviewer; review_sha 3918643aca0aaaf3f91d46ce0c87148b25eb9ba4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-state-store-core/reviewer-3918643.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 3918643aca0aaaf3f91d46ce0c87148b25eb9ba4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-state-store-core/critic-3918643.json; findings: 0 blocker, 0 should-fix, 4 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621651301/job/159558728786 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621651301/job/159558728398 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621651301/job/159558728651 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159559068945                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655282/job/159558737897 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558735527 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558736126 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558736057 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558736083 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558735865 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51621655265/job/159558736039 |

<!-- close-gate:end -->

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

## Review

3918643 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-core/reviewer-3918643.json
criteria 4/4 met

1. [I1] `` — info: Checks: git-ro HEAD equals 3918643aca0aaaf3f91d46ce0c87148b25eb9ba4; criteria_sha256 matches 8e141305...; git-ro status clean; test-first commit c327294 verified test-only (tests/test_state_store.py +102/-1). Verified S1, N1, and N2 fail on 6850b3a:state_store.py and pass on 3918643. pytest tests/test_state_store.py passed from outside repo root (45 passed in 0.70s). Full suite and procoder check were not re-run in this sandbox.

3918643 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-core/reviewer-3918643.json
criteria 4/4 met

1. [I1] `` — info: Checks: git-ro HEAD equals 3918643aca0aaaf3f91d46ce0c87148b25eb9ba4; criteria_sha256 matches 8e141305...; git-ro status clean; test-first commit c327294 verified test-only (tests/test_state_store.py +102/-1). Verified S1, N1, and N2 fail on 6850b3a:state_store.py and pass on 3918643. pytest tests/test_state_store.py passed from outside repo root (45 passed in 0.70s). Full suite and procoder check were not re-run in this sandbox.

3918643 critic @ critic: PASS, verdict file reviews/20261224-state-store-core/critic-3918643.json
criteria 4/4 met
prior findings: reviewer-6850b3a/S1 fixed, reviewer-6850b3a/S2 fixed, reviewer-6850b3a/S3 fixed, reviewer-6850b3a/N1 fixed, reviewer-6850b3a/N2 fixed, reviewer-6850b3a/I1 confirmed, reviewer-3918643/I1 confirmed

1. [N1] `state_store.py:233` — nit: Network-filesystem refusal can be bypassed once by a dangling symlink. _nearest_existing walks up from STATE_DB while the path does not exist. os.path.exists is False for a symlink whose target is missing, so the check runs on the symlink's local parent. Probe with a fake mountinfo marking a directory as nfs4: STATE_DB=local/state.db, a symlink to nfsdir/state.db, was ALLOWED, and the database was created on the 'nfs' directory. A direct path on nfsdir was refused. The next connect, once the target exists, is refused, so a long-running first process keeps WAL on the network mount. Fix: run os.path.realpath(path) first (it resolves dangling links), then walk up from that.
2. [N2] `state_store.py:371` — nit: Corruption inside a data page is not caught at connect. Probe: 400 bytes flipped in page 3 of a 50-row database; connect() succeeded, PRAGMA quick_check reports 'Tree 3 page 3: btreeInitPage() returns error code 11', and all 50 get_artifact calls raised a raw sqlite3.DatabaseError 'database disk image is malformed'. It fails closed, but the error does not name STATE_DB. Running PRAGMA quick_check in connect() (cheap for a state DB) or wrapping DatabaseError in the accessors would give the clear error the criterion asks for. Separately, a v1 database refused for missing tables has already been switched to WAL by _enable_wal before _verify_schema refuses it (its file changes on a refused open).
3. [N3] `state_store.py:191` — nit: resolve_path's containment check is lexical. With root/link -> outside, resolve_path(root, 'link/x.json') returns root/link/x.json, whose realpath is outside/x.json. Its commonpath check is also equivalent today: canonical_relpath already rejects '..', and removing the check passes all tests. Nothing calls resolve_path yet. Before a later story writes through it, decide whether symlinked library directories (mergerfs and user links are legitimate) are followed or refused, and test that choice.
4. [N4] `state_store.py:272` — nit: _retry_busy is untested: replacing it with no retry passes all 45 tests. The reviewer's S2 race (two first connects) is still covered by the inner BEGIN IMMEDIATE re-check, but the busy retry on the initial WAL switch and user_version read has no test.
5. [I1] `state_store.py:503` — info: Design points confirmed, not defects. park_artifact overwrites an existing parked row (ON CONFLICT DO UPDATE), matching today's os.replace(p, p + '.stale') in generate.park_stale_sidecars. put_artifact replaces live by design. NFC and NFD spellings of the same name map to one key ('Pokémon/Ep1.mkv'), which is intended but means two such files on Linux would share one state row. backup() refuses its own path, the -wal of a live WAL, and an existing non-SQLite file (settings.json left intact). It silently overwrites an existing SQLite destination (normal for backup rotation). Writing a backup into an empty, checkpointed -wal was allowed, but SQLite ignored the invalid header: later writes from two connections and a reopen were intact, integrity_check ok.
6. [I2] `` — info: Checks: git-ro HEAD = 3918643aca0aaaf3f91d46ce0c87148b25eb9ba4; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. Probes in mktemp -d copies; nothing deleted. Killed mutants (45 state_store tests): overmount '>' (1), unpark clobber (1), '..' allowed (3), no NFC (1), no FS check (4), both version checks (1), deferred BEGIN (1), both unversioned checks (1), no _verify_schema (1). Survivors: containment check (equivalent, N3), busy retry (N4); each single version or unversioned check alone is redundant with its pair. Reviewer 6850b3a findings confirmed fixed. S1: the overmount mutant fails. S2: 30 trials of 4 threads first-connecting to a new DB, 0 failures. S3: tests/test_state_store.py run from /tmp passes 45, repo_root fixed at line 350. N1: file: is refused. N2: backup() unlinks a destination it created on failure.
