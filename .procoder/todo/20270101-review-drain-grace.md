# fix(run): give the review server its full drain on a container stop

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4: free, knows the supervisor from #440), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: container_run.sh, tests/ (soft-stop tests), changelog.d/review-drain-grace.md
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-drain, branch fix/review-drain-grace (from origin/main). Since PR #511, `kill_child` in container_run.sh SIGKILLs a child 8 s (40 ticks) after TERM. The review server drains in-flight writes for up to `SHUTDOWN_DRAIN_S` = 10.0 s (review_server.py:3177, :3238), so a save or Apply still running at 8 s is now cut off. In v0.5.6 the soft-stop path let that drain finish (it waited up to 75 s for review_pid). This blocks the 0.5.7 release.

Fix: the review server loop gets a kill deadline comfortably above its drain; the other loops keep theirs. Keep the guarantee #440 added: a child that ignores TERM is still killed and the supervisor exits. Change nothing else in the stop path. Do not edit docs/ or CHANGELOG.md (the release branch owns the wording); add a changelog fragment only.

## Acceptance criteria

- [x] On a container stop, a review server that needs 10 s after TERM to exit is not killed; a test fails without the fix.
- [x] A review server child that ignores TERM is still killed and the supervisor exits, within a bound the test asserts.
- [x] The other loops' kill deadline is unchanged.
- [x] `procoder check` has no blocking finding and the soft-stop tests pass.

## Evidence

<!-- close-gate:begin sha256=7a062a809ebcae1deb9981e6eac6c939ea2874e072ea222ba3307648803f1322 -->

Head: 9008a4bf63229476618775bb05f214679e19844f
Criteria sha256: 2307533f966ecbda00f529c16bb41c2359630cafb6746287fc65628a776fb5f1

- reviewer: dubtitlerr-reviewer; review_sha 9008a4bf63229476618775bb05f214679e19844f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-review-drain-grace/reviewer-9008a4b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 9008a4bf63229476618775bb05f214679e19844f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-review-drain-grace/critic-9008a4b.json; findings: 0 blocker, 0 should-fix, 1 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131252840/job/164528046116 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131252840/job/164528046406 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131252840/job/164528046330 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164528229633                         |
| github-advanced-security        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131262269/job/164528076566 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528049299 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528049106 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528049183 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528049016 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528048794 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53131254454/job/164528049153 |

<!-- close-gate:end -->

## Result

On a container stop the review server now gets 13 s after TERM, up from 8 s, so its 10 s drain of writes in flight can finish. The merge loop still gets 8 s. Committed on `fix/review-drain-grace`; not pushed.

### What changed

- `container_run.sh`: `kill_child` waits `kill_ticks` (default 40); the review loop sets 65. Comments updated. The supervisor's 75-tick (15 s) safety net and the rest of the stop path are unchanged.
- `tests/test_soft_stop.py`: new drain test; the deaf-child test now asserts a lower and upper bound per loop, and is renamed because the review cases exceed 10 s.
- `tests/test_review_sigterm.py`: fails if the review loop's 13 s no longer exceeds `SHUTDOWN_DRAIN_S` and the exit around it.
- `changelog.d/review-drain-grace.md`: the fragment, under `### Changed`. The 8 s cut-off came with #511 and was never released, so the release owner may drop the line.

13 s is above the server's longest exit by reading `review_server.serve()`: 0.5 s poll, 10 s drain, two thread joins of 1 s each.

### Evidence

1. A server needing 10.5 s after TERM is not killed: `test_supervisor_lets_the_review_server_finish_its_drain_on_a_container_stop`, failing before the change.
2. A review server that ignores TERM is killed and the supervisor exits in 12 to 15 s, on container stop (rc 0) and when `gen_loop` dies (rc 7). Both failed before the change on the lower bound.
3. A merge child that ignores TERM is still killed in 7.5 to 10 s.
4. `pytest -n auto`: 9616 passed, 2 skipped; `test_soft_stop.py` and `test_review_sigterm.py` three more times: 34 passed each; `procoder check`: 0 blocking; `shellcheck` and `shfmt -d container_run.sh` clean.

### Escalations

1. **Docker's default 10 s stop grace is still shorter than the drain** (by reading, not run). Under a plain `docker stop`, or any compose file or host template without a longer grace, Docker kills the container at 10 s, so a write that needs the full drain can still be cut off. The supplied `compose.yaml` sets `stop_grace_period: 15m`. This also means a review server that ignores TERM now outlasts the default grace (13 s, was 8 s); #440's 10 s test bound no longer holds for the review cases.

## Review

9008a4b reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20270101-review-drain-grace/reviewer-9008a4b.json
criteria 4/4 met

9008a4b critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-review-drain-grace/critic-9008a4b.json
criteria 4/4 met

1. [N1] `tests/test_review_sigterm.py:408` — nit: `assert "kill_ticks=65" in src` checks raw file text including comments rather than the stripped non-comment `lines` list already built at line 400. A commented-out or prose mention of `kill_ticks=65` would satisfy this assertion even if the live assignment were lowered.
2. [N2] `tests/test_soft_stop.py:340` — info: The deaf-review cases assert `12 <= elapsed < 15`, and `65 x sleep 0.2` measured 13.083 s under idle bash here (~1.9 s headroom). Under heavy CI load or a slower shell where each fork adds >30 ms, `< 15` (and PID 1's 15 s safety net at container_run.sh:215) could become tight. dash is not installed here, so dash loop overhead in the image is unverified.
3. [N3] `container_run.sh:215` — info: The task description says v0.5.6 waited 'up to 75 s' for `review_pid`, whereas pre-#511 `git show d95717fa^1:container_run.sh` actually waited 75 ticks of 0.2 s (15 s), matching the comment and log line `review server still alive after 15s`. Code and changelog fragment (`10 s` drain, `13 s` kill, `15 minutes` in `compose.yaml`) are accurate.
4. [N4] `tests/test_review_sigterm.py:294` — info: `reviewer-9008a4b.json` reports '34 passed' for `tests/test_soft_stop.py` + `tests/test_review_sigterm.py`; in this sandbox `pytest -rs` ran 33 passed and 1 skipped (line 294: user/PID namespaces with `unshare` unavailable here).
