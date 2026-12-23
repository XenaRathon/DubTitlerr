# ASR bakeoff — measured results

Per-entrant results from `tools/asr_bakeoff.py`, run 2026-09-04 on two cards. The narrative
— which model wins, why each failure is a hardware ceiling or an environment bug — is
[Choosing an ASR model](../wiki/Choosing-an-ASR-Model.md). These files are the numbers behind it.

| File                | Card                         |
| ------------------- | ---------------------------- |
| `gtx1060-6gb.json`  | GTX 1060, 6 GB, Pascal       |
| `rtx2070s-8gb.json` | RTX 2070 Super, 8 GB, Turing |

**Metrics only.** The harness also emits every entrant's full transcript (`texts`, `words`,
per-episode `text`) — that is a commercial dub's script, so it is stripped before the report
enters this repository, along with the release tags in each episode filename. `wer_vs_ref`,
`peak_vram_mib`, `load_s`, `wall_s` and the confidence distributions are what the write-up
cites, and they are all kept. Re-run the harness locally if you need the transcripts.
Scoring strips `<|...|>`, `[...]` and `(...)` spans from the hypothesis text before WER, so a real word inside parentheses that is part of the speech is also lost (the accepted cost).

## Environment record

Every report carries an `env` block: the Python version, the OS string, one version per
package in the venv (`torch`, `torchaudio`, `transformers`, `crisperwhisper`, `nemo_toolkit`,
`qwen-asr`, `faster-whisper`, `ctranslate2`, `demucs`, `pysubs2`, `jellyfish`, `numpy`, or
`"not installed"`), the CUDA runtime and driver when `torch` is already imported, and the GPU name and VRAM from `nvidia-smi` (null where there is none). Only the first
`nvidia-smi` GPU is recorded, so on a multi-GPU host set `CUDA_VISIBLE_DEVICES` knowingly.
It records no environment variables, hostnames, usernames or paths. A merged `--report-only`
report lists each input's `env` under `envs`; its own top-level `env` is the merging host's
environment, separate from each input's own. `--report-only` prints one env summary line per input
(file name, python, torch, GPU, and the packages that differ from the first input)
plus one `ENV MISMATCH` line naming any package with different versions across the
inputs — or `envs match` when they agree — so runs from different venvs cannot be
compared as if they matched.

## Running the Cohere entrant

Cohere Transcribe 2 (`CohereLabs/cohere-transcribe-2.0` and `-nano`) runs through transformers ≥ 5.27, in a venv of its
own. The plan and decision rule are in [cohere-transcribe-2.md](cohere-transcribe-2.md) §5.

```sh
python3.11 -m venv .venv-cohere
.venv-cohere/bin/pip install -r tools/requirements-cohere.txt

# Whisper entrants, in the existing bake-off venv:
.venv-asr/bin/python tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models large-v3,large-v3-turbo --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" \
  --out /scratch/cohere/whisper-$CARD.json
# Cohere entrants, in their own venv (no faster-whisper needed):
.venv-cohere/bin/python tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models CohereLabs/cohere-transcribe-2.0-nano,CohereLabs/cohere-transcribe-2.0 \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/cohere/cohere-$CARD.json
# Both reports together, with agreement computed across them (no GPU):
python3 tools/asr_bakeoff.py --report-only --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" \
  --out /scratch/cohere/whisper-$CARD.json --out /scratch/cohere/cohere-$CARD.json
```

- **Phase B runs Whisper twice** (neutral, then with the glossary prompt), and both runs carry the same model label, so the
  merge refuses to put them in one report. Merge each Whisper run with the Cohere report separately: one `--report-only`
  call for the neutral report and the Cohere report, a second for the glossary report and the same Cohere report. Agreement
  is joined per episode by name, so the reports need not list the episodes in the same order.
- **bf16 → fp16.** The weights ship in bf16, which neither Pascal (GTX 1060) nor Turing (RTX 2070 Super) runs natively, so
  the harness loads them as fp16. Check the transcripts as well as the load: fp16 output from a bf16-trained model is
  unproven.
- **Greedy only.** Word timestamps need greedy decoding with one sequence per input, so the Cohere entrants run without
  beam search (Whisper runs beam 7). The report labels them `(fp16)`.
- **Settings** are command-line flags, and the default is logged when one is not given:
  - `--cohere-chunk-s`: seconds of audio per transcribe call, default 35;
  - `--cohere-transcript-mode`: `clean` by default, which drops fillers like "uh"; `verbatim` keeps them.
- **`unaligned_words`**, per episode and in total: words the aligner could not time. They cannot become subtitle cues.

## Resilience on GPU runs

- **Cohere alignment tokenizer.** The Cohere entrant needs one online `AutoProcessor` load per model to cache the alignment tokenizer; an offline run otherwise falls back to the root tokenizer (16384 ids, blank 13764) against the 14965-class CTC head, so the harness retries `alignment_tokenizer` from the subfolder and disables the aligner for that run with a logged/reported `aligner-disabled` reason if it still disagrees (the transcript text is kept).
- **Per-chunk aligner failures.** A failed Cohere `align_word_timestamps` call keeps that chunk's text, counts its words as `unaligned_words`, records `align_errors` (`count` and first message) in the report, and logs the episode, chunk index, text length, sorted non-ASCII characters `repr`, and exception.
- **Fatal CUDA errors.** An illegal memory access / device-side assert / `AcceleratorError` / `CUBLAS_STATUS_EXECUTION_FAILED` stops remaining GPU entrants as `not-run: cuda-fatal earlier`, still lets `api:` and `gemini:` entrants run, writes the report after every entrant, and exits non-zero telling you to re-run the rest in a fresh process.

