# Word times past the end of the audio must not crash the episode

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #216

## Description

A speech service can return word times beyond the audio duration. `reflow.time_cards()` then raises `CascadeInfeasible` and the episode gets no subtitle. Pulled into sprint 016 (2026-12-23) to land before Gemini (#207).

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A failing test reproduces the crash before the fix.
- [ ] Word times past the audio end are brought inside it, or the tail card handled, without dropping, changing or reordering words.

## Evidence
