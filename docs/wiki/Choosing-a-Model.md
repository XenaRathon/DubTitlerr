# Choosing a model

Understanding-oriented. DubTitlerr uses a model at three points: speech recognition, repair, and
the glossary decision stages. This page gathers the evidence behind each default and the options
you can choose instead. The defaults are local; a hosted model is always your choice, with your
own key.

If you want a value looked up, see [Reference](Reference.md). If you want the transcription
history in full, see [Choosing an ASR model](Choosing-an-ASR-Model.md).

---

## The short answer

| Choice            | Default                                                                                | What the evidence says                                                                                                                                                                               |
| ----------------- | -------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Speech (ASR)      | `WHISPER_MODEL=large-v3-turbo`, `COMPUTE_TYPE=int8`, `WHISPER_BEAM_SIZE=7`             | Stays. New One Piece and pooled Kaguya + One Piece results: every alternative tied or lost. Cloud backends are your choice with your own key. See [Choosing an ASR model](Choosing-an-ASR-Model.md). |
| Repair            | `REPAIR_BACKEND=llamacpp`, `REPAIR_MODEL=qwen3-4b-instruct`                            | Stays. On 107 human verdicts it led exact matches (56) with 1 trap; a live anchored bake-off found it the only candidate with zero hallucinations. Hosted APIs are your choice with your own key.    |
| Glossary decision | opt-in through the verify or acquire Connection; local `VERIFY_MODEL=qwen3:8b` default | No hosted model is chosen for you. On the 108-item One Piece key the hosted arms were statistically tied; the measured numbers and caveats are below.                                                |

---

## Speech recognition (ASR)

**The default stays faster-whisper `large-v3-turbo` at int8 with beam 7.** The earlier September
and Kaguya tables, and the method behind them, are in
[Choosing an ASR model](Choosing-an-ASR-Model.md). Two checks on 2026-12-17 added a second data
point and a pooled comparison; every alternative tied or lost.

### One Piece S23E09 (2026-12-17)

Run on an RTX 2070 SUPER with DubTitlerr v0.4.3. The reference is the episode's embedded English
(CC) track: 510 cues, 2,394 normalised words; dropping the 49 song cues (307 words) gives the
lyrics-free reference of 2,087 words. The CC track includes sound-effect and music cues, so
deletions of non-speech cues count as errors.

| Entrant                | Full WER | Full verdict vs turbo beam 7  | Lyrics-free WER | Lyrics-free verdict vs turbo beam 7 |
| ---------------------- | -------: | ----------------------------- | --------------: | ----------------------------------- |
| turbo beam 7 (default) |   17.21% | baseline                      |          10.45% | baseline                            |
| turbo beam 1           |   16.58% | tie                           |          15.81% | tie                                 |
| turbo beam 3           |   18.34% | tie                           |          18.21% | tie                                 |
| large-v3 beam 7        |   19.26% | tie                           |          15.67% | worse (+5.3 pt [+0.2, +11.2])       |
| Cohere full            |   16.75% | tie                           |           8.82% | tie                                 |
| Cohere nano            |   26.65% | worse (+9.5 pt [+0.4, +23.6]) |          32.87% | worse                               |
| Demucs + turbo beam 7  |   16.71% | tie                           |          12.41% | tie                                 |
| Gemini transcribe-1    |   20.43% | tie                           |          12.46% | tie                                 |

Gemini transcribe-1 ran without a GPU: full WER 20.43%, bootstrap difference +3.17 pt
([-0.25, +9.07]) tie; lyrics-free WER 12.46%, difference +2.03 pt ([-4.71, +10.67]) tie. Granite
4.1 2B Plus and MOSS Transcribe-Diarize were not run.

This is a small episode: 2,394 words against Kaguya's 13,687, so the intervals are wide (turbo
beam 7: 8.6 to 29.0%). Treat it as a second data point, not a stronger one. Demucs + turbo tied plain turbo here (-0.5 pt [-1.9, +0.8]); there is no evidence for
Demucs by default in these results.

### Pooled lyrics-free comparison (Kaguya + One Piece, 2026-12-17)

Pooled over both sources, with the source mix fixed: 13,563 lyrics-free words (16,081 full),
2,000 paired block resamples. **No entrant is better or worse than turbo beam 7 at 95% on either
lens.**

Lyrics-free lens:

