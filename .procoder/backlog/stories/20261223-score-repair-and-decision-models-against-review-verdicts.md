# Score repair and decision models against review verdicts

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #238

## Description

Human review verdicts are a measured reference for repair and decision models and prompts.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A script reports how often repair was accepted, rejected or corrected, by kind of change, and how often a turned-down repair was wanted.
- [ ] Another model or prompt can be run on the same lines and compared.
- [ ] Reports hold counts only, no subtitle text.

## Evidence
