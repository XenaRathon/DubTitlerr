# State store: SQLite-backed episode state, ported from the SaxxyToo fork

Status: open
Created: 2026-12-24
Sprint: 017-use-what-others-already-made
Issue: #255

## Description

SQLite state store reimplemented on main with credit to SaxxyToo/DubTitlerr, keyed by library-root-relative path. Design first, then test-first stories.

## Acceptance Criteria

- [ ] An existing library upgrades without re-transcribing anything.
- [ ] Moving the library root keeps history.
