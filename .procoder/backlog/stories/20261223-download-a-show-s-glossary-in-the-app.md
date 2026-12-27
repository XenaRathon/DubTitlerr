# Download a show's glossary in the app

Status: open
Created: 2026-12-23
Epic: community-sharing
Sprint: -
Carried: 017-use-what-others-already-made — 0.6.0 step 2: held PR #293
Issue: #81

## Description

Fetch a show's glossary from the community repository on the Glossary page, preview it and apply it. A download only adds; it never changes or removes local entries.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A preview shows exactly what would be added before anything is written.
- [ ] Applying adds only; existing names, fixes and review state are unchanged.
- [ ] A failed or invalid download leaves local files untouched.

## Evidence
