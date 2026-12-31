# v0-2-0-hardening

Status: open
Created: 2026-09-21
Spec: v0-2-0-hardening @ b0d444793550

## Description

v0.2.0 hardening: the pipeline fails closed instead of stamping failed stages, the review server's posture matches its docs, decoder provenance is recorded and compared, timing-compare gets its go/no-go, and every live-host fact is written down before a sweep runs. Sprints 010-015 in `.procoder/plans/v0-2-0-hardening.md`.

Seeded from .procoder/specs/v0-2-0-hardening.md — one story per acceptance criterion.

## Outcome

2026-11-05, user decision (#51); recorded 2026-12-31. Every commit named below is an ancestor of `v0.2.0`.

| Sprint                     | Where it went                                                                                                   |
| -------------------------- | --------------------------------------------------------------------------------------------------------------- |
| 010, ground truth          | Landed (`08fa1be`, stories closed in `47450be`).                                                                |
| 011, fail closed           | Landed (`258e50a`).                                                                                             |
| 012, provenance and policy | Landed (`38f9ed4`, `21e2656`).                                                                                  |
| 013, posture and liveness  | Landed (`6cce3ea`, tests ported in `91d7652`). No loop wrote the heartbeat until 0.4.0.                         |
| 014, measurement           | `FFMPEG_TIMEOUT` default (`81f8f32`), tasks.md reconciliation (`f75bb55`) and S&S prototype (`d604337`) landed. |
| 015, release               | `uv.lock` scan (`0e9a1f1`) and release preparation (`8acc889`) landed.                                          |

Carried items:

- osv-scanner gap (S-21): done, recorded in azrtydxb/procoder#301.
- Release verification note (S-22): superseded. The S-17 run was folded into the reference-lines real-media test, and the R-2 live revalidation was dropped.
- Three-show timing-compare run (S-17): folded into the reference-lines real-media test. Phase-1 timing gating is dropped as a separate goal.
- Queue and publish note (S-18): moved to the publish-unit task (`20261214-publish-unit-image`) and `community-glossary-sync`; the order-file drift check is dropped (A-7).
- Storage and host note (S-19): single active worker confirmed; the other host items moved to the operator's homelab backlog.
