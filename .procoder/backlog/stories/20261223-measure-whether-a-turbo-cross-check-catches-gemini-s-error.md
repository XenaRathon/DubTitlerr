# Measure whether a turbo cross-check catches Gemini's errors

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #203

## Description

Repair needs a way to pick suspect lines when the model gives no confidence scores. Disagreement with a second turbo pass is one candidate; it has been measured for Cohere but not for Gemini. Use the stored bake-off transcripts, no GPU and no new API calls.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Precision, recall and share of words flagged are reported for Gemini words flagged by disagreement with turbo, pooled and per source, with intervals.
- [ ] The same figures for wrong glossary names, including wrong names with no word to flag.
- [ ] The report states whether the cross-check is worth building for Gemini, beside the Cohere figures.

## Evidence