| Entrant         | Pooled exact errors | Pooled exact WER | Diff vs turbo [95%]        | Verdict |
| --------------- | ------------------: | ---------------: | -------------------------- | ------- |
| turbo beam 7    |               3,315 |           24.44% | baseline                   | —       |
| large-v3 beam 7 |               3,310 |           24.40% | -0.0002 [-0.0286, +0.0206] | tie     |
| Cohere full     |               3,530 |           26.03% | +0.0166 [-0.0217, +0.0681] | tie     |
| Gemini t-1      |               2,744 |           20.23% | -0.0424 [-0.1130, +0.0053] | tie     |

Full reference (song cues kept):

| Entrant         | Pooled exact errors | Pooled exact WER | Diff vs turbo [95%]        | Verdict |
| --------------- | ------------------: | ---------------: | -------------------------- | ------- |
| turbo beam 7    |               2,859 |           17.78% | baseline                   | —       |
| large-v3 beam 7 |               2,929 |           18.21% | +0.0036 [-0.0060, +0.0133] | tie     |
| Cohere full     |               2,858 |           17.77% | -0.0014 [-0.0218, +0.0292] | tie     |
| Gemini t-1      |               3,042 |           18.92% | +0.0100 [-0.0075, +0.0297] | tie     |

Cohere full's One Piece lyrics-free lead did not survive pooling: its pooled point estimate is
+1.7 pt worse than turbo (interval [-2.2, +6.8], tie), and on Kaguya lyrics-free alone it is
worse (29.16% vs 26.99%, exact). Gemini transcribe-1 has the best pooled dialogue point estimate
(-4.2 pt, interval [-11.3, +0.5], tie), partly because the lyrics-free lens rewards a model that
skips songs. Kaguya lyrics-free exact WER: turbo 26.99%, large-v3 25.99%, Cohere full 29.16%,
Gemini t-1 21.65%.

Caveats: the lyrics-free lens is not neutral, because it drops song cues from the reference so
every sung line a model transcribes counts as an insertion (turbo and Cohere transcribe the
songs; Gemini skips them). Kaguya's Gemini run deleted a sung end-credits stretch (about 46% of
its full deletions are sung lyrics). One Piece is small, about 15% of the pooled mix, and the
song rules differ by source. The earlier Kaguya full-reference table is in
[Choosing an ASR model](Choosing-an-ASR-Model.md).

