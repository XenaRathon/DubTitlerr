# feat(asr-bakeoff): Cohere Transcribe 2 entrant, cross-report merge, and its own venv (#68)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: wrote the Cohere research (the spec for this task) and the glossary bake-off plan; code-coder3 is busy on 20261214-cublas-hint.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, tools/requirements-cohere.txt (new), docs/asr-bakeoff/README.md (a "Running the Cohere entrant" section only), docs/asr-bakeoff/cohere-transcribe-2.md (corrections only, if the build proves a claim wrong), .procoder/todo/20261214-asr-bakeoff-cohere.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cohere-entrant, branch `feat/asr-bakeoff-cohere`, from 562cc12 (the research branch head; it carries `docs/asr-bakeoff/cohere-transcribe-2.md`)

## Description

The user approved the A/B of Cohere Transcribe 2 against Whisper as written in `docs/asr-bakeoff/cohere-transcribe-2.md`. Section 4 of that doc is the spec for this task, and section 5's commands must work once you're done. Thresholds are fixed (section 5), so don't change the decision rule.

1. **Routing:** `is_cohere_name` (the `coherelabs/` org prefix, case-insensitive), checked in `run_entrant` before the NeMo fallback (`tools/asr_bakeoff.py:773-790`).
2. **`CohereRun` and `run_cohere`,** following `run_qwen`'s shape (`:665-742`):
   - lazy `torch`/`transformers` import;
   - timed load, with a failed load recorded as the result;
   - fp16 on cuda;
   - `chunk_wav` at `COHERE_CHUNK_S` (default 35, logged when the default is used);
   - word timestamps with offsets, and `unaligned_words` counted per episode;
   - the VRAM peak, and a proven offload.

   The label is `"<name> (fp16)"` on cuda. Check the transformers API you call against current docs (`npx ctx7@latest`), and cite it in Result.

3. **`parse_cohere_words`:** a pure function, as the doc describes.
4. **Token scores:** optional, behind a flag, only if the API path checks out in the docs. Otherwise leave it out and say so.
5. **Venv imports:** import `generate` only when a whisper entrant runs (`:920`), so the Cohere venv needs no faster-whisper. Keep the glossary behaviour for whisper entrants the same.
6. **Cross-report merge:** `--report-only` accepts several `--out` JSONs and merges their entrants, so `pairwise_agreement` (`:181`) compares Whisper and Cohere across two venvs' reports.
7. **`tools/requirements-cohere.txt`,** and a short "Running the Cohere entrant" section in `docs/asr-bakeoff/README.md`. The section gives the venv commands from the doc's section 5, and the bf16→fp16 and greedy-only caveats. Don't edit the wiki.

**Tests** (all with no GPU import; check through `sys.modules`):

- routing for Cohere, NeMo and Qwen names;
- `parse_cohere_words`: offsets, `None` timestamps, empty chunks;
- the chunk merge keeps order;
- the `(fp16)` label;
- importing the tool doesn't import `transformers`;
- a stubbed failed load is recorded as "did not load";
- the multi-report merge;
- a whisper-free run doesn't import `generate`.

