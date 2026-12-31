# fix(deploy): the publisher service uses the job's lock

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: deploy/, docs/submission-job.md, the publisher image definition if it lacks flock, their tests, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-unit, branch fix/publisher-unit-lock (stacked on fix/publisher-contributed). Escalations 1, 2 and 8 of .procoder/todo/20261230-publisher-contributed.md: deploy/dubtitlerr-publish.service neither mounts the job's state directory nor passes --state-dir, so no lock is taken; docs/submission-job.md "Before going live" still lists closed gaps and never mentions --state-dir; it is unverified that the publisher image has flock. An install that does not use sharing must keep publishing exactly as before (no new required directory or setting). The doc should say what still blocks going live: see issue #487. No push.

## Acceptance criteria

- [ ] The service passes the state directory when the maintainer has set one, and behaves as before when not; a test covers both.
- [ ] flock is shown to exist in the publisher image, or added.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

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
