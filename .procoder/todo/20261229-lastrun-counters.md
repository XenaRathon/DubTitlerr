# fix: lastrun word counters

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: generate.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-lastrun, branch fix/lastrun-counters (from origin/main). Fix GitHub issues #404 (read each with gh issue view). Each fix lands with a test that fails without it; performance fixes report a before/after timing on a small input. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [x] The issues are fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=624ee0cbc2d9582831faa60d76fa7d149d04bcb2b6374bb765961296a16ea338 -->

Head: 878357b20c0595df8729e3147ac8c3b9ff70ac72
Criteria sha256: 29ffd58e0f43c6a64147ae7f8fe9b8c9720d15f7ac1c6e5169d7b670fde7b34d

- reviewer: dubtitlerr-reviewer; review_sha 878357b20c0595df8729e3147ac8c3b9ff70ac72; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-lastrun-counters/reviewer-878357b.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: dubtitlerr-critic; review_sha 878357b20c0595df8729e3147ac8c3b9ff70ac72; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-lastrun-counters/critic-878357b.json; findings: 0 blocker, 0 should-fix, 3 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583463379/job/162706135801 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583463379/job/162706136454 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583463379/job/162706136353 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162706540503                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706146016 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706146094 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706145572 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706146176 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706146835 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52583469101/job/162706146061 |

<!-- close-gate:end -->

## Result

Done, committed as `97be5955`, `6e2682dc` and `58f57601` (the fix for critic C1 on `32db8e26`). Issue #404 was already closed: `e3c88689`, on main, added the counter plumbing. One gap remained, which this commit fixes. A stale-version, missing or unreadable `words.json` sends an episode to transcription, and `lastrun.json` reported 0 for it. It is now counted only when transcription runs: a preflight skip, a failed or crashed WAV extraction and a failed batch preparation count nothing.

### What changed

- `generate.py`: `_routed_words_stats()` reads the cache before transcription overwrites it; the single and batch loops add the result to the totals only for a transcribed episode (the batch loop checks `results_pre`, the single loop `_ASR_STARTED`, which `process()` sets just before it calls the model). The batch loop reads before the first prefetch, because preflight parks a superseded `words.json`. A first transcription counts nothing.
- `tests/test_generate.py`: real-routing tests for a version mismatch, an absent cache and an unreadable cache.
- `tests/test_generate_batch.py`: real-routing version-mismatch tests for the batch loop, one with the real preflight that parks `words.json`.
- Both test files: never-transcribed cases (`-k never_transcribed`): no-eng-dub and extract-failed in both loops, a raising extraction in the single loop.

### Evidence per criterion

All runs used `PYTEST_XDIST_AUTO_NUM_WORKERS=8` and `PATH=/home/xena/work/dubtitlerr/DubTitlerr/.venv/bin:$PATH`.

- Issue fixed with tests (verified): before the fix, `pytest tests/test_generate.py tests/test_generate_batch.py -k real_routing` failed all 4 tests with the counter at 0. `-k real_preflight` then failed the same way for a batch version bump until the second commit. For C1, `pytest tests/test_generate.py tests/test_generate_batch.py -k never_transcribed` failed all 5 new tests on the counter before `58f57601`. With it, the full `pytest` run exits 0.
- No blocking finding (verified): `procoder check` exits 0, `0 unformatted, ... (0 blocking)`.
- The full run prints `IndexError` thread warnings from `tests/test_repair_transport_retry.py:267`, a file this branch does not touch (see Escalations).
- Not a performance fix, so there is no before/after timing. Each episode on the transcribe list now gets one extra `words.json` read.

### Notes

- This worktree's own `.venv` has no pytest or pysubs2. With `uv run pytest`, or plain `pytest` without the `PATH` above, 3 tests fail: two deeply-nested-JSON tests and the publisher stdin test. The same 3 failed under `uv run` on an export of the unchanged HEAD `54ce2119`.
- `words_missing` can count one episode twice: once for an absent expected cache, and again if writing the new `words.json` fails.
- No changelog edit: `changelog.d/` is outside `Owns:`, and `changelog.d/asr-failures.md` already says these counters are reported.

### Escalations

- Critic C2, not fixed: the counter read can create an empty directory under `OUTPUT_ROOT` for a skipped episode, through `common.read_words` calling `out_for`. The fix is in `common.py`, outside `Owns:`.
- Critic C3, not fixed (pre-existing): a `words.json` holding non-object JSON such as `[]` raises in `common.read_words`, also outside `Owns:`.
- `tests/test_repair_transport_retry.py:267` raises `IndexError` in a server thread during the full run. The tests still pass.
- `with-secret GH_TOKEN=GITHUB_PAT` returned 403 for this seat. I read #404 through GitHub's public API without credentials.
- Lead's call: an episode re-transcribed for `words_config_mismatch` or `words_video_mismatch` still shows nothing in `lastrun.json`, which has no field for either. #404 says "mismatched"; I added no new field.
