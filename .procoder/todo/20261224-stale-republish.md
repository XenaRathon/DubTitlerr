# fix: an old subtitle is never republished as current, #279

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Assigned: coder (code-coder)
Reason: wrote the design.
Owns: common.py, generate.py, mux.py, merge_pass.sh, review_apply.py, tools/reapply_glossary.py, tools/reopen_for_signs.py, review_status.py, their tests, docs, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-stale, branch `fix/stale-republish` (stacked on `fix/uppercase-ext`)

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Implement /home/xena/work/code/.team/research/279-design.md, tests first. One gap in it must be closed: at upgrade, an episode caught between generate and merge (sidecar, no stamp, no marker) must not be held forever or silently. Either prove from records already on disk that it belongs to the current video and deliver it, or park it and rebuild from stored words; if something must be held, the status page and log say why and what to do. No mass re-transcription. Before finishing, merge the latest `fix/uppercase-ext` into your branch.

## Acceptance criteria

- [ ] A replaced video or removed stamp never gets the old subtitle delivered and stamped as current.
- [ ] Review verdicts, reapply_glossary and reopen_for_signs still deliver exactly once.
- [ ] Delivered libraries are untouched by the upgrade and nothing is re-transcribed in bulk.
- [ ] No episode is left held without a visible reason.

## Evidence

## Result