No model download and no GPU run: that's the homelab's step after this merges.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] A `CohereLabs/...` entrant routes to `run_cohere`; NeMo and Qwen names route as before (tests).
- [x] `run_cohere` follows the harness rules (lazy GPU imports, failed load recorded, chunking with offsets, unaligned-word count, VRAM peak, offload); the transformers calls are cited from current docs.
- [x] `--report-only` merges several reports, and agreement is computed across them (test).
- [x] A run with no whisper entrant does not import `generate` or faster-whisper (test).
- [x] `tools/requirements-cohere.txt` and the README section let the homelab run section 5's commands.
- [x] Gate and suites pass (outputs pasted); `git diff --stat 562cc12...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=8cd87b7068b5e4d4be3a72f9f3c912e60394f0205a0ee70c256962feb01a584d -->

Head: 5757453ad46d4b2c0b9f5dea03e866c1a821f3bc
Criteria sha256: 5e76172e54ffb9972d3c6e0075f7381bd9e64a587cd5d4d3f087e173d233ed54

- reviewer: code-reviewer; review_sha 09050ca53a0a1099a55c1cf5237de0ea22dfb842; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-cohere/reviewer-09050ca.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha a30027b38bd52c26553857d5de4d10c07ae01643; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-cohere/critic-a30027b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49404828282/job/152064073629 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49404828282/job/152064074049 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49404828282/job/152064073143 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49404828282/job/152064073668 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49404828282/job/152064073739 |

<!-- close-gate:end -->

## Result

**Outcome: done.** The Cohere Transcribe 2 entrant, the cross-report merge and the faster-whisper-free Cohere path are on `feat/asr-bakeoff-cohere`, in commits 47422e8, 4680d00 and 9501d3b. Not pushed; no model download, no GPU run.

**What changed**

- `tools/asr_bakeoff.py`:
  - **Routing:** `is_cohere_name` matches the `coherelabs/` org prefix, case-insensitive, and is checked before the NeMo fallback.
  - **`CohereRun` and `run_cohere`,** in `run_qwen`'s shape: lazy `torch`/`transformers` imports, a timed load with a failure recorded as the result, fp16 on cuda, `chunk_wav` with offsets, `unaligned_words` per episode, the VRAM peak, and a proven offload.
  - **`parse_cohere_words`:** a pure function.
  - **Settings:** `--cohere-chunk-s` (default 35) and `--cohere-transcript-mode` (`clean` by default, or `verbatim`). Each logs its default when not given.
  - **`merge_reports`:** `--out` is now repeatable. `--report-only` merges the reports and recomputes agreement across them, and refuses a model label that appears twice. A live run accepts only one `--out`.
  - **`generate` is imported only when a whisper entrant runs.** The audio path is a local copy (`eng_audio_index`, `extract_wav`, with the same `WHISPER_AUDIO_FILTER`/`FFMPEG_TIMEOUT`/`FFPROBE_TIMEOUT`/`REQUIRE_ENG` behaviour), pinned to generate's argv by a test.
  - **Verdict output:** the fp16 CAVEAT now names NeMo/Qwen/Cohere. A greedy-decoding CAVEAT appears when a Cohere entrant is present. The entrant line shows `unaligned N`.
- `tests/test_asr_bakeoff.py`: 27 new tests (68 in the file), none importing a GPU library. The full `run_cohere` path runs against fake `torch`/`transformers` modules.
- `tools/requirements-cohere.txt` (new): `transformers[torch,audio]>=5.27.0` and `pysubs2>=1.7`, Python 3.11 or later, no faster-whisper.
- `docs/asr-bakeoff/README.md`: a new "Running the Cohere entrant" section with the venv and §5 commands, the merge form, and the bf16→fp16 and greedy-only caveats.
- `docs/asr-bakeoff/cohere-transcribe-2.md`, corrections only:
  - the venv now needs no faster-whisper;
  - the chunk length is the `--cohere-chunk-s` flag;
  - prettier re-padded the §4 table.

**Transformers API used.** Checked against the current transformers docs via ctx7 (`/huggingface/transformers`: `docs/source/en/model_doc/cohere_asr_v2.md`, `src/transformers/models/cohere_asr_v2/modeling_cohere_asr_v2.py`) and the model files at commit `e7a14c4`:

- **Loading:** `AutoProcessor.from_pretrained` and `AutoModelForSpeechSeq2Seq.from_pretrained(name, dtype=..., device_map=...)`. In v5 the keyword is `dtype`; `torch_dtype` is the legacy alias (`modeling_utils.py` docstring).
- **Request:** `processor.apply_transcription_request(audio, language="en", transcript_mode=...).to(model.device, dtype=model.dtype)`. `transcript_mode` takes `verbatim` (the default) or `clean` (model doc; the `prompt_slots` in `processor_config.json`).
- **Generate:** `model.generate(**inputs, return_alignment_logits=True, num_beams=1, max_new_tokens=448)`.
  - The source raises `ValueError` unless decoding is greedy or sampled with one sequence, so `num_beams=1` is passed explicitly.
  - `generation_config.json` has no `num_beams` and sets `max_length` 512, so 448 is set explicitly.
- **Decode:** `processor.decode(out.sequences, skip_special_tokens=True, audio_chunk_index=inputs.audio_chunk_index)` gives one transcript per audio.
- **Align:** `processor.align_word_timestamps(texts, out.alignment_logits, inputs.attention_mask, language="en", audio_chunk_index=...)` returns per audio `{"chunks": [{"text", "timestamp": (s, e)}], "unaligned_words": [...]}`.
- **Token scores: left out.** The path exists: `generate` forwards keyword arguments to the standard `generate` with `return_dict_in_generate=True`. But `summarise`'s logprob thresholds (`HIST_LP_*`) are calibrated for whisper, so a pseudo `avg_logprob` on another scale would fill `logprob_median`/`p05` with misleading numbers.

**Proof, per criterion**

1. **Routing.** `test_run_entrant_dispatches_each_family_to_its_runner` covers 2 Cohere, 2 NeMo (including `nvidia/canary-qwen-2.5b`), Qwen and whisper names, plus `test_cohere_name_router_ignores_cohere_in_a_non_cohere_org`.
   - Before the fix it failed for the right reason, the misroute: `AssertionError: assert ['run_nemo'] == ['run_cohere']`.
   - Now it passes.
2. **`run_cohere` follows the harness rules:**
   - `test_run_cohere_merges_chunks_in_order_with_offsets_and_counts_unaligned`: two chunks, order and offsets, the `unaligned_words` total, the VRAM peak, fp16, `num_beams=1`, and the per-chunk/episode/offload `empty_cache`;
   - `test_run_entrant_labels_cohere_fp16_and_carries_the_unaligned_total`;
   - `test_run_entrant_records_a_failed_cohere_load_as_did_not_load`;
   - `test_cohere_settings_log_when_they_fall_back_to_defaults`.
   - The API citations are listed above.
3. **Merge:**
   - `test_report_only_merges_reports_and_computes_agreement_across_them`: `main --report-only --out a --out b` prints the whisper↔Cohere agreement.
   - `test_report_only_refuses_a_model_label_present_in_two_reports`.
   - A live check with system `/usr/bin/python3`, which has neither faster_whisper nor transformers: `asr_bakeoff.py --report-only --out w.json --out c.json` printed `large-v3 (int8) <-> CohereLabs/cohere-transcribe-2.0 (fp16): 14.29%`. The duplicate case printed `error: model 'large-v3 (int8)' appears in more than one report`.
4. **No `generate` without whisper:**
   - `test_a_run_without_whisper_entrants_never_imports_generate`: `main()` with `sys.modules["generate"]` and `["faster_whisper"]` set to `None`, so any import of either would raise.
   - `test_importing_the_tool_pulls_in_no_gpu_or_whisper_stack`, in a fresh interpreter: no transformers, torch, generate, faster_whisper, nemo or qwen_asr.
   - `test_a_whisper_run_still_loads_the_glossary`: whisper behaviour is unchanged.
   - `test_local_audio_path_matches_generate_command_for_command[None|""]` and `test_local_audio_index_honours_require_eng`: the drift guard.
5. **Requirements and README.** `tools/requirements-cohere.txt` plus the README section give the §5 commands. Not run end to end: that needs the homelab and a model download.
6. **Gate and suites:**
   - `PATH=$PWD/.venv/bin:$PATH python -m pytest -p no:cacheprovider -o addopts="" -q` gave **5214 passed in 284.65s**; `tests/test_asr_bakeoff.py` alone gave **68 passed**.
   - In one earlier full run, `tests/test_bakeoff.py::test_ask_openai_total_deadline_cuts_off_a_trickling_server_and_is_opt_in` failed once. It is a wall-clock check (`< 3.5 s`) on `tools/bakeoff.py`, which this branch does not touch. It passed 3 of 3 alone and in the next full run, so it looks flaky under load.
   - `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py tools/requirements-cohere.txt docs/asr-bakeoff/README.md docs/asr-bakeoff/cohere-transcribe-2.md` (venv on PATH): "4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 70 hygiene finding(s) (0 blocking)". The infos include C901 complexity on `run_cohere` (12) and `main` (11).
   - `ruff check` and `ruff format` are clean on both Python files.
   - `git diff --stat 562cc12...HEAD` lists only Owns files: `.procoder/todo/20261214-asr-bakeoff-cohere.md`, `docs/asr-bakeoff/README.md`, `docs/asr-bakeoff/cohere-transcribe-2.md`, `tests/test_asr_bakeoff.py`, `tools/asr_bakeoff.py` and `tools/requirements-cohere.txt`.

**Deviations from the task text**

- **The chunk length and transcript mode are CLI flags, not environment variables.**
  - My first version read `COHERE_CHUNK_S` from the environment. `tests/test_settings_registry_scan.py::test_every_env_read_is_in_the_registry` then failed (`missing from settings_registry.REGISTRY: ['COHERE_CHUNK_S', 'COHERE_TRANSCRIPT_MODE']`).
  - Registering them would mean editing `settings_registry.py`, which is outside Owns, and that registry holds pipeline settings, not harness knobs.
  - The default is still logged when used. A test (`test_the_cohere_knobs_read_no_environment_variable`) keeps them off the environment.
- **The audio path is a local copy, not `generate`'s functions.** `_extract_dub_wav` imported `generate` for every entrant, so moving only the `:920` import would not have kept faster-whisper out of the Cohere venv.

**Escalations**

1. **`transcript_mode` default is `clean`, a judgement call.**
   - `verbatim` (the model's default) keeps fillers such as "uh". Neither whisper output nor a dub script carries them, so `verbatim` would add insertions to Cohere's WER against the Kaguya reference.
   - `--cohere-transcript-mode verbatim` switches it.
2. **A duplicated audio path, outside Owns.** The cleaner fix is moving `eng_audio_index`/`extract_wav` (and their constants) out of `generate.py` into a module that doesn't import faster-whisper. Then `asr_bakeoff` could import them again and drop the copy and its drift test.
3. **Hugging Face metadata requests during the red phase.**
   - Before `--out` became repeatable, `test_a_live_run_takes_exactly_one_out` reached a real `run_whisper` and faster-whisper tried to fetch `large-v3-turbo` from the Hugging Face Hub.
   - It failed to write to `/models` (read-only / absent). No weights were downloaded: `~/.cache/huggingface/hub` has no turbo entry, only the pre-existing `faster-whisper-base`/`-tiny`.
   - Only unauthenticated metadata requests went out. `~/.cache/huggingface/.agent_harnesses.json` is newer than the test file and may have been written then; I left it alone.
   - The test now has a tripwire runner that fails if a model load is attempted.
4. **A flaky test, outside Owns.** `tests/test_bakeoff.py::test_ask_openai_total_deadline_cuts_off_a_trickling_server_and_is_opt_in` depends on wall-clock timing and failed once under full-suite load.
5. **Task header:** it says "coder@claude sonnet"; this seat ran Opus.

**Follow-up checks after the final review** (commit ae5626a)

- **transformers 5.27.0 is released.** PyPI's JSON API (read 2026-12-14) lists 5.27.0 and 5.27.1; 5.27.1 is the latest. So `tools/requirements-cohere.txt` installs as written.
- **Chunks now go in as arrays, not paths.**
  - Given a path, transformers decodes the file itself with torchcodec or soundfile (`audio_utils.load_audio`, backend "auto", v5.27.1), and the requirements file does not pin either.
  - `run_cohere` now passes each chunk as a 16 kHz float32 array read with stdlib `wave` (`wav_to_float32`, with a lazy numpy import). The processor's documented inputs include "a numpy array sampled at 16 kHz" (`processing_cohere_asr_v2.py`, `apply_transcription_request` docstring).
  - Tests: `test_wav_to_float32_scales_int16_pcm_to_unit_range`, plus an assertion in `test_run_cohere_merges_chunks_in_order_with_offsets_and_counts_unaligned` that every request carries a 1-D float32 array. Both failed first (`AttributeError: ... no attribute 'wav_to_float32'`, and `assert False` on the dtype check), then passed.
- **The decode/align pairing is verified from source** (transformers v5.27.1, `models/cohere_asr_v2/processing_cohere_asr_v2.py`):
  - `decode(..., audio_chunk_index=...)` joins chunk rows into one text per audio (`:261-284`);
  - `align_word_timestamps` accepts one text per audio when given `audio_chunk_index` (`:472-490`).
- **The "never split again" claim is verified from source.** The feature extractor keeps audio whole when `total_samples <= chunk_size` (`models/cohere_asr/feature_extraction_cohere_asr.py:135`, chunk size = `max_audio_clip_s` × 16000). A 35.0 s chunk is exactly 560,000 samples, so it stays one row. Both citations are now in code comments.
- **Re-run:**
  - `python -m pytest -p no:cacheprovider -o addopts="" -q`: **5215 passed in 284.35s**;
  - `procoder check <5 changed files>`: "4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 72 hygiene finding(s) (0 blocking)";
  - `git diff --stat 562cc12...HEAD`: the same 6 Owns files.

## Round 2 (critic K1 and K2)

**Outcome:** K1 is fixed: cross-report agreement now joins each entrant's transcripts per episode by name, so the order the episodes were run in no longer matters. K2 is in the README. Committed on the branch (`fix(asr-bakeoff): join cross-report agreement per episode by name; ...`); not pushed. K3 (info) untouched.

### What changed

- `tools/asr_bakeoff.py`: `pairwise_agreement` now goes through a new `_agreement_texts(a, b)`. It compares the episodes that completed without error on each side; if the name sets differ, the answer is `None` as before. When every such episode carries its own `text` (every runner writes it) the texts are paired by episode name, in sorted name order for both sides. A report without per-episode text (hand-made or older) is joined in run order only when both sides list the episodes in the same order; with a different order there is no safe pairing and the answer is `None` (it never guesses). Duplicate episode names in one entrant also fall to that path.
- `docs/asr-bakeoff/README.md` (K2): a bullet in "Running the Cohere entrant" says that Phase B runs Whisper twice under the same label, that the merge refuses the pair, and that each Whisper report is merged with the Cohere report separately, one `--report-only` call each; it also notes that agreement no longer depends on episode order.
- `tests/test_asr_bakeoff.py`: four new tests: `test_agreement_joins_per_episode_by_name_not_in_run_order` (identical transcripts, swapped order: `0.0`), `test_agreement_across_swapped_order_still_sees_a_real_difference` (one word in nine differs: `1/9`, so the fix does not just return 0), `test_merge_reports_agreement_ignores_the_episode_order_of_each_report` (through `merge_reports`, the real use) and `test_agreement_without_per_episode_text_needs_the_same_episode_order`. The existing agreement tests pass unchanged.

### Evidence (verified)

- **Fail without the fix:** with `tools/asr_bakeoff.py` reverted to the previous commit (`git apply -R`, re-applied after): `4 failed, 69 passed`, the four new tests (the swapped-order case gave a non-zero WER). With the fix: `python -m pytest tests/test_asr_bakeoff.py` → `73 passed in 0.46s`.
- `ruff check .` → `All checks passed!`; `ruff format` clean on both Python files; `npx prettier --check docs/asr-bakeoff/README.md` → `All matched files use Prettier code style!`.
- `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH) → `5219 passed in 280.95s`.
- `procoder check --paths-from <git diff --name-only 562cc12...HEAD>` → `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 1 out of scope, 76 hygiene finding(s) (0 blocking)`.
- `git diff --name-only 562cc12...HEAD` lists only Owns files (list printed above).

