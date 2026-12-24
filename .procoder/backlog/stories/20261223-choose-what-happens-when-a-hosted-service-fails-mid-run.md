# Choose what happens when a hosted service fails mid-run

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #206

## Description

When a hosted service is busy, out of credit or over the spending limit: by default the episode is left undone, retried on a later sweep and the reason shown. A setting allows falling back to local turbo instead.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] By default a failed episode gets no subtitle, is retried on a later sweep and its reason is visible on the dashboard.
- [ ] With the fallback setting on, the episode is transcribed with local turbo and records that it was.
- [ ] A different model is never used without the setting being on.

## Evidence
