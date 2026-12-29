# feat: split editor core (part 1 of 3)

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: split_edit.py (new), tests/test_split_edit.py (new), Dockerfile.builder, Dockerfile, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-split, branch feat/split-editor-core. GitHub issue #308 with all its decision comments (gh issue view 308 --comments). Part 1 is pure logic in a new module; part 2 (storage, apply, API) and part 3 (page) come later. Do not edit review_apply.py, review_server.py, repair.py, decisions.py (open branches change them); read them to match how cards, card limits (line length, line count, characters per card; a person's correction may exceed reading speed) and word timings are represented.

Provide: (1) split one card into two or more parts, each with its own text and times, using the card's time plus the silent gap on either side, never overlapping a neighbour; split points and times prefilled from word timings and caller-adjustable. (2) Move a word or two from a card to the previous or next card; the time boundary between those two cards moves with the words, no other card changes, and the joined card must still meet the limits. (3) Validation that returns which rule fails, for the page to show. In Result, propose how part 2 should store these edits (keyed like removals and one-card corrections, by episode, card timing and text), how they survive a re-run, and how they interact with the "fully reviewed" mark. A new module must be listed in the Dockerfiles that copy modules.

## Acceptance criteria

- [ ] Split and word-move functions with tests covering gaps, neighbours, limits and missing word timings.
- [ ] `procoder check` has no blocking finding.

## Evidence