## Review

958a90b reviewer @ code-reviewer: PASS, verdict file reviews/20261214-asr-bakeoff-cohere/reviewer-958a90b.json

a2dcc42 critic @ critic: REJECT, verdict file reviews/20261214-asr-bakeoff-cohere/critic-a2dcc42.json

Checked: HEAD is a2dcc42 (matches REVIEW_SHA); the criteria hash matches; 958a90b..a2dcc42 touches only this task file, so the reviewer's PASS at 958a90b (no findings) covers the same code. Full suite at HEAD (`.venv/bin` first, temp HOME): `5215 passed`; `ruff check` clean on both Python files; `git diff --name-only 562cc12...HEAD` lists only Owns files. In a bare Python venv with no packages, `import asr_bakeoff` loads (only `hallucination`/`reflow` from the repo, both stdlib-only) and pulls in none of generate, faster_whisper, torch, transformers or numpy.

Transformers calls checked against the v5.27.1 source myself (`processing_cohere_asr_v2.py`, `modeling_cohere_asr_v2.py`, `feature_extraction_cohere_asr.py`, `model_doc/cohere_asr_v2.md`, `setup.py`):

- `apply_transcription_request(audio, language, transcript_mode)` takes a 16 kHz numpy array, and `clean`/`verbatim` are its modes.
- `generate` raises unless `num_beams` is 1, and needs `decoder_input_ids`, which the processor supplies.
- `audio_chunk_index` is absorbed in `prepare_inputs_for_generation`, so `generate(**inputs)` is safe.
- `decode(..., audio_chunk_index=...)` needs the language token in the sequences, and `generate` returns them with the prompt.
- The extractor keeps audio whole at `total_samples <= chunk_size`.
- `generate` and `align_word_timestamps` require torchaudio, and the `audio` extra installs it (`extras["audio"] = torchaudio, soundfile, soxr`).

