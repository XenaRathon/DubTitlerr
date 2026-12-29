# fix: review server request dir, classic pages and list performance

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_server.py, review_requests.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-reviewperf, branch fix/review-server-perf (from fix/review-queue). Fix GitHub issues #400, #402, #391 and #393 (read each with gh issue view). Each fix lands with a test that fails without it; performance fixes report a before/after timing on a small input. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [x] The issues are fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=303bf2347ac90b55005fbcd85a9042573369c4e3f1ed0c8b957d49311bf7d15e -->

Head: ef6e954c0562a757be8e617456a045e48332223a
Criteria sha256: 29ffd58e0f43c6a64147ae7f8fe9b8c9720d15f7ac1c6e5169d7b670fde7b34d

- reviewer: dubtitlerr-reviewer; review_sha ef6e954c0562a757be8e617456a045e48332223a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-review-server-perf/reviewer-ef6e954.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha ef6e954c0562a757be8e617456a045e48332223a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-review-server-perf/critic-ef6e954.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592685523/job/162737976904 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592685523/job/162737976257 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592685523/job/162737976638 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162738471382                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737992292 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737992504 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737991919 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737992277 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737992480 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52592692054/job/162737992296 |

<!-- close-gate:end -->

## Result

All four issues are fixed, each with tests that failed before the fix. The full suite passes (7782 passed, 1 skipped; see the intermittent failure under Escalations) and the gate has no blocking finding.

### What changed

- `review_requests.py`: the requests folder and schedule file default under `CONFIG_DIR`; an empty variable counts as unset (#400).
- `review_server.py`: one verdict scan per show per list request (#391); classic-page fixes (#402); forced, single-flight library refresh (#393).
- `tests/`: new `test_review_config_dir_paths.py`, `test_review_list_scaling.py`, `test_review_classic_scripts.py`, `test_review_warm_refresh.py`; two edits in `test_review_server.py`.

Commits: `f4257b93`, `95ff16d5`, `6732a959`, `dec8eefe`, `272d2414`.

### Evidence by issue (verified)

- **#400:** `test_review_config_dir_paths.py` compares the server's paths with the ones `gen_loop.sh`'s own lines resolve. Red: 2 failed, then 1 more for the empty-variable containment check. Green now.
- **#391:** `test_review_list_scaling.py` counts store scans and checks the counts and shared rows. Red: 3 scans where 1 was expected. `handle_index`, 457 episodes (229 pending), best of 5:

  | Decisions | Before    | After   |
  | --------- | --------- | ------- |
  | 0         | 6.6 ms    | 6.7 ms  |
  | 1,000     | 31.0 ms   | 7.0 ms  |
  | 5,000     | 222.9 ms  | 8.6 ms  |
  | 20,000    | 2254.1 ms | 16.1 ms |

  The remaining growth includes reading the store itself (5.1 ms at 20,000). `unresolved.undecided` still owns the rule.

- **#402:** decision taken: **fix, not retire** (retiring needs README changes outside `Owns:`). Red: the `/shared` script did not parse under `node --check` or run, and `GET /` raised `UnicodeEncodeError`. Green: all three page scripts parse; `/shared`'s Save runs against a DOM stub and the route accepts what it posts; sorting stays inside each show; the index is served over HTTP and its link opens the non-UTF-8 episode. Opening it also needed the review-record key to accept that name. The stub is not a real browser.
- **#393:** `test_review_warm_refresh.py` runs the real warm loop on a simulated clock (slow and fast walks, slow queue reads): no expiry between refreshes, no request walks or waits, and the walk interval stays bounded. Also: concurrent cold requests share one walk, and a write during a refresh is not overwritten. Red: 7 failed, then 2 more for the slow-queue cases. Real-thread run with a 1.5 s walk and TTL scaled down to seconds, 30 s of requests: before, 6 of 210 waited on a walk (max 1500 ms); after, 0 of 300.

Behaviour to know for #393: while the warm thread is working, requests get the current list even past its expiry. A new episode appears on the next refresh, one walk-derived TTL plus one refresh after the last.

### Gate

- `procoder check --paths-from <the 7 changed files>`: 0 blocking, 0 unformatted (plain `procoder check` sees no files once committed).
- `ruff check .` and `ruff format --check` on the changed files: pass. `ruff format --check .` flags 8 files this branch does not change.
- The one skipped test needs `--run-gcp-stt` (paid live call).

### Escalations

1. **Changelog fragment (outside `Owns:`).** The agent guide asks for `changelog.d/<slug>.md` for a user-visible change. Suggested `### Fixed` bullets: request queue and schedule follow `CONFIG_DIR`; classic `/shared` Save works; a non-UTF-8 file name no longer breaks the classic index; the episode list stays fast with many verdicts; requests no longer wait on a library walk during refresh.
2. **Verdicts on a non-UTF-8 episode cannot be saved** (verified): "the decisions could not be saved". A `/shared` ruling on a line it shares fails too, for the whole show's batch. Likely cause: the UTF-8 write in `decisions.save`.
3. **Episode page fails for a file name containing `?`** (verified, same on base `b443e453`): `handle_episode` raises `ValidationError: episode_key is not a safe public path`. `#` and `\` are rejected by the same check (unverified by run). Real titles contain `?`; worth its own issue.
4. `review_status.py:104` has the same per-episode verdict scan as #391.
5. `settings_registry.py:185-186` still lists `/config/requests` and `/config/schedule.json` as fixed defaults.
6. `tests/test_review_server.py::test_an_unset_token_is_generated_persisted_0600_and_required` failed twice in combined runs: `resolve_token` returns a process-wide token left by an earlier test without writing the file. The test now resets it. Not reproduced on the base commit.
7. `tests/test_asr_gemini.py:855` failed once in a full run, then passed alone and in the next full run. Untouched by this branch.
