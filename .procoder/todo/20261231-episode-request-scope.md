# fix: an episode run request reads every unsubtitled video of the show (#351)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: gen_loop.sh, mine_glossary.py, their tests, docs/, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-351, branch fix/episode-request-scope, from main. Issue #351 (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md): a request for one episode drains through prep_show (gen_loop.sh around :162 and :312), which runs mine_glossary.py over the whole show (os.walk at mine_glossary.py:392) before generate is filtered to the episode. Verify it is still true, then make a single-episode request stop paying for the whole show, without making the show's glossary worse: say what a whole-show mine gives the episode (names learned from other episodes) and keep that, for example by reusing an existing mined result. A full sweep behaves as before. No push.

## Acceptance criteria

- [ ] A one-episode request does not read every unsubtitled video of the show when the show was already mined.
- [ ] The glossary used for that episode is no worse than before, and a full sweep is unchanged.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
