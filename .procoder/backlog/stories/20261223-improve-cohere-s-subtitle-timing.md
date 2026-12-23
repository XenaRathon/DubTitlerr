# Improve Cohere's subtitle timing

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #213

## Description

Cohere through audio.cpp makes fewer errors than turbo but its word timings are less accurate (about 772 ms typical error against 606 ms on the test set).

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] The cause of the timing gap is measured.
- [ ] On the test set, Cohere's typical start-time error is within 50 ms of turbo's.

## Evidence