## Qwen3-ASR with per-show context

`Qwen/Qwen3-ASR-1.7B` takes a free-text `context` string on `transcribe()`, which the package puts in the chat template's
system message ahead of the audio; there is no separate hotword argument, so hotwords are terms written into that string.
`--qwen-context` fills it per episode:

- `none` (default, logged): no `context` argument at all, the call every earlier run made.
- `glossary`: the show's glossary prompt, as `glossary.prompt_for` hands it to Whisper. The glossary is the first ancestor
  directory of the episode with a `<name>.json` in `--glossaries`.
- `glossary+baseline`: that, plus the episode's own fansub-track terms (the Baseline extractor of
  `tools/glossary_asr_bakeoff.py`).

```sh
.venv-asr/bin/python tools/asr_bakeoff.py "$EP1" "$EP2" --models Qwen/Qwen3-ASR-1.7B \
  --qwen-context glossary+baseline --glossaries /scratch/gbo/glossaries --out /scratch/qwen-ctx.json
```

The report label carries the mode (`Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary)`), so a run without context and runs with it merge
into one report. The context is capped at 1500 characters: the package documents no limit on the string (the text model's
window is 65536 tokens, shared with the audio), so this is the harness's own small budget. Baseline terms are dropped from the
end, least frequent first, and every episode's log line says what was kept.

## IBM Granite Speech 4.1 2B Plus

`ibm-granite/granite-speech-4.1-2b-plus` runs through transformers ≥ 5.8 (`AutoProcessor` /
`AutoModelForSpeechSeq2Seq`) in its own venv with torch and torchaudio. The
[model card](https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus) documents speaker-attributed ASR and
word-level timestamps as two prompt modes (`[Speaker N]:` tags and `[T:N]` end-centisecond tags, 10 s rollover), and
says audio segments work well up to 9 minutes for ASR/SAA and 3.5 minutes for timestamps. The harness therefore chops at
3.5 minutes and runs both documented prompts per chunk (speaker turns are aligned onto the timestamped words). The Plus
model emits no punctuation or casing; WER/agreement use the harness's normalisation, and the report records that in
`text_style`. The report label carries `(fp16, bias=...)`; fp16 follows the other local entrants because the
homelab Pascal/Turing cards do not run bf16 natively. fp16 activations from bf16-trained weights can overflow, so the
first real run should be checked for empty or garbled chunks (a `text` empty or timestamp words missing) before trusting
its WER.

```sh
.venv-granite/bin/python tools/asr_bakeoff.py "$EP1" "$EP2" \
  --models ibm-granite/granite-speech-4.1-2b-plus --granite-biasing glossary \
  --glossaries /scratch/gbo/glossaries --out /scratch/granite.json
```

`--granite-biasing` is `none` (default, logged) or `glossary`: the glossary vocabulary (`names`, `phrases`, canonical
`hard_fixes` values via `glossary_asr_bakeoff.inventory_of`) is appended as the model card's `Keywords: ...` prompt
suffix. The docs state no numeric keyword cap; the harness keeps the first 60 unique terms and logs truncation. The two
arms stay distinct in a merged report through the `bias=` label.

## CrisperWhisper 2.0

