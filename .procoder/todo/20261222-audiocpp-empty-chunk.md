# fix(asr): a silent chunk makes the audio.cpp backend fail the whole episode, reported as a GPU error

Status: closed 2026-12-23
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

- [x] A silent chunk or file yields zero segments in all three paths, later timestamps are unchanged, and the count is logged.
- [x] A missing words file for a request with text, or with no evidence either way, still fails.
- [x] A missing-output failure with exit 0 is not reported as a GPU error; real GPU failures still are.
- [x] One changelog fragment; the diff touches only Owns files.
- [x] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- close-gate:begin sha256=97723b74a8e4cc0f98ed6084959a5efaa3b2508e4c76678c1c2f7e6348a8c27d -->

Head: 75c69dc8d1ae728e8c8f1ed8c29e279fe995084a
Criteria sha256: 515e051dd9d341d95b187cc22e0f2ac5fb860e050fb1a2037ea2504be3ec9a1f

- reviewer: code-reviewer2; review_sha 59bc49d7aec95879240de157544ec10c6409d2c3; verdict PASS; file /home/xena/work/code/.team/reviews/20261222-audiocpp-empty-chunk/reviewer-59bc49d.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208530094/job/158169069498 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208530094/job/158169069982 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208530094/job/158169070123 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158169458951                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169078788 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169078805 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169078706 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169078660 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169078161 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51208535711/job/158169079099 |

<!-- close-gate:end -->

## Result

1. What changed

- `asr_audiocpp.py`: `_run_cli` now returns missing words paths confirmed as silent and parses CLI status output (`_single_request_silent`, `_batch_request_blocks`, `_batch_silent_paths`); an exit-0 missing words file is accepted only when the matching request shows an empty `text_output=` line and no `words_out=` line; exit-0 missing-output failures raise `ValueError` and are never classified as GPU errors; `_transcribe_chunked`, `transcribe` and `transcribe_batch` treat silent requests as zero segments and log `audiocpp: silent chunks=<n> of <total>`.
- `tests/test_asr_audiocpp.py`: added fake-CLI tests for a silent middle chunk with later offsets unchanged, a silent end chunk, an entirely silent single file, one silent input in a multi-file batch, missing words with non-empty text or no evidence, exit-0 missing output with CUDA start-up lines still `ValueError`, and non-zero CUDA failure still `RuntimeError`.
- `changelog.d/audiocpp-silent-chunks.md`: `### Fixed` fragment.

Source reading for request identification: at upstream commit `f0f0d10f`, `app/workflow/file_sink.cpp:564-575` writes words JSON and prints `words_out=` only when `word_timestamps` is non-empty, while `:577-579` prints `text_output=<text>` (empty value for silence); `:667-670` (`emit_batch_item_result`) prints `request_index=<index>` and `request_id=safe_output_name(item.id)` before each request result, and `app/cli/batch.cpp:205-243` (`:242`) sets the batch item id to `path.stem().string()` (so our `0000.wav` is `request_id=0000`). At tag `v0.9.9` (`488cdc6`), the same guards are `app/workflow/file_sink.cpp:427-438,440-442` and the same request markers are `:514-521`; `app/cli/batch.cpp:205-243` sets the same stem id. In single mode there is one request per invocation, so the `text_output=` line identifies its transcript; in batch mode each request is identified by its `request_id=`/`request_index=` block. Empty and failed requests are distinguishable when the words file is missing: exit 0 plus a matching block with an empty `text_output=` and no `words_out=` is zero segments; non-empty text, a `words_out=` claim, a missing block or no `text_output=` evidence still fails (fail closed).

2. Evidence

- TDD failure before the fix, `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_audiocpp.py -q` on origin/main with the new tests: 41 passed, 5 failed. One failure:

```
test_transcribe_entirely_silent_file_returns_zero_segments_and_logs_count
> segs, info = m.transcribe("/tmp/a.wav", language="en")
E RuntimeError: audiocpp_cli failed (exit 0): CUDA device 0 ready
E family=asr
E task=asr
E mode=offline
E text_output=
```

- After the fix, `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_audiocpp.py`: `52 passed in 0.59s`.
- Full suite, `PATH="$PWD/.venv/bin:$PATH" pytest`: `6327 passed in 325.32s (0:05:25)`.
- `/usr/bin/ruff format asr_audiocpp.py tests/test_asr_audiocpp.py` -> 1 file reformatted, 1 unchanged; `/usr/bin/ruff check asr_audiocpp.py tests/test_asr_audiocpp.py` -> `All checks passed!`.
- `PATH="$PWD/.venv/bin:$PATH" procoder format .procoder/todo/20261222-audiocpp-empty-chunk.md` -> task file formatted.
- Gate on the four Owns files (origin/main moved from the b41adcc checkout base to 2767cc1 with six unrelated upstream commits, so the four task paths were passed to the same gate): `procoder check --paths-from -` -> `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 42 hygiene finding(s) (0 blocking)`, exit 0.

3. Escalations
   None.

## Review

59bc49d reviewer @ code-reviewer2: PASS, verdict file reviews/20261222-audiocpp-empty-chunk/reviewer-59bc49d.json
criteria 5/5 met

1. [F1] `.procoder/todo/20261222-audiocpp-empty-chunk.md:1` — nit: The Result's base-run count is a stale snapshot: it says 'on origin/main with the new tests: 41 passed, 5 failed', but with asr_audiocpp.py reverted to origin/main in a scratch copy the same test file gives 47 passed, 5 failed (52 collected). The five failures are the new behaviour tests, so the claim that they fail without the fix holds; only the pass count is off by six. Fix: re-run the base and paste the current count, or drop the count and keep the pasted failure.
