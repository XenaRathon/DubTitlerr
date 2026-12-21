# feat(tools): CrisperWhisper 2.0 entrant for the ASR bake-off, and the Distil-Whisper large-v3.5 route (scorecard 2026-12-21)

Status: open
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

## Acceptance criteria

- [ ] A `nyralabs/CrisperWhisper2.0_*` id routes to the new runner at every routing site (dispatch, label, family, non-GPU check, the `generate` import check) and never to `run_whisper` or NeMo, each shown by a test that fails on origin/main.
- [ ] `--crisper-mode verbatim|intended` selects the decoder mode, the mode is in the report label, and the default is `intended`.
- [ ] The runner never passes `hotwords`, imports the package lazily (a venv without it still runs every other entrant and gets a clear NOT RUN line), and frees the GPU and proves it afterwards.
- [ ] Word timestamps are reported when the package returns them; confidence is carried if the package returns it and otherwise reported as `confidence_source: none` with the missing fields named; no unknown value is reported as clean.
- [ ] Tags, fillers or markers the package can emit never count as words in WER, with a test per tag form.
- [ ] The Distil-Whisper large-v3.5 id that loads on the faster-whisper runner is named in the README with its source, and a test shows it routes to `run_whisper`.
- [ ] The README section carries the non-commercial licence warning, the own-venv note and what the entrant reports; one changelog fragment is added; the diff touches only files listed under Owns.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- Filled at close time: the commands run and what their output proved,
     one line per criterion. Empty evidence keeps the task open. -->

## Result

(coder fills)
