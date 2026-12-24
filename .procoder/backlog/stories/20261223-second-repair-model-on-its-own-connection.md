# Second repair model on its own connection, for escalation only

Status: open
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: -
Issue: #240

## Description

Let a cheaper main repair model escalate doubtful repairs to a stronger model on another connection.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] The second model can use a different connection (URL, key name, model).
- [ ] The trigger can be narrowed so only doubtful repairs are escalated, and the number is logged per episode.
- [ ] Hosted calls count against the spending limit where a price is known.
- [ ] With no second model set, behaviour is unchanged.

## Evidence
