# fix(tools): the ASR bake-off survives a bad aligner chunk and a fatal CUDA error, and keeps what it finished (#68)

Status: closed 2026-12-15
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

- [x] A failing Cohere aligner call loses neither the episode's texts nor its other chunks' words; the failure is counted, logged and shown in the report (test); the likely cause is stated from the code.
- [x] A fatal CUDA error stops the remaining GPU entrants cleanly, with the earlier results already written, non-GPU entrants still run, and the exit is non-zero (tests); the report is written after every entrant (test).
- [x] The CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=1b0590722dbc483e777dc74f3422c12f5d6f7dbd7f9e667de8e48bb1b2f7608b -->

Head: c1d539ecd680e4adbe85265e9e4b74a014ba4df2
Criteria sha256: 101e776c98af40cfcb452c1a78fa4df60c097e6f457ba0fae657317093469531

- reviewer: code-reviewer4; review_sha c1d539ecd680e4adbe85265e9e4b74a014ba4df2; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-bakeoff-resilience/reviewer-c1d539e.json; findings: 0 blocker, 0 should-fix, 4 nit, 0 info
- critic: critic; review_sha c1d539ecd680e4adbe85265e9e4b74a014ba4df2; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-bakeoff-resilience/critic-c1d539e.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480452185/job/152322370879 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480452185/job/152322371327 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480452185/job/152322371350 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152322582346                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322377678 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322377873 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322377455 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322377828 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322378182 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49480456151/job/152322377759 |

<!-- close-gate:end -->

## Result

Implemented on branch `fix/bakeoff-resilience`; no production pipeline change outside `tools/asr_bakeoff.py`, tests, README and CHANGELOG.

**Cohere aligner root cause (from transformers v5.27.1 source).** `src/transformers/processing_utils.py:2044-2058` loads an additional tokenizer from its subfolder (`alignment_tokenizer`) and, on `OSError` or `ValueError`, logs "Could not load tokenizer from subfolder ... Falling back to loading from the root directory" and silently retries the root tokenizer. `src/transformers/models/cohere_asr_v2/configuration_cohere_asr_v2.py:153-155,172` defines `alignment_head_config.vocab_size = 14965` (classes + blank), and `modeling_cohere_asr_v2.py:1254-1266` builds the CTC word-timestamp head with that `self.config.vocab_size`. The real `alignment_tokenizer/` is a 14716-entry tokenizer with blank id 14964 (`14965 - 1`); the root tokenizer is 16384 tokens with blank id 13764. When the fallback uses the root tokenizer, any token id >= 14965 is a target outside the CTC head's 14965 classes, and `torchaudio.functional.forced_align` raises `ValueError: targets values must be less than the CTC dimension` (called from `processing_cohere_asr_v2.py:560-576`). The aligner normalisation in that source is per word: `_map_to_ctc_labels` (`processing_cohere_asr_v2.py:775-783`) applies `NFKC` + `casefold` then `alignment_tokenizer.encode`; the alignment tokenizer normalizer (`:184-188`) collapses whitespace/control separators, maps an Arabic decimal separator between digits to `.`, and drops control/punctuation/symbols except a decimal point between digits. No speculative non-ASCII pre-normalisation was kept because the source and homelab probe identify the tokenizer mismatch as the cause.

**What changed in `tools/asr_bakeoff.py`:**

