# feat(tools): CrisperWhisper 2.0 entrant for the ASR bake-off, and the Distil-Whisper large-v3.5 route (scorecard 2026-12-21)

Status: closed 2026-12-22
Created: 2026-12-21
Type: code
Review: full
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
Reason: the 2026-12-21 scorecard lists CrisperWhisper 2.0 (verbatim fine-tune with word timestamps and an intended mode) and Distil-Whisper large-v3.5 as unrun candidates for the bake-off. The Fish entrant is merged (PR #190), so this touches `tools/asr_bakeoff.py` without a conflict. A name routing trap makes the work more than a flag: `is_whisper_name` matches any model whose name holds "whisper", so a CrisperWhisper id would go to the faster-whisper runner and fail.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (a new CrisperWhisper section and one Distil-Whisper line only), changelog.d/ (one new fragment), .procoder/todo/20261221-asr-bakeoff-crisperwhisper.md
Checkout: /home/xena/work/code/DubTitlerr-crisper, branch `feat/asr-bakeoff-crisperwhisper`, from origin/main 2d1524a

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Another entrant for `tools/asr_bakeoff.py`, plus a routing fix. The repo is public: no personal names, local paths or keys anywhere. The Fish entrant (`run_fish`, `FishRun`, `is_fish_name`) is the nearest pattern for report fields, unknown confidence and tests; the Cohere, Qwen and Granite runners (`run_cohere`, `run_qwen`, `run_granite`) are the nearest pattern for a local transformers runner that loads lazily.

Checked facts (read the pages again before you rely on them and cite them in the Result; do not build from memory):

- CrisperWhisper 2.0 is `nyrahealth/CrisperWhisper` (code, MIT) with weights `nyralabs/CrisperWhisper2.0_large`, `_turbo`, `_medium`, `_small` (the `_pro` weights are commercial only). Docs: https://github.com/nyrahealth/CrisperWhisper/blob/main/DOCS.md.
- Weights and every output are under the nyra health Non-Commercial Research License (https://huggingface.co/nyralabs/CrisperWhisper2.0_large/raw/main/LICENSE.md). The README section must say so: benchmarking only, nothing bundled, nothing shipped.
- Route: the transformers backend. The `[ct2]` extra needs `ctranslate2-crisperwhisper`, a fork that conflicts with `faster-whisper`, so the faster-whisper route is out. The runner imports the package lazily inside the runner so a venv without it still imports `tools/asr_bakeoff.py` and runs every other entrant; a missing package is `NOT RUN` with a clear line, not a traceback.
- Two modes differ only by the decoder prompt prefix: `verbatim` (default, keeps fillers and stutters) and `intended` (clean). The scorecard wants intended mode tested. Add `--crisper-mode verbatim|intended` (default `intended`), and put the mode in the report label so two runs never merge as one.
- Hot words are a Pro-model feature; passing them to the free models degrades them and raises a `UserWarning`. The runner never passes `hotwords`, and a test proves it.
- Word timestamps come from the package (cross-attention plus Viterbi alignment). Report whether word times came back. Confidence follows the 0.4.5 contract: if the package returns a per-word probability, carry it; if it does not, say `confidence_source: none` and list the missing fields, as the Fish entrant does. Never report unknown as clean.
- Routing: choose an HF organisation prefix check like `is_cohere_name` (`nyralabs/`, case-insensitive) and make it run BEFORE `is_whisper_name` at every routing site: the dispatch in `run_entrant` (around line 4423 to 4478), `_entrant_label` (around 4354 to 4381), `_entrant_family` (around 4696 to 4713), `_is_non_gpu_entrant` if it applies, and the "only whisper entrants need generate" check in `main` (around line 5010). A `nyralabs/CrisperWhisper2.0_large` id must reach the new runner and never `run_whisper`, and the `generate` import must not be triggered for it. Add a routing test for each site.

Distil-Whisper large-v3.5 (a check plus a README line, small): `is_whisper_name` already matches "distil" and "whisper". Find, from the installed faster-whisper (`faster_whisper/utils.py`, its model-name table) and the Hugging Face model pages, the exact `--models` id that loads on the faster-whisper runner (a CTranslate2 conversion or a built-in name; the plain transformers checkpoint does not load there). Say which id works, with the file and line or the page, add it to the README, and add a test that the id routes to `run_whisper` and not to NeMo. Do not download or run any model.

Build:

1. **Router and runner** as above: `is_crisper_name`, `run_crisper` (lazy import, device handling like the other local runners, full offload and VRAM proof afterwards like `run_whisper`, `FatalCudaError` handling like the others), `CrisperRun`, label with mode. Long audio: read the package docs for its longform and chunking path and use it; say in the Result what it does for a 24 minute episode.
2. **Report fields**: `has_word_timestamps`, confidence fields as above, `crisper_mode`, `segments`/words in the same shape the other entrants write so the scorer and `merge` accept them.
3. **Tags and fillers.** Verbatim mode emits fillers and disfluency markers. Check what the package emits (words, tags, brackets) and make sure no tag or marker counts as a word in WER the way the #136 stripping does for the Fish tags; add a test per tag form the package can emit.
4. **No weights, no network in tests.** Tests mock the package. A test that the runner is not imported when the entrant is not requested (a fresh-import check, as the Fish tests do).
5. **README.** A new CrisperWhisper section: the entrant name form, `--crisper-mode`, the licence warning, the venv note (own venv; do not install `faster-whisper` or upstream `ctranslate2` beside the `[ct2]` extra), what the entrant reports and does not. One line for the Distil-Whisper id.
6. **Changelog.** One fragment under `### Added` in `changelog.d/`.

Out of scope: any Pro model, hot words, speculative decoding, the `[ct2]` backend, changes to production code (`generate.py` and the rest), other entrants, docs outside the two named places. If you need a file outside Owns, stop and put it in the Result as an escalation.

Gate, from the checkout: the new tests first (`PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "crisper or distil or routing" -q`), then the full suite (`PATH="$PWD/.venv/bin:$PATH" pytest`), then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Paste exit codes and the last summary line of each. Each new test must fail on origin/main without your change; paste one such failure for the routing test. No em dashes in code, docs or fragments. One `feat(tools): ...` commit with no AI trailer; do not push. Format this task file with `procoder format` before you commit. Leave the Evidence section, Status and the criteria boxes untouched; write only under `## Result`.

Lead correction (2026-12-21, after the first Result): the routing list above named `_is_non_gpu_entrant` "if it applies". It does not apply. CrisperWhisper is a local GPU runner, so remove `is_crisper_name` from `_is_non_gpu_entrant` and replace any test that asserts it is non-GPU with one that shows it is skipped after a fatal CUDA error.

Lead addition (2026-12-21, user asked for the critic's three nits to be fixed before the PR; see `reviews/20261221-asr-bakeoff-crisperwhisper/critic-1c33e5f.json`): criteria 9 to 11 below. For the cut-off words: `strip_scoring_tags` and `normalise_words` are shared by every entrant and by the closed-caption reference, where a trailing hyphen marks interrupted speech, so do not drop hyphen words there. Apply the cut-off removal only to the CrisperWhisper verbatim hypothesis, keep the raw text in the report, and leave all other scoring byte-identical. Add a `### Round 3` under Result.

## Acceptance criteria

- [x] A `nyralabs/CrisperWhisper2.0_*` id routes to the new runner at every routing site (dispatch, label, family, the `generate` import check) and never to `run_whisper` or NeMo, each shown by a test that fails on origin/main; it counts as a GPU entrant (`_is_non_gpu_entrant` is false for it, so after a fatal CUDA error it is recorded NOT RUN like the other GPU entrants), shown by a test.
- [x] `--crisper-mode verbatim|intended` selects the decoder mode, the mode is in the report label, and the default is `intended`.
- [x] The runner never passes `hotwords`, imports the package lazily (a venv without it still runs every other entrant and gets a clear NOT RUN line), and frees the GPU and proves it afterwards.
- [x] Word timestamps are reported when the package returns them; confidence is carried if the package returns it and otherwise reported as `confidence_source: none` with the missing fields named; no unknown value is reported as clean.
- [x] Tags, fillers or markers the package can emit never count as words in WER, with a test per tag form.
- [x] The Distil-Whisper large-v3.5 id that loads on the faster-whisper runner is named in the README with its source, and a test shows it routes to `run_whisper`.
- [x] The README section carries the non-commercial licence warning, the own-venv note and what the entrant reports; one changelog fragment is added; the diff touches only files listed under Owns.
- [x] The full suite and `procoder check` on the changed files pass.
- [x] A Pro weights id (`nyralabs/...` ending in `_pro`, any case) is recorded NOT RUN with the licence named, before the package is imported or anything is loaded, shown by a test, and the README says so.
- [x] `crisperwhisper` is in `ENV_PACKAGES`, the README package list and the exact-set test, so reports made with different versions do not merge as matched.
- [x] A verbatim cut-off token such as `th-` in CrisperWhisper verbatim output does not count in WER, the raw text is still in the report, and scoring of references and of every other entrant is unchanged, each shown by a test.

## Evidence

<!-- close-gate:begin sha256=34838c535daa4dd4ecf9947a855055d4a1df68271258438fa9ee9dcc3edc0d3f -->

Head: b4fee0c411096d35dd04d371912b6b3a41a456c8
Criteria sha256: cecc0fcbcde7413fceaa0578d768e1bbdeadcd3ff4d399a85269fcc863432e19

- reviewer: code-reviewer2; review_sha 442b1c1ad699b0c9cf5f044a97631b49317f9fcd; verdict PASS; file /home/xena/work/code/.team/reviews/20261221-asr-bakeoff-crisperwhisper/reviewer-442b1c1.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info
- critic: critic (Freebuff); review_sha 442b1c1ad699b0c9cf5f044a97631b49317f9fcd; verdict PASS; file /home/xena/work/code/.team/reviews/20261221-asr-bakeoff-crisperwhisper/critic-442b1c1.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330471065 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330470678 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330471064 |
| test (3.10) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330471125 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330471251 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50963218162/job/157330471228 |

<!-- close-gate:end -->

## Result

Outcome: CrisperWhisper 2.0 is a new lazy-loading transformers entrant (`nyralabs/CrisperWhisper2.0_*`) with `--crisper-mode verbatim|intended` (default `intended`, in the report label), package longform for whole episodes, word timestamps and carried word confidence or explicit unknown confidence, tag-stripped scoring, and a routing fix that sends `nyralabs/` ids to this runner before `is_whisper_name` at every routing site. The Distil-Whisper large-v3.5 faster-whisper id is documented and pinned by a routing test. No weights were downloaded, no network or GPU model was run in tests, and no push was made.

1. What changed:

- `tools/asr_bakeoff.py`: added `is_crisper_name` (`nyralabs/`, case-insensitive), `CrisperRun`, `crisper_label`, `crisper_mode`, `crisper_confidence`, `crisper_words_from_result` and `run_crisper` (lazy `crisperwhisper`/`torch` import with a clear NOT RUN line when missing, `backend="transformers"`, float16 on cuda and float32 on cpu, one whole-episode `transcribe` call on the package's `continuation` longform path, `word_timestamps=True`, `word_confidence=True`, never `hotwords`, per-word `prob` carried as returned, `confidence_source: partial` when probabilities are present and `none` with missing fields named when absent, full offload with `del model`, `gc.collect`, `torch.cuda.empty_cache` and `time.sleep(3)`, `FatalCudaError` re-raise on load and per episode); Crisper routing before `is_whisper_name` in `run_entrant` dispatch, `_entrant_label`, `_entrant_family`, `_is_non_gpu_entrant` and the `main` `generate`-import check; `--crisper-mode` CLI flag; Crisper report fields (`crisper_mode`, confidence fields, `timing_source`); `strip_scoring_tags` also removes CrisperWhisper prompt markers; verdict caveat; `--models` help updated.
- `tests/test_asr_bakeoff.py`: 33 new tests covering prefix routing at each site (dispatch, label, family, non-GPU check, generate import), mode default/log/flag/label, documented transformers call and no hotwords, cpu/cuda precision, word timestamp reporting, per-word probability carried (including 0.0) and unknown confidence not coerced, missing package NOT RUN, load and transcribe FatalCudaError handling, tag stripping for `[um]`, `[uh]`, `[UM]`, `[UH]`, `[laughter]`, `[sigh]`, `[verbatim_1]`, `[intended_1]`, `<htx>`, `<ehtx>`, `<vtx>`, `<evtx>`, `<ctx>`, `<ectx>`, `<sot>`, `<eot>`, fresh-import isolation, and Distil-Whisper routing to the faster-whisper runner not NeMo.
- `docs/asr-bakeoff/README.md`: one new CrisperWhisper 2.0 section (entrant form, own venv and install command, no faster-whisper or upstream ctranslate2 warning, `--crisper-mode`, licence warning, longform and tags, reported fields, no hotwords) plus one Distil-Whisper large-v3.5 line.
- `changelog.d/asr-bakeoff-crisperwhisper.md`: one new fragment under `### Added`.
- `.procoder/todo/20261221-asr-bakeoff-crisperwhisper.md`: this Result only; status, Evidence and criteria boxes were left untouched.

2. Evidence:

- New tests (exact command from the brief): `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "crisper or distil or routing" -q` -> exit 0 (the repo's addopts already includes `-q`, so adding another `-q` prints dots only); same selector without the extra `-q` -> `33 passed, 320 deselected in 0.21s`, exit 0.
- Origin/main routing red (detached worktree at origin/main `2d1524a` with the new test file copied in): `test_crisper_id_routes_to_crisper_runner_before_whisper` failed on `assert calls[0][0] == "crisper"` with `AssertionError: assert 'whisper' == 'crisper'`, exit 1.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6288 passed in 327.14s (0:05:27)`, exit 0.
- Gate on all five changed files (exact command from the brief): `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 318 hygiene finding(s) (0 blocking)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` on both -> `2 files already formatted`.
- Diff scope: `git diff --name-only origin/main` lists only the five Owns files: `.procoder/todo/20261221-asr-bakeoff-crisperwhisper.md`, `changelog.d/asr-bakeoff-crisperwhisper.md`, `docs/asr-bakeoff/README.md`, `tests/test_asr_bakeoff.py`, `tools/asr_bakeoff.py`.
- Commit: one `feat(tools): ...` commit, no AI trailer, not pushed.
- Vendor docs re-read before building and cited:
  - https://github.com/nyrahealth/CrisperWhisper/blob/main/DOCS.md: models `nyralabs/CrisperWhisper2.0_large` (default), `_turbo`, `_medium`, `_small`; Pro `_pro` weights commercial only; `CrisperWhisperModel(model, backend="transformers", compute_type=..., device=...)`; `transcribe(audio, *, language="en", mode="verbatim"|"intended", hotwords=..., sr=..., longform_strategy="continuation", word_timestamps=False, word_confidence=False, ...)`; `mode` changes only the decoder prompt prefix; `hotwords` are Pro-only and warn or degrade the standard models; `word_confidence=True` implies timestamps and attaches `WordTimestamp.probability` (mean token probability) and `tokens`; `result.words` is `None` without the flags; longform auto-chunks audio over 30 s into overlapping windows with default stride 26 s and continuation context, mapping timestamps back to original audio; result fields `text`, `language`, `mode`, `duration`, `processing_time`, `chunks`, `words`, `timing_method`.
  - https://huggingface.co/nyralabs/CrisperWhisper2.0_large/raw/main/LICENSE.md: inference software MIT; model weights, checkpoints, parameters and every output under the nyra health Non-Commercial Research License; commercial use requires a separate licence; Pro weights commercial only. The README section states benchmarking and non-commercial research only, nothing bundled and nothing shipped.
  - https://raw.githubusercontent.com/nyrahealth/CrisperWhisper/main/crisperwhisper/prompt.py and https://raw.githubusercontent.com/nyrahealth/CrisperWhisper/main/README.md: decoder prompt markers `[verbatim_N]`, `[intended_N]`, `<htx>..<ehtx>`, `<vtx>..<evtx>`, `<ctx>..<ectx>`, `<sot>..<eot>` (stripped from decoded output by `strip_prompt_artifacts`); verbatim examples and filler/sound forms `[um]`, `[uh]`, `[laughter]`; `th-` cutoffs remain partial words.
  - Distil-Whisper large-v3.5: installed faster-whisper 1.2.1 `faster_whisper/utils.py:28` maps the built-in id `distil-large-v3.5` to the CTranslate2 repo `distil-whisper/distil-large-v3.5-ct2`; the Hugging Face pages for `distil-whisper/distil-large-v3.5` and `distil-whisper/distil-large-v3.5-ct2` both answered 200, and the plain transformers checkpoint is not the faster-whisper load path. The README names `distil-large-v3.5` with that source, and `test_distil_large_v3_5_routes_to_faster_whisper_not_nemo` shows it routes to `run_whisper` and not NeMo.
- 24 minute episode behavior: `run_crisper` passes the whole episode to the package's `transcribe` with `longform_strategy="continuation"` and `sr=16000`; the package slices audio over 30 s into overlapping windows (26 s default stride, 4 s overlap), conditions each next chunk on the last confirmed words, uses overlap-aware boundary drop, and returns global timestamps, so the runner needs one model load and one transcribe call per episode.
- No em dashes were added in code, docs, tests or the changelog fragment.

3. Escalations: none.

### Round 2

Outcome: lead correction applied. CrisperWhisper is a local GPU entrant and is no longer counted as non-GPU; after a fatal CUDA error it is now recorded `not-run: cuda-fatal earlier` like the other GPU entrants. No push was made.

1. What changed:

- `tools/asr_bakeoff.py`: removed `is_crisper_name` from `_is_non_gpu_entrant`; the Crisper id still routes before `is_whisper_name` at dispatch, label and family, and is excluded from the `generate` import in `main` only because it is a local transformers runner that does not use the faster-whisper path. No other site treats it as remote or non-GPU.
- `tests/test_asr_bakeoff.py`: replaced the non-GPU assertion with `test_crisper_is_recorded_not_run_after_a_fatal_cuda_error`, which asserts `_is_non_gpu_entrant(CRISPER) is False`, runs a fatal CUDA entrant before Crisper, and asserts only the first entrant ran and the Crisper entry is `verdict: not-run`, `family: crisperwhisper`, `error: not-run: cuda-fatal earlier`; the routing site test was renamed to `test_crisper_routing_sites_cover_label_family_gpu_status_and_generate`.
- `.procoder/todo/20261221-asr-bakeoff-crisperwhisper.md`: this Round 2 added under Result; the original Result text above is corrected by this section; status, Evidence, criteria and the lead correction note were left untouched.

2. Evidence:

- RED before the fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k crisper_is_recorded_not_run` -> `AssertionError: assert True is False` on `ab._is_non_gpu_entrant(CRISPER)`, `1 failed, 353 deselected in 0.73s`.
- Targeted tests after the fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "crisper or distil or routing" -q` -> exit 0; same selector without the extra `-q` -> `34 passed, 320 deselected in 0.24s`, exit 0.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6289 passed in 318.82s (0:05:18)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` -> `2 files already formatted`.
- Gate on all five changed files: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 321 hygiene finding(s) (0 blocking)`, exit 0.
- Commit: no trailer, not pushed.

3. Escalations: none.

### Round 3

Outcome: the critic's three nits are fixed. Pro weights ids are refused before any package import, `crisperwhisper` is recorded in the environment block, and CrisperWhisper verbatim cut-off tokens (`th-`) are removed only from that entrant's verbatim hypothesis before WER while references and every other entrant stay byte-identical. No push was made.

1. What changed:

- `tools/asr_bakeoff.py`: `run_crisper` refuses any `nyralabs/..._pro` id (any case) with NOT RUN and the commercial licence named before importing `crisperwhisper` or loading anything; `ENV_PACKAGES` now includes `crisperwhisper`; added `crisper_scoring_text`, which drops trailing-hyphen cut-off tokens only when the entry's family is `crisperwhisper` and its `crisper_mode` is `verbatim`, and applied it in `score_against_references` and `_agreement_texts`; the shared `strip_scoring_tags`, `normalise_words`, references and all other entrants are unchanged, and the raw report text is untouched.
- `tests/test_asr_bakeoff.py`: updated the environment exact-set assertion with `crisperwhisper`; added Pro refusal tests for three `_pro` spellings plus the did-not-load entry, the `crisperwhisper` version and env-mismatch test, the CrisperWhisper verbatim cut-off WER/raw-text test, the reference/other-entrant/intended unchanged test, and the pairwise-agreement cut-off test.
- `docs/asr-bakeoff/README.md`: added `crisperwhisper` to the environment package list and noted in the CrisperWhisper section that `_pro` ids are refused with the licence named before import and that only the CrisperWhisper verbatim hypothesis drops trailing-hyphen cut-offs from WER while the raw report text keeps them.
- `.procoder/todo/20261221-asr-bakeoff-crisperwhisper.md`: this Round 3 added under Result; status, Evidence, criteria and the lead addition/correction notes were left untouched.

2. Evidence:

- RED before the fixes: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "pro_weights or pro_weight_entry or crisperwhisper_version or verbatim_cutoff or cutoff_scoring or environment_record_reports_python_platform"` -> `9 failed, 353 deselected in 1.14s`.
- Targeted tests after the fixes: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "crisper or distil or routing" -q` -> exit 0; same selector without the extra `-q` -> `41 passed, 321 deselected in 0.25s`, exit 0.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6297 passed in 324.18s (0:05:24)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` -> `2 files already formatted`.
- Gate on all five changed files: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 327 hygiene finding(s) (0 blocking)`, exit 0.
- Commit: no trailer, not pushed.

3. Escalations: none.

## Review

1c33e5f reviewer @ code-reviewer2: PASS, verdict file reviews/20261221-asr-bakeoff-crisperwhisper/reviewer-1c33e5f.json
criteria 8/8 met

1. [F1] `tests/test_asr_bakeoff.py:5090` — nit: 10 of the 34 new tests pass on origin/main, so they do not prove the change: the 8 [...] tag forms ([um], [uh], [UM], [UH], [laughter], [sigh], [verbatim_1], [intended_1]) are already handled by the pre-existing shared [...] stripping, test_importing_the_tool_pulls_in_no_crisper_stack passes because the tool never imported crisper, and test_distil_large_v3_5_routes_to_faster_whisper_not_nemo passes because is_whisper_name already matched. Verified by reverting tools/asr_bakeoff.py to origin/main in a scratch copy: 24 failed, 10 passed. The brief asked each new test to fail on origin/main; the change itself is covered by the other 24.

1c33e5f critic @ critic (Freebuff): PASS, verdict file reviews/20261221-asr-bakeoff-crisperwhisper/critic-1c33e5f.json
criteria 8/8 met
prior findings: F1 confirmed

1. [F1] `tools/asr_bakeoff.py:297` — nit: The verbatim cutoff form is not stripped from scoring. The package documents cutoff as one of the verbatim word kinds with the example th- (DOCS.md:521) and its own README verbatim example contains "the th- thursday" (README.md:24). normalise_words (tools/asr_bakeoff.py:297) turns th- into the token th, so scoring that example against the intended reference gives WER 0.4286 with th as an insertion (ran normalise_words and wer at 1c33e5f), while the bracketed fillers are dropped. Intended mode (the default) does not emit cutoffs and stutters still count, so this is a nit, but a verbatim run is penalised for a disfluency marker only this entrant emits. Fix: drop trailing-hyphen cutoff tokens in strip_scoring_tags or normalise_words (shared, so fair across entrants) and add a test using the package README example th- thursday -> thursday.
2. [F2] `tools/asr_bakeoff.py:119` — nit: ENV_PACKAGES (tools/asr_bakeoff.py:119-131) does not include crisperwhisper, although this entrant runs in its own venv with that package as its defining dependency. environment_record() records torch and transformers but not the crisperwhisper version, so two reports made with different crisperwhisper versions and the same torch/transformers merge with envs match and can be compared as if matched, against the README Environment record claim (docs/asr-bakeoff/README.md:22-31). Fix: add crisperwhisper to ENV_PACKAGES, update the exact-set assertion at tests/test_asr_bakeoff.py:1990-2002, and add it to the README package list.
3. [F3] `tools/asr_bakeoff.py:1955` — nit: is_crisper_name matches every nyralabs/ id, so nyralabs/CrisperWhisper2.0_large_pro and the other _pro ids reach run_crisper and load commercial-only weights. DOCS.md:25 and docs/asr-bakeoff/README.md:162-165 say Pro weights are commercial only and the entrant is for benchmarking and non-commercial research only, and the task excludes Pro models, but nothing refuses those ids. Fix: refuse an id ending in _pro in run_crisper with a NOT RUN line that names the licence (and a test), or state the refusal in the README section.
4. [F4] `?` — info: Could not check: a live model run (no weights were downloaded, no model was run, no key or GPU was used). The call surface was compared with vendor source read from GitHub main (**init**.py, model.py, result.py, prompt.py, transformers_engine.py, longform/continuation.py, word_timing.py) and HF metadata (generation_config.json for large, turbo, medium, small; LICENSE.md). The full pytest suite, ruff and procoder gate were not re-run by the critic; the focused 34-test selection exited 0 and the coder and reviewer results are cited. Also not checked live: VRAM on a 6-8 GB card for the transformers eager-attention path over a 24 minute episode (the package bounds it per 30 s chunk, but the eager cross-attention allocation is the package's, not this change's).

442b1c1 reviewer @ code-reviewer2: PASS, verdict file reviews/20261221-asr-bakeoff-crisperwhisper/reviewer-442b1c1.json
criteria 11/11 met

1. [F1] `tests/test_asr_bakeoff.py:5090` — nit: Carried over from the round 2 verdict: 10 of the 34 round 1/2 tests still pass on origin/main, so they do not prove the change (the 8 [...] tag forms are already handled by the shared stripping, test_importing_the_tool_pulls_in_no_crisper_stack passes because the tool never imported crisper, and test_distil_large_v3_5_routes_to_faster_whisper_not_nemo passes because is_whisper_name already matched). The round 3 tests all fail without their fix (verified: reverting the Pro guard, ENV_PACKAGES and crisper_scoring_text gives 4, 2 and 3 failures). The change is covered; only the brief's per-test red requirement is unmet for those 10.
2. [F2] `tools/asr_bakeoff.py:1949` — nit: _CRISPER_CUTOFF_TOKEN = r'(?<!\S)[^\s-]\S*-+(?=\s|$)' drops any token ending in a hyphen, so a complete word written with a trailing hyphen ('well-', 'thursday-') is removed from the CrisperWhisper verbatim hypothesis, not only a partial cut-off ('th-'). The brief asked the removal not to delete 'a word followed by a dash'; the separated form ('well -') is preserved, and an internal hyphen ('well-known', 'co-op') is preserved, but the attached form cannot be told from a cut-off by regex. The package's WordTimestamp.kind ('cutoff' vs 'word') would distinguish them but is only populated by the forced aligner, which this runner does not use. Fix: if the brief means the attached form too, gate on a shorter/partial token or document the limitation in the README section.

442b1c1 critic @ critic (Freebuff): PASS, verdict file reviews/20261221-asr-bakeoff-crisperwhisper/critic-442b1c1.json
criteria 11/11 met
prior findings: F1 confirmed, F2 confirmed

1. [F1] `tools/asr_bakeoff.py:1948` — nit: The lookahead of _CRISPER_CUTOFF_TOKEN, r'(?<!\S)[^\s-]\S*-+(?=\s|$)', accepts only whitespace or end after the hyphen, so a cut-off followed by punctuation is not removed. Probed at 442b1c1: crisper_scoring_text on 'the th-, thursday.' returns it unchanged, and normalise_words turns 'th-,' into the token 'th', which counts as an insertion against 'the thursday' (the package README example has no punctuation after the cut-off, so this is an edge only). Fix: allow trailing punctuation in the lookahead, for example (?=[\s,.;:!?)\]]|$).
2. [F2] `?` — info: Could not check: a live model run (no weights were downloaded, no model was run, no key or GPU was used), the full pytest suite, ruff and procoder gate (cited from the coder Round 3 and reviewer verdict; the critic re-ran only the focused 41-test selection at HEAD and the red check of the 9 round 3 tests against 1c33e5f in a scratch copy), and the branch README render. Also not checked live: whether the package ever emits punctuation directly after a cut-off hyphen.
