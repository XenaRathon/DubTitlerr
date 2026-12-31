# The release note records verification against representative media selected for this purpose (cross-referenced to S-17's 3 shows), not the beta rollout, as evidence.

Status: open
Created: 2026-09-21
Epic: v0-2-0-hardening
Sprint: -
Carried: 015-release-osv-scanner-gap-ledger-and-the-0-2-0-release — OWNER/LIVE — requires representative media on the deployed worker over SSH; no live run happened this sprint and docs/timing-compare/ does not exist, so there is nothing to record

## Description

Scope S-22 of `.procoder/specs/v0-2-0-hardening.md`: Release 0.2.0: bump `pyproject.toml`'s version, finalize the `CHANGELOG.md` `0.2.0` section with a date, run `procoder release 0.2.0` clean, and print (never execute) the tag command.

Delivered by Task 24 of `.procoder/plans/v0-2-0-hardening.md` (sprint 015); the task holds the literal test and implementation steps. Done means the criterion below is observably true and the evidence names the command and its output.

## Acceptance criteria

<!-- Each criterion is testable. Check a box ONLY when it is verifiably
     true — the closer will ask for the evidence. -->

- [ ] The release note records verification against representative media selected for this purpose (cross-referenced to S-17's 3 shows), not the beta rollout, as evidence.

## Evidence

<!-- Filled at close time: the commands run and what their output proved,
     one line per criterion. Empty evidence keeps the story open. -->

## Outcome

2026-11-05, user decision (#51); recorded 2026-12-31.

Superseded; the criterion was not met. The S-17 media run was folded into the reference-lines real-media test. The R-2 live revalidation was dropped (user: the S33 playback symptom fixed itself and was the player, not the dubtitles).
