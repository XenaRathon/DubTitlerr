# Cohere default test on finished subtitles

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #178

## Description

Cohere replaces turbo as the default only if, run through the whole pipeline at default settings, its finished subtitles have fewer wrong words and wrong names after repair than turbo's, its typical timing error is within 50 ms of turbo's, and it fits a 6 GB card.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Both models are run end to end at default settings on the test set.
- [ ] Wrong words and wrong names after repair, timing error and peak GPU memory are reported for both.
- [ ] The default changes only if every condition holds; otherwise the result and the gap are recorded.

## Evidence
