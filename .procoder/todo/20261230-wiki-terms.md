# feat(glossary): mine creature, place and technique terms from the wikis

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/, the shipped glossary directory, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-wikinames, branch feat/wiki-terms. The shipped glossaries hold mostly character names; creature, place, item and technique terms are missing, so repair never learns them. Widen the general wiki mining used for #353 to those categories for every shipped show. Sources are the wikis only: never the test episodes, their captions or the frozen name lists. Every added term is exact-match only and must not rewrite ordinary words (the #353 whole-wordlist test must still pass for every tier). Keep the repair prompt's size limits in mind.

## Acceptance criteria

- [ ] Added terms come from wiki categories other than characters, with the source category recorded in the Result per show (counts).
- [ ] A test fails if any added term would rewrite a word-list word; `procoder check` has no blocking finding.

## Evidence
