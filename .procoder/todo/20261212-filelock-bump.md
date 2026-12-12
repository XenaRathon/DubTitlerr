# chore(deps): bump filelock to 4.3.0 (OSV advisories)

Status: open
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: idle Claude coder; small lockfile bump.
Owns: uv.lock (filelock; round 2 also av), web/package-lock.json (round 2: cross-spawn only), pyproject.toml (only if a filelock pin there blocks 4.3.0), CHANGELOG.md (one line under Unreleased), .procoder/todo/20261212-filelock-bump.md (Result only)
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
- **Task file:** write only under `### Lead addendum (round 2, 2026-12-12)
Open PRs checked by the lead: none touches uv.lock or web/package-lock.json. Round 2 widens this to the dependency findings the coder escalated, so CI and the gate go green in one PR: (a) web/package-lock.json cross-spawn 7.0.6 -> 7.1.0 or later (`npm update cross-spawn` in web/, or the smallest lock change that does it; nothing else in the npm lock changes beyond what that requires, show the diff), then `npm ci && npm test && npm run build` in web/; (b) av 18.1.0 (yanked) -> 18.1.1 in uv.lock via `uv lock --upgrade-package av==18.1.1`, full pytest again on a scratch venv. Keep filelock at 4.3.0.

## Result`.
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

Outcome: `uv.lock` now pins `filelock` 4.3.0 on `chore/filelock-4-3` (commit "chore(deps): bump filelock 4.2.10 -> 4.3.0"). Nothing pushed. Full suite passes on a venv built from the new lock. **CI's osv-scan will still fail**, though, because of an unrelated npm finding (Escalation 1).

### What changed
- `uv.lock`: filelock 4.2.10 → 4.3.0 (version, sdist and wheel URLs/hashes only). No constraint blocked it, and `pyproject.toml` is untouched.
- `CHANGELOG.md`: one line under Unreleased / Security.
- I pinned 4.3.0 on purpose (`uv lock --upgrade-package filelock==4.3.0`). A plain `--upgrade-package filelock` resolves to 4.5.2, published today (2026-12-12), and I didn't want a same-day release. 4.5.2 also scans clean if the lead prefers it.

### Evidence per criterion
- **Lock diff [verified]:** `git diff --stat origin/main...HEAD` → `CHANGELOG.md | 1 +`, `uv.lock | 6 +++---`, plus this task file (only Owns files). The `uv.lock` hunk is one `[[package]]` block: `version = "4.2.10"` → `"4.3.0"`, the sdist line and the wheel line. `uv lock` printed only `Updated filelock v4.2.10 -> v4.3.0`.
- **OSV [verified]:** `osv-scanner --lockfile uv.lock` → "Scanned ... found 35 packages ... No issues found". On origin/main's lock the same scanner lists 30 filelock findings (e.g. GHSA-22wc-j8c9-7gxg → fixed in 4.3.0; GHSA-386w-3w6q-9c53 → 4.2.12).
- **Tests [verified]:** scratch venv at `/tmp/claude-1000/s/775621426218/scratchpad/venv` from `UV_PROJECT_ENVIRONMENT=<that path> uv sync --frozen --extra dev` (`filelock.__version__` = 4.3.0; `.venv` untouched). `python -m pytest -o addopts="" -q` → `4876 passed in 204.57s`, rc 0.
- **Changelog check [verified, from the upstream changelog and the installed sources]:**
  - faster-whisper doesn't import filelock. Only huggingface-hub does, through `huggingface_hub/utils/_fixes.py` (`WeakFileLock`): `FileLock(lock_file, timeout=..., mode=0o664)`, `SoftFileLock`, `Timeout`, `BaseFileLock`, `lock.acquire(timeout=)` and `lock.release()`. It's used at runtime for model downloads and for the stored token.
  - 4.3.0 adds a Windows-only release API and soft-lock and ReadWriteLock fixes. None of that is used.
  - **Behaviour change that touches HF:** a Unix lock now picks the soft fallback per path, and "new lock files exclude group and other writes by default. Set `mode=0o660` for group sharing". HF passes `mode=0o664` explicitly, so it keeps group-writable lock files.
  - HF's `except NotImplementedError ... "use SoftFileLock instead"` branch matches no message in either 4.2.10 or 4.3.0 (grepped both), so it's unchanged. The new in-library fallback makes it even less needed.
  - 4.3.2 fixes a blobfuse2 EIO; these filesystems aren't in this setup.
  - I didn't exercise a real model download; the check is by reading, plus the suite passing (it stubs HF). unverified at runtime.
- **Gate:** `procoder check --paths-from` on `CHANGELOG.md uv.lock` → 1 BLOCKING, **not from my files**: `web/package-lock.json` cross-spawn 7.0.6 has 3 vulnerabilities, max severity 9.2 (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh; fixed in 7.1.0). `CHANGELOG.md` reads "unformatted" by one blank line after `### Removed`, which is the same on origin/main, so I left it.

### Escalations
1. **osv-scan will still fail after this lands.** The `web/package-lock.json` cross-spawn 7.0.6 (dev, severity 9.2, fixed in 7.1.0) is outside Owns. It needs its own bump (`npm update cross-spawn` in `web/`).
2. **Open-PR check unverified.** AGENTS.md asks for `gh pr list` before editing `uv.lock`. Unauthenticated gh gave a 401, and the seat's `with-secret GITHUB_AI_PAT` got a 403 (no grant for this seat). The lead should confirm no open PR touches `uv.lock`.
3. `uv lock` warns that `av==18.1.0` is yanked (double free when decoding audio with custom channel layouts; fixed in 18.1.1). Out of Owns and unchanged; worth its own bump, since the pipeline decodes audio.

