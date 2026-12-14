# Cohere Transcribe 2 vs Whisper: facts, fit and an A/B plan (issue #68)

Issue #68 asks whether Cohere Transcribe 2 could replace Whisper. This file answers what the model is, whether it runs
on the homelab cards, what the pipeline would lose, how it plugs into `tools/asr_bakeoff.py`, and how to A/B it. Nothing
here has been run: no download, no GPU.

Every claim cites a URL with the date read, or `path:line` at `origin/main` 5ece7e3, or is marked **unverified**.

**Sources** (all read 2026-12-14):

- [S1] Model card, pinned to commit `e7a14c47621a0b2f905fe22e42f601ac0e218201`:
  https://huggingface.co/CohereLabs/cohere-transcribe-2.0 (raw `README.md` at that sha, 546 lines).
- [S2] Hugging Face model API, no auth: `https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0?blobs=true`
  and the same for `cohere-transcribe-2.0-nano` (Nano commit `d99838e261282b5198596c33d7a106ca66230ff0`).
- [S3] Nano model card: https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano.
- [S4] Cohere launch post: https://cohere.com/blog/transcribe-2 (dated Dec 07, 2026).
- [S5] transformers source, `src/transformers/models/cohere_asr_v2/modeling_cohere_asr_v2.py` and
  `docs/source/en/model_doc/cohere_asr_v2.md` on `main`, read through the ctx7 docs CLI.
- [S6] GitHub REST API (no auth): issue #68 with comments, `coolcoder613eb`'s repos and gists, and the forks of
  `XenaRathon/DubTitlerr`.

S3 and S4 were read by a web-fetch subagent. The facts the verdict rests on (license, size, timestamps, prompting,
chunking, decoding) were re-read first-hand from S1, S2 and S5.

## Verdict in brief

- **It runs locally:** open weights, Apache 2.0, not gated, through stock transformers ≥ 5.27.
- **6 GB card (GTX 1060):**
  - the 2B model is borderline but plausible with pre-chunking (**unverified**). The closest measured analogue,
    Qwen3-ASR-1.7B plus its 0.6B aligner, fit at a 4,599 MiB peak;
  - Nano (456M) very likely fits.
- **8 GB card (RTX 2070 Super):**
  - the 2B model plausibly fits at fp16 (**unverified**);
  - Nano fits.
- **Neither card runs its native bf16.** Both would run it cast to fp16, and whether quality holds after that cast is
  **unverified**.
- **What it lacks against the Whisper path:**
  - **No name prompt.** It cannot take a vocabulary or text prompt at all.
  - **No per-word probability and no no-speech probability.** Only raw token scores are reachable, and they need extra
    code.
  - **No beam search together with word timestamps.** Timestamps force greedy decoding.
- **What it has:** word timestamps (10 ms), and built-in silence robustness (HushBench 0.00%).
- **The leaderboard lead may not carry over to anime dubs.** On the Open ASR Leaderboard it beats Whisper large-v3 by
  3.45 points. But in our September dub test, Qwen3-ASR-1.7B also leads Whisper on that leaderboard (6.15 vs 8.24 [S1])
  and still lost to Whisper on real dub audio (23.5–23.7% vs 18.25–18.93%, `docs/wiki/Choosing-an-ASR-Model.md:19-27`).
  So only an A/B can decide.

## 1. What it is

| Fact         | Cohere Transcribe 2                                                | Nano                        | Source         |
| ------------ | ------------------------------------------------------------------ | --------------------------- | -------------- |
| Weights      | open, on Hugging Face, not gated (`gated: false`)                  | same                        | S2             |
| Also an API  | yes, Cohere API and Model Vault (pricing **unverified**)           | —                           | S4             |
| License      | Apache 2.0 (`license:apache-2.0`)                                  | Apache 2.0                  | S2             |
| Parameters   | 2,147,302,279 (BF16)                                               | 456,018,823 (BF16)          | S2             |
| Size on disk | `model.safetensors` 4,294,823,566 bytes (4.29 GB)                  | 912,147,414 bytes (0.91 GB) | S2             |
| Architecture | conformer encoder-decoder, two small encoder heads for word timing | same family                 | S1 lines 70-86 |
| Languages    | 14: ar, de, el, en, es, fr, it, ja, ko, nl, pl, pt, vi, zh         | same 14                     | S1 line 148    |
| Released     | Dec 07, 2026 (repo created 2026-12-04)                             | same                        | S4, S2         |

