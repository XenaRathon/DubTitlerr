# fix(asr): a silent chunk makes the audio.cpp backend fail the whole episode, reported as a GPU error

Status: open
Created: 2026-12-22
Type: code
Review: single
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder2), reviewer: (code-reviewer2)
Reason: found running the shipped backend against a current audio.cpp build. Anyone with `ASR_BACKEND=audiocpp` whose episode has a silent stretch (tail or credits) would hit it.
Owns: asr_audiocpp.py, tests/test_asr_audiocpp.py (or the existing test file for this module), changelog.d/ (one new fragment), .procoder/todo/20261222-audiocpp-empty-chunk.md (Result section only)
Checkout: worktree /home/xena/work/code/DubTitlerr-silent, branch `fix/audiocpp-empty-chunk`, from origin/main b41adcc

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. The repo is public.

Facts (observed with `audiocpp_cli` built at upstream commit `f0f0d10f`, batch mode, 4 silent chunks): for a chunk whose transcript is empty the CLI exits 0, prints `text_output=` with nothing after it, and writes no words JSON and no `words_out=` line. `_run_cli` (`asr_audiocpp.py`, around line 373) fails when any expected words file is missing, so `_transcribe_chunked`, `transcribe` and `transcribe_batch` all fail on silence. The error carries the CLI's output, whose start-up lines mention CUDA, so `_GPU_ERROR_RE` classifies it as a GPU error.

Fix:

1. A missing words file with exit 0, where the CLI shows the transcript for that request was empty, is zero segments. A missing words file for a request that did produce text, or with no sign either way, still fails: silently dropping speech is worse than failing. Read the CLI's output code upstream (https://github.com/0xShug0/audio.cpp, `app/cli`, at `f0f0d10f` and at tag `v0.9.9`) to see how a request is identified in single and batch mode, and cite it. If empty and failed requests cannot be told apart from the output, say so and propose the safest rule before writing it.
2. Log how many chunks were silent, so the default is visible.
3. A failure with exit 0 (missing output) is never classified as a GPU error from start-up lines. Real GPU failures (non-zero exit with a GPU error, or a signal) stay classified as today.

Tests with a fake CLI: silent chunk in the middle and at the end of a chunked episode (offsets of later words unchanged); an entirely silent file in the single path; `transcribe_batch` with one silent input; missing words with non-empty text still fails; exit 0 failure with CUDA start-up lines is not a GPU error; a non-zero exit with a CUDA error still is. Each new behaviour test fails on origin/main; paste one failure.

Gate: the module's tests, then `PATH="$PWD/.venv/bin:$PATH" pytest`, then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Changelog fragment under `### Fixed`. One commit, no AI trailer, don't push. Format this task file. Leave the Evidence section empty and the boxes unticked.

## Acceptance criteria

- [ ] A silent chunk or file yields zero segments in all three paths, later timestamps are unchanged, and the count is logged.
- [ ] A missing words file for a request with text, or with no evidence either way, still fails.
- [ ] A missing-output failure with exit 0 is not reported as a GPU error; real GPU failures still are.
- [ ] One changelog fragment; the diff touches only Owns files.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

## Result

(worker fills)
