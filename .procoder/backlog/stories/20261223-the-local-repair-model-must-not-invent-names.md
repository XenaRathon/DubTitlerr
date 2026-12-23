# The local repair model must not invent names

Status: open
Created: 2026-12-23
Epic: glossary-quality
Sprint: -
Issue: #174

## Description

Repair with the local default model inserts names that were not said.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A failing test reproduces an invented name.
- [ ] Repair output adds no name absent from the original line and its audio evidence on the test set.

## Evidence
