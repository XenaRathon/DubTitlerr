# chore(deps): bump filelock to 4.3.0 (OSV advisories)

Status: open
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: idle Claude coder; small lockfile bump.
Owns: uv.lock, pyproject.toml (only if a filelock pin there blocks 4.3.0), CHANGELOG.md (one line under Unreleased), .procoder/todo/20261212-filelock-bump.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-filelock, branch `chore/filelock-4-3`, from origin/main 98ad3d5

## Description

CI's `osv-scan` job now fails on every branch: `uv.lock` pins `filelock` 4.2.10, which has 30 OSV advisories (5 medium, 25 low; for example GHSA-22wc-j8c9-7gxg), all fixed in 4.3.0. It's a transitive dependency (huggingface-hub / faster-whisper side). The earlier bump (`20261115-osv-dep-bump`, PR #61) moved it to 4.x.

1. Upgrade only filelock in the lock: `uv lock --upgrade-package filelock` (use the repo's `uv`; build any venv under your scratchpad, never install into the shared `.venv` symlink). If a constraint keeps it below 4.3.0, find it and say which.
2. Check that nothing else in the lock changed beyond filelock (paste `git diff --stat` and the filelock hunk).
3. Run the full test suite against a scratch venv built from the new lock (`uv sync --frozen` into a scratch path, then `python -m pytest -q`), and run `osv-scanner --lockfile uv.lock` if it's available; otherwise say so.
4. Read the filelock 4.2.10→4.3.0 changelog for API changes that huggingface-hub or faster-whisper use at runtime (not only at import), and say what you found.

### House rules
- **Checkout:** the worktree named above. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commits, no `Co-Authored-By` or other AI trailer (the procoder gate blocks them).
- **Task file:** write only under `## Result`.
- **Gate before Result:** `procoder check` on changed files, 0 BLOCKING; the full pytest run passes. Paste both.
- **Public repo:** nothing private in the task file.
- **Outside Owns:** escalate in Result; don't fix.

## Acceptance criteria

- [ ] `uv.lock` pins filelock 4.3.0 or later, and nothing else in the lock changed (diff shown)
- [ ] The full test suite passes on a venv built from the new lock (output pasted)
- [ ] The filelock changelog check for runtime API changes is reported
- [ ] `git diff --stat origin/main...HEAD` lists only Owns files

## Evidence

## Result
