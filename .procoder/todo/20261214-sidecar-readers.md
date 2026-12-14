# fix: stage and repair-summary sidecars are read from where they are written (XenaRathon/DubTitlerr#48)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: an idle Claude coder; adopted for 0.4.0 from Jules-era issue #48 (user, 2026-12-14), because the sidecar default makes OUTPUT_ROOT setups more likely.
Issue: XenaRathon/DubTitlerr#48 (https://github.com/XenaRathon/DubTitlerr/issues/48)
Owns: common.py (path helpers only), review_status.py, mux.py (sidecar readers only), repair.py (sidecar readers only), tests/test_sidecar_readers.py (new), tests/test_review_status*.py (additions only), .procoder/todo/20261214-sidecar-readers.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar-readers, branch `fix/sidecar-readers`, from origin/main d49f293

## Description

The spec is issue #48. Its line numbers are from 2026-11-05, so re-locate every one at d49f293 before you change anything. Read the issue with `gh issue view 48 -R XenaRathon/DubTitlerr`, but follow this task's House rules, not the issue's Jules notes.

1. **Readers use the writer's path.** The stage sidecar and the repair summary are written through `common.out_for()` (`_stages_path`; repair's summary writer) but read from the bare `stem + suffix` path:
   - in `review_status.py` (stages);
   - in `mux.py` (`_stages_ran`, the repair summary);
   - in `repair.py`.

   With `OUTPUT_ROOT` set, those reads miss. Make every reader use the same path function as its writer, adding a small `common` helper for the repair-summary path if none exists. Also check the other sidecar kinds the 0.4.0 work added (mux backup markers, run status) for the same mismatch, and list what you checked in Result.
2. **`review_status` stops re-implementing `common`.** Call `common.stale_tiers` and `common.failed_stage` instead of the local copies (which miss `muxed` and the size+mtime checks). If the status view deliberately differs anywhere, keep the difference explicit and say why in Result.
3. **Tests:**
   - with `OUTPUT_ROOT` set to a temp dir, sidecars written through the writers are found by each reader. This must fail on origin/main; show the run.
   - a status test for an episode whose stamp is stale only by size or mtime.

Out of scope: atomic JSON writes (#47, a later task) and anything else in `mux.py` or `repair.py`.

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

- [ ] Every stage-sidecar and repair-summary reader resolves the same path as its writer; with `OUTPUT_ROOT` set, each reader finds what the writer wrote (test fails on origin/main, run pasted).
- [ ] `review_status` uses `common.stale_tiers` and `common.failed_stage` (or documents a deliberate difference); a size/mtime-only stale stamp shows as stale (test).
- [ ] The other 0.4.0 sidecar kinds were checked for the same mismatch (listed in Result).
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
