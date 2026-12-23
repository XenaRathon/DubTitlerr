# Repair without confidence scores

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #208

## Description

For models without confidence scores, the glossary name check picks lines for repair by default. A setting adds a second local turbo pass and also sends lines where the two disagree.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] With no confidence available, lines with unknown names are still selected for repair.
- [ ] With the cross-check setting on and a GPU, disagreeing lines are also selected; with it off, no second pass runs.
- [ ] Output records which selector picked each repaired line.

## Evidence
