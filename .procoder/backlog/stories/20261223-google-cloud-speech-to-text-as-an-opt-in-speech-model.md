# Google Cloud Speech-to-Text as an opt-in speech model

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #211

## Description

Add Google Speech-to-Text V2 through the plug-in point. Needs a service account and a storage bucket; setup must be documented.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] It can be selected and produces subtitles through the normal pipeline.
- [ ] Uploaded audio is deleted after transcription.
- [ ] Setup, cost and the audio-leaves-the-machine notice are documented and shown.

## Evidence
