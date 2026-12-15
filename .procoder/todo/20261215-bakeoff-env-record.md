# feat(tools): the ASR bake-off report records package versions and the host (#124)

Status: open
Created: 2026-12-15
Type: code
Assigned: coder (Freebuff)
Reason: The 09-04 reports don't say which nemo-toolkit, torch or CUDA produced them, and homelab's re-runs can't confirm they match. Every report from now on should carry its own environment.
Issue: XenaRathon/DubTitlerr#124
Owns: tools/asr_bakeoff.py (the report-writing and merge paths only), tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (one short section), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261215-bakeoff-env-record.md (Result only)
Checkout: this repo, branch `feat/bakeoff-env-record`, from origin/main bb3bbf4

## Description

Other branches (Gemini, Granite) edit the same file, so keep the diff small and the change local: one new helper and one call site. Don't reformat or move anything else.

1. A helper `environment_record()` returns a dict:
   - `python`: the version;
   - `platform`: the OS string;
   - `packages`: each of torch, torchaudio, transformers, nemo_toolkit, qwen-asr, faster-whisper, ctranslate2, demucs, pysubs2, jellyfish, numpy, read with `importlib.metadata.version`, and the string `"not installed"` when absent (never an import);
   - `cuda`: the CUDA runtime and driver, if torch is already imported by the entrant; **never import torch just to read it**, and `null` otherwise;
   - `gpu`: the device name and VRAM from `nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader` if it exists, with a short timeout, `null` when it doesn't (logged, never fatal).
2. Each report JSON gets a top-level `env` block from the helper, written once per run. The merged `--report-only` output lists each input report's `env`, and flags **a mismatch for the same package across reports** in one line.
3. **No secrets or personal data:** don't record environment variables, hostnames, usernames or paths.
4. Tests (no network, no GPU): the helper with `importlib.metadata` and the `nvidia-smi` seam stubbed (present, absent, timing out), the `env` block in a written report, the mismatch line in a merge, and the CI-only import with no torch loaded.

Run the full suite with `.venv/bin` first on PATH (paste the summary line exactly, with a single -q) and procoder check. Commit on the branch, with no personal names or addresses, and don't push.

## Acceptance criteria

- [ ] Every report carries an `env` block (python, platform, package versions with "not installed", cuda, gpu); torch is never imported for it; no env vars, hostnames or paths.
- [ ] The merged report lists each input's env and flags a same-package version mismatch; both are tested.
- [ ] The CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result

- `tools/asr_bakeoff.py`: new `environment_record()` helper (plus `ENV_PACKAGES`, `_nvidia_smi_gpu()`, `env_mismatch_line()`); `shape_report()` writes the top-level `env` block once per run, `merge_reports()` lists each input's env under `envs`, `print_verdict()` prints a same-package version mismatch in one line.
- `tests/test_asr_bakeoff.py`: 11 new tests — helper with `importlib.metadata` and the `nvidia-smi` seam stubbed (present, missing, timing out), `env` block in a written report, `envs` list plus one-line mismatch in a merge, and a fresh-interpreter check that no `torch` is loaded.
- `docs/asr-bakeoff/README.md`: one short "Environment record" section.
- `CHANGELOG.md`: one `[Unreleased]` line.
- Evidence: `5459 passed in 305.36s (0:05:05)` (full suite, `.venv/bin` first on PATH, single `-q` via config); `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 150 hygiene finding(s) (1 blocking)` — the blocking finding is environmental, not from this change: procoder's python-tests step uses system python3.14, where every test errors in conftest setup importing `review_auth`; the full suite passes under `.venv/bin`.
- Escalations: none.

## Result (Round 2 — reviewer N1 fix)

