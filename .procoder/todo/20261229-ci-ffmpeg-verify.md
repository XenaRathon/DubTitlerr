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

## Result

C1 to C5 are fixed on `ci/ffmpeg-cache-verify`. Nothing is pushed, so the workflow has not run on GitHub.

### What changed

- `.github/workflows/ci.yml`, `review-ui` job only:
  - C1: the PATH step checks both binaries' sha256 before running either. It also rejects a directory holding anything else, so a cache cannot add its own `npm` or `node` to PATH. On rejection it removes the directory, warns, and apt installs ffmpeg.
  - C2: `actions/cache` is split into `restore` and `save`. Save runs right after the download step, only when that step succeeded.
  - C3: tag, version and the three sha256 values are in the job's `env`.
  - C4: download limit 5 to 3 minutes, `--retry 1 --max-time 60`, restore and save limited to 2 minutes each, job limit 15 to 25.
  - C5: staging beside the target, `--proto '=https' --tlsv1.2`, traps for EXIT, INT and TERM.
- `tests/test_ci_ffmpeg_cache.py`: runs the two step scripts under `bash -e` with stand-in binaries, and checks step order, pins and time limits.

### Evidence per criterion

- Red then green: before the change `pytest tests/test_ci_ffmpeg_cache.py` had 7 failures and 2 passes. After it, that file and the hygiene tests gave 16 passed.
- Verified before use: the pinned tarball was downloaded and its sha256 matches the release's `checksums.sha256`. The binary pins come from that tarball. Running the two step scripts locally with the real pins and a scratch `HOME`: download passed all three checks, both binaries reached PATH; after one byte was appended to `ffmpeg`, the check reported FAILED, PATH stayed empty and the directory was removed.
- Save after verification: `test_cache_is_saved_right_after_a_successful_download`; a wrong binary pin leaves nothing to cache.
- Pin written once: `test_each_pin_is_written_once`.
- Time limits: restore, download, save and apt total 2+3+2+8 = 15 of 25 minutes. Three earlier `review-ui` runs took 4.5 to 5.7 minutes in total (`gh run view`).
- Staging and traps: sending INT and TERM to the download script's process group during a stalled `curl` exited 130 and 143 and left no staging directory. A signal sent to the shell alone waits for the running command to finish.
- `actionlint` exit 0; `pytest` 8501 passed, 1 skipped; `ruff check .` passes; `procoder check` 0 blocking.

### Escalations

- Restore and save cannot run locally. After the push, the first run should show a miss, a download and a save. A later run that can see that cache should show a hit, both binaries `OK`, and apt skipped.
- A cache entry that fails verification stays: a hit skips the download, so every run warns and uses apt until someone deletes the entry.
- The check covers `~/.local/ffmpeg`, not what the cache action's own extraction might write elsewhere. Saving before any npm code runs is the protection against that.
- C6, not changed: `actions/cache` v4.3.0 runs on Node 20, and `actions/checkout` here lacks `persist-credentials: false`. Whether the pinned release is November's last autobuild is unverified.
- No changelog fragment: CI only, nothing a user sees.
