# fix(export): one-time repair of 30 episodes with sung .srt lines

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/derive_published_srt.py, its tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-sung, branch fix/sung-lines-override. tools/derive_published_srt.py skips published episodes whose .srt has cues the .ass lacks. The user approved dropping those sung lines for exactly these 30 episodes, once: Sword Art Online S01E01-E14 and S01E25; One Piece "One Pace" S17E03-E06, S27E01-E06, S36E29-E32; JoJo's Bizarre Adventure S01E14. Add an explicit override that takes the episode list from a file (ship no default, no show-wide or pattern match): only a listed episode may lose uncovered cues; every other refusal (no dialogue, cut-short track) still applies to listed episodes too. The dry run prints each cue it would drop so they can be checked. Write the list file to /home/xena/work/dubtitlerr/.team/notes/sung-override-episodes.txt using the real episode keys from the public subtitle repo checkout you used before; dry run only, never --apply, no push. Report how many of the 30 would rebuild and whether any dropped cue does not look sung.

## Acceptance criteria

- [ ] Without the override the tool behaves as before.
- [ ] With it, only listed episodes may drop uncovered cues, and each dropped cue is printed.
- [ ] A listed episode refused for another reason stays refused.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