- `tools/asr_bakeoff.py`: new `env_summary_lines()` helper (one line per input: file name, python, torch, GPU name or `none`, plus non-torch packages that differ from the first input; pre-#124 inputs without an env print `no env record`); `print_verdict()` takes `env_names` and prints the summary lines for a merge plus `ENV MISMATCH` or `envs match`, and one summary line for a single `--report-only` input; the `--report-only` branch passes the input basenames.
- `tests/test_asr_bakeoff.py`: 2 new tests — per-input summary lines plus the single `ENV MISMATCH` line on a differing merge, and `envs match` with no `MISMATCH` on an agreeing merge.
- `docs/asr-bakeoff/README.md`: the "Environment record" section now describes the per-input summary lines and `envs match`.
- Evidence: `5508 passed in 307.48s (0:05:07)` (full suite, `.venv/bin` first on PATH, single `-q` via config); targeted file `129 passed in 1.87s`; `ruff check` and `ruff format --check` clean on both changed Python files; `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 131 hygiene finding(s) (1 blocking)` — the blocking item is the same pre-existing environmental one (procoder's python-tests step uses system python3.14, where every test errors in conftest setup importing `review_auth`).
- Escalations: none.

## Result (Merge — resilience + Gemini on main, ad3a7c1)

- `CHANGELOG.md`: kept both sides — our env-record line stays right after the Publish gate bullet under Added, then the resilience bullets.
- `tools/asr_bakeoff.py`: kept both blocks at the same seam (our `ENV_PACKAGES`/`environment_record()`/`env_mismatch_line()`/`env_summary_lines()` plus their `FATAL_CUDA_MARKERS`/`is_fatal_cuda_error()`/`FatalCudaError`); `shape_report()` still writes the top-level `env`, so the new `_write_live_report()` path (report after every entrant) and the CUDA-fatal partial report both carry the env block with no further change; only seam blank lines added for `ruff format`.
- `tests/test_asr_bakeoff.py`: kept both sides (our env tests plus the round-3 aligner/tokenizer/fatal-CUDA/incremental-report tests); new test `test_cuda_fatal_partial_report_carries_the_env_block` drives `main()` with a fatal CUDA error on the second entrant and asserts the written report carries the stubbed `env` (torch 2.6.0, GTX 1060).
- Evidence: `5592 passed in 306.00s (0:05:06)` (full suite, `.venv/bin` first on PATH, single `-q` via config); targeted file `200 passed in 3.08s`; `ruff check` and `ruff format --check` clean on both changed Python files; `procoder gate: 14 clean, 0 unformatted, 0 unchecked, 0 out of scope, 380 hygiene finding(s) (2 blocking)` — blocking items: (1) the pre-existing environmental one (procoder's python-tests step uses system python3.14, where every test errors in conftest setup importing `review_auth`; the full suite passes under `.venv/bin`); (2) commit `c620459` carries an AI-attribution trailer line from the earlier session's commit footer — left in place (rewriting it mid-merge would risk the merge; branch unpushed); this merge commit itself carries no such trailer.
- Escalations: none.

## Review

110118e reviewer @ code-reviewer4: PASS, verdict file reviews/20261215-bakeoff-env-record/reviewer-110118e.json

Checked: HEAD is 110118e (matches REVIEW_SHA). `environment_record()` (`tools/asr_bakeoff.py:150-188`) records python, platform, packages via `importlib.metadata.version` (each of the 11 names, `"not installed"` on absence), gpu from the `nvidia-smi` query with a 10 s timeout, and cuda only from an already-present `sys.modules["torch"]`; it never imports torch or any heavy module (`importlib.metadata` and `platform` are local imports; the fresh-interpreter tests pin this). Missing/timeout/bad nvidia-smi output is caught, logged with the exception class only, and returns `gpu: null`; no environment variables, hostnames, usernames or paths are placed in the record. `shape_report` adds the top-level `env`; `merge_reports` carries each input under `envs`; `print_verdict` prints one `ENV MISMATCH` line via `env_mismatch_line`. The docs section and one-line CHANGELOG entry are present, and the merge kept the entry beside the publish-gate entry. Result pastes the full-suite line `5459 passed in 305.36s (0:05:05)`; the single procoder blocking item is the noted system-python environmental one surfaced by the test step.

- **N1 [nit] `tools/asr_bakeoff.py:1790,1825-1828`: the `--report-only` CLI merge does not actually list each input's env on stdout.** `merge_reports` puts them in the returned dict under `envs`, but `main --report-only` neither writes the merged dict nor prints `envs`; `print_verdict` only prints the `ENV MISMATCH` line when versions differ, so a matched merge shows no env record at all. If the task's "merged `--report-only` output lists each input report's `env`" is meant to be CLI-visible (as the README says), print a short env summary or write the merged report; otherwise the README wording should say `merge_reports` returns `envs`.

## Result (Merge — 0.4.1 release on main, fb4b01d)

- `CHANGELOG.md`: only conflict — main emptied `[Unreleased]` into the new `0.4.1` section, so our env-record line is re-added under `## [Unreleased] ### Added`; the whole `0.4.1` section (Added/Changed/Fixed) is kept from main.
- `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`: no conflicts — the release touched docs/config only, so both env and resilience sides merge untouched; `_write_live_report()` already goes through `shape_report()`, so the live report written after every entrant and the CUDA-fatal partial report both carry the `env` block.
- `tests/test_asr_bakeoff.py`: new test `test_live_report_written_after_each_entrant_carries_the_env_block` calls `_write_live_report()` directly and asserts the written file carries the stubbed `env` (torch 2.6.0, GTX 1060), beside the existing `test_cuda_fatal_partial_report_carries_the_env_block`.
- Evidence: `5593 passed in 303.36s (0:05:03)` (full suite, `.venv/bin` first on PATH, single `-q` via config); targeted file `201 passed in 3.13s`; `ruff check` and `ruff format --check` clean on both Python files; `procoder gate: 10 clean, 0 unformatted, 0 unchecked, 3 out of scope, 297 hygiene finding(s) (2 blocking)` — blocking items: (1) the pre-existing environmental one (procoder's python-tests step uses system python3.14, 0 passed/0 failed at collection; the full suite passes under `.venv/bin`); (2) commit `c620459` still carries the AI-attribution trailer from the earlier session — left in place (rewriting it mid-merge would risk the merge; branch unpushed); this merge commit itself carries no such trailer.
- Escalations: none.

3e83fc7 critic @ critic: REJECT, verdict file reviews/20261215-bakeoff-env-record/critic-3e83fc7.json

**Checks:**

- HEAD is 3e83fc7, matching REVIEW_SHA. The criteria hash is f1534df2…
- The full suite, run on a git-initialised snapshot with `.venv/bin` first on PATH: `5593 passed in 307.91s (0:05:07)`.
- A plain import of the tool loads none of torch, transformers, numpy, faster_whisper, nemo, ctranslate2, pysubs2 or jellyfish.
- The diff touches only the five Owns files.
- The commit message is one line with no trailer. The author is the noreply address. The diff has no local paths or emails.

**Reviewer N1 (110118e): fixed.** `--report-only` now prints one summary line per input, and `ENV MISMATCH` or `envs match`.

**Report paths:**

- Every report goes through `shape_report` (`tools/asr_bakeoff.py:2702`): the final report, the live report after each entrant (`_write_live_report`), the CUDA-fatal partial report, and Gemini/`api:` entrants alike. Tests cover the live and fatal paths.

**Secrets:**

- On this host the record is python, a `platform.platform()` string (kernel release and glibc only), package versions, and `cuda`/`gpu` null.
- It holds no environment variables, hostname, username or path.
- The nvidia-smi failure log prints only the exception class.

**Mutations:**

| Mutation                                 | Result                                         |
| ---------------------------------------- | ---------------------------------------------- |
| drop `env` from `shape_report`           | 3 failed                                       |
| mismatch threshold `> 1` to `> 2`        | 2 failed                                       |
| `"not installed"` to None                | 1 failed                                       |
| `import torch` in the helper             | 28 failed                                      |
| drop inputs that have no env from `envs` | **survives** (no test merges a pre-#124 input) |

**Findings:**

- K1 should-fix, `tools/asr_bakeoff.py:2770`: `envs match` prints when any input has an env and no package differs, even if the other inputs have none.
  - Probe: merging a pre-#124 report with a new one prints `old.json: no env record`, then `envs match`.
  - That is the exact case #124 exists for: a homelab re-run merged with a 09-04 report is told the environments match, when one was never recorded.
  - Fix: print `envs match` only when every input has an env. Otherwise say the comparison is incomplete (for example `envs: N of M inputs have no record`). Add a test merging a report without `env`; that test also kills the surviving mutation.
- N1 nit, `tools/asr_bakeoff.py:2760`: a single pre-#124 `--report-only` input prints no env line at all. The brief expects `no env record`. Fix: let the single-input branch pass `[report.get("env")]` to the summary.
- N2 nit, `tools/asr_bakeoff.py:2702,2720`: `merge_reports` goes through `shape_report`, so the merged dict also gets a top-level `env`. That is the merging machine's environment, not any input's. It also runs nvidia-smi (and logs "nvidia-smi unavailable") on a plain `--report-only`. Keep the inputs' `envs` only, or label the extra block as the merging host.
- I1 info, `tools/asr_bakeoff.py:166`: `torch.cuda.get_driver_version` does not exist in torch. I checked torch/cuda/**init**.py on pytorch main: no such function. So `cuda.driver` is always the NVIDIA driver from nvidia-smi, or null when nvidia-smi is missing, and the getattr branch is dead. The value is still useful; the README's "CUDA runtime and driver" is accurate in that sense.
- I2 info, `tools/asr_bakeoff.py:140`: only the first nvidia-smi row is recorded. On a multi-GPU host with `CUDA_VISIBLE_DEVICES` set, that may not be the GPU the entrants used.

3e83fc7 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-bakeoff-env-record/reviewer-3e83fc7.json

Checked: HEAD is 3e83fc7 (matches REVIEW_SHA); `git diff --name-status origin/main...HEAD` lists only the five Owns files; the commit body is one line with no trailer; `git log --format=%B` and the diff contain no personal path or address. `environment_record()` records python, the platform string, the 11 requested package versions with `"not installed"` fallbacks, cuda only from an already-imported torch, and the first nvidia-smi GPU with a bounded timeout; it imports no torch, and a real call on this host produced no hostname, username or path. The final report, every per-entrant live report, the CUDA-fatal partial report and the generic Gemini/api path all go through `shape_report()`. Full suite on a clean copy of 3e83fc7: all tests passed; targeted `tests/test_asr_bakeoff.py`: 201 passed. Three mutations were killed: dropping `env` from `shape_report` failed the three report-path tests, replacing the `sys.modules` lookup with `import torch` failed the no-torch test, and raising the mismatch threshold to `>2` failed the merge test. Findings: **K1 [should-fix] `tools/asr_bakeoff.py:2770`** prints `envs match` when one input has no env (a pre-#124 report merged with a new one prints `old.json: no env record` then `envs match`); print it only when every input has an env, otherwise name the missing inputs, and add a test. **N1 [nit] `tools/asr_bakeoff.py:2758-2760`** prints no line for a single pre-#124 `--report-only` input; the brief expects `no env record`. **N2 [nit] `tools/asr_bakeoff.py:2702,2720`** adds a top-level `env` for the merging host to every merged report and runs nvidia-smi during `--report-only`; label it or keep only the input `envs`.

## Result (Round 3 — critic K1/N1 + I1/I2 fixes)

- `tools/asr_bakeoff.py`: `print_verdict()` prints `envs match` only when every merged input carries an env; when any input lacks one it prints `env comparison incomplete: N of M inputs have no env record: <names>` naming the missing inputs (plus `ENV MISMATCH` when the recorded envs differ), and never `envs match`. The single-input branch builds `envs` from `report.get("env")` even when None, so a single pre-#124 `--report-only` input prints `no env record`. `environment_record()` drops the dead `torch.cuda.get_driver_version` branch (no such function): `cuda.driver` is the nvidia-smi driver, or null where nvidia-smi is unavailable.
- `tests/test_asr_bakeoff.py`: 2 new tests — a pre-#124 report merged with a new one prints `old.json: no env record`, names old.json in the incomplete line, and never prints `envs match` (dropping the env-less input from the comparison loses the `no env record` line, so this kills the surviving mutation); a single pre-#124 `--report-only` input prints `no env record`.
- `docs/asr-bakeoff/README.md`: the "Environment record" section gains two sentences — only the first nvidia-smi GPU is recorded, so set `CUDA_VISIBLE_DEVICES` knowingly on a multi-GPU host; a merged `--report-only` report's own top-level `env` is the merging host's environment, separate from each input's env under `envs`.
- Evidence: `5595 passed in 302.06s (0:05:02)` (full suite, `.venv/bin` first on PATH, single `-q` via config); targeted `tests/test_asr_bakeoff.py -q -k "env or report_only or merge"` green including the 2 new tests; `ruff check` and `ruff format --check` clean on both Python files; `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 223 hygiene finding(s) (1 blocking)` — the blocking item is the pre-existing environmental one (procoder's python-tests step uses system python3.14, where every test errors in conftest setup importing `review_auth`; the full suite passes under `.venv/bin`).
- Escalations: none.

## Result (Merge — Granite on main, ae2bd20)

- `CHANGELOG.md`: only conflict — kept both sides under `## [Unreleased]` `### Added`: our env-record line plus main's Granite entrant line.
- `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md`: auto-merged, both sides kept (our env-record blocks plus Granite entrant/docs/tests); no markers remain.
- Evidence: `5615 passed in 306.30s (0:05:06)` (full suite, `.venv/bin` first on PATH, single `-q` via config).
- Escalations: none.
