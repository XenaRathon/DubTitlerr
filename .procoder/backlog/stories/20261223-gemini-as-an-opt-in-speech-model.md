# Gemini as an opt-in speech model

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #207

## Description

Offer gemini-transcribe-1 as a hosted speech model. It is run without a word list, because with one it returns no word timestamps. The setting states that episode audio leaves the machine and shows the cost per episode.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Gemini can be selected in Settings with a key and produces subtitles through the normal pipeline.
- [ ] The setting states that audio is sent to Google and shows an estimated cost per 22-minute episode.
- [ ] Looped or truncated replies are detected and handled by the failure setting, never silently written.
- [ ] It is not the default for anyone who has not chosen it.

## Evidence