Cloud speech backends are your choice with your own key; in these tests they did not beat the
default. `ASR_BACKEND=audiocpp` selects the experimental Cohere Transcribe 2 backend through
audio.cpp (you supply the binary and model); `ASR_BACKEND=gemini` selects the opt-in hosted Gemini provider (see [Use Gemini as the speech model](How-To-Guides.md#use-gemini-as-the-speech-model)), and Gemini, Fish Transcribe 2 Pro and CrisperWhisper 2.0 are also bake-off entrants in `tools/asr_bakeoff.py`.

---

## Repair

**The local default is `REPAIR_BACKEND=llamacpp` with `REPAIR_MODEL=qwen3-4b-instruct`.** The
supported repair backends are:

- `llamacpp` (default): llama.cpp chat endpoint (`REPAIR_LLAMACPP_URL`). Start the server with
  `--jinja`, or `chat_template_kwargs.enable_thinking=false` is ignored and a thinking-capable
  model can spend its whole budget reasoning and return empty content. `qwen3-4b-instruct` has no
  thinking mode.
- `ollama`: Ollama endpoint (`OLLAMA_URL`).
- `openai`: any OpenAI-compatible chat API (`REPAIR_OPENAI_URL`), with the key variable named by
  `REPAIR_OPENAI_KEY_ENV`.

`REPAIR_MODEL_SECONDARY` names a second-opinion model for name changes on the same backend
(default: the primary model). A stored repair Connection in Settings > Connections exports the
same variables.

**Know where your text goes.** Every repair request carries the dub line, the lines around it,
the glossary names and the overlapping fansub line. A hosted repair API is your choice with your
own key; the comparison below includes hosted models. `tools/bakeoff.py` can test a
candidate on real target lines before you switch (`--openai-url`, `--key-env`, `--models`).

### Measured repair comparison (2026-08-31)

On One Pace, 107 human verdicts, Q8_0 throughout. The columns are as published in the beta
design record: `exact` is the number of lines matching the human's correct text, `trap` a
reproduced proposal the human had refused, and `s/line` seconds per line.

| Model                   |  exact |  trap | hit | wrong | s/line      |
| ----------------------- | -----: | ----: | --: | ----: | ----------- |
| **qwen3-4b-instruct**   | **56** | **1** | 68% |    14 | 1.59        |
| phi4-mini               |     52 |     3 | 74% |    19 | 1.10        |
| qwen3-8b                |     51 |     2 | 67% |    10 | 2.05        |
| qwen3-4b                |     50 |     2 | 68% |     8 | 1.60        |
| gemma3n-e2b             |     50 |     4 | 77% |    15 | 0.53        |
| qwen3.5-4b              |     48 |     4 | 66% |    10 | 4.76        |
| gemma3-4b               |     44 |     4 | 64% |    26 | 3.90        |
| `nanbeige4.2-3b` (old)  |     43 |     4 | 63% |    13 | 0.98        |
| smollm3-3b              |     41 |     3 | 66% |    17 | 0.43        |
| lfm2-2.6b               |     41 |     4 | 67% |    32 | 0.82        |
| falcon3-7b              |     40 |     3 | 67% |    25 | 2.18        |
| granite-4.2-3b          |     38 |     2 | 53% |    16 | 0.50        |
| nemotron-mini           |     38 |     2 | 49% |    37 | 3.20        |
| mistral-7b              |     36 |     1 | 58% |    44 | 2.25        |
| qwen3.5-2b              |     27 |     2 | 37% |     8 | 1.90        |
| exaone-deep 2.4b / 7.8b |      0 |     0 |  0% |   107 | 1.83 / 7.12 |
| tinyllama               |      0 |     0 |  0% |   106 | 0.57        |

Three candidates could not be judged: `olmo2-7b`, `minicpm3-4b` and `lfm2.5-2.6b` (load or
serving failures; see the beta design record in `docs/superpowers/specs/`).

The default was flipped from `nanbeige4.2-3b` to `qwen3-4b-instruct` on 2026-09-01 after a live
anchored bake-off against real production data (Trigun, MARRIAGETOXIN, Serial Experiments Lain).
Four candidates were compared on real repair targets; `qwen3-4b-instruct` was the only one with
zero hallucinations, zero severe content drops and zero verbatim-reference-copy instances.
`nanbeige4.2-3b` and `gemma3n-e2b` both imported the reference verbatim on the same Trigun line,
and `phi4-mini` fabricated an entire line on MARRIAGETOXIN. `qwen3-4b-instruct` was also the
2026-08-31 unanchored verdict-bake-off's exact-match leader (59/90 against `nanbeige4.2-3b`'s
43/90).

### Repair results on three sources

Three sources with a glossary and an English ASS reference track were tested: Frieren S01E19,
Fire Force S02E01 and One Piece S23E09. One Piece has 105 repair targets and a baseline error
rate with no repair of 17.21% full / 10.45% without songs.

**Two lenses.** Word error rate compares the repaired text with the reference subtitle track word
by word, so a correct name the captions spell differently still counts as an error and the metric
cannot reward a correct name fix. The name lens counts glossary names against the episode's
reference subtitle track and glossary with `tools/bakeoff.py --name-score`: fixed, broken,
inserted, missed, unchanged-correct and net (`fixed - broken - inserted`).

| Run                                                                | Frieren S01E19 | Fire Force S02E01 | One Piece S23E09 (full) | One Piece S23E09 (without songs) | Notes                                                                                                                                                                       |
| ------------------------------------------------------------------ | -------------: | ----------------: | ----------------------: | -------------------------------: | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No repair (baseline)                                               |          6.99% |            13.62% |                  17.21% |                           10.45% | baseline                                                                                                                                                                    |
| Local qwen3-4b-instruct (the default; llama.cpp on a consumer GPU) |          6.79% |            13.85% |                  17.67% |                           10.97% | slightly worse than no repair on One Piece (+0.46 pt; 95% interval above 0); 23 of 24 accepted; 0 failures; 15-18 s per episode                                             |
| DeepSeek v4.1-flash, reasoning off                                 |          6.71% |            13.22% |                  17.54% |                           10.83% | slightly worse than no repair on One Piece (+0.33 pt; 95% interval above 0); 24 of 27 proposed repairs accepted; 0 failed requests; 70-90 s per episode, about $0.002-0.003 |
| DeepSeek v4.1-flash, reasoning on, max_tokens 1024                 |              — |                 — |                       — |                                — | 53% of requests failed (reasoning used the token budget before any answer); at 8192 tokens 17% still failed, same error-rate tie, about $0.14 and 23 min                    |
| LongCat-2.5, thinking off                                          |          7.31% |            13.71% |                  17.34% |                           10.59% | 3-4.5 min per episode                                                                                                                                                       |

On WER, no repair model beats no repair. Pooled WER: every arm ties no repair.

#### Name-level results

Each cell is fixed/broken/inserted/net; net = fixed - broken - inserted.

| Source                       | local qwen3-4b | DeepSeek v4.1-flash (reasoning off) | LongCat-2.5 (thinking off) |
| ---------------------------- | -------------- | ----------------------------------- | -------------------------- |
| Frieren S01E19               | 6/0/5/+1       | 7/0/0/+7                            | 7/0/3/+4                   |
| Fire Force S02E01            | 9/0/7/+2       | 10/0/1/+9                           | 11/0/2/+9                  |
| One Piece S23E09             | 1/0/9/-8       | 2/0/9/-7                            | 4/0/10/-6                  |
| Pooled, Frieren + Fire Force | 15/0/12/+3     | 17/0/1/+16                          | 18/0/5/+13                 |

No model broke a correct name in any episode.

**One Piece caveat:** this episode's caption track spells almost none of the glossary names the
glossary way, so its rows cannot credit correct repairs; treat them as uninformative.

**Switching reasoning off.** Use `REPAIR_EXTRA_BODY` (or the repair Connection's extra-body
field; `openai` backend only) to pass the provider's switch: `{"reasoning_effort":"none"}` for
OpenDesign Go-style OpenAI-compatible providers, `{"reasoning":{"enabled":false}}` for
OpenRouter. Check your provider's docs for its field. Otherwise a reasoning model that spends its
`max_tokens` budget returns empty content and repair logs
`llm fail: truncated (finish_reason=length): raise REPAIR_MAX_TOKENS or disable reasoning via REPAIR_EXTRA_BODY`
(`repair.py`).

---

## Glossary decisions

### The result

**The default is local, and no hosted model is chosen for you.** The decision model is opt-in
through the verify or acquire Connection. Until you choose a decision Connection, verification
runs on the local default: `VERIFY_MODEL=qwen3:8b` through a local backend. When you do opt in,
bring whichever provider key you already have.

Four providers work:

- **OpenRouter** — reads `OPENROUTER_JEV_API_KEY`. The arms with published numbers on it are
  `typesafe/jev-1.13`, `openai/gpt-6-luna-decisions`, `upstage/solar-decide-flash`,
  `perplexity/pplx-decider-v1.3:free` and `perplexity/pplx-decider-v1.2`.
- **CommandCode** — reads `COMMANDCODE_API_KEY`; model `typesafe/jev`.
- **Celeris** — reads `CELERIS_API_KEY`; model `celeris-1.1-decision`. In production, verify sends
  Celeris the rule-explicit question (the `@rule` framing below); the other providers keep the
  plain question.
- **Local llama.cpp** — `VERIFY_DECISION_PROVIDER=local` with `VERIFY_DECISION_MODEL` and
  `VERIFY_DECISION_URL` set to the server's `/v1/systemone` URL; optional
  `LOCAL_DECISION_API_KEY`. It keeps the plain v1 question, accepts https to any host or plain
  http only to a loopback or private-network address (bad ports refused), and sends the key only
  when set.

`VERIFY_DECISION_KEY_ENV` defaults to the key variable for the model's provider, so set it only
when you use a different variable name. A model id is valid only for its own provider:
`typesafe/jev-1.13` is OpenRouter's id and `typesafe/jev` is CommandCode's.

**On the 108-item One Piece answer key (tested 2026-12-17), the arms are statistically tied.**
The 95% interval is about ±9 points on every row, so no arm is significantly better than another.
What separates them is the shape of their mistakes and their cost. 50 of the 108 items were right
for every arm and 9 were wrong for every arm.

| Arm                                    | Accuracy       | Missed | Over-matched | Attested names right (of 34) | Plain-word cases right (of 74) |
| -------------------------------------- | -------------- | -----: | -----------: | ---------------------------: | -----------------------------: |
| jev-openrouter (`typesafe/jev-1.13`)   | 78.7% (85/108) |   1.9% |        19.4% |                        32/34 |                          53/74 |
| gpt-6-luna-decisions                   | 76.9% (83/108) |   3.7% |        19.4% |                        30/34 |                          53/74 |
| celeris-1.1-decision (plain = explain) | 74.1% (80/108) |   5.6% |        20.4% |                        28/34 |                          52/74 |
| jev (CommandCode)                      | 73.1% (79/108) |   1.9% |        25.0% |                        32/34 |                          47/74 |
| solar-decide-flash                     | 73.1% (79/108) |   0.9% |        25.0% |                        32/34 |                          47/74 |
| pplx-decider-1.3:free                  | 71.3% (77/108) |   4.6% |        24.1% |                        29/34 |                          48/74 |
| pplx-decider-1.2                       | 68.5% (74/108) |   8.3% |        22.2% |                        24/34 |                          50/74 |

What the numbers show:

- **Celeris with the rule question** scored 75.0%, 31/34 attested names and 50/74 plain-word
  cases right (its plain row is 74.1%, 28/34 and 52/74). It left fewer ordinary-word false
  matches than CommandCode Jev: 50/74 plain-word cases right against 47/74 for Jev plain and
  43/74 for Jev@rule, and the plain row's over-matched rate was 20.4% against Jev's 25.0%.
  - Cost: Celeris's published price is $0.004 per 1M input tokens with output free, about $0.0003
    for the earlier 345-request comparison run. Jev's is $0.042 per 1M input tokens (output $0),
    about $0.0064 for that run. The maintainer's Celeris usage dashboard (December 2026) showed
    about 1,070 requests and 230,000 tokens with the balance still at $4.99 of $5.00 (it rounds
    to the cent). At the published price those tokens cost about $0.001, so roughly 1,000 Celeris
    decisions cost about a tenth of a cent.
  - Speed: Celeris's plain run had a median latency of 0.14 s against Jev's 0.24 s.
- **Jev caught the most names.** CommandCode's `typesafe/jev` found 32/34 attested names (73.1%,
  47/74 plain words right), and OpenRouter's `typesafe/jev-1.13` also found 32/34 (78.7%, 53/74).
  Under the rule question CommandCode Jev scored 26/34 and 63.9%.
