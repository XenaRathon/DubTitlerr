# feat(asr): one plug-in point for hosted speech services, refusing any without word timestamps

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #204 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: first story of sprint 016; #205 (spending limit), #206 (failure setting) and #207 (Gemini) build on it.
Owns: a new module for the provider interface, generate.py, asr_result.py, settings_registry.py, web/ (only if the settings page needs it), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-seam, branch `feat/asr-provider-seam`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md` first.

Hosted speech services must plug into the pipeline through one interface, so each provider (Gemini next, then Fish, Google, any OpenAI-compatible endpoint) is added without touching pipeline code. Today `ASR_BACKEND` picks faster-whisper or `asr_audiocpp.AudioCppModel` in `generate.py`; `tools/asr_bakeoff.py` already has request and parsing code for Gemini, Fish and Google that later stories will reuse.

Decisions already made by the user:
- A service that returns no word timestamps is refused with a message saying why, before anything is billed, checked with a short test clip when it is set up. (A local alignment model for such services is a later story; do not build it.)
- No real provider is added in this story. Use a fake provider in tests.
- Story #205 will add a monthly spending limit and cost estimate: give the interface a place for per-request cost and a pre-request check, without implementing the limit.
- Story #206 will add failure handling: a provider failure must surface as one typed error the pipeline can act on; no silent fallback to another model.
- If you have no license-clean speech clip for the test, make the check take a clip path and say what you need in Result.

Test first: write the failing tests, commit them alone, run them and record the failing output in Result; then implement and commit. Gate: the module's tests and their callers', the full Python suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, no personal names or local paths, don't push. Then `touch /home/xena/work/code/.team/notes/asr-provider-seam.done`.

## Acceptance criteria

- [ ] A provider is added by implementing one interface; a test registers a fake provider and runs it through the generate stage with no change to pipeline code.
- [ ] Selecting a provider whose test clip returns no word timestamps fails with a clear message and no episode audio is sent.
- [ ] API keys are read by environment variable name and never logged or written to subtitle, stamp or cache files.
- [ ] Provider failures raise one typed error and never fall back to another model.
- [ ] Local turbo and audio.cpp behaviour is unchanged.

## Evidence

## Result
