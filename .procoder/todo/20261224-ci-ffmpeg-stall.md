# ci: review-ui no longer hangs installing ffmpeg

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Issue: #267
Assigned: coder3 (code-coder3)
Reason: the hang has blocked three merges today.
Owns: .github/workflows/pr-checks.yml (or the workflow holding review-ui), this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-ci, branch `ci/review-ui-ffmpeg`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, issue #267. The review-ui job stalls in `sudo apt-get update && sudo apt-get install -y ffmpeg` until the 15-minute job timeout. Make that step bounded and resilient (step timeout with a retry, --no-install-recommends, skip if ffmpeg is already on the runner, or a pinned static binary with a checksum); keep what the tests need. Keep action pins and permissions as they are. Gate: procoder check on the changed files; say in Result how you verified the YAML. One `## Result` heading, leave the evidence section empty, commit, don't push. Then `echo done > /home/xena/work/code/.team/notes/ci-ffmpeg.done`.

## Acceptance criteria

- [ ] A stalled package install is cut off and retried well inside the job timeout.
- [ ] The job still has a working ffmpeg for the browser tests.

## Evidence

## Result

1. **What changed.**
   - `.github/workflows/ci.yml`: replaced the unguarded `sudo apt-get update && sudo apt-get install -y ffmpeg` step in the `review-ui` job with a named bounded step (`timeout-minutes: 7`). It exits immediately when both `ffmpeg` and `ffprobe` are already on the runner, otherwise tries up to 3 attempts. Each attempt runs update + `install -y --no-install-recommends ffmpeg` inside `timeout --signal=TERM --kill-after=5s 100s bash -euo pipefail -c ...`, with apt `Acquire::http::Timeout=15`, `Acquire::https::Timeout=15`, `Acquire::Retries=1` and `Acquire::ForceIPv4=true`. Between attempts it removes stale apt/dpkg locks, runs `dpkg --configure -a` under a 15s timeout, and sleeps 5s; after a successful attempt it checks both binaries (and prints `ffmpeg -version`) instead of trusting the apt exit code. All action pins and permissions are untouched.
   - Commit: `6972990` (`ci: bound and retry ffmpeg install in review-ui`); branch `ci/review-ui-ffmpeg`, not pushed.

2. **Evidence.**
   - YAML verified with `actionlint .github/workflows/ci.yml` -> exit 0, no diagnostics; `python` + PyYAML `yaml.safe_load` parsed the workflow and confirmed `jobs.review-ui` steps include `Install ffmpeg (bounded, with retry)` with `timeout-minutes: 7`; `git diff` of the commit shows only the run step changed (action SHAs and permissions unchanged).
   - Shell verified by extracting the step's `run` block from the parsed YAML and running `bash -n` -> syntax OK.
   - Behaviour verified in a temporary copy with the per-attempt timeout shortened to 1s and `sleep 5` -> `sleep 0`, plus a fake `sudo`: (a) with fake `ffmpeg`/`ffprobe` on PATH it exits 0 with "already available; skipping apt-get"; (b) when attempt 1's install exits 1, it logs attempt 1 failure and succeeds on attempt 2; (c) when attempt 1's install sleeps 30s, GNU timeout kills it after the 1s cap and attempt 2 succeeds in elapsed 1s, proving a stalled install is cut off and retried.
   - CI gate: `git diff --name-only origin/main | PATH="$(cd ../DubTitlerr/.venv && pwd)/bin:$PATH" procoder check --paths-from -` -> exit 0, `2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`.
   - No full test suite was run because this task changes only the CI workflow (no application or test source files).

3. **Escalations.**
   - Issue #267 could not be read by this seat: `../../.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 267 --repo XenaRathon/DubTitlerr --comments` returned Vault HTTP 403 permission denied for `GITHUB_PAT`. The change follows the task Description and the existing `review-ui` job.
   - Gate info findings are pre-existing and outside this change: `release.yml:18` job `ci-gate` has no `timeout-minutes`, and `Dockerfile.builder:68` DL3025 warning; both non-blocking.