- **`solar-decide-flash`** missed 0.9% of items and found 32/34 attested names, but over-matched
  25.0% and kept 47/74 plain-word cases right (73.1%).
- **OpenRouter arms:** `openai/gpt-6-luna-decisions` scored 76.9% with 30/34 names and 53/74 plain
  words right; `typesafe/jev-1.13` scored 78.7% with 32/34 and 53/74. The 95% intervals of the
  arms overlap, so no arm is significantly better than another.

Model ids and prices rotate. OpenRouter withdrew `inception/mercury-decide:free` in December 2026
(a live call returned HTTP 404), and `pplx-decider-v1.1-27b` and `mercury-decide` returned 404 and
were not run on this key. Check that a model is still offered before relying on a row above.

### What the decision model does

The decision backend answers the two glossary stages that choose between known candidates:

- **verify** asks one `choice` question over the candidate wiki titles plus `none` ("no candidate
  is the same named entity"). A non-none pick at or above `VERIFY_DECISION_TAU` (default 0.5) is
  `high` and may be written; below it, it is flagged. A `none` pick is recorded as no canonical
  name.
- **acquire** asks one `noul` question over a pair of spellings: whether they are the same name
  mis-transcribed (true) or two different forms (false). It records the same entity when the
  probability is at least 0.5, and `high` confidence when the larger of the probability and its
  complement is at least `ACQUIRE_DECISION_TAU` (default 0.8).

Both stages are opt-in: each uses a decision Connection only when you choose one for it.

**Know where your text goes.** Each verify call sends the show name, the term and its candidate
wiki page titles. Each acquire call sends the show name, both spellings and up to a few transcript
lines quoting each. Nothing else leaves the machine. A failed call is never turned into an answer:
by default the term stays pending for the next sweep (`VERIFY_DECISION_FALLBACK=none`); `local`
lets the local model decide instead.

### How this was measured

The key is the human English closed-caption (CC) track of One Piece S23E09, built with
`tools/glossary_cc_key.py`. 108 verify items have a clear key from that episode:

- 34 where the CC attests a candidate name;
- 74 where the term is only an ordinary lowercase word, so the answer is `none`.

Every arm ran on exactly those 108 items, with the same prompts as the earlier runs. A failed or
missing row would count as a miss; there were none.

The maintainer's rule (2026-12-16): a full name, a name part (a given name, a surname, one word of
a longer title) or a spelling variant counts as a match; a common word that only resembles a name,
or a shortened word that is not a name part, does not.

