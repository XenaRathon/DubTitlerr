# Apply glossary flags on a second signal

Status: open
Created: 2026-12-23
Epic: glossary-quality
Sprint: -
Issue: #232

## Description

A flagged entry is changed in the shared glossary without maintainer review once another install flags it or the show's wiki disagrees with it. Verified entries are never removed automatically.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] One report alone changes nothing shared.
- [ ] A second independent report or a wiki disagreement applies the change, recorded and reversible.
- [ ] Human-verified entries are never removed automatically.

## Evidence
