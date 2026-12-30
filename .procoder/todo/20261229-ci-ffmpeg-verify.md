# fix: verify the cached ffmpeg before CI runs it

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer)
Owns: .github/workflows/ci.yml, tests/test_ci_ffmpeg_cache.py
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-cicache, branch ci/ffmpeg-cache-verify. Fix the five findings of the post-merge critic review of the static ffmpeg cache in the `review-ui` job (#267, PR #453). C1: a cache hit runs the binaries without checking them. C2: the cache is saved after the npm steps have run. C3: the pin is written twice. C4: the step timeouts leave too little of the job limit. C5: staging is not beside the target, curl does not force HTTPS, and only EXIT is trapped. Only the user can push workflow files, so the branch stays local.

## Acceptance criteria

- [ ] Cached binaries are sha256-checked on a hit and a miss before they run or reach PATH; a mismatch or an extra file falls through to apt.
- [ ] The cache is saved right after a verified extraction, and only then.
- [ ] Each pin value is written once.
- [ ] The ffmpeg steps at their timeout limits still leave the job time for the tests.
- [ ] Downloads stage beside the target over HTTPS only, and clean up on EXIT, INT and TERM.

## Evidence
