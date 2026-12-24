# fix(asr): fold a short last chunk into the previous one

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #263
Assigned: coder5 (code-coder5)
Reason: live rerun still fails; blocks confidence in Gemini for 0.5.0.
Owns: asr_gemini.py, tests/test_asr_gemini.py, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail3, branch `fix/gemini-tail-fold`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`. Live case: 1510.1 s episode, last chunk 93.8 s (ending song, no dialogue), Gemini returns no candidates, the episode fails. Today folding uses the same 30 s limit as accepting an empty reply (asr_gemini.py:82 and ~800). Separate them: fold a last chunk of up to 300 s into the previous chunk whenever the result stays within CHUNK_MODEL_LIMIT_S, so it is never sent alone. Keep the 30 s accept limit unchanged. Offsets and word timestamps stay correct; output token cap follows the longer duration.

Test first (include a 93.8 s tail after a 600 s chunk with production constants). Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/tail-fold.done`.

## Acceptance criteria

- [ ] A 93.8 s last chunk is sent together with the previous chunk, with correct word offsets.
- [ ] The 30 s empty-reply limit is unchanged and no request exceeds the model limit.

## Evidence

## Result
