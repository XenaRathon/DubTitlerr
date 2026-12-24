# Spending limit and cost estimate for hosted services

Status: closed 2026-12-24
Created: 2026-12-23
Epic: speech-model-choice-and-confidence
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #205

## Description

A monthly spending limit protects against surprise bills. It is on by default at a small amount (about $5) and each user sets their own amount in Settings; they can raise it or turn it off. The estimated cost is shown before a large sweep.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] Settings has a monthly limit a user can change or turn off; the default is about $5.
- [ ] No request is sent once it would take the month's estimated spend over the limit, including after restarts and across concurrent loops.
- [ ] Before a sweep the dashboard or log shows the estimated cost and how many episodes fit under the limit.
- [ ] Retries and failed requests that may be billed count towards the limit.

## Evidence
