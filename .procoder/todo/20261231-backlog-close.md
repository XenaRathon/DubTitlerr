# chore(backlog): close the v0.2.0 hardening and Buffy epics, correct CHANGELOG claims (#51)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-writer), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: .procoder/backlog/, CHANGELOG.md, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-51, branch chore/backlog-close, from main. Issue #51 (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Do what it lists, using the procoder verbs for backlog changes; if a verb refuses, report it and leave that item. Check each CHANGELOG claim against the code before rewording it, and never claim more than is true. This repository is public. No push.

## Acceptance criteria

- [x] Every point of #51 is done, or named as not done with the reason.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=9253b63d08976c8fbc46667f69fea9330515c81828bd6e956d818606d5279a9e -->

Head: 27947b8f380e0448319deb811ffafb5cc22072b7
Criteria sha256: b5473e3e9d59dc7c01ea2fd4d561da1fa6611a88825136dec49e6e119711a970

- reviewer: dubtitlerr-reviewer; review_sha 6a529a80837707f3a89de0a4880e329697ec393f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-backlog-close/reviewer-6a529a8.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031974649/job/164210362743 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031974649/job/164210363238 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031974649/job/164210363156 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164210624740                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976893/job/164210364426 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364793 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364794 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364437 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364942 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364757 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53031976880/job/164210364906 |

<!-- close-gate:end -->

## Result

**#51 is done except closing four stories and the `v0-2-0-hardening` epic, which `procoder` refused.** Reader: the maintainer reading the backlog and the CHANGELOG. No code changed, nothing pushed.

### Point by point

1. **Stories:** all six carry what #51 asked for.
   - `…a-tracked-issue…`: criterion ticked with evidence and closed (`done 2026-12-31`). verified
   - `…the-release-note-records…`, `…tools-timing-compare…`, `…systemd-analyze…`, `…single-active-worker…`: `## Outcome` added, still `open`. Their criteria were not met, so nothing was ticked, and `procoder backlog` has no drop or supersede verb. Each `close story` printed: `no acceptance criterion is checked`, `1 acceptance criterion(s) unchecked`, `Evidence is empty — record the commands run and what their output proved` (three also printed `the gate is not clean`, from two table-formatting misses in my epic edits, since fixed). **Escalation:** leave them open, or say how they should be closed.
   - `…r-1…`: stays done; wording now says the change landed on `main` as `787a0a7`. verified: `git tag --contains 787a0a7` lists `v0.2.2` and `v0.3.0`.
2. **Epics:**
   - `buffy-release-review-fixes`: Outcome added, closed (`done 2026-12-31`).
   - `v0-2-0-hardening`: Outcome added, **stays open**: `stays OPEN — these stories are not done` (the four above). The closer also warned that the spec's acceptance criteria changed since seeding.
   - `community-glossary-sync`: C-4, C-5 and the #301 note added (7 lines added, 0 removed). It was superseded by `community-sharing` (#218) on 2026-12-23. **Escalation:** copy them into the live epic?
3. **CHANGELOG:** three corrections, 6 lines added, 0 removed.
   - 3a is **worded differently from #51** and dated 2026-12-31. "Planned fix in 0.5.0" is out of date: the loop has written the heartbeat since 0.4.0. verified: no caller of `common.heartbeat` outside tests at `v0.2.0` or `v0.3.0`; `gen_loop.sh` calls it at `v0.4.0`; the 0.4.0 entry says so.
   - 3b: verified that `docs/timing-compare/` does not exist and `specs/timing-compare/tasks.md:87` (T12) is unchecked. I found no record that the reference-lines real-media test has run, and the wording does not say it has.
   - 3c: verified: no `v0.2.1` tag locally or on origin; `787a0a7` is in `v0.2.2`, not in `v0.2.0`.
4. **`code-health-later.md`:** created (roadmap). Line numbers were re-read on current `main`, not copied from #51. `WHISPER_BEAM_SIZE` is now read in seven places, not three.
5. **Sprint-013 test gap:** the gap the retro recorded was mostly filled by `91d7652`.
   - `/healthz` route: `tests/test_review_server.py:2265` and `:2377` go through `Handler.do_GET` with a fake wire, not a socket.
   - `/healthz` writer: `tests/test_healthz_heartbeat.py:172` onwards runs the real `gen_loop.sh`, then `handle_healthz()`. Tests from `tests/test_review_server.py:2116` write their own heartbeat.
   - `HEALTHCHECK`: `tests/test_dockerfile_copy.py:196` checks the Dockerfile text only; nothing runs it.
   - Cookie: the server side is exercised (`tests/test_review_server.py:2308`, `:2359`; `tests/test_review_auth_roles.py:130`). The page script that set the token cookie is no longer in the code (`tests/test_review_classic_pages.py:3` lists it as retired).
   - Locks: the locked page is exercised (`tests/test_review_server.py:2289`, `:2343`); file locks in `tests/test_decisions.py:455` and `tests/test_glossary_lock.py:76`; claim against remove in `tests/test_review_requests.py:1972`. **Still no test of concurrent `review_requests.create()`.**

### Stale or wrong, for the lead

- The same 0.2.0 bullet as 3b also says the S-18 checklist "is verified live" and the S-19 storage/host checklist "is closed". Neither note was written. #51 allows three corrections only, so I left it. Suggested: "**Correction:** the S-18 and S-19 checklists were not written up; S-19's `FFMPEG_TIMEOUT` change did land."
- #51 names a publish-unit task `20261105-publish-unit-image`. The task is `20261214-publish-unit-image` (landed `2c33d40`, first in `v0.4.0`), and the Outcomes cite that one. A `systemd-analyze verify` and timer check on the live host is **unverified**: that task left it to the operator.
- "A-7 retires the order file" is recorded as decided in #51; the text of A-7 does not mention the order file.
- "One active worker, checked 2026-11-05" and the other two hosts' builders being set to `restart=no` come from #51; I did not check either.

### Checks

- `procoder check`: 0 unformatted, 0 unchecked, 0 blocking; two info findings in files this task did not touch (`release.yml:18`, `Dockerfile.builder:68`).
- `python -m pytest -q -n auto`: exit 0; 9525 passed, 2 skipped (counted from the progress dots). Run in parallel, with the worktree's `.venv` linked for the run. It ran before this Result was written and before the commit; `tests/test_public_repo_hygiene.py` was rerun after the commit and passed.

## Review

6a529a8 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-backlog-close/reviewer-6a529a8.json
criteria 2/2 met

1. [I1] `CHANGELOG.md:1128` — info: Deviations from #51 left open for the lead's decision (all explicitly reported and escalated by the coder in the task's Result, none hidden): (1) the four superseded/folded/moved stories and epic v0-2-0-hardening remain Status: open because procoder's close-story controller refused with no ticked criteria and empty evidence and has no drop/supersede verb — closing them requires a user/lead decision (tick & close with honest evidence, or leave open with the Outcome notes). (2) CHANGELOG correction 3a's date was set to 2026-12-31 and its wording updated to past tense ('Fixed in 0.4.0') rather than #51's stale 2026-11-05 'planned fix in 0.5.0' — verified true against the code, and consistent with the workspace rule never to claim more than is true. (3) The S-18/S-19 stale neighbouring claims in the 0.2.0 bullet remain unfixed because #51 allowed only three corrections. (4) `community-glossary-sync` epic was superseded by `community-sharing` on 2026-12-23 while #51 dated its C-4/C-5 decision 2026-11-05.
