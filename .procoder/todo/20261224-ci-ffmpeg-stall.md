# ci: review-ui no longer hangs installing ffmpeg

Status: closed 2026-12-24
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #267
Assigned: coder3 (code-coder3)
Reason: the hang has blocked three merges today.
Owns: .github/workflows/pr-checks.yml (or the workflow holding review-ui), this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-ci, branch `ci/review-ui-ffmpeg`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, issue #267. The review-ui job stalls in `sudo apt-get update && sudo apt-get install -y ffmpeg` until the 15-minute job timeout. Make that step bounded and resilient (step timeout with a retry, --no-install-recommends, skip if ffmpeg is already on the runner, or a pinned static binary with a checksum); keep what the tests need. Keep action pins and permissions as they are. Gate: procoder check on the changed files; say in Result how you verified the YAML. One `## Result` heading, leave the evidence section empty, commit, don't push. Then `echo done > /home/xena/work/code/.team/notes/ci-ffmpeg.done`.

## Acceptance criteria

- [x] A stalled package install is cut off and retried well inside the job timeout.
- [x] The job still has a working ffmpeg for the browser tests.

## Evidence

<!-- close-gate:begin sha256=0a735a3d1e41a9df9d0f87178ea9112c5c49ede74e0c436d4c6955eb258e3861 -->

Head: 9b6f372fb1a6a96fa655dacb71bb5d08562851bd
Criteria sha256: 757b227831a8ce5ffb31c0c9f5d13cbcb2242094d59420b75ed77516815d0da2

- reviewer: reviewer; review_sha ad2fb26325d25caea913709333c19789044d7c49; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-ci-ffmpeg-stall/reviewer-ad2fb26.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 6b454af6ceb21828786c9e18b58187e60250a07c; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-ci-ffmpeg-stall/critic-6b454af.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656269341/job/159674300866 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656269341/job/159674301484 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656269341/job/159674301172 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159674602017                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302283 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302629 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302667 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302963 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302651 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656271608/job/159674302627 |

<!-- close-gate:end -->

## Result

The `review-ui` ffmpeg step still skips when ffmpeg is present and still bounds/retries the install, but every package command now runs under a root `timeout`, the retry no longer deletes apt/dpkg lock files, and the final failed attempt does not waste time on cleanup/sleep.

1. **What changed.**
   - `.github/workflows/ci.yml`: in the `review-ui` `Install ffmpeg (bounded, with retry)` step, both `apt-get update` and `apt-get install -y --no-install-recommends ffmpeg` now run as `sudo env DEBIAN_FRONTEND=noninteractive timeout --signal=TERM --kill-after=5s 100s apt-get ...` so `timeout` executes as root and can signal the whole apt/dpkg process group (reviewer S1). `dpkg --configure -a` cleanup now runs as `sudo timeout --signal=TERM --kill-after=5s 15s dpkg --configure -a`. Removed `sudo rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/cache/apt/archives/lock /var/lib/apt/lists/lock` (reviewer S2). Cleanup/sleep only runs when `[ "${attempt}" -lt 2 ]`, skipping it after the final attempt (reviewer N1).
   - Reduced the retry loop to two attempts and raised the step `timeout-minutes` from 7 to 8 so the worst case fits inside the step and the 15-minute job cap: attempt 1 up to 100s update + 5s kill-after + 100s install + 5s kill-after + 15s dpkg + 5s kill-after + 5s sleep = 235s; attempt 2 up to 100s update + 5s + 100s install + 5s = 210s; total 445s (7m25s) < 8m step < 15m job. Existing action SHA pins, permissions and the ffmpeg/ffprobe presence check are untouched.
   - Commit: `073fad4` (`fix(ci): run ffmpeg timeouts as root and keep apt locks`); branch `ci/review-ui-ffmpeg`, not pushed.

2. **Evidence.**
   - Test-first failing verification before the fix: `/tmp/test_ci_ffmpeg.py` exited 1 with `S1 apt-get timeout not run under sudo twice (found 0)`, `S1 dpkg configure timeout not run under sudo`, `S2 still removes dpkg/apt lock files`, `N1 cleanup is not guarded against final attempt`, plus runtime S1 and N1 failures; `bash -n` on the parsed step script and `actionlint .github/workflows/ci.yml` both exited 0 before the change.
   - After the fix: `/tmp/test_ci_ffmpeg.py` exited 0 with `PASS: S1/S2/N1 structural + shell + retry/failure behaviour`. It parses the workflow YAML, checks both apt-get invocations have `sudo ... timeout ... 100s`, checks `sudo timeout ... dpkg`, checks no lock-file `rm -f`, checks the final-attempt cleanup guard, runs `bash -n`, and runs a fake `sudo`/`apt-get` simulation with shortened 1s timeouts: a stalled first install is killed by the root timeout, retried, and succeeds on attempt 2; an always-failing run exits 1 after 2 install attempts with 1 dpkg cleanup and no lock removal.
   - `actionlint .github/workflows/ci.yml` exited 0; PyYAML parsed the workflow and `bash -n` on the extracted step `run` exited 0; `git diff 155df4b` confirms only the ffmpeg step changed (action SHAs and top-level permissions unchanged).
   - Gate: `printf '.github/workflows/ci.yml\n' | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`. No full test suite was run because this task changes only the CI workflow.

