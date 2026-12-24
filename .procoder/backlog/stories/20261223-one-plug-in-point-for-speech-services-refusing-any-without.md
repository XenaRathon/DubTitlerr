# One plug-in point for speech services, refusing any without word timestamps

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #204

## Description

Add a single interface that hosted speech services plug into, so each provider is added without rework. A service that returns no word timestamps cannot be used: it is refused with a message saying why, checked with a short clip before any episode is billed.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A provider is added by implementing one interface; the pipeline code does not change per provider.
- [ ] Selecting a service whose test clip returns no word timestamps fails with a clear message and no episode is sent.
- [ ] API keys are read by environment variable name and never logged or written to subtitle, stamp or cache files.
- [ ] Local turbo and audio.cpp behaviour is unchanged.

## Evidence
