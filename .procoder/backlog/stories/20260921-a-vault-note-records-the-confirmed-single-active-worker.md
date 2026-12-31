# A vault note records the confirmed single active worker host, mergerfs `pfrd` persistence status, the `sdc1` writer finding, and `llama-embed`'s confirmed presence on the 1050 Ti via `nvidia-smi` output.

Status: open
Created: 2026-09-21
Epic: v0-2-0-hardening
Sprint: -
Carried: 014-measurement-timing-compare-t12-on-three-shows-queue-publish — Vault deliverable absent: no storage/host checklist note in the DubTitlerr folder under Xena's Scratchpad. Needs docker ps and nvidia-smi on the live worker host to confirm the single active worker, mergerfs pfrd persistence through the OMV-managed config, the continuous sdc1 writer, and llama-embed back on the 1050 Ti — host access required. (Task 21's code half did ship in 81f8f32 and closed separately as the FFMPEG_TIMEOUT story.)

## Description

Scope S-19 of `.procoder/specs/v0-2-0-hardening.md`: Write a storage/host checklist note: the single active worker confirmed (not assumed), mergerfs `pfrd` persistence through the OMV-managed config, the unexplained continuous writer on `sdc1`, and `llama-embed` confirmed back on the 1050 Ti after any heavy run.

Delivered by Task 21 of `.procoder/plans/v0-2-0-hardening.md` (sprint 014); the task holds the literal test and implementation steps. Done means the criterion below is observably true and the evidence names the command and its output.

## Acceptance criteria

<!-- Each criterion is testable. Check a box ONLY when it is verifiably
     true — the closer will ask for the evidence. -->

- [ ] A vault note records the confirmed single active worker host, mergerfs `pfrd` persistence status, the `sdc1` writer finding, and `llama-embed`'s confirmed presence on the 1050 Ti via `nvidia-smi` output.

## Evidence

<!-- Filled at close time: the commands run and what their output proved,
     one line per criterion. Empty evidence keeps the story open. -->

## Outcome

2026-11-05, user decision (#51); recorded 2026-12-31.

Moved; the vault note was not written. A single active worker was confirmed on 2026-11-05, and the stopped builders on the other two hosts were set to `restart=no` the same day (verified by the operator). The mergerfs `pfrd`, `sdc1` writer and `llama-embed` items moved to the operator's homelab backlog (not DubTitlerr work).