**License fit.**

- Apache-2.0 is compatible with GPL-3.0: a GPL-3.0 program may use Apache-2.0 components, but not the reverse (FSF
  license list, https://www.gnu.org/licenses/license-list.html#apache2, read 2026-12-14: "compatible with version 3
  of the GNU GPL").
- Users download the weights themselves at home, and DubTitlerr never redistributes them. The only obligation would
  be the Apache NOTICE and attribution if we ever shipped the weights in an image, which this plan does not.

**English quality claims** (S1 summary table, lines 300-326, and leaderboard table, lines 351-365; leaderboard v1.18.0):

| Benchmark (WER %, lower is better)  | Transcribe 2 | Nano | Whisper large-v3 |
| ----------------------------------- | -----------: | ---: | ---------------: |
| Open ASR Leaderboard, all 9 sets    |         4.97 | 5.77 |             8.24 |
| Open ASR Leaderboard, 7 public sets |         4.39 | 5.22 |             7.84 |
| AMI (meetings)                      |         6.52 | 7.70 |            13.63 |
| Earnings-22                         |         4.27 | 5.05 |             7.99 |
| Long-form, 6 sets                   |         7.77 | 8.20 |     not in table |
| HushBench, clips with any output, % |         0.00 | 0.61 |     not in table |

- Whisper large-v3-turbo itself is not in the table. The row named "thewhisper-large-v3-turbo" (5.65 on 9 sets, S1
  line 360) is a different checkpoint from the one DubTitlerr runs. Treat it as **unverified** for our turbo.
- None of these sets is anime or dub audio. Our own measured ranking (`docs/wiki/Choosing-an-ASR-Model.md:19-27`)
  inverted Qwen3-ASR vs Whisper relative to this same leaderboard.

## 2. Running it locally

**Inference stack.**

- Native in transformers from v5.27.0, which needs Python 3.11+: `pip install "transformers[torch,audio]>=5.27.0"`
  (S1 lines 118-121). No `trust_remote_code`; the class is `cohere_asr_v2` (S5).
- The calls are `AutoProcessor`, `AutoModelForSpeechSeq2Seq` and `processor.apply_transcription_request(audio,
language="en")`, then `model.generate(**inputs)` (S1 lines 135-148).
- Also listed: vLLM through a separate `-vllm` repo (S1 line 282), and community runtimes including `audio.cpp`
  (S1 line 465) and `speech.cpp` (S1 line 466). Out of scope here.
- **Separate venv.** transformers ≥ 5.27 will very likely conflict with the NeMo and qwen_asr pins already in the
  bake-off environment (**unverified**). The wiki's torch-pin lesson (`docs/wiki/Choosing-an-ASR-Model.md:110-120`)
  argues for a separate venv per family.
- **That venv also needs faster-whisper**, or a small refactor. Outside `--report-only`, `asr_bakeoff.main()` calls
  `generate.load_glossary()` unconditionally (`tools/asr_bakeoff.py:920`), and `_extract_dub_wav` imports `generate`
  (`tools/asr_bakeoff.py:428-438`). `generate` imports faster_whisper at module scope (`generate.py:54`).
  - Whether faster-whisper's dependencies (tokenizers, huggingface_hub) resolve together with transformers ≥ 5.27 is
    **unverified**.
  - The follow-up task chooses between installing faster-whisper in that venv and importing `generate` only for
    whisper entrants.
  - **Resolved by the follow-up (feat/asr-bakeoff-cohere):** `generate` is now imported only when a whisper entrant
    runs, and the harness carries its own copy of the audio path, pinned to generate's argv by a test. The Cohere venv
    needs no faster-whisper (`tools/requirements-cohere.txt`).

**Precision.**

- The weights are BF16 (S2). There is no official fp16 or int8 build. `fp8_scales` are used only by the `fast-gpu-asr`
  batched path (S1 line 289).
- Native bf16 needs Ampere or newer; the GTX 1060 is Pascal and the RTX 2070 Super is Turing (general knowledge,
  **unverified** here). So the harness would cast to fp16, as it already does for NeMo and Qwen
  (`tools/asr_bakeoff.py:773-790`).
- Whether a bf16-trained model stays sound at fp16 is **unverified**: overflow is possible. The A/B must check the
  output, not just whether it loads.

**VRAM.** Cohere states no VRAM requirement (S1). Estimates:

| Card                 | 2B at fp16            | Nano at fp16 |
| -------------------- | --------------------- | ------------ |
| GTX 1060, 6 GB       | borderline, plausible | likely fits  |
| RTX 2070 Super, 8 GB | plausible             | fits         |

- 2B weights alone are about 4.0 GiB at fp16 (4.29 GB file).
- On the 1060, Qwen3-ASR-1.7B ran all three episodes at fp16 with a 4,599 MiB peak
  (`docs/asr-bakeoff/gtx1060-6gb.json`). Its 0.6B forced aligner was loaded alongside
  (`tools/asr_bakeoff.py:644`, `:677-683`), about 2.3B parameters in total, more than Cohere's 2.15B.
- Against that, NeMo's canary-1b-v2, half the size, ran out of memory at load on the same card with 5.91 GiB in use
  (same file, entrant `nvidia/canary-1b-v2 (fp16)`). That points at how NeMo loads models more than at parameter
  count.
- So, on the 1060: about 4.0 GiB of weights out of about 5.9 GiB available, with 35 s chunks. It is borderline.
- Nano's weights are about 0.85 GiB, so it should fit both cards.
- All figures are **unverified**: the run measures them.

**Long audio.** "Audio longer than 35 s is split automatically at quiet points and rejoined via `audio_chunk_index`"
(S1 line 148), and the transcript should cover all speech for audio "of any length" (S1 line 222). So a 24-minute
episode is accepted. Whether the processor holds the whole episode's features on the GPU at once is **unverified**.

- The harness already learned that a library's internal chunking still ran out of memory on 6 GB for Qwen
  (`tools/asr_bakeoff.py:633-641`).
- The entrant should therefore pre-chunk with `chunk_wav` (`tools/asr_bakeoff.py:398`) and add offsets back, as
  `run_qwen` does.

## 3. Features the pipeline needs, vs the Whisper path

The Whisper call is `generate.py:1002-1013`: beam 7, `word_timestamps=True`, `vad_filter=False`,
`no_speech_threshold=0.9`, `initial_prompt=INITIAL_PROMPT`.

| Need                     | Whisper today                                                                                                                                  | Cohere Transcribe 2                                                                                                                                                                                                                                 | Lost                                                                                                                                      |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| Word timestamps (reflow) | per word (`generate.py:1008`, `:1044`)                                                                                                         | per word at 10 ms with `return_alignment_logits=True` and `processor.align_word_timestamps` (S1 lines 151-181, S5)                                                                                                                                  | **beam search**: timestamps need "greedy or sampled decoding with one sequence per input" (S1 line 181; S5 raises `ValueError` otherwise) |
| Per-word confidence      | `prob` per word (`generate.py:1044`); feeds `has_low_prob_word` in repair targeting (`repair.py:311`, `:325`)                                  | none documented (S1). `generate` forwards extra kwargs to the standard `generate` with `return_dict_in_generate=True` (S5), so token scores via `output_scores=True` are probably reachable, but mapping them to words is new code (**unverified**) | per-word `prob`. Without it every word defaults to 1.0, and low-probability-word targeting never fires                                    |
| Per-segment confidence   | `avg_logprob`, `no_speech_prob` per segment; `avg_logprob` drives `flag_reason` (`hallucination.py:176-179`) and `is_target` (`repair.py:325`) | none (S1)                                                                                                                                                                                                                                           | both, the same as the Qwen and NeMo entrants (`tools/asr_bakeoff.py:625-630`)                                                             |
| Name prompt (glossary)   | `initial_prompt` from the glossary (`generate.py:146`, `:1013`)                                                                                | "**No unstructured prompting.** … free-form text prompts and custom vocabulary lists are not supported" (S1 line 436)                                                                                                                               | **decoder-side name biasing**. `glossary.correct()` and repair still run on the text afterwards                                           |
| Silence / non-speech     | VAD off; loose thresholds; the hallucination gate cleans up                                                                                    | built in: HushBench 0.00% clips with any output (S1 line 316); no VAD needed. Diarization: none (S1 line 438)                                                                                                                                       | nothing; probably a gain (**unverified** on music-heavy dub audio)                                                                        |
| Language lock            | `language="en"` (`generate.py:1002-1013`)                                                                                                      | `language="en"` (S1 line 148)                                                                                                                                                                                                                       | nothing                                                                                                                                   |

## 4. Fit in `tools/asr_bakeoff.py`

**How the existing entrants plug in.**

- `run_entrant` dispatches on the name (`tools/asr_bakeoff.py:773-790`):
  - `is_whisper_name` (`:752`) sends a name to `run_whisper` (`:441`);
  - `is_qwen_name` (`:763`), a `qwen/` org prefix, sends it to `run_qwen` (`:665`);
  - everything else goes to `run_nemo` (`:527`).
- `QwenRun(NemoRun)` (`:625`) is a result record with `words` and text-only `segments`.
- `run_qwen` follows a fixed shape:
  - a lazy import of the GPU stack, inside the function (`:671-672`);
  - the load timed, with a failure recorded as the result (`:675-688`);
  - pre-chunking with `chunk_wav`, with offsets added to the word times (`:702-714`);
  - `vram_used_mib` peaks (`:95`);
  - a proven offload at the end (`:736-742`).
- The report half imports no GPU library (`tools/asr_bakeoff.py:27-31`).

**A routing bug to fix first.** `CohereLabs/cohere-transcribe-2.0` has no whisper token and no `qwen/` prefix, so
today `run_entrant` would hand it to `run_nemo`, which would fail to load it.

**What a Cohere entrant needs** (follow-up coding task, sized):

| Part                                     | What                                                                                                                                                                                                                                                                                                                                                                                                         | Size (estimate)                             |
| ---------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------- |
| `is_cohere_name(name)`                   | `coherelabs/` org prefix, checked before the NeMo fallback in `run_entrant`                                                                                                                                                                                                                                                                                                                                  | ~10 lines                                   |
| `CohereRun(NemoRun)`                     | family `cohere-transcribe`                                                                                                                                                                                                                                                                                                                                                                                   | ~8                                          |
| `run_cohere(model_name, videos, device)` | lazy `torch`/`transformers` import; `AutoProcessor` + `AutoModelForSpeechSeq2Seq` at fp16 on cuda; `chunk_wav` at a configurable chunk length (default 35; built as the `--cohere-chunk-s` flag); per chunk `apply_transcription_request(language="en")`, `generate(return_alignment_logits=True)`, `align_word_timestamps`; offsets added; `unaligned_words` counted per episode; VRAM peak; proven offload | ~110                                        |
| `parse_cohere_words(chunks, offset)`     | pure function: `{'text', 'timestamp': (s, e)}` to the harness word shape, offset applied, `None` timestamps dropped and counted                                                                                                                                                                                                                                                                              | ~25                                         |
| Label                                    | `f"{name} (fp16)"` on cuda, as for NeMo/Qwen (`:786-790`)                                                                                                                                                                                                                                                                                                                                                    | in dispatch                                 |
| Optional: token scores                   | `output_scores=True` + `compute_transition_scores`, mean per chunk as a pseudo `avg_logprob`                                                                                                                                                                                                                                                                                                                 | ~30, separate flag, **unverified** API path |
| Venv import path                         | install faster-whisper in the Cohere venv, or import `generate` only for whisper entrants (`tools/asr_bakeoff.py:920`)                                                                                                                                                                                                                                                                                       | ~0-25                                       |
| Cross-report agreement                   | `--report-only` reads several `--out` JSONs and merges their entrants, so `pairwise_agreement` (`tools/asr_bakeoff.py:181`) compares Whisper with Cohere across the two venvs' reports                                                                                                                                                                                                                       | ~20 + 1 test                                |
| Docstring and wiki                       | the bf16→fp16 caveat, and the "greedy only with timestamps" caveat in the report's CAVEAT line                                                                                                                                                                                                                                                                                                               | ~15                                         |

**Tests** go in `tests/test_asr_bakeoff.py` (today 41 tests, 397 lines). About 6 to 8 new tests, around 120 lines, all
with no GPU import:

- routing: `CohereLabs/cohere-transcribe-2.0` goes to Cohere; `nvidia/canary-qwen-2.5b` still goes to NeMo; `Qwen/…`
  still goes to Qwen;
- `parse_cohere_words`: offsets, `None` timestamps, empty chunks;
- the merge across two chunks keeps order and times;
- the report label carries `(fp16)`;
- importing `tools.asr_bakeoff` does not import `transformers`, checked through `sys.modules`;
- a failed load is recorded as "did not load", using a stubbed loader.

**Total:** about 250 lines of tool and 140 of tests; one coder task of half a day. Plus a `requirements-cohere.txt` (or
a documented pip line) for the separate venv. That file is outside this task's Owns list; the follow-up task decides it.

## 5. The A/B plan

**Episodes and cards.** The September run used three episodes on both cards (`docs/asr-bakeoff/gtx1060-6gb.json`,
`docs/asr-bakeoff/rtx2070s-8gb.json`):

- Solo Leveling (2024) S02E04;
- Fate/Zero (2011) S01E01;
- Cosmic Princess Kaguya! (2026), the 142-minute movie (`docs/wiki/Choosing-an-ASR-Model.md:51-53`).

Only Kaguya has a real dub reference, its mislabelled SDH track (`docs/wiki/Choosing-an-ASR-Model.md:56-62`). The run
has two phases:

- **Phase A (comparability):** the same three episodes on both cards, so the new numbers sit next to the wiki table.
- **Phase B (only if Phase A is not a drop):** the validated-show spread from `docs/glossary-bakeoff/PLAN.md` §2 (One
  Pace with and without fansub, SAO, Digimon), on the card that loaded the 2B model. This is where the missing name
  prompt shows up.

**Metrics.**

- From the harness: `wer_vs_ref` (Kaguya), pairwise `agreement_wer` (across the Whisper and Cohere reports only once
  the merge step in §4 exists; without it, agreement is computed within each report only), `blocklist_hits`, `peak_vram_mib`, `load_s`,
  per-episode `wall_s`, `word_count`, `has_word_timestamps` (`tools/asr_bakeoff.py:773-838`).
- Plus name recall and the false-name rate as defined in `docs/glossary-bakeoff/PLAN.md` §3:
  - Phase A: against the Kaguya SDH reference and the fansub tracks of the other two;
  - Phase B: against fansub tracks.
- The inventory is the Verbatim-style term list from the reference sub (PLAN.md §3), because none of the three
  September shows has a repo glossary.
- The September transcripts were stripped before commit (`docs/asr-bakeoff/README.md`), so **Whisper must be re-run**
  to get name recall.
- Plus `unaligned_words` per episode for Cohere: words the aligner could not time cannot become subtitle cues.

**Whisper's prompt.**

- `asr_bakeoff` calls `generate.load_glossary()` (`tools/asr_bakeoff.py:920`), and `run_whisper` passes
  `generate.INITIAL_PROMPT` (`:480`). With no `GLOSSARY_FILE`, that is the neutral `prompt_for` sentence.
- Phase A runs Whisper neutral, a fair model-vs-model comparison, since Cohere gets no prompt.
- Phase B runs Whisper twice, neutral and with the show's glossary prompt (`GLOSSARY_FILE=…`). The gap shows what
  Cohere gives up by having no prompt.

**Commands** (homelab; two venvs; transcripts stay out of the repo):

```sh
# Phase A, per card. Whisper entrants in the existing bake-off venv:
.venv-asr/bin/python tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models large-v3,large-v3-turbo --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" \
  --out /scratch/cohere/whisper-$CARD.json
# Cohere entrants in their own venv (transformers>=5.27, Python 3.11+; no faster-whisper needed):
.venv-cohere/bin/python tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models CohereLabs/cohere-transcribe-2.0-nano,CohereLabs/cohere-transcribe-2.0 \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/cohere/cohere-$CARD.json
# Re-print a report without a GPU (after the merge step: both reports together, for cross-family agreement):
python3 tools/asr_bakeoff.py --report-only --out /scratch/cohere/cohere-$CARD.json
```

- The 2B model is listed second: if it fails to load on the 1060, the failure is recorded and the Nano run is already
  done.
- Name recall uses the `score` step of `tools/glossary_asr_bakeoff.py` once that tool exists (PLAN.md §6). Until then
  it is a manual count on Kaguya.
- **One worker per library** (`AGENTS.md`): stop or idle the gen_loop worker on that library during the run.
- Commit only metrics, stripped like the September files: `docs/asr-bakeoff/<card>-cohere.json`.

**GPU time** (an **estimate**: Cohere's H100 RTFx figures in S1 assume batched server load, the shape the wiki
warns against, `docs/wiki/Choosing-an-ASR-Model.md:134-137`). Measured September `wall_s` totals for the three
episodes, from the two JSON files:

| Entrant                                                |          GTX 1060 |   RTX 2070 Super |
| ------------------------------------------------------ | ----------------: | ---------------: |
| Whisper large-v3 int8                                  |  1,715 s (29 min) |   911 s (15 min) |
| Whisper large-v3-turbo int8                            |    891 s (15 min) |   766 s (13 min) |
| Qwen3-ASR-1.7B fp16 (closest size analogue for the 2B) | 6,678 s (111 min) | 2,035 s (34 min) |
| Qwen3-ASR-0.6B fp16 (analogue for Nano)                | 6,302 s (105 min) | 2,033 s (34 min) |

**Phase A budget**, assuming Cohere is no slower than the Qwen analogue (**unverified**):

- 2070S: about 15 + 13 + 34 + 34 ≈ 1.6 h, plus loads.
- 1060: about 29 + 15 + 105 + 111 ≈ 4.3 h, plus loads. The 2B is budgeted at the Qwen3-ASR-1.7B time, in case it
  loads.

**Phase B:** about 32 episodes × 3 passes on one card, sized as in PLAN.md §4 (about 4 to 9 h).

**Decision rule** (thresholds are proposals; confirm before the run):

- **Drop** if any of these holds:
  - the 2B model fails to load or run on the 8 GB card, and Nano's Kaguya WER is no better than large-v3's
    (18.25% on the 2070S, 18.93% on the 1060);
  - or the best Cohere entrant's Kaguya WER is not at least 2 points below large-v3 on the same card;
  - or more than 2% of its words are unaligned;
  - or fp16 output is garbled.
- **Offer as an option** (a `WHISPER_MODEL`-style switch, documented as "no name prompt, no confidence") if both of
  these hold:
  - it beats large-v3 by at least 2 points of Kaguya WER;
  - in Phase B its name recall is within 2 points of Whisper **with** the glossary prompt, and its false-name rate is
    no higher.

  Phase B is the only test that charges for the missing prompt.

- **Switch the default** only if all of these hold:
  - the option criteria hold on both cards: Nano on the 1060 is acceptable;
  - wall time is no worse than 2× large-v3 on the same card;
  - a replacement exists for the confidence signals repair and the flag rule use (`repair.py:325`,
    `hallucination.py:176-179`).

  That last point is its own design task, so "switch" realistically follows "option".

## 6. coolcoder613eb's patches

- **No public DubTitlerr fork or branch.** `GET /repos/coolcoder613eb/DubTitlerr` returns "Not Found" (S6). The forks
  of `XenaRathon/DubTitlerr` are `shashikiran797`, `flujo-app` and `SaxxyToo`, none by coolcoder613eb (S6).
- **The patches are private so far.**
  - In the issue, coolcoder613eb asked on 2026-12-13 for "a discord or email or whatever I could send you my patches".
  - The maintainer replied on 2026-12-14 with their Discord handle (S6).
  - No patch is attached to the issue.
- **Related public work.** Their fork `coolcoder613eb/audio.cpp` (of `0xShug0/audio.cpp`) has two commits authored by
  them, both about OmniVoice Latin text-to-speech support (`468b981`, 2026-11-17; `17fddff`, 2026-11-18), and none about
  Cohere (S6).
  - Upstream `audio.cpp` is listed on the Cohere model card as a runtime "with word timestamps and forced alignment"
    (S1 line 465).
  - Whether their private patches use it is **unverified**.
- Their public gists (6) are unrelated (S6).
- Nothing was posted or sent anywhere.
