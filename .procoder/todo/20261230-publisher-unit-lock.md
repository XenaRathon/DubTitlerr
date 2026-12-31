# fix(deploy): the publisher service uses the job's lock

Status: closed 2026-12-31
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: deploy/, docs/submission-job.md, the publisher image definition if it lacks flock, their tests, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-unit, branch fix/publisher-unit-lock (stacked on fix/publisher-contributed). Escalations 1, 2 and 8 of .procoder/todo/20261230-publisher-contributed.md: deploy/dubtitlerr-publish.service neither mounts the job's state directory nor passes --state-dir, so no lock is taken; docs/submission-job.md "Before going live" still lists closed gaps and never mentions --state-dir; it is unverified that the publisher image has flock. An install that does not use sharing must keep publishing exactly as before (no new required directory or setting). The doc should say what still blocks going live: see issue #487. No push.

## Acceptance criteria

- [x] The service passes the state directory when the maintainer has set one, and behaves as before when not; a test covers both.
- [x] flock is shown to exist in the publisher image, or added.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=8cea379c7eb22befce1eaea67404af091b7cf56f93f090e0c4b87a78ee100187 -->

Head: 386c99379d2a732b741aba591a95bdba98485666
Criteria sha256: 2f6b2f22640e3887099d0eb4088ff9ebd2a301d92c81b83b0e16c165053fc440

- reviewer: dubtitlerr-reviewer; review_sha 386c99379d2a732b741aba591a95bdba98485666; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-publisher-unit-lock/reviewer-386c993.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897615086/job/163764448777 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897615086/job/163764448740 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897615086/job/163764448557 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163764607559                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618318/job/163764454285 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454643 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454556 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454822 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454697 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454615 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52897618319/job/163764454305 |

<!-- close-gate:end -->

## Result

All three criteria are met. Committed on `fix/publisher-unit-lock`, not pushed. The unit has not been run under real systemd and Docker (the Docker daemon is down here).

### What changed

- `deploy/dubtitlerr-publish.service`: new optional `SUBMISSION_STATE_DIR` (default empty). When set, the directory is mounted at `/state` and the script gets `--state-dir /state`. `ExecStart` now goes through `/bin/sh -c`, because systemd cannot add arguments only when a variable is set.
- The mount is `--mount`, not `-v`: a mistyped path then stops the run instead of locking a new empty directory.
- `tests/test_deploy_publish_unit.py`: the tests now run the unit's command with a stub docker and check the argv it receives.
- `docs/submission-job.md`: the closed gaps are gone, #487 is named as the blocker, and a new section explains the setting.
- `changelog.d/publisher-unit-lock.md`: the addition and the contract change.

### Evidence

- **Service, set and unset:** `test_without_a_state_directory_docker_gets_what_it_always_got` compares the whole argv with the old one; it passed before the unit changed and passes now. `test_a_state_directory_is_mounted_and_passed_to_the_script` (including a path with spaces and shell characters) and the default-order test failed first, then passed. `systemd-analyze verify` on the service: exit 0.
- **flock:** `/usr/bin/flock` (mode 755) is in the base layer of `ghcr.io/xenarathon/dubtitlerr:latest` (built 2026-12-30), read from the registry. No whiteout of it in the layers read; the two large layers (3.0 GB and 1.5 GB) were not read. No image change.
- **Gate:** `procoder check`: 0 blocking.
- **Suite:** fresh Python 3.13 environment with `pytest`, `pytest-xdist`, `pysubs2`, `jellyfish`, 8 workers: 9247 tests, 0 failures, 0 errors, 7 skipped. That run was before the last doc-only commit.
- In the shared `DubTitlerr/.venv`, `test_hostile_or_oversize_input_is_refused_and_the_queue_moves_on` errors with `Argument list too long: 'git'` (recorded by the previous task as also on its base commit). The first gate run, without the fresh environment on `PATH`, stopped at its 10-minute test limit.

### Escalations

1. Outside `Owns:`: `docs/AGENT-GUIDE.md` describes the publish unit and its settings but not `SUBMISSION_STATE_DIR`.
2. To take effect, the host needs the new unit installed, an image whose script knows `--state-dir`, and the variable set. Setting it with an older image stops publishing with `unknown argument`.
3. #487 still blocks `--publish`.

## Review

00bcb6f reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-publisher-unit-lock/reviewer-00bcb6f.json
criteria 3/3 met

386c993 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-publisher-unit-lock/reviewer-386c993.json
criteria 3/3 met