- **Cohere tokenizer guard:** after `AutoProcessor.from_pretrained`, `_cohere_ctc_vocab_size` reads `model.config.alignment_head_config.vocab_size`, and `_cohere_aligner_mismatch` requires the alignment tokenizer's blank id (`word_start_token`, `▁`) to equal `classes - 1` and every vocabulary label to be at or below the blank (labels must be below it). On mismatch, it tries `PreTrainedTokenizerFast.from_pretrained(model_name, subfolder="alignment_tokenizer")` (`AutoTokenizer` does not work offline against that subfolder), re-checks and assigns it to `processor.alignment_tokenizer`; if that fails or still disagrees, the aligner is skipped for the whole run with one logged line and `entry["aligner_error"] = "aligner-disabled: alignment tokenizer mismatch (<blank> vs <classes>; tokenizer len <len>)"`, while transcription and WER text continue; all words count as `unaligned_words`.
- **Per-chunk aligner catch (safety net):** a failing `align_word_timestamps` call keeps that chunk's text, counts `len(normalise_words(text))` as unaligned, records `ep["align_errors"] = {"count": n, "first": "<Type>: <message>"}` (aggregated into `entry["align_errors"]` and printed by `print_verdict`), and logs one line with model, episode, chunk index, chunk text length, sorted non-ASCII characters `repr`, exception type/message and unaligned word count.
- **Fatal CUDA classifier and isolation:** added `FATAL_CUDA_MARKERS` (`illegal memory access`, `cudaErrorIllegalAddress`, `device-side assert`, `cudaErrorAssert`, `CUBLAS_STATUS_EXECUTION_FAILED`, `CUDNN_STATUS_EXECUTION_FAILED`, `cudaErrorLaunchFailure`, `cudaErrorIllegalInstruction`, `cudaErrorAddressing`, `cudaErrorMisalignedAddress`, `misaligned address`, `unspecified launch failure`, `AcceleratorError`) and `is_fatal_cuda_error(exc)` walking cause/context chains. GPU runner load/episode catches re-raise fatal CUDA via `FatalCudaError` carrying the partial run. The per-entrant loop records the entrant with `verdict="error"` and `error="cuda-fatal: <Type>: <message>"` plus episodes finished so far, writes the report immediately, marks every remaining GPU entrant `verdict="not-run"` / `error="not-run: cuda-fatal earlier"`, still runs `api:` and `gemini:` entrants, and exits 1 with a message to re-run the remaining entrants in a fresh process.
- **Incremental report persistence:** `_write_live_report` atomically (`tempfile.mkstemp` + `os.replace`) writes the report after every entrant (including fatal and not-run entries), not only at the end. A non-CUDA exception from a later entrant still leaves the earlier report on disk.
- **Tests added in `tests/test_asr_bakeoff.py`:** aligner per-chunk failure keeps all texts, marks that chunk's words unaligned, records/report `align_errors` and detailed log line; matching tokenizer `14716 / blank 14964` against 14965 classes uses the aligner; mismatch `16384 / blank 13764` is repaired by explicit subfolder reload `(14716, 14964)` and uses the aligner; unfixable mismatch (explicit load fails or returns wrong tokenizer) skips aligner once, keeps text, reports `aligner-disabled: alignment tokenizer mismatch (13764 vs 14965; tokenizer len 16384)`; `is_fatal_cuda_error` positive/negative cases; fatal main run keeps earlier entrant, records `cuda-fatal`, skips later GPU entrant as `not-run: cuda-fatal earlier`, still runs API entrant, exits non-zero, prints fresh-process message; report is on disk after entrant 1 when entrant 2 raises.
- **Docs/CHANGELOG:** added `## Resilience on GPU runs` to `docs/asr-bakeoff/README.md`, including the line that the Cohere entrant needs one online `AutoProcessor` load per model to cache the alignment tokenizer (offline runs otherwise fall back to the wrong root tokenizer), and one `[Unreleased]` line to `CHANGELOG.md`.

**Parakeet / NeMo:** the parakeet-v2 `c10::AcceleratorError: cudaErrorIllegalAddress` crash is most likely the NeMo 2.7.3 / torch 2.11 environment on a Turing card; the harness does not guess or change NeMo. It can now isolate the sticky context: stop remaining GPU entrants, preserve earlier episodes in the report, run non-GPU entrants, and direct a fresh-process re-run of the rest.

**Evidence:**

- Targeted: `tests/test_asr_bakeoff.py`: `132 passed in 1.55s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `5520 passed in 315.75s (0:05:15)`
- `procoder lint tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md CHANGELOG.md`: `procoder lint: 0 finding(s) (0 blocking)`
- Gate (`.venv/bin` first on PATH): `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 147 hygiene finding(s) (0 blocking)`
- Diff scope: `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md`, `CHANGELOG.md`, `.procoder/todo/20261215-bakeoff-resilience.md` (Owns files only).

### Merge note (origin/main fc715b0)

Merged `origin/main` (Gemini entrant, fc715b0) into `fix/bakeoff-resilience`, keeping both sides in the `tools/asr_bakeoff.py` and `tests/test_asr_bakeoff.py` conflicts: Gemini's `GeminiRun` entry fields and tests remain alongside `aligner_error`, the fatal-CUDA per-entrant handling, atomic report writes, and both the Gemini `incomplete` exit path and the fatal-CUDA exit message. `_is_non_gpu_entrant` covers `api:` and `gemini:`, and added `test_fatal_cuda_error_does_not_skip_a_gemini_entrant` proving a fatal CUDA error skips the later GPU entrant while running the Gemini entrant. `CHANGELOG.md` and `docs/asr-bakeoff/README.md` auto-merged with both sections.

- Targeted: `tests/test_asr_bakeoff.py`: `186 passed in 3.08s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `5578 passed in 338.10s (0:05:38)`
- Gate (`.venv/bin` first on PATH): `procoder gate: 8 clean, 0 unformatted, 0 unchecked, 0 out of scope, 309 hygiene finding(s) (0 blocking)`