`--models nyralabs/CrisperWhisper2.0_large` (also `_turbo`, `_medium`, `_small`) runs CrisperWhisper 2.0 through the
`crisperwhisper` package's `transformers` backend in its own venv. The `[ct2]` extra needs
`ctranslate2-crisperwhisper`, a fork that conflicts with `faster-whisper`, so this entrant stays on the transformers
route ([package documentation](https://github.com/nyrahealth/CrisperWhisper/blob/main/DOCS.md)). `--crisper-mode
verbatim|intended` selects the decoder prompt prefix: `verbatim` keeps fillers and disfluencies, `intended` is the
default (logged) and carries `mode=` in the report label so the two runs never merge as one entrant. The package is
imported lazily inside the runner; in a venv without it the entrant is `NOT RUN` with a clear line and every other
entrant still imports and runs.

```sh
python3.11 -m venv .venv-crisper
.venv-crisper/bin/pip install "crisperwhisper[transformers]" pysubs2
.venv-crisper/bin/python tools/asr_bakeoff.py "$EP1" "$EP2" \
  --models nyralabs/CrisperWhisper2.0_large --crisper-mode intended --out /scratch/crisper.json
```

Do not install `faster-whisper` or upstream `ctranslate2` in this venv beside the `[ct2]` extra: upstream overwrites the
fork's files in site-packages (the package docs warn about this). Prefer a dedicated venv with only
`crisperwhisper[transformers]` and `pysubs2`; the harness imports `pysubs2`, so the entrant needs it too.

Hardware, as observed on 2026-12-22: the entrant needs about the whole of an 8 GB card, and it ran out of memory on
a 6 GB card. A Pascal card (GTX 10xx) needs torch 2.7.1+cu126, because torch 2.16+cu132 ships no sm_61.

- **Report fields.** The entry carries `crisper_mode`, `has_word_timestamps`, `timing_source` (`word` when word times
  came back, otherwise `text`), `confidence_source`, `confidence_missing_fields` and `words` rows of
  `{text, start, end, prob}`. Word timestamps come from the package's cross-attention Viterbi alignment. Per-word
  probabilities are carried as returned (a real 0.0 stays 0.0); because the package gives no segment `avg_logprob` or
  `no_speech_prob`, probabilities present makes `confidence_source: partial` with
  `confidence_missing_fields: ["avg_logprob", "no_speech_prob"]`. With no probability at all the report says
  `confidence_source: none`, `prob: null` and missing fields `["avg_logprob", "no_speech_prob", "prob"]`; unknown is
  never reported as clean. `hotwords` is never passed: it is a Pro feature and passing it to the free models warns and
  degrades them.
- **Long audio and mode.** Each episode is passed whole to the package's `continuation` longform path: audio longer
  than 30 s is sliced into overlapping 30 s windows at a 26 s stride, each next chunk is conditioned on the last
  confirmed words, and timestamps are mapped back to the original audio, so a 24 minute episode needs one model load
  and one transcription call. `verbatim` and `intended` differ only by the decoder prompt prefix.
- **Tags and fillers.** Verbatim output can contain bracket fillers and vocal events (`[UM]`, `[UH]`, `[laughter]`, ...)
  and prompt markers (`[verbatim_N]`, `[intended_N]`, `<htx>`, `<ehtx>`, `<vtx>`, `<evtx>`, `<ctx>`, `<ectx>`, `<sot>`,
  `<eot>`). Scoring strips all of these before WER, so no tag or marker counts as a word; the raw transcript stays in
  the report. A verbatim cut-off token such as `th-` is also removed before WER, but only from the CrisperWhisper
  verbatim hypothesis: the shared normalisation, reference scoring and every other entrant keep trailing-hyphen words,
  and the raw report text still has the cut-off.
- **Licence.** The inference code is MIT, but the model weights and every output are under the nyra health
  Non-Commercial Research License (https://huggingface.co/nyralabs/CrisperWhisper2.0_large/blob/main/LICENSE.md):
  benchmarking and other non-commercial research only, nothing bundled and nothing shipped. Pro weights are commercial
  only: any `_pro` id (any case) is refused with `NOT RUN` and the licence named before the package is imported.

Distil-Whisper large-v3.5: `--models distil-large-v3.5` loads on the faster-whisper runner; faster-whisper 1.2.1 maps that built-in name to `distil-whisper/distil-large-v3.5-ct2` in its `_MODELS` table (`faster_whisper/utils.py:28`), while the plain transformers checkpoint `distil-whisper/distil-large-v3.5` does not load there.

## Running an API entrant (OpenAI-compatible transcription)

`--models api:<model>` sends the episode audio to an OpenAI-compatible `POST <base>/audio/transcriptions` endpoint,
[OpenRouter](https://openrouter.ai/docs/guides/overview/multimodal/stt) by default. It needs no GPU and no extra packages
(stdlib HTTP), so it runs in any venv that runs the harness.

```sh
export OPENROUTER_API_KEY=...   # your key; the harness reads it from the environment only and never prints it
python3 tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models api:fish-audio/transcribe-2-pro:free \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/api/fish.json
# merge with the local entrants' reports, as for Cohere:
python3 tools/asr_bakeoff.py --report-only --out /scratch/cohere/whisper-$CARD.json --out /scratch/api/fish.json
```

Other models on OpenRouter run the same way by name alone, for example `api:cohere/transcribe-2`,
`api:openai/whisper-large-v3`, `api:nvidia/nemotron-3.5-transcribe` or `api:google/gemini-3.5-transcribe`.
Settings are flags, and the default is logged when a flag is not given:

- `--api-base`: the base URL, default `https://openrouter.ai/api/v1`. Any OpenAI-compatible server works, a local one
  included.
- `--api-key-env`: the **name** of the environment variable holding the key, default `OPENROUTER_API_KEY`. The key
  itself is never a flag.
- `--api-chunk-s`: seconds of audio per request, default 300, at most 779. Requests are multipart uploads, capped at
  25 MB, and the harness's 16 kHz mono WAV is 32 kB/s. Upstream providers also time out after 60 s per request; a model
  that keeps timing out needs smaller chunks.

**Request budget.** Each chunk is one request: ceil(episode minutes × 60 / chunk seconds) per episode. At the default,
a 24-minute episode is 5 requests and a 142-minute film 29. OpenRouter's `:free` variants allow 20 requests a minute and
50 a day (1,000 a day once 10 credits have been bought), so a free run covers about ten TV episodes a day.

- **Rate limits and errors.** A 429, a 5xx or a network error is retried up to 5 times with exponential backoff and
  jitter, honouring `Retry-After`; each retry is logged. A chunk that still fails makes that episode an error row, never
  a partial transcript. A final 429, or a `Retry-After` beyond 5 minutes (a daily quota), stops the entrant, and the rest
  of the episodes read `not-run`. A 401, 402 or 403 stops it at once.
- **Resume.** With `--out`, every finished chunk and episode is appended to `<out>.<model>.jsonl`. Re-run the same
  command the next day and only what is missing is sent.
- **Timings.** The harness asks for word and segment timestamps (`verbose_json`). The report's `timing_source` says what
  came back: `word`, `segment`, or `text` when the model returns text only. A model that refuses `verbose_json` is asked
  for plain text from then on, and every word counts in `unaligned_words`, because it cannot become a cue.
- **Wall time** includes upload, queueing and backoff (`wait_s` per episode), so it is not comparable with a local GPU's.

**Privacy.** An API entrant uploads the episode's dub audio, a commercial recording, to a third-party provider, and
through OpenRouter to whichever upstream provider serves the model. Free tiers may log or keep the inputs. Run it only on
audio you are willing to send to that provider, and check the provider's data policy first.

## Running a Fish Transcribe 2 Pro entrant (`fish:<model>`)

`--models fish:<model>` adds Fish Transcribe 2 Pro (`transcribe-2-pro`) through the shared API transport. A namespaced
id such as `fish:fish-audio/transcribe-2-pro:free` uses OpenRouter's OpenAI-compatible
`POST https://openrouter.ai/api/v1/audio/transcriptions`; a bare id (`fish:transcribe-2-pro`) uses Fish's own multipart
`POST https://api.fish.audio/v1/asr` with the exact `model: transcribe-2-pro` header
([Fish speech-to-text guide](https://docs.fish.audio/features/speech-to-text),
[API reference](https://docs.fish.audio/api-reference/endpoint/openapi-v1/speech-to-text),
[OpenRouter model guide](https://openrouter.ai/fish-audio/transcribe-2-pro:free/llms.txt)). The entrant takes the base
URL and the **name** of the key environment variable from the existing `--api-base` and `--api-key-env` flags (defaults:
OpenRouter base and `OPENROUTER_API_KEY`, or Fish's base and `FISH_API_KEY` for a bare model id); the key is read from
the environment and never printed, logged, cached or written to the report. The OpenRouter route supports word and
segment timestamps but rejects `diarize` and `keyterms`; it sends neither field, and speaker markers arrive inline in
the text as `<|speaker:N|>` tags. Fish's own endpoint supports word timestamps and the `keyterms` arm. Chunking,
429/5xx backoff, auth stop and per-chunk/per-episode JSONL resume are shared with `api:`; a failed chunk names the chunk
and the server's error.

```sh
export OPENROUTER_API_KEY=...
python3 tools/asr_bakeoff.py "$EP1" "$EP2" \
  --models fish:fish-audio/transcribe-2-pro:free --fish-arm none \
  --ref "$(basename "$EP2")=$EP2_SDH_SRT" --out /scratch/fish-none.json
# Fish's own endpoint supports both arms:
export FISH_API_KEY=...
python3 tools/asr_bakeoff.py "$EP1" "$EP2" --models fish:transcribe-2-pro --fish-arm none --out /scratch/fish-direct.json
python3 tools/asr_bakeoff.py "$EP1" "$EP2" \
  --models fish:transcribe-2-pro --fish-arm glossary --glossaries glossaries \
  --ref "$(basename "$EP2")=$EP2_SDH_SRT" --out /scratch/fish-glossary.json
```

- **Two arms.** `--fish-arm none` (default, logged) sends no keyterms on either route. `--fish-arm glossary` takes the show's glossary
  through the same lookup and inventory as the Granite biasing path (`names`, `phrases` and canonical `hard_fixes`
  values) and fits it to Fish's documented keyterm limits: at most 128 terms, each at most 50 characters and 8 words,
  without an ASCII comma, backslash, `< > [ ] { }`, control/invisible characters, or a reserved
  `style:`/`format:`/`verbatim:`/`tags:`/`language hint:`/`glossary:` prefix; case/width duplicates are collapsed. Every
  dropped term is counted and sampled in the log. Fish also limits all terms together to 1024 tokens, which the server
  enforces (a 400 error names `keyterms[position]`). The report label carries the arm (`(arm=none)` or
  `(arm=glossary)`), so both runs merge into one report. `keyterms` is available only on Fish's own endpoint; a
  namespaced OpenRouter id with `--fish-arm glossary` is `NOT RUN` before any request and points to the bare direct id
  `fish:transcribe-2-pro`, because the OpenRouter route refuses keyterms.
- **Word timestamps on.** Both routes request word-level timings (`timestamp_granularities[]=word` on OpenRouter,
  `ignore_timestamps=false` on Fish's own API). The report records `has_word_timestamps` and `timing_source` (`word`,
  `segment` or `text`), so a run that did not get word times says so.
- **Tags and speaker turns.** Speaker markers (`<|speaker:N|>`) and bracketed audio-event/cue text (`[laughter]`,
  `[高兴]`, any language) stay in the raw reported transcript but are stripped before WER scoring the same way as the
  #136 tag stripping, and never count as words. On Fish's own endpoint, timed `speaker_turns` are kept in the
  Granite/Gemini report shape (`episode.speakers` turns, `episode.chunks`, speaker ids on words/segments) for later
  speaker scoring; the OpenRouter route returns no speaker labels on `words`, and text speaker tags are not turned into
  timed turns. No speaker metric is built here. The shared chunker splits every episode (300 s default), so
  conversations are split across requests and speaker ids reset per chunk (`speaker_id_scope: per-chunk` on the report
  entry); Fish's guide recommends sending the whole recording, up to 60 minutes, in one request because speaker labels
  are consistent only within one response.
- **Confidence unknown.** Fish documents no per-word or per-segment confidence, so the report and every episode record
  carry `confidence_source: none` (unknown, never clean).
- **Free tier and terms.** Fish's Terms of Use (https://fish.audio/terms/) license the free services for internal,
  personal, non-commercial use; commercial use requires Paid Services. OpenRouter's free-variant limits (re-read
  2026-12-21, https://openrouter.ai/docs/api_reference/limits) are 20 requests per minute and 50 per day with fewer than
  10 credits purchased, rising to 1,000 per day with at least 10 credits purchased. Both routes upload the episode's dub
  audio, a commercial recording, to Fish and/or OpenRouter, and free tiers may log or retain inputs; run only on audio
  you are willing to send.

## Running a MOSS-Transcribe-Diarize entrant (`moss:<model>`)

`--models moss:<model>` sends the episode audio to an operator-run
[MOSS-Transcribe-Diarize](https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize) server
([SGLang or a pinned vLLM nightly](https://github.com/OpenMOSS/MOSS-Transcribe-Diarize)) exposing the same
OpenAI-compatible `POST <base>/audio/transcriptions` endpoint the `api:` entrant uses, so the retry/backoff/auth-stop
and chunk/episode JSONL resume machinery is shared. It needs no GPU and no extra packages (stdlib HTTP), so it runs in
any venv that runs the harness.

The model is a 0.9B joint ASR+diarization model (Apache-2.0, 50+ languages) whose spans print as
`[start][Sxx]text[end]`, with the speaker ids assigned relative to that input only; a single pass handles up to 90
minutes of audio.

```sh
# an SGLang server on the default port, keyless:
python3 tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models moss:OpenMOSS-Team/MOSS-Transcribe-Diarize \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/moss/moss.json
```

Settings are flags, and the default is logged when a flag is not given:

- `--moss-base`: the server's base URL, default `http://localhost:8000` (the serving default port).
- `--moss-key-env`: the **name** of the environment variable holding the key, default `MOSS_API_KEY`. An empty or
  unset variable sends no `Authorization` header at all, for a keyless local server; the key itself is never a flag.
- `--moss-chunk-s`: seconds of audio per request, default 600, at most 779. 600 s is far inside the model's own
  90-minute single-pass window, so chunking here only bounds per-request latency and memory; the cap stays the 25 MB
  multipart one the endpoint shape shares with the `api:` entrant.
- `--moss-max-new-tokens`: the server-side generation budget per request, default 65536 (the serving docs' long-audio
  example). It is sent as a form field; a server that does not take it ignores unknown fields.

- **Timings and speakers.** The harness asks for `verbose_json` first: an SGLang omni server returns parsed speaker
  segments, which land in the report with their `speaker` keys. Anything else (a `json` reply, or `verbose_json`
  refused with a 400, which falls back to plain text from then on) is parsed as the canonical `[start][Sxx]text[end]`
  spans: a span without `[Sxx]` keeps its times but no speaker key, an unclosed span or an end before its start keeps
  its text untimed, and an unreadable line is counted, logged and skipped. Tags and timestamps never reach the scored
  text. The report's `timing_source` says what came back (`segment` in the usual case); every word without a time
  counts in `unaligned_words`, because it cannot become a cue.
- **Speaker turns.** Every episode carries `chunks` (the per-chunk spans) and `speakers` (the Granite turn shape:
  `speaker`, `start`, `end`, `text`, `chunk`, `chunk_start`, `chunk_end`), for the #134 diarization comparison. A
  response with no speaker ids still gives the chunk spans, with an empty turn list. Speaker ids
  reset every chunk — S01 in chunk 0 is not S01 in chunk 1 — and the report says so on the entry (`speaker_id_scope:
per-chunk`) and in the verdict caveat.
- **Cache isolation.** Chunk records carry `parser=moss` (and the token budget) in the cache base, so `moss:` chunks
  never reuse `api:` records for the same audio, and a budget change re-sends.
- **Wall time and privacy.** The per-request socket timeout covers the whole chunk (three times the audio duration,
  floored at 180 s), because a local server answers only when the chunk is done. The audio stays on the operator's
  own server, not a third-party provider's — but it is still a commercial recording leaving the machine, so run it
  only against a server you trust with it.

## Running a Gemini entrant (`gemini:<model>`)

`--models gemini:<model>` calls Gemini's batch transcription endpoint,
`POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent`, with the key in the
`x-goog-api-key` header (never a URL query). Batch models only; the `-live` models are rejected. Docs read 2026-12-15:
[Gemini Transcribe 3.5 API guide](https://ai.google.dev/gemini-api/docs/generate-content/transcribe),
[Gemini Transcribe 1 model page](https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1),
[audio input limits](https://ai.google.dev/gemini-api/docs/audio),
[pricing](https://ai.google.dev/gemini-api/docs/pricing) and
[data logs policy](https://ai.google.dev/gemini-api/docs/logs-policy).

```sh
export GEMINI_API_KEY=...   # or name another variable with --gemini-key-env

# Arm (a) timing: word_timestamp + diarization, mode VERBATIM
python3 tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models gemini:gemini-transcribe-1,gemini:gemini-3.5-transcribe \
  --gemini-arm timing \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/gemini/timing.json

# Arm (b) vocab: custom_vocabulary from the show glossary + honorifics
python3 tools/asr_bakeoff.py "$SOLO" "$FATEZERO" "$KAGUYA" \
  --models gemini:gemini-transcribe-1,gemini:gemini-3.5-transcribe \
  --gemini-arm vocab --glossaries glossaries \
  --ref "$(basename "$KAGUYA")=$KAGUYA_SDH_SRT" --out /scratch/gemini/vocab.json
```

- **Two arms, because the API forbids mixing them.** `custom_vocabulary` cannot be combined with word timestamps or
  diarization, so arm `timing` turns on `wordTimestamp` and `diarization` with `mode: "VERBATIM"` (required for
  timestamps), and arm `vocab` sends `customVocabulary` only. The report label carries the model, arm and codec, e.g.
  `gemini:gemini-3.5-transcribe (arm=timing, codec=flac)`.
- **Vocabulary arm.** Terms come from the show's glossary (names, phrases, hard-fix values and terms in the stored
  prompt), found with `find_glossary` and `prompt_for` the same way the Qwen context option does, plus `-san`, `-kun`,
  `-sama`, `-senpai` and `-chan`. The list is deduplicated, capped at the documented 1000 terms (the API's best results
  are up to 100, though; a cap truncation is logged).
- **Request and audio.** Each chunk is sent inline as `contents[].parts[].inlineData` (base64) with
  `generationConfig.audioTranscriptionConfig`; `languageCodes` is `["en-US"]`. The inline request limit is 20 MB total,
  so the harness prefers 16 kHz mono FLAC and falls back to MP3 at 96 then 64 kbps until the request fits; the codec
  used is recorded in the label and episode cost. Larger inputs would need the Files API, which this entrant does not use
  because its chunks stay under 20 MB. Supported input formats include FLAC (`audio/flac`), MP3 (`audio/mp3`) and WAV.
- **Chunking, quietest gap first.** The shared chunker cuts at the centre of the quietest 0.5 s gap inside a 10-14 minute
  window (default `--gemini-chunk-min-s 600 --gemini-chunk-max-s 840`), which catches the eyecatch on a ~23 minute
  episode instead of cutting mid-dialogue; later chunks are shifted onto one timeline by their offset. The window is
  clamped to the documented model/arm limits:

  | Model                   | Arm                                  | Documented limit                          | Harness cap          |
  | ----------------------- | ------------------------------------ | ----------------------------------------- | -------------------- |
  | `gemini-transcribe-1`   | `timing` (diarization)               | up to 15 min with speaker diarization     | 14:59 (below 15 min) |
  | `gemini-transcribe-1`   | `vocab`                              | up to 8 h transcription / word timestamps | 8 h                  |
  | `gemini-3.5-transcribe` | `timing` (timestamps or diarization) | 30 min                                    | 30 min               |
  | `gemini-3.5-transcribe` | `vocab`                              | 1 h unary audio                           | 1 h                  |

  The same silence-cut helper is available to the `api:` entrant with `--api-silence-chunks` (off by default, which
  keeps the fixed chunks).

- **Speakers.** With `timing`, each returned word (and part segment) keeps its `speakerLabel` in the report's `words`
  rows; diarization supports up to 8 speakers (3+ is experimental per the docs).
- **Rate limits and resume.** Retries, `Retry-After`, redirect refusal, the chunk/episode JSONL cache and key redaction
  are shared with the `api:` entrant. Without an explicit `--gemini-key-env`, `GEMINI_API_KEY` is used and the default
  is logged. `--gemini-arm` defaults to `timing` and is logged.
- **Completeness and timeouts.** Only a candidate whose `finishReason` is `STOP` is accepted; `MAX_TOKENS`, `SAFETY`,
  `RECITATION`, `OTHER` or a missing value raises an error, stops the Gemini run at that first incomplete chunk (chunks
  already finished stay cached), caches nothing for the failed episode, and exits non-zero naming the reason, episode
  and chunk, so a rerun retries it. `--gemini-timeout-s` sets the per-request timeout (default 600 s, logged), sized for
  a 15-30 minute chunk; a timeout or connection drop after upload is re-sent at most once and logged at WARNING as a
  possible double charge, while a pre-send `URLError` (DNS, connect refused, connect timeout) keeps the normal retry
  count. Chunk cache records store start and end offsets, and a record whose offsets differ from the current silence
  plan is a cache miss; offset-less records written by origin/main still hit in fixed chunk mode only.
- **Free-tier limits (unverified).** The homelab's figures are 30 requests/minute, 100k tokens/minute and 300
  requests/day. The rate-limit docs read on 2026-12-15 describe the RPM/TPM/RPD dimensions but did not show this
  model's numeric row, so treat those numbers as unverified and check AI Studio before a run.

The entrant sends `generationConfig.maxOutputTokens` (`--gemini-max-output-tokens`, positive, default 262144 — the
documented ceiling for `gemini-transcribe-1`; logged with `(default)` when used and recorded in the report with its
`default`/`flag` source). A non-STOP
response is saved before the error is reported as `<cache dir>/failed/<episode>-chunk<N>-<UTC timestamp>.json` with only
`finishReason`, `usageMetadata` and `text` (no key, headers or URL); the chunk stays uncached so a rerun retries it, and
a write failure is logged without masking the original error.

- **Repetition loops (seen on `gemini-transcribe-1`).** A chunk response that finished without STOP whose text is a
  run of the same line 6+ times in a row (`GEMINI_LOOP_MIN_REPEAT`; a doubled line alone never counts) fails by name
  as `repetition loop: <line> repeated <n> times (finishReason <reason>, <tokens> output tokens)` instead of only
  `MAX_TOKENS`. A STOP response that repeats a line is a chant in the audio and parses as before. The original
  looping response is captured before anything else. The timing arm then retries the chunk once from 5 s earlier
  (`GEMINI_LOOP_RETRY_SHIFT_S`, clamped at the episode start) under its own shifted cache offsets, so the failed
  boundary is never reused or poisoned, and trims every retry word and timed segment starting before the original
  chunk start, so the previous chunk's tail is not transcribed twice; the retry and its result are logged, and a
  retry that also loops fails with the loop message. The vocab arm never retries: its text has no timestamps to trim
  an overlap, and the Transcribe guides document no sampling knob for this request shape (parameter reference: only
  `language_codes`, `custom_vocabulary`, `word_timestamp`, `diarization`, `mode`).

**Privacy.** A Gemini entrant uploads the episode's dub audio, a commercial recording, to Google. On the free tier the
pricing page marks "Used to improve our products: Yes"; the logs policy says unpaid-services data may be reviewed by
humans. Only run it on audio you may send to Google, and use a paid project if that is not acceptable.

## Running a Google Cloud Speech-to-Text entrant (`gcp:<model>`)

`--models gcp:chirp_2` and `--models gcp:chirp_3` add Google Cloud Speech-to-Text V2 entrants using the
regional `BatchRecognize` API from Cloud Storage. They are optional tools with two extra packages, imported
lazily only when a `gcp:` entrant actually runs; the pipeline has no dependency on them. Install both in a
separate venv:

```sh
python3.11 -m venv .venv-gcp
.venv-gcp/bin/pip install google-cloud-speech google-cloud-storage
export GOOGLE_APPLICATION_CREDENTIALS=...   # path to a service-account key; the harness never prints it
export GCP_PROJECT_ID=...
export GCS_BUCKET=...                       # bucket name; objects go under dubtitlerr-stt-tests/
# optional: override the model default location with GCP_STT_LOCATION
.venv-gcp/bin/python tools/asr_bakeoff.py "$EP1" "$EP2" \
  --models gcp:chirp_2,gcp:chirp_3 --gcp-arm none \
  --ref "$(basename "$EP2")=$EP2_SDH_SRT" --out /scratch/gcp.json
```

- **Credentials and missing settings.** Authentication uses only `GOOGLE_APPLICATION_CREDENTIALS`; the project
  comes from `GCP_PROJECT_ID`, the bucket from `GCS_BUCKET` and the location from `GCP_STT_LOCATION`. A missing
  variable, project or bucket, or missing packages, makes the entrant `NOT RUN` naming what is missing, without
  printing the key path, project id, bucket name or any key value. `chirp_2` defaults to `us-central1`; `chirp_3`
  defaults to `us`; both use the regional endpoint `<location>-speech.googleapis.com` and a recognizer under that
  location. Neither model supports the `global` endpoint. `chirp_2` is offered in `us-central1`, `europe-west4` and
  `asia-southeast1`; the current Chirp 3 model page lists only the `us` and `eu` multi-regions, so `chirp_3`
  accepts only those two and any other override (including `global`, `us-central1`, or retired preview regions) is
  `NOT RUN` before upload. Query the Locations API for live availability
  ([Chirp 2](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-2),
  [Chirp 3](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3),
  [supported languages](https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages),
  [Locations API](https://docs.cloud.google.com/speech-to-text/docs/locations)).
  The request sets `language_codes=["en-US"]`, automatic punctuation, word time offsets, automatic decoding and
  inline output for the single uploaded file
  ([BatchRecognize](https://docs.cloud.google.com/speech-to-text/docs/batch-recognize)).
- **Audio and cleanup.** Audio is extracted through the harness's English-dub path and encoded by `ffmpeg` to
  mono 16 kHz FLAC with `-vn -ac 1 -ar 16000 -c:a flac`, then uploaded under
  `gs://<GCS_BUCKET>/dubtitlerr-stt-tests/`. Only FLAC is uploaded. `chirp_2` sends a full episode (up to 8
  hours); `chirp_3` accepts at most 20 minutes per file with word timestamps, so longer audio is split at quiet
  gaps through the existing `chunk_wav` helper and every word/segment offset is shifted back onto the original
  timeline. `--cleanup` deletes each uploaded object after its episode finishes or fails definitely, including
  after a per-file recognition error or a definite pre-execution rejection (local temporary files are always
  removed). A `BatchRecognize` operation that finishes with an error status (the operation reports done with an
  error, whether `operation.result()` raises that error or a completed response carries a per-file error) is
  terminal: its pending record is cleared, the object is deleted under `--cleanup`, and the failure is reported
  once without retrying the operation within the same run. A done operation without an error whose result polling
  fails, and a local parse/cache failure or interrupt after `result()` returned, keep the pending record and the
  object: cleanup is deferred and logged, so a rerun re-polls the completed operation instead of resubmitting the
  audio. It never deletes the object of a still-pending operation: an ambiguous submission error, an interrupt
  during the request, or a fetch/polling failure that leaves the status unknown keeps the pending record, defers
  cleanup and logs it, so a resume can poll the operation without resubmitting the audio; the object is deleted
  once the operation completes successfully or fails terminally (or on a rerun that finishes it).
- **Glossary arm.** `--gcp-arm none` (default, logged) sends no hints; `--gcp-arm glossary` takes the show's
  glossary terms through the same `find_glossary` + `inventory_of` lookup as the Fish and Granite arms and sends
  them as an inline `SpeechAdaptation` `PhraseSet` of phrase hints (up to 1,000 phrases, each at most 100
  characters, at most 100,000 characters per request; the 1,000 cap is the documented `chirp_3` limit and fits
  inside `chirp_2`'s 1,200-per-PhraseSet limit — see
  [model adaptation](https://docs.cloud.google.com/speech-to-text/docs/model-adaptation) and
  [quotas](https://docs.cloud.google.com/speech-to-text/docs/quotas)). The arm is in the report label
  (`(arm=none)` / `(arm=glossary)`) and the cache key.
- **Cues from `reflow.py`.** Every episode's words go through the repository's `reflow.reflow` (42 characters per
  line, 2 lines, 17 characters/second, 0.83–7.0 seconds, sentence and pause splits); there is no second grouping.
  The report carries each episode's `cue_count` and the entry total, titled word times and `wall_s`/`runtime_s`.
  `--gcp-srt-dir DIR` writes `<stem>.gcp-<model>.srt`. If `reflow` cannot satisfy a profile rule, the episode
  reports the named fault (`over_line_len`, `over_lines`, `over_chars`, `over_cps`, `over_max_duration`,
  `under_min_duration`) in `cue_profile_faults`, or errors naming the 0.83 s minimum-duration/non-overlap cascade.
- **Unknown confidence.** The Chirp docs say word-level confidence is returned but is not a true confidence score
  (`chirp_3` lists it as unsupported; `chirp_2` says the returned value isn't truly a confidence score). Like the
  Fish entrant, the report and every episode carry `confidence_source: none`,
  `confidence_missing_fields: ["avg_logprob", "no_speech_prob", "prob"]`, and no word `prob` is reported.
- **Cost guard, resume and billing safety.** `--gcp-max-usd` (default 10, logged) is an invocation-wide ceiling
  covering every `gcp:` entrant and arm in the same invocation: one shared budget is passed to each entrant, and
  before any upload the harness prints that entrant's estimated minutes and price plus the running invocation total.
  If adding that estimate would put the invocation total above `--gcp-max-usd`, the entrant is `NOT RUN` before any
  upload, so two models or arms cannot each spend the full limit. The estimate uses the standard Speech-to-Text V2
  rate of $0.016/min for the first 500,000 minutes, billed per second and per channel; only mono FLAC is uploaded so
  there is one channel. The pricing page and BatchRecognize guide document a cheaper dynamic-batching option
  ($0.003/min, up to 24 hour turnaround) with the `chirp_3` sample and `chirp` (V2 only) in the dynamic-batch list;
  `chirp_2` dynamic batching is not documented, so this entrant uses standard batch for both models
  ([pricing](https://cloud.google.com/speech-to-text/pricing)). `BatchRecognize` is submitted at most once per
  chunk, is called with `retry=None` so the client library cannot resubmit it underneath the guard, and is never
  retried after a request may have reached the server; only the idempotent object upload and long-running-operation
  polling are retried. A possibly accepted request is recorded in the cache as a pending operation (with its
  operation name when returned), so a rerun polls that pending operation or reports it instead of resubmitting the
  audio. The pending marker is cleared on definite pre-execution rejections (gRPC `INVALID_ARGUMENT` 3,
  `NOT_FOUND` 5, `PERMISSION_DENIED` 7, `UNAUTHENTICATED` 16 or HTTP 400/401/403/404) and on a terminal operation
  error status; `CANCELLED` (1), HTTP 499 and unknown submission errors are treated as ambiguous and keep the
  marker, as do a done-without-error result polling failure and local parse/cache failures. With `--out`, the
  append-only JSONL cache also
  stores finished chunks and episodes
  keyed by input, model, location, arm and phrase list, so a rerun resumes without uploading or submitting a
  finished file again.
- **Live test.** The one live test is marked `gcp_live` and skipped unless `--run-gcp-stt` is passed; it also needs
  `GCP_LIVE_VIDEO` pointing at a short local clip plus the Google environment variables above. The default test
  run is offline and makes no Google call.

**Privacy.** A `gcp:` entrant uploads the episode's dub audio, a commercial recording, to Google Cloud Storage and
sends it to Google Cloud Speech-to-Text. Check your Google Cloud data-retention and billing terms before running it,
and only send audio you are allowed to upload.

## Vocal separation for the bake-off

`tools/separate_vocals.py` caches 16 kHz mono vocals stems for the bake-off (setup and outputs in
[demucs.md](demucs.md)). Long audio is separated in overlapping windows, so peak RAM follows the window rather than the
film:

- `--chunk-min`: minutes of audio per window, default 10; `0` keeps the single-pass path for every length.
- `--chunk-overlap` (alias `--overlap`): seconds of linear crossfade between windows, default 5.

Windows are read from and streamed to disk one at a time. Audio that fits one window takes the unchanged single-pass
path; the cache key includes the video path, model, segment and both chunking settings, so chunked and unchunked stems
never reuse each other. The device is left out of the key on purpose: CPU and CUDA stems for the same settings are
equivalent for scoring, so they share one cache file.
