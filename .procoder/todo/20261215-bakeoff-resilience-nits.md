# fix(tools): four resilience nits in the ASR bake-off harness

Status: closed 2026-12-16
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: Four nits from the review of the resilience task (20261215-bakeoff-resilience) were left open at merge. None changes a verdict, but N2 fails open and N4 splits one entrant into two labels in merged reports.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, CHANGELOG.md (one [Unreleased] > Fixed line), .procoder/todo/20261215-bakeoff-resilience-nits.md
Checkout: a worktree on branch `fix/bakeoff-resilience-nits`, from origin/main

## Description

Read the Findings section of `.procoder/todo/20261215-bakeoff-resilience.md` first; the nits are N1 to N4 there (the reviewer's and the critic's numbering differ, so match by content). Line numbers have moved since; find the code by name. Keep the diff local: other work touches the same file, so don't reformat or move anything.

1. **Double wrapping of a fatal CUDA error.** A `FatalCudaError` raised by `_reraise_if_fatal_cuda` inside `align_word_timestamps` is caught by the outer episode `except` and wrapped again, so the report error reads `cuda-fatal: FatalCudaError: RuntimeError: ...`. Re-raise an existing `FatalCudaError` unchanged (or restructure the nested try). Test: the report error and console message carry the CUDA message once, with no `FatalCudaError:` prefix.
2. **Fail closed on an unreadable class count.** When `_cohere_ctc_vocab_size(model)` returns None, `_cohere_aligner_mismatch` returns `""`, so a wrong tokenizer skips the subfolder retry and the one-time aligner-disabled path. An unreadable class count must be treated as a mismatch that disables the aligner once, with a logged line saying the class count could not be read (visible default). Test: a config with no `alignment_head_config.vocab_size`.
3. **Untested guard branch.** The `max_label <= blank_id` clause of the aligner guard is never exercised: `_FakeAlignTokenizer` has no `get_vocab`. Add a fake tokenizer whose `get_vocab()` gives a blank id equal to `classes - 1` and a label id above it (for example blank 14964, label 15000), and assert the mismatch is reported. Deleting the clause must fail a test.
4. **Fatal entry label.** `_fatal_cuda_entry` uses the partial run's raw name, so real NeMo, Cohere and Qwen fatal entries lose the `(fp16)` suffix and Whisper entries lose `(compute_type)`. Use the normal report label so a later report for the same model matches and a merge hits the duplicate-label refusal. Test: the fatal entry's label equals the label of a normal entry for the same model and dtype, for at least Whisper and one other family.

Merge origin/main into your branch before you finish. Run the full suite with `.venv/bin` first on PATH (single `-q`; if it prints no summary line, say so and give the exit code and the collected count) and procoder check. Commit with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Don't push. Write the Result under `## Result`.

## Acceptance criteria

- [x] N1 to N4 are fixed, each with a test that fails without the fix.
- [x] The class-count fallback logs that it was used.
- [x] The full-suite result and gate are pasted; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=05c2971df32a1bb1208a337f9bdfd844457b759f202f0f43b8bdc65e11929708 -->

Head: 2d53e3f8e1cf10f8c2bc6b7ac7c893197dd2aeeb
Criteria sha256: b39830b534fe4f274e5db7e7646057dabf7ae3f5e5f3b1cd6d074059100031c2

- reviewer: code-reviewer3; review_sha d9a3ea081259d659def83d6958c5dc1f6645fa2f; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-bakeoff-resilience-nits/reviewer-d9a3ea0.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687369277/job/153052053813 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687369277/job/153052054244 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687369277/job/153052054276 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153052285248                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052063643 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052063772 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052063233 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052064054 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052063890 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49687374609/job/153052063753 |

<!-- close-gate:end -->

## Result

Done on branch `fix/bakeoff-resilience-nits`; `origin/main` (4c725d3) was already the base, so no merge was needed. No push.

What changed (one line each):

- `tools/asr_bakeoff.py`: N1 re-raises an existing `FatalCudaError` unchanged instead of wrapping it again; N2 returns a "class count could not be read" mismatch when the CTC class count is unreadable, so the run fails closed through the existing one-time aligner-disabled path; new `_entrant_label` helper computes the normal report label for both the success and fatal paths, and `run_entrant` stamps it on a fatal partial run (N4).
- `tests/test_asr_bakeoff.py`: one failing-first test per nit, plus `_FakeAlignTokenizer` gained an optional vocab (default behavior unchanged) and `_fake_cohere_stack` an `align_exc` knob (default unchanged).
- `CHANGELOG.md`: one `[Unreleased]` > Fixed line for the four nits.
- `.procoder/todo/20261215-bakeoff-resilience-nits.md`: this Result.

Evidence (all with `.venv/bin` first on PATH):

- New tests failed before the fix (6 red: N1 identity + N1 run_cohere cause, N2 fail-closed, N4 all 3 families; the N3 and console-line pins passed pre-fix by construction).
- N3 mutation: with `and max_label <= blank_id` deleted, `test_cohere_aligner_guard_reports_a_label_id_above_the_blank` fails (`assert '' != ''`); production file restored byte-identical from backup (verified with `grep -n`, clause at line 1340).
- After the fix: new-test subset `8 passed`; full `tests/test_asr_bakeoff.py` green; full suite `python -m pytest -q` prints dots only with no summary line, exit code 0 (5742 collected via `--collect-only -q`).
- `procoder check`: first run `1 clean, 1 unformatted, 0 unchecked, 0 out of scope, 300 hygiene finding(s) (0 blocking)`, exit 1 — the only format diff in new code was the helper signature (pre-existing style drift untouched); collapsed it to one line, re-ran: `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 300 hygiene finding(s) (0 blocking)`, exit 0.
- `git diff --stat origin/main...HEAD` lists only Owns files.

Escalations:

- `_not_run_cuda_entry` still uses the raw name (existing tests key not-run entries by raw name); out of scope, since only the fatal entry was required to carry the normal label.
- No GPU run was possible here; all new tests stub the transport and the torch/transformers stacks, and the CI-only import check (`test_importing_the_tool_pulls_in_no_gpu_or_whisper_stack`) still passes.

## Review

d9a3ea0 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-bakeoff-resilience-nits/reviewer-d9a3ea0.json

Checked: HEAD is d9a3ea0 (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` lists only the four Owns files. Each nit is fixed and mutation-checked in a scratch copy: removing the `FatalCudaError` re-raise guard fails the N1 identity/run_cohere tests; restoring the `classes is None -> ""` path fails the N2 fail-closed test; deleting `max_label <= blank_id` fails the N3 guard test; reverting `_fatal_cuda_entry` to the raw name fails all three N4 label tests. N2 logs the readable-mismatch line through the existing aligner-disabled path once; Qwen's normal and fatal labels also match (`Qwen/Qwen3-ASR-1.7B (fp16)` verified directly). Full suite with `.venv/bin` first on PATH: `5742 passed in 327.46s (0:05:27)`. `procoder lint` reports 0 findings; the diff touches only the four Owns files and has no trailer or local path.
