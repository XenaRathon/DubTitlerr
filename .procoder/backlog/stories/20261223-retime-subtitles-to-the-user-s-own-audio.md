# Retime subtitles to the user's own audio

Status: open
Created: 2026-12-23
Epic: community-sharing
Sprint: -
Carried: 017-use-what-others-already-made — not in 0.6.0: exact-match downloads work without it (user, 2026-12-27)
Issue: #222

## Description

A retime button for one or several episodes, and automatic retiming of a downloaded subtitle whose running time does not quite match. Check existing tools (ffsubsync, alass) and their licences before writing our own.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] The button retimes selected episodes and keeps the original recoverable.
- [ ] A downloaded near match is retimed automatically before use.
- [ ] Signs and songs move with the dialogue.
- [ ] A retime that does not converge is refused and reported.

## Evidence
