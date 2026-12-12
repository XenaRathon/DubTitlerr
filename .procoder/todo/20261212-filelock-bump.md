# chore(deps): bump filelock to 4.3.0 (OSV advisories)

Status: closed 2026-12-12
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
- **Task file:** write only under `## Result`.
- **Gate before Result:** `procoder check` on changed files, 0 BLOCKING; the full pytest run passes. Paste both.
- **Public repo:** nothing private in the task file.
- **Outside Owns:** escalate in Result; don't fix.

### Lead addendum (round 2, 2026-12-12)

Open PRs checked by the lead: none touches uv.lock or web/package-lock.json. Round 2 widens this to the dependency findings the coder escalated, so CI and the gate go green in one PR: (a) web/package-lock.json cross-spawn 7.0.6 -> 7.1.0 or later (`npm update cross-spawn` in web/, or the smallest lock change that does it; nothing else in the npm lock changes beyond what that requires, show the diff), then `npm ci && npm test && npm run build` in web/; (b) av 18.1.0 (yanked) -> 18.1.1 in uv.lock via `uv lock --upgrade-package av==18.1.1`, full pytest again on a scratch venv. Keep filelock at 4.3.0.

## Acceptance criteria

- [x] `uv.lock` pins filelock 4.3.0 or later, and nothing else in the lock changed (diff shown)
- [x] The full test suite passes on a venv built from the new lock (output pasted)
- [x] The filelock changelog check for runtime API changes is reported
- [x] `git diff --stat origin/main...HEAD` lists only Owns files

## Evidence

<!-- close-gate:begin sha256=37cf4d91e959f15ec9b05f77e6492d1217a8fa3202c713fb833e73b1287b0243 -->

Head: 2a51644f529cc7f341b56b07f17495fd7b32d46c
Criteria sha256: 5ab7a04461ff7717f484e54044832555416f7d89a1f63d6bc1b9b1d55e577da5

- reviewer: code-coder2; review_sha 372372480f347959047ccf858ad82bdd499a733e; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-filelock-bump/reviewer-3723724.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: critic; review_sha 0552fd1ad942055ae33e4b5d374a4ddfddaf01b1; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-filelock-bump/critic-0552fd1.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49019832894/job/150778539937 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49019832894/job/150778540189 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49019832894/job/150778540339 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49019832894/job/150778540296 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49019832894/job/150778540271 |

<!-- close-gate:end -->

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

### Round 2

Outcome: both extra bumps are done in one commit ("chore(deps): bump av to 18.1.1 (yanked 18.1.0) and cross-spawn to 7.1.2"); filelock stays at 4.3.0. The gate shows 0 BLOCKING. Nothing is pushed. Two items remain for the lead (below).

- **(a) cross-spawn [verified]:** `npm update cross-spawn --package-lock-only` in `web/` changed one lock entry and nothing else: `7.0.6` → `7.1.2` (version, resolved URL, integrity), `web/package-lock.json | 6 +++---`. 7.1.2 is at or above the 7.1.0 fix. Then in `web/`: `npm ci` → ok; `npm test` → `ℹ pass 109, ℹ fail 0`; `npm run build` → `✓ built in 1.20s`. Only the lock changed; `node_modules` is untracked and ignored (`git status` showed just the lock).
- **(b) av [verified]:** `uv lock --upgrade-package av==18.1.1` → `Updated av v18.1.0 -> v18.1.1`, and the yank warning is gone. The `uv.lock` diff is a single hunk group inside the `av` package block (version, sdist, wheels; 22 lines out, 22 in). I added `UV_PROJECT_ENVIRONMENT=<scratch> uv sync --frozen --extra dev` into the same scratch venv: `av 18.1.1`, `filelock 4.3.0`. `python -m pytest -o addopts="" -q` → `4876 passed in 207.48s`, rc 0.
- **OSV [verified]:** `osv-scanner --lockfile uv.lock` → "No issues found". CI's `osv-scan` job scans only `uv.lock` (`ci.yml:90-93`), so CI should go green.
- **Gate [verified]:** `procoder check --paths-from` on `CHANGELOG.md uv.lock web/package-lock.json` → `(0 blocking)`. The cross-spawn BLOCKING from round 1 is gone. Left over: `CHANGELOG.md` "unformatted" by one blank line (same on origin/main) and `web/package-lock.json` UNCHECKED (the gate can't find `prettier-plugin-svelte`, the same as in the earlier task).
- **`git diff --stat origin/main...HEAD`:** this task file, `CHANGELOG.md` (2 lines added over both rounds), `uv.lock`, `web/package-lock.json`. All are in the widened Owns line.
- **CHANGELOG:** one added line for av and cross-spawn under Unreleased / Security.

Escalations:

1. **`minimatch` 10.2.6 (dev) still has 2 npm findings** (GHSA-g3hv-75wg-m249, 6.9, fixed in 11.0.1; GHSA-c859-jr93-m5j4, 5.4, fixed in 11.0.8). They were already on origin/main and weren't in the round 2 scope. The fix is a major bump (10 → 11), and minimatch is pulled in through `typescript-eslint` and `eslint`, so it needs its own look. Neither CI's osv-scan (uv.lock only) nor the procoder gate (severity cut) flags it today.
2. The "Lead addendum" text sits inside the House rules bullet "Task file" (it splits the sentence), so that bullet now reads oddly. I didn't touch it, since only `## Result` is mine.

## Review

3723724 reviewer @ code-coder2 (Claude Opus, standing in for the agy reviewer): PASS, verdict file reviews/20261212-filelock-bump/reviewer-3723724.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 372372480f…). Every criterion and every changed hunk checked.