## Review

c1d539e reviewer @ code-reviewer4: PASS, verdict file reviews/20261215-bakeoff-resilience/reviewer-c1d539e.json

Checked: HEAD ref is c1d539ecd680e4adbe85265e9e4b74a014ba4df2 (matches REVIEW_SHA); `git diff --stat origin/main...c1d539e` lists only the five Owns files (tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md, CHANGELOG.md, .procoder/todo/20261215-bakeoff-resilience.md), and the origin/main fc715b0 Gemini merge keeps GeminiRun fields, cache, incomplete handling and tests alongside the resilience work. Criteria hash matches `101e776c98af40cfcb452c1a78fa4df60c097e6f457ba0fae657317093469531`.

I verified transformers v5.27.1 from raw.githubusercontent.com: processing_utils._load_tokenizer_from_pretrained catches OSError/ValueError and falls back to the root tokenizer; config.alignment_head_config.vocab_size is real (default 14965, and 14965 in both cohere-transcribe-2.0 configs) and CohereAsrV2AlignmentHead passes it to the CTC head; processing_cohere_asr_v2._map_to_ctc_labels applies NFKC + casefold then alignment_tokenizer.encode and forced_align raises when the root tokenizer's labels reach the head dimension. The guard therefore checks the real attribute, the 14716/blank-14964 ok tokenizer against 14965 classes passes, the 16384/blank-13764 fallback fails and triggers the explicit PreTrainedTokenizerFast subfolder retry or one-time aligner-disabled fallback.

- **N1 — tools/asr_bakeoff.py:1314 (nit):** a fatal CUDA error inside `align_word_timestamps` is raised as `FatalCudaError` by the inner `_reraise_if_fatal_cuda`, then caught by the outer episode `except` and wrapped again at line 1344. With `RuntimeError('CUDA error: an illegal memory access was encountered')` the report error becomes `cuda-fatal: FatalCudaError: RuntimeError: ...` and the console message prefixes `FatalCudaError:`; re-raise an existing `FatalCudaError` unchanged or restructure the nested try.
- **N2 — tools/asr_bakeoff.py:1208 (nit):** when `_cohere_ctc_vocab_size(model)` returns None (config without `alignment_head_config.vocab_size`), `_cohere_aligner_mismatch` returns `""`, so a wrong root tokenizer would skip the subfolder retry and the one-time aligner-disabled path and only log per-chunk aligner errors; the real v5.27.1 config has the attribute, but fail closed when the class count is unreadable.
- **N3 — tests/test_asr_bakeoff.py:526 (nit):** `_FakeAlignTokenizer` has no `get_vocab`, so the `max_label <= blank_id` branch at tools/asr_bakeoff.py:1216-1217 is never exercised; deleting that clause would not fail any visible test. Add a fake tokenizer with `get_vocab()` whose blank id equals `classes - 1` but has a label id above blank (e.g. blank 14964, label 15000).
- **N4 — tools/asr_bakeoff.py:2686 (nit):** `_fatal_cuda_entry` uses the partial run's raw name rather than the normal report label, so real NeMo/Cohere/Qwen fatal entries lose `(fp16)` and Whisper entries lose `(compute_type)`; a later report for the same model would use the suffixed label, so a merge treats them as different entrants instead of triggering the duplicate-label refusal.

OOM decision: ordinary OOM is not sticky and is not matched by `is_fatal_cuda_error` (`RuntimeError("CUDA out of memory")` and `OutOfMemoryError` are negative tests); the required `acceleratorerror` type-name marker would also match an `AcceleratorError` whose message is an OOM, which is the only residual false-positive path.

