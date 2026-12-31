# fix(deploy): the publisher service uses the job's lock

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: deploy/, docs/submission-job.md, the publisher image definition if it lacks flock, their tests, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-unit, branch fix/publisher-unit-lock (stacked on fix/publisher-contributed). Escalations 1, 2 and 8 of .procoder/todo/20261230-publisher-contributed.md: deploy/dubtitlerr-publish.service neither mounts the job's state directory nor passes --state-dir, so no lock is taken; docs/submission-job.md "Before going live" still lists closed gaps and never mentions --state-dir; it is unverified that the publisher image has flock. An install that does not use sharing must keep publishing exactly as before (no new required directory or setting). The doc should say what still blocks going live: see issue #487. No push.

## Acceptance criteria

- [ ] The service passes the state directory when the maintainer has set one, and behaves as before when not; a test covers both.
- [ ] flock is shown to exist in the publisher image, or added.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
