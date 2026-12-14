# fix: park and re-key out_for-written sidecars at their real paths under OUTPUT_ROOT (#48 follow-ups)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder2)
Reason: follow-ups the critic found on #48 (PR #95, critic I1/I2); same seat that fixed #48.
Owns: generate.py (park_stale_sidecars only), tools/reclaim_orphans.py (the sidecar re-key only), common.py (clear_stage path only), tests/test_sidecar_followups.py (new), other tests (additions only), .procoder/todo/20261214-sidecar-followups.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar-followups, branch `fix/sidecar-followups`, from origin/main 7622964

## Description

#48 (PR #95) made readers use `common.out_path` / `repair_summary_path` for sidecars written through `out_for`. Three places still use raw `stem + suffix` paths for those sidecars, so they misbehave when `OUTPUT_ROOT` is set:

1. **`generate.park_stale_sidecars`** parks raw paths "because mux reads these same raw paths". That's no longer true for qc, which mux now reads via `out_path`. So under `OUTPUT_ROOT` a superseded `qc.json` is never parked, and mux may read the last run's `restore_runs_sent`.
   - Park every sidecar at the path its writer uses.
   - Keep raw paths for the sidecars that really are raw on both sides (mux backup, recovery marker, `.dubtitles.done`, `.dubtitles.fail`).
   - Update the comment.
2. **`tools/reclaim_orphans.py`'s re-key** renames raw `stem + suffix` paths for the `out_for`-written sidecars (repair summary, qc, conf, words). Under `OUTPUT_ROOT` those don't follow a renamed video. Re-key each sidecar at its writer's path.
3. **`common.clear_stage`** resolves its path with `out_for`, which creates the directory even when it then returns early because the sidecar is missing. Resolve with `out_path` first, and create nothing when there's nothing to clear.

**Tests:** with `OUTPUT_ROOT` set to a temp dir, each of the three behaves correctly. Each test must fail on origin/main; show the run. Nothing changes with `OUTPUT_ROOT` empty (test).

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [ ] park_stale_sidecars parks each out_for-written sidecar at its writer's path (raw-both-sides sidecars unchanged); test fails on origin/main.
- [ ] reclaim_orphans re-keys out_for-written sidecars at their writer's paths; test fails on origin/main.
- [ ] clear_stage creates no directory when there is nothing to clear; behaviour with OUTPUT_ROOT empty unchanged (tests).
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