**Caveats.** This is one episode and one wiki-based franchise (One Piece), so 108 items. The key
is derived from the CC with rules that went through 3 review rounds on this data (15 of 15 sampled
titled rows were right), but it is still a heuristic and has not been hand-checked. The
maintainer's own judgement of the 42 earlier disagreement items (with audio) remains the human
reference. All runs together cost a few cents.

### The rule-explicit question (`@rule`)

The rule-explicit prompt states the rule above in the question: a full name, a name part or a
spelling variant counts; a common word that only resembles a name, or a shortened word that is not
a name part, does not. Same candidates plus `none` as before; only the instruction changed. One
run per arm on the same 108-item key.

| Arm              |  Accuracy | Attested names right (of 34) | Plain-word cases right (of 74) |
| ---------------- | --------: | ---------------------------: | -----------------------------: |
| celeris (plain)  |     74.1% |                           28 |                             52 |
| **celeris@rule** | **75.0%** |                       **31** |                         **50** |
| jev (plain)      |     73.1% |                           32 |                             47 |
| **jev@rule**     | **63.9%** |                       **26** |                         **43** |

- **Celeris did what the rule asks:** it found 3 more real names and lost none, at the cost of 3
  plain-word cases it now over-matches (1 fixed). Net +1 item: within noise, but the shift is in
  the intended direction.