3. **Escalations.**
   - Issue #267 could not be read by this seat: `../../.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 267 --repo XenaRathon/DubTitlerr --comments` returned Vault HTTP 403 permission denied for `GITHUB_PAT`. The fix follows the task Description, the brief, and the reviewer findings.
   - Gate info findings are pre-existing and outside this change: `release.yml:18` job `ci-gate` has no `timeout-minutes`, and `Dockerfile.builder:68` DL3025 warning; both non-blocking.

## Review

23bb6c7 reviewer @ reviewer: REJECT, verdict file reviews/20261224-ci-ffmpeg-stall/reviewer-23bb6c7.json
criteria 1/2 met; not met: 1 (The timing math fits (3 x ~130s = 6m30s < 7m step cap < 15m job cap), and YAML/shell syntax pass (actionlint exit 0, bash -n exit 0), but timeout runs outside sudo (ci.yml:80, 101) so SIGKILL cannot reliably stop a stalled root apt-get/dpkg child (S1), and retry cleanup unconditionally deletes dpkg/apt lock files (ci.yml:100), which races with a surviving apt-get or unattended-upgrades process (S2).)

1. [S1] `.github/workflows/ci.yml:80` — should-fix: timeout wraps sudo instead of running inside sudo (both line 80 for apt-get and line 101 for dpkg --configure -a). When timeout runs as the non-root runner UID, sudo execs apt-get/dpkg with RUID=EUID=SUID=0, so timeout's process-group SIGTERM/SIGKILL cannot directly signal apt-get, dpkg or their children (EPERM). If apt-get is blocked or slow to exit on SIGTERM (e.g., hung dpkg/postinst or stuck syscall), --kill-after=5s SIGKILL kills sudo itself and orphans the root apt-get/dpkg process (and under sudo Defaults use_pty, sudo puts the child in a separate session anyway). The fake-sudo test did not catch this because fake sudo ran as the same non-root UID as timeout. Run timeout inside sudo instead: `sudo env DEBIAN_FRONTEND=noninteractive timeout --signal=TERM --kill-after=5s 100s apt-get ...` (and similarly `sudo timeout --signal=TERM --kill-after=5s 15s dpkg --configure -a`), so timeout executes as root and signals the full apt-get/dpkg process group.
2. [S2] `.github/workflows/ci.yml:100` — should-fix: Retry cleanup unconditionally runs `sudo rm -f /var/lib/dpkg/lock-frontend /var/lib/dpkg/lock /var/cache/apt/archives/lock /var/lib/apt/lists/lock || true`. If a root apt-get/dpkg process from attempt 1 survived (see S1), or if another runner process (such as unattended-upgrades) holds a lock, removing the lock files lets attempt 2 run apt-get/dpkg concurrently and corrupt /var/lib/dpkg/status or /var/lib/apt/lists. POSIX/fcntl lock files are released automatically when the holding process exits (even on SIGKILL). Fix S1 first so the prior attempt is dead before retrying, and remove the unconditional lock deletion (use `-o DPkg::Lock::Timeout=30` instead if waiting on background apt is desired).
3. [N1] `.github/workflows/ci.yml:102` — nit: The loop runs cleanup and `sleep 5` even after the final (3rd) failed attempt before failing the step; skipping cleanup/sleep when attempt == 3 avoids wasted seconds.
4. [I1] `.github/workflows/ci.yml:70` — info: Checks: git-ro HEAD equals 23bb6c7370de63911881537a80666577b40c8dde; criteria_sha256 matches 757b2278...; git-ro status clean before render. actionlint .github/workflows/ci.yml exited 0 with no diagnostics; yaml.safe_load confirmed job timeout-minutes=15 and step timeout-minutes=7; bash -n on the extracted run block exited 0. Top-level permissions (contents: read) and all action SHA pins are unchanged. Worst-case 3 attempts total 3 x (100+5+15+5+5) = 390s (6m30s) inside the 7m step cap and 15m job cap.

ad2fb26 reviewer @ reviewer: PASS, verdict file reviews/20261224-ci-ffmpeg-stall/reviewer-ad2fb26.json
criteria 2/2 met

