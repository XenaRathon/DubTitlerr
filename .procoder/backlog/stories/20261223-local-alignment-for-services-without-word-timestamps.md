# Local alignment for services without word timestamps

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #214

## Description

Accept services that return text only by working out word timings locally with a small alignment model. The user is told by a popup that an alignment model is needed.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A text-only service can be used and its subtitles are timed within a measured, published error.
- [ ] A popup tells the user an alignment model is needed before it is used.
- [ ] Without the alignment model the service is still refused with a clear message.

## Evidence
