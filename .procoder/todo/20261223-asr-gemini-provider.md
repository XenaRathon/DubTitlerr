# feat(asr): Gemini as an opt-in hosted speech model

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #207 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: the user's own default speech model; best names in the bake-off (851/1338).
Owns: a new provider module, asr_provider.py (registration only), generate.py, settings_registry.py, web/ and review_server.py (settings notice only), requirements and Dockerfile.builder, docs/wiki (one setup section), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gemini, branch `feat/asr-gemini`, stacked on `feat/asr-failure-setting` (#205 and #206, reviewed, merge first)
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the merged seam (`asr_provider.py`, `asr_spend.py`), the bake-off's Gemini runner under `tools/` (chunking, loop and truncation handling that worked) and current Google docs for `gemini-transcribe-1` (cite them). Run no live API call and read no key.

Offer `gemini-transcribe-1` as a hosted speech provider: key by env var name, no word list (with one it returns no word timestamps), punctuation preserved, short chunks as in the second bake-off run, billed cost reported from usage so the spending limit works, a price estimate per 22-minute episode. Looped, truncated or empty-where-speech replies are detected and go to the failure handling; nothing wrong is written silently. The setting states that episode audio is sent to Google and shows the estimated cost. Never the default for anyone who has not chosen it.

Test first with recorded-shape fake responses: failing tests in their own commit, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only feat/asr-failure-setting | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, Conventional Commit subjects. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-provider.done`.

## Acceptance criteria

- [ ] Gemini can be selected in Settings with a key and produces subtitles through the normal pipeline.
- [ ] The setting states that audio is sent to Google and shows an estimated cost per 22-minute episode.
- [ ] Looped or truncated replies are detected and handled by the failure setting, never silently written.
- [ ] It is not the default for anyone who has not chosen it.

## Evidence

## Result
