# feat(glossary): clean ordinary words out of shared glossaries

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer)
Owns: glossary share/clean code and tools, the shipped glossary directory, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b230, branch feat/clean-shared-glossaries. GitHub issue #230: apply the share-copy rules to every shipped/published glossary and to contributions; list removed entries in the Result; keep verified and curated names; include sound effects in initial_prompt (for example Bang, Fwoosh, Blam) if the rules cover them, else report it. Note any change to initial_prompt's effect on stored words. Do not edit repair.py, generate.py, merge_pass.sh or tools/export_subtitles.py.

## Acceptance criteria

- [ ] Every shipped glossary is cleaned and the removed entries are listed; verified and curated names are kept (tested).
- [ ] Contributions are cleaned by the same rule before publishing; `procoder check` has no blocking finding.

## Evidence