**The lock diffs touch only the three named packages** (verified):

- `uv.lock` has two hunks. The `av` block goes 18.1.0 → 18.1.1: version, sdist and 18 wheels, with no dependency lines changed. The `filelock` block goes 4.2.10 → 4.3.0: version, sdist and wheel. Nothing else changes.
- `web/package-lock.json` has one hunk: `node_modules/cross-spawn` 7.0.6 → 7.1.2 (version, resolved and integrity).
- `CHANGELOG.md` gains two lines under Unreleased / Security.

**The locks are consistent and match upstream** (my own checks):

- `uv lock --check` on a scratch copy of `pyproject.toml` + `uv.lock` → "Resolved 36 packages", rc 0.
- All 19 locked `av` 18.1.1 hashes and both `filelock` 4.3.0 hashes are among PyPI's published sha256 digests for those releases, and neither release is yanked.
- The cross-spawn 7.1.2 integrity matches the npm registry. Its dependency ranges (`which ^2.0.1`, `path-key ^3.1.0`, `shebang-command ^2.0.0`) match the unchanged lock entry. Its only dependent, `eslint`, asks for `^7.0.6`, which 7.1.2 satisfies.

**Criteria:**

1. **Met.** filelock is 4.3.0. The only other lock changes are the round-2 `av` and `cross-spawn` bumps that the lead addendum widened Owns for.
2. **Met, and re-run by me.** A scratch venv from `UV_PROJECT_ENVIRONMENT=<scratch> uv sync --frozen --extra dev` imports `filelock 4.3.0` and `av 18.1.1`. `python -m pytest -q -p no:cacheprovider -o addopts=""` → `4876 passed in 205.66s`. The worktree stayed clean (`git status --short` empty).
3. **Met.** The changelog check is reported: HF's `WeakFileLock` passes `mode=0o664`, so the 4.3.0 default lock-file mode change doesn't apply, and no other API in use changed. Neither package is imported directly by repo code (grep found nothing), so both are transitive only. I didn't re-read the upstream changelog myself.
4. **Met.** `git diff --stat origin/main...HEAD` → the task file, `CHANGELOG.md`, `uv.lock` and `web/package-lock.json`, all in the widened Owns.

**Other checks:**

- `osv-scanner --lockfile uv.lock` → "No issues found". CI's osv-scan job scans `uv.lock` only, so it should go green.
- `procoder check CHANGELOG.md uv.lock web/package-lock.json` → 0 blocking.
- The `CHANGELOG.md` "unformatted" finding is already there on origin/main: the formatter gives the same one-blank-line diff on origin/main's copy.

**Findings (none blocking):**

- **info:** `web/package-lock.json` still has the two pre-existing dev-only `minimatch` 10.2.6 findings (GHSA-g3hv-75wg-m249 at 6.9, GHSA-c859-jr93-m5j4 at 5.4); `osv-scanner` on the web lock confirms both. They're out of scope, already escalated by the coder, and need a 10 → 11 major bump.
- **info:** filelock is pinned at 4.3.0 on purpose, although 4.5.2 exists. The task says 4.3.0 or later, so this is fine; a later bump can move it.

0552fd1 critic @ critic: PASS, verdict file reviews/20261212-filelock-bump/critic-0552fd1.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 0552fd1a…), and the criteria hash matches. The reviewer's verdict (3723724) found no findings to confirm or refute beyond its two info notes, and the minimatch note is confirmed.

- **The lock hunks touch only the three packages:** av 18.1.0 → 18.1.1 and filelock 4.2.10 → 4.3.0 in `uv.lock`, and cross-spawn 7.0.6 → 7.1.2 in `web/package-lock.json`. No dependency lines changed.
- **Hashes, checked by the critic against PyPI's JSON API and the npm registry:**
  - all 19 av 18.1.1 sha256 digests and both filelock 4.3.0 digests are published on PyPI, and neither release is yanked;
  - the cross-spawn 7.1.2 integrity equals npm's `dist.integrity`.
- **Runtime, in a scratch venv from `uv sync --frozen --extra dev`** (av 18.1.1, filelock 4.3.0, huggingface_hub 1.28.0, faster_whisper 1.2.1):
  - huggingface_hub's `WeakFileLock` passes `mode=0o664` and keeps its `SoftFileLock` branch. Its lock file came out `0o664` under umask 002. A second acquirer blocked while the lock was held and got it after release.
  - `generate.py` extracts 16 kHz mono WAV with ffmpeg, and faster-whisper's `decode_audio` reads it with av. A 16 kHz mono WAV, a 48 kHz stereo WAV and a 5.1 FLAC each decoded to float32 of the expected length with no crash. 5.1 is a non-default channel layout, the area of 18.1.0's double free.
- **CI osv-scan:** the job runs osv-scanner-action v2.5.1 on `uv.lock` only (`ci.yml:87-90`). Local osv-scanner 2.5.1 on this lock → "No issues found" (the database is live; as of today).
- **Break attempts:**
  - a lock diff that drifts outside the three packages (none);
  - a hash that isn't on PyPI or npm (none);
  - an HF lock mode or contention regression (none);
  - an av decode crash on a non-default channel layout (none).
- **Not re-run:** the full pytest. I relied on the reviewer's run (4876 passed).