Tried and held: routing (`is_whisper_name` is False for the CohereLabs ids); a NeMo/Qwen run no longer calls `load_glossary`, and only `run_whisper` reads `generate.INITIAL_PROMPT`; the README commands match section 5.

- [should-fix] K1 `tools/asr_bakeoff.py:201` (via `merge_reports`, `:1118`): agreement joins each entrant's segment texts in run order (`cross_wer`, `:184`), and `pairwise_agreement` only checks that the episode _sets_ match. Inside one run every entrant shares one order. Across the two venvs' reports, which is the only reason the merge exists, the order comes from two separate command lines. Probe: two entrants with identical transcripts for ep1, ep2, merged with the second report in order ep2, ep1, gives `agreement_wer` 1.0 instead of 0.0, with no warning. With Kaguya (142 min) and two short episodes, a swapped order gives a large but plausible-looking number. Fix: join per episode by name (each episode's text in a fixed order), or have the merge refuse reports whose clean-episode order differs. Add a test with the order swapped.
- [info] K2 section 5's Phase B runs Whisper twice (neutral and with the glossary prompt) under the same label `large-v3 (int8)`, so those two reports can't be merged together (`merge_reports` refuses the duplicate). Each can still be merged with the Cohere report separately; worth one line in the README section when Phase B runs.
- [info] K3 `tools/asr_bakeoff.py:993`: `del model, processor` leaves the last chunk's `inputs`/`out` (GPU tensors) referenced until `run_cohere` returns, so the in-function `empty_cache` doesn't free them. They go at return, before the next entrant loads, so there's no effect in practice; the same pattern as `run_qwen`.

70f0baf reviewer @ code-reviewer: PASS, verdict file reviews/20261214-asr-bakeoff-cohere/reviewer-70f0baf.json

5f9fa5e critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-cohere/critic-5f9fa5e.json

Checked: HEAD is 5f9fa5e (matches REVIEW_SHA); the criteria hash matches; 70f0baf..5f9fa5e touches only this task file, so the reviewer's PASS at 70f0baf (no findings) covers the same code. Full suite at HEAD (`.venv/bin` first, temp HOME): `5219 passed`; `ruff check` clean on both Python files; `git diff --name-only 562cc12...HEAD` lists only Owns files.

- K1 (a2dcc42) fixed: `_agreement_texts` (`tools/asr_bakeoff.py:191`) pairs per-episode text by name in sorted order, and falls back to run order only when both sides list the same order; otherwise it returns None. My a2dcc42 probe (identical transcripts, swapped order, through `merge_reports`) now gives `0.0` (was `1.0`). Every runner writes `ep["text"]` as the same `" ".join` of that episode's segment texts that fed `texts` (`:597`, `:686`, `:811`, `:998`), so a single-run report's agreement is unchanged in substance. The one difference is that a partly transcribed errored episode no longer leaks into the join, which is better.
- K2 (a2dcc42, info) addressed: the README bullet says to merge each Phase B Whisper report with the Cohere report separately.
- K3 (a2dcc42, info) unchanged, as expected.
- Tried this round: duplicate episode names in one entrant fall to the run-order path (no silent dedupe); a report stripped of per-episode text (as the committed September files are) can't be paired across different orders and gives None, never a guess.

**Round 3** (CI run 49395435231, job test (3.11): two tests failed on `ModuleNotFoundError: No module named numpy`). Fixed in commit 4df8ac9, not pushed.

**Cause.** `run_cohere` decodes each chunk with `wav_to_float32`, which imports numpy lazily. numpy arrives with transformers in the Cohere venv, but CI installs only `pytest pysubs2 jellyfish` (`.github/workflows/ci.yml:35`). Locally `.venv` had numpy, so the two tests passed here.

**Fix, tests only (`tests/test_asr_bakeoff.py`).** The harness is unchanged and still import-light: numpy stays a lazy import inside `wav_to_float32`. `_local_audio`, the helper both tests use to stub the audio path, now:

- replaces `ab.wav_to_float32` with a stdlib decoder (`wave` + `struct`) that returns `_Pcm`, a list tagged `dtype="float32"`, `ndim=1`. So the assertions that the processor receives a 1-D float32 array of 16000 samples per chunk still hold;
- sets `sys.modules["numpy"] = None`, so any numpy import on `run_cohere`'s path fails in every environment, not only in CI. With numpy installed, this run would otherwise have passed again without proving anything.

`wav_to_float32` itself stays covered by `test_wav_to_float32_scales_int16_pcm_to_unit_range`, which runs where numpy exists and is skipped (`importorskip`) where it doesn't.

**Proof**

- **Scratch venv with exactly CI's install set:** `uv venv --python 3.11` plus `uv pip install pytest pysubs2 jellyfish`; `python -c "import numpy"` gives `ModuleNotFoundError: No module named 'numpy'`.
  - **Before the fix:** `pytest -q tests/test_asr_bakeoff.py::test_run_cohere_merges_chunks_in_order_with_offsets_and_counts_unaligned tests/test_asr_bakeoff.py::test_run_entrant_labels_cohere_fp16_and_carries_the_unaligned_total` gave `2 failed in 0.32s` (`assert [] == ['Kaelin,', 'On']`, `KeyError: 'unaligned_words'`). The numpy error is caught as an episode error, so no words come back.
  - **After:** the same command gave `2 passed in 0.15s`.
  - **Whole file in that venv:** `70 passed, 3 skipped`. The skips are the two generate-argv tests (no faster_whisper) and the numpy-only decoder test.
- **`.venv` (numpy present):** `tests/test_asr_bakeoff.py` gave `73 passed`. The full suite, `python -m pytest -p no:cacheprovider -o addopts="" -q`, gave **5219 passed in 283.38s**.
- **Gate:** `procoder check tests/test_asr_bakeoff.py` gave "1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 70 hygiene finding(s) (0 blocking)". `ruff check` and `ruff format --check` are clean.
- `git diff --stat 562cc12...HEAD`: the same 6 Owns files.

**Escalation:** none new. CI and the Cohere venv differ on purpose; a test that needs a GPU-side library should stub it like this or skip.

09050ca reviewer @ code-reviewer: PASS, verdict file reviews/20261214-asr-bakeoff-cohere/reviewer-09050ca.json

a30027b critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-cohere/critic-a30027b.json

Checked: HEAD is a30027b (matches REVIEW_SHA); the criteria hash matches; 5f9fa5e..a30027b changes `tests/test_asr_bakeoff.py` and this task file only, so `tools/` and `docs/` are as I passed them at 5f9fa5e. The reviewer's PASS at 09050ca covers the same test change.

- **CI's environment reproduced:** a fresh Python 3.11 venv with exactly `.github/workflows/ci.yml:35`'s `pytest pysubs2 jellyfish` (`import numpy` → `ModuleNotFoundError`), on PATH, temp HOME. `pytest tests/` → `5218 passed, 1 skipped`, so the two runner tests that failed in CI pass there. (Without the venv on PATH, 83 tests fail because the shell scripts' `python3` finds a system Python without pysubs2. That's my harness, not the branch.)
- **The stub still tests something:** `_local_audio` blocks numpy (`sys.modules["numpy"] = None`), so a numpy import on `run_cohere`'s path fails everywhere, not only in CI. The stdlib decoder returns the same 16000 samples per chunk, tagged float32 and 1-D, so the dtype and shape assertions on what reaches the processor still bite.
- **The real decoder stays covered:** `wav_to_float32` keeps its own `importorskip` test wherever numpy exists. No production code changed.
