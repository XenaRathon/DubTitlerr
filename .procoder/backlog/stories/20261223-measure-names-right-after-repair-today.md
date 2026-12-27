# Measure names right after repair today

Status: open
Created: 2026-12-23
Epic: glossary-quality
Sprint: 018-0-6-0-step-1-measure-name-accuracy-show-all-lines-checked
Issue: #229

## Description

Measure the finished-subtitle name accuracy of the current pipeline on the test set, so later glossary fixes are compared against it.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Names right, wrong names and names added by repair that were not spoken are reported per source and pooled.
- [ ] The measurement is a script that can be rerun after each fix.

## Evidence