1. [I1] `.github/workflows/ci.yml:71` — info: Checks: git-ro HEAD equals ad2fb26325d25caea913709333c19789044d7c49; criteria_sha256 matches 757b2278...; git-ro status clean before render. Round 1 S1, S2, and N1 resolved. Commit 073fad4 touches only the review-ui ffmpeg step (+13/-14); ad2fb26 updates only the task file. actionlint .github/workflows/ci.yml exited 0; yaml.safe_load confirmed job timeout-minutes=15 and step timeout-minutes=8; bash -n on the extracted run block exited 0. Top-level permissions and all action SHA pins are untouched. Note: the && short-circuits cleanly if update fails, leaving 35s of headroom inside the 8m step cap (7m25s worst case).

ad2fb26 reviewer @ reviewer: PASS, verdict file reviews/20261224-ci-ffmpeg-stall/reviewer-ad2fb26.json
criteria 2/2 met

1. [I1] `.github/workflows/ci.yml:71` — info: Checks: git-ro HEAD equals ad2fb26325d25caea913709333c19789044d7c49; criteria_sha256 matches 757b2278...; git-ro status clean before render. Round 1 S1, S2, and N1 resolved. Commit 073fad4 touches only the review-ui ffmpeg step (+13/-14); ad2fb26 updates only the task file. actionlint .github/workflows/ci.yml exited 0; yaml.safe_load confirmed job timeout-minutes=15 and step timeout-minutes=8; bash -n on the extracted run block exited 0. Top-level permissions and all action SHA pins are untouched. Note: the && short-circuits cleanly if update fails, leaving 35s of headroom inside the 8m step cap (7m25s worst case).

ad2fb26 reviewer @ reviewer: PASS, verdict file reviews/20261224-ci-ffmpeg-stall/reviewer-ad2fb26.json
criteria 2/2 met

1. [I1] `.github/workflows/ci.yml:71` — info: Checks: git-ro HEAD equals ad2fb26325d25caea913709333c19789044d7c49; criteria_sha256 matches 757b2278...; git-ro status clean before render. Round 1 S1, S2, and N1 resolved. Commit 073fad4 touches only the review-ui ffmpeg step (+13/-14); ad2fb26 updates only the task file. actionlint .github/workflows/ci.yml exited 0; yaml.safe_load confirmed job timeout-minutes=15 and step timeout-minutes=8; bash -n on the extracted run block exited 0. Top-level permissions and all action SHA pins are untouched. Note: the && short-circuits cleanly if update fails, leaving 35s of headroom inside the 8m step cap (7m25s worst case).

6b454af critic @ critic: PASS, verdict file reviews/20261224-ci-ffmpeg-stall/critic-6b454af.json
criteria 2/2 met
prior findings: reviewer-23bb6c7/S1 fixed, reviewer-23bb6c7/S2 fixed, reviewer-23bb6c7/N1 fixed, reviewer-23bb6c7/I1 confirmed, reviewer-ad2fb26/I1 confirmed

1. [N1] `.github/workflows/ci.yml:93` — nit: Two paths pass the step with an ffmpeg that does not run. Simulation: the fake install wrote ffmpeg and ffprobe stubs that exit 127 ('error while loading shared libraries'), and the step exited 0. `ffmpeg -version | head -n 1` runs without pipefail, so head's exit status wins. The early skip ('already available') also only checks that the names exist. The browser tests would then fail with a clearer error, so CI still goes red, just later. `ffmpeg -version >/dev/null && ffprobe -version >/dev/null` as the check (in both places) would catch it here.
2. [N2] `.github/workflows/ci.yml:91` — nit: Lock contention fails rather than waits. On a fresh runner, apt-daily or unattended-upgrades can hold the dpkg lock for a minute or two. apt-get fails at once ('Could not get lock'), the retry comes 5 s later, and the step fails in about 5 s (simulated). That is safe, but flaky. `-o DPkg::Lock::Timeout=60` on the install would wait within the existing budget. Also, `dpkg --configure -a` is capped at 15 s. After a kill mid-unpack, configuring ffmpeg's libraries can take longer, and the second attempt then fails with 'dpkg was interrupted'. It fails rather than hangs.
3. [I1] `` — info: Scope: only the review-ui ffmpeg step changed. The diff from origin/main to 6b454af in ci.yml has no changed `uses:` or `permissions` lines, so action pins and permissions are unchanged. The workflow is the same as at ad2fb26, which the reviewer passed (git diff ad2fb26 6b454af -- .github/ is empty). actionlint .github/workflows/ci.yml exits 0, and bash -n on the extracted run block exits 0. Reviewer-23bb6c7 findings S1, S2 and N1 are fixed (the cleanup and sleep now run only between attempts). Checks: git-ro HEAD = 6b454af6ceb21828786c9e18b58187e60250a07c; criteria hash matches. Simulation used fake sudo, apt-get and dpkg on a PATH without the host's ffmpeg, in a mktemp -d folder: no real apt, no root, no network, nothing deleted. Full test suite not run: a workflow-only change.
