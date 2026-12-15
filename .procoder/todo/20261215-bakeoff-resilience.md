# fix(tools): the ASR bake-off survives a bad aligner chunk and a fatal CUDA error, and keeps what it finished (#68)

Status: open
Created: 2026-12-15
Type: code
Assigned: coder (code-coder2)
Reason: Two failures on homelab's overnight GPU runs, both losing work. (1) Cohere nano on FateZero: `ValueError: targets values must be less than the CTC dimension` from `processor.align_word_timestamps`, so the whole episode was marked ERROR. (2) parakeet-v2 (NeMo 2.7.3, torch 2.11.0+cu126) crashed with `c10::AcceleratorError: cudaErrorIllegalAddress`. A CUDA illegal-address error is sticky: the process's context is unusable afterwards.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py (the Cohere chunk loop, the per-entrant run loop and the report writing only), tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (one short section), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261215-bakeoff-resilience.md (Result only)
Checkout: this repo, branch `fix/bakeoff-resilience`, from origin/main 12c8dd6

## Description

Other branches (Gemini, Granite, the env record) edit the same file; keep the diff local, and don't reformat or move anything.

1. **Cohere aligner fault tolerance** (the loop around `processor.align_word_timestamps`, tools/asr_bakeoff.py near the Cohere run):
   - A failing aligner call for one chunk must not lose the episode. Catch it per chunk, keep that chunk's TEXT, count its words as `unaligned` (they cannot become cues), log one line naming the episode, chunk index and the exception, and carry on with the next chunk.
   - Record `ep["align_errors"]` (a count, and the first message) so the report shows it. This is a visible fallback.
   - Find out why it raised, from the code, and say so in the Result. A plausible cause is a chunk whose decoded text has more CTC targets than audio frames (a repetition loop up to COHERE_MAX_NEW_TOKENS, or a nearly empty chunk). If you can detect that cheaply before the call, do so and skip the aligner with a clear log; otherwise the catch is enough.
   - Tests with a stub processor: one chunk's aligner raises, so the episode still has all texts, unaligned counts that chunk's words, `align_errors` is 1, and the other chunks' words are present.
2. **Fatal CUDA errors:**
   - Add a small classifier `is_fatal_cuda_error(exc)` (message contains an illegal memory access, `cudaErrorIllegalAddress`, `CUDA error: device-side assert`, `CUBLAS_STATUS_EXECUTION_FAILED`, an `AcceleratorError` type name, and similar; list the strings you used).
   - When an entrant raises one, the per-entrant loop must: record the entrant as `error: cuda-fatal: <message>` with the episodes finished so far, **write the report with everything finished before this entrant**, skip every remaining GPU entrant with `not-run: cuda-fatal earlier`, still let non-GPU entrants (api:, gemini:) run, and exit non-zero with a message that says to re-run the rest in a fresh process.
   - Tests with a stub entrant that raises the error: the earlier entrant's results are in the written report, the later GPU entrant is marked not-run, an API entrant still runs, and the exit code is non-zero.
3. **Persist incrementally:** check that a report file is written after EACH finished entrant, not only at the end. If it isn't, make it so (atomic write), and test it with a stub that raises on the second entrant.
4. **Say what you could not determine.** The parakeet crash itself is probably the environment (NeMo 2.7.3 against torch 2.11 on a Turing card); do not guess a fix to NeMo. Note in the Result whether the harness could do anything more about it.

No network, GPU or real model in tests. The CI-only import must load no heavy module. Run the full suite with `.venv/bin` first on PATH (paste the summary line exactly) and procoder check. Commit on the branch, with no personal names or addresses, and don't push.

## Acceptance criteria

- [ ] A failing Cohere aligner call loses neither the episode's texts nor its other chunks' words; the failure is counted, logged and shown in the report (test); the likely cause is stated from the code.
- [ ] A fatal CUDA error stops the remaining GPU entrants cleanly, with the earlier results already written, non-GPU entrants still run, and the exit is non-zero (tests); the report is written after every entrant (test).
- [ ] The CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