- **Jev got worse with the rule:** it now misses 6 more real names, and on plain words it changed
  24 answers (10 fixed, 14 broken). Paired over all 108 items: 11 fixed, 21 broken. That is not
  significant on its own (about p 0.1), and Jev's run-to-run variance has not been measured, so
  read it as "the rule does not help Jev", not as a firm drop.

In production, verify uses the rule question automatically when the provider is Celeris; the
bake-off's `<decision arm>@rule` arm is how the same framing was measured. Acquire questions are
unchanged.

### The earlier 400-item run

Before the answer key, #152 compared Celeris and Jev on a 400-item sample (seed 11, 345 items sent
per arm, 55 answered locally, 0 errors). With no gold labels, it was not an accuracy score. What
stood:

- agreement with Jev: 358/400 (89.5%);
- median / p95 latency: Celeris 0.14 s / 0.17 s, Jev 0.24 s / 0.34 s;
- tokens in / out over 345 requests: Celeris 69,655 / 0, Jev 151,578 / 20,233;
- price per 1M input tokens: Celeris $0.004 (output free), Jev $0.042 (output $0);
- run cost: about $0.0003 for Celeris, about $0.0064 for Jev.

Two blind judges on the 42 disagreements reversed each other: the first scored Celeris best/worst
27/15, the second 5/34 (3 of its 42 lines were rejected, so it covers 39 items; the two agreed on
the best arm in 15 of 39 items, 38%). The split followed whether a partial name counts, so the
maintainer decided on 2026-12-16 that it does. Under that rule Jev is ahead on the disagreements
the second judge scored (34 best to Celeris's 5), which is why the 108-item key above replaced
model judges with an objective reference.

A follow-up `--explain` run on the same 400 sample returned 345 explanations, 0 missing, with
picks identical to the plain run on 396 of 400 items; median latency was 0.26 s with explanations
against 0.14 s without. Reading Celeris's reason for the 34 items where it said `none` and Jev
picked a title: Celeris applied a strict whole-name match and Jev took some common words; under
the maintainer's rule neither arm was better, and the one-line explanations were sometimes
unreliable as reasoning. That reading led to the rule-explicit prompt.

### Local models

Local open-weight decision models (Kev-4B, h2o-lightning-4b, d1-2B, Laya, Clef-Flash, Wald-4B):
results pending.

Until they are published, the local default stands: `VERIFY_MODEL=qwen3:8b` through a local
backend, and no hosted model is chosen for you. If you have no hosted key, keep the local default;
the decision backend is opt-in.

### When this could change

- **A larger, hand-checked key across more shows and franchises.** The current table is one
  episode and one franchise, 108 items, with intervals about ±9 points; it cannot separate the
  arms.
- **A change to the partial-name rule.** The maintainer's rule counts name parts and spelling
  variants; if that changes, both the ranking and the `@rule` result can move with it.
- **Measured Jev run-to-run variance.** The `@rule` change for Jev is about p 0.1 with no variance
  measurement, so it is not a firm drop yet.
- **New or withdrawn models and prices.** Model ids rotate (Mercury was withdrawn in December
  2026); rerun the bake-off before relying on a row above.
- **The planned comparison of small open-weight decision models** for local use.

Until one of those changes, the numbers above are evidence only: no hosted provider is chosen or
recommended for you. With no hosted Connection chosen, the local default stands.