Tests prove the claims: forcing the tokenizer guard off fails the repair/unfixable tests, removing the per-chunk align catch fails the aligner-failure test, removing the GPU skip fails the fatal-entrant test, and removing the per-entrant write fails the incremental-report test. The Result pastes the targeted 186 passed line, the full-suite line and the gate line; the fresh-interpreter import test asserts no torch, transformers, generate, faster_whisper, nemo or qwen_asr module is loaded.

c1d539e critic @ critic: PASS, verdict file reviews/20261215-bakeoff-resilience/critic-c1d539e.json

Checked: HEAD is c1d539e (matches REVIEW_SHA); the criteria hash matches. Full suite with `.venv/bin` first on PATH: `5578 passed in 356.56s (0:05:56)`. `tests/test_asr_bakeoff.py` → `186 passed`.

- **The tokenizer guard is right against the real model.**
  - In transformers v5.27.1 (fetched raw), `CohereAsrV2AlignmentHead` builds its CTC head with `config.alignment_head_config.vocab_size`, default 14965. That is the attribute `_cohere_ctc_vocab_size` reads.
  - The real public `CohereLabs/cohere-transcribe-2.0` files match: `config.json` has `alignment_head_config.vocab_size = 14965`, and `alignment_tokenizer/tokenizer.json` has 14716 entries, blank `▁` = 14964, max id 14964, with no id above the blank. So the guard passes the real tokenizer and fails the root fallback (blank 13764 ≠ 14964).
  - The subfolder retry, the single `aligner-disabled` log line, `entry["aligner_error"]` and the kept text are each tested.
- **The per-chunk align catch keeps the text.** The text is appended before alignment runs, `ep["text"]`/WER use it, and the failed chunk's words count as unaligned.
- **The fatal-CUDA classifier matches type name and message along the cause/context chain.** OOM is not a match: `OutOfMemoryError: CUDA out of memory` contains no marker, and that case is tested.
  - **My decision on `AcceleratorError`:** match it as fatal. torch uses that class for any CUDA runtime error, some of them not sticky, so a non-sticky one stops the remaining GPU entrants unnecessarily. That is a loud, re-runnable cost; missing a sticky error would poison every later entrant.
  - After a fatal error, the remaining GPU entrants are `not-run`, and `api:`/`gemini:` still run. `run_entrant` touches no CUDA for those entrants. The report is written atomically after every entrant, and the run exits 1.
- **The live report fits the other paths.** The Gemini cache is a separate `<out>.<slug>.jsonl`. Fatal and not-run entries have `verdict` ≠ ok, so agreement and `--report-only` merges skip them. Their raw-name labels can't collide with `(fp16)`/compute-type labels when a fresh-process re-run is merged.
- **Merge c1d539e:** `tools/asr_bakeoff.py` carries exactly the branch's changed lines. The tests keep every main test and add a Gemini-not-skipped test. The README has `## Resilience on GPU runs` plus main's Gemini and Vocal sections, with no conflict markers.
- **Scope and imports:** a plain import of the tool loads none of torch, transformers, numpy, faster_whisper, nemo or ctranslate2. The diff lists only Owns files.
- **Mutations against `tests/test_asr_bakeoff.py`:**

  | Mutation                              | Result        |
  | ------------------------------------- | ------------- |
  | blank == classes                      | 4 failed      |
  | text dropped on align failure         | 1 failed      |
  | gemini/api skipped too                | 2 failed      |
  | no live write after an entrant        | 1 failed      |
  | exit 0 on fatal                       | 2 failed      |
  | no subfolder retry                    | 3 failed      |
  | label check dropped                   | survives (N1) |
  | no re-raise in the Cohere align catch | survives (N2) |
  | no live write for not-run entries     | survives (I2) |

- **Findings:**
  - [nit] N1 `tools/asr_bakeoff.py:1217`: the "labels at or below the blank" half of the guard has no test. It is harmless on the real tokenizer (verified above).
  - [nit] N2 `tools/asr_bakeoff.py:1314`: the fatal re-raise inside the align catch is untested. If it were lost, the next chunk's `generate` would still hit the sticky error and the episode catch would re-raise it.
  - [info] I1 `tools/asr_bakeoff.py:1208`: when the CTC class count can't be read, the guard returns "no mismatch" without logging. The real config always has the class count, but one log line would satisfy the visible-defaults rule.
  - [info] I2: the first live write replaces an existing report at `--out` after one entrant, where before it was replaced only at the end. Reusing an `--out` path from an earlier full run loses that report sooner.
