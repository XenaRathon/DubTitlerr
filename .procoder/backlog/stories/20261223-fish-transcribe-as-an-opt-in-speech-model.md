# Fish Transcribe as an opt-in speech model

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #210

## Description

Add Fish through the plug-in point. Its word timings carry no punctuation, so punctuation is carried over from the response text. Its terms limit free use to non-commercial; say so in the setting.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Fish can be selected and produces punctuated subtitles through the normal pipeline.
- [ ] Cost, the audio-leaves-the-machine notice and the licence limit are shown.
- [ ] Vocabulary limits are respected and what was dropped is logged.

## Evidence
