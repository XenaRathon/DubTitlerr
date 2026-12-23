# Any OpenAI-compatible transcription endpoint

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #212

## Description

Let users point DubTitlerr at any OpenAI-compatible transcription endpoint, hosted or self-hosted. Endpoints without word timestamps are refused by the plug-in point.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A user can set URL, key variable and model, and the test clip decides whether it is usable.
- [ ] Private and loopback addresses are handled under the same URL safety rules as other connections.
- [ ] Cost is shown as unknown unless the user enters a price, and the spending limit says it cannot be enforced then.

## Evidence
