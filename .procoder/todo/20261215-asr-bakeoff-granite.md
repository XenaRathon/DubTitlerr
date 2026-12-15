# feat(tools): IBM Granite Speech entrant and a speaker/SDH metric for the ASR bake-off (#68)

Status: closed 2026-12-15
Created: 2026-12-15
Type: code
Assigned: coder (code-coder3)
Reason: The user wants Granite Speech 4.1 2B Plus in the #68 bake-off, and a metric for the speaker information it returns. Homelab's GPU kit waits for the merge sha.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (the Granite and speaker-metric section only), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261215-asr-bakeoff-granite.md (Result only)
Checkout: this repo, branch `feat/asr-bakeoff-granite`, from origin/main bb3bbf4

## Description

Another entrant for tools/asr_bakeoff.py, built the way the existing local entrants are (a lazy import of its own packages, strictly sequential loading, VRAM offload, a CI-only import with no heavy modules).

**Read the current docs first.** Fetch the model card and the transformers documentation for **IBM Granite Speech 4.1 2B Plus** (`npx ctx7@latest library granite-speech "<question>"`, or the Hugging Face model card). Cite what you rely on in the Result. Don't build from memory.

1. **Entrant:** load the model, transcribe 16 kHz audio in chunks sized to what the model supports (cite the limit), and parse what it returns into the harness's common run result:
   - words with timestamps, if the model returns them; if not, say which timing source you used;
   - speaker attribution, from the model's inline speaker tags;
   - the model's text has **no punctuation or casing**, so score through the harness's existing text normalisation, and record that in the report.
2. **Keyword biasing:** if the model supports it, an arm that passes glossary terms (the glossary vocabulary, capped as the docs say), as the Qwen context and Gemini vocab arms do. Keep the arm name and its settings in the report label.
3. **Speaker/SDH metric:** first check whether the Kaguya SDH reference actually carries speaker cues (dash-prefixed turn changes, `[Name]` labels, `(sound)` tags). Cite what you find; if there are none, say so and **stop this item, leaving it out**.
   - If the reference has cues, add a metric: speaker-change accuracy (turn boundaries found within a tolerance) and, for models that return speaker ids, speaker-attribution agreement after a best-case id mapping.
   - It must work for any entrant that returns speaker ids (Gemini and MOSS later), and skip with a logged reason for those that don't.
   - Cross-chunk speaker ids aren't comparable, so score within a chunk and say so.
4. **Report and CLI:** the label carries the arm and settings, as the other entrants do. The merged `--report-only` output includes the metric.
5. **Tests:** no network and no real model; stub the model seam with recorded-shape fixtures. Cover the tag parser (inline tags, a missing tag, an unclosed tag), the no-punctuation normalisation, the metric on a hand-built reference, and the CI-only import with no torch.
6. Merge origin/main into your branch before you finish: Gemini (a sibling entrant in the same file) may have landed. Resolve conflicts keeping both.

Credit nothing and no one is required here. Run the full suite with `.venv/bin` first on PATH (paste the summary line exactly) and procoder check. Commit on the branch, and don't push.

## Acceptance criteria

- [x] A Granite entrant runs through the harness seams with a tag parser, no-punctuation scoring and, where supported, a keyword-biasing arm; each doc claim is cited.
- [x] The speaker/SDH metric is deferred to issue #134 after two review rounds found its design unsound; none of it remains in this branch (no dead code, no docs or CHANGELOG text promising it), and the Granite entrant still emits the speaker data the metric will need.
- [x] Tests need no network or model; the CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=57fa68cedf294fa426ef44fe46eaa5ef34d7b748041a6e419adbd6bb98b435b9 -->

Head: 4c3b7262753a4b13b59835074b8488c068bae028
Criteria sha256: 11eb4cdf0f3b64993055753bb7ed2cfe8ab6f273ec7de9f7541c989be9fa049d

- reviewer: code-reviewer4; review_sha 4c3b7262753a4b13b59835074b8488c068bae028; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-asr-bakeoff-granite/reviewer-4c3b726.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 4c3b7262753a4b13b59835074b8488c068bae028; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-asr-bakeoff-granite/critic-4c3b726.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512489438/job/152430562743 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512489438/job/152430563304 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512489438/job/152430563346 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152430874201                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430577215 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430577528 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430576744 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430577218 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430577221 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49512495567/job/152430577171 |

<!-- close-gate:end -->

## Result

> **Superseded in part:** the speaker/SDH metric described in this round-1 text, and the Kaguya reference finding behind it, was removed from this branch in round 3 and is deferred to issue #134. The Granite entrant text below stands.

Implemented the IBM Granite Speech 4.1 2B Plus entrant and the speaker/SDH metric in `tools/asr_bakeoff.py`, with tests and docs.

**Docs relied on**

- Model card `https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus` (read 2026-12-15): natively supported in `transformers>=5.8` via `AutoProcessor` / `AutoModelForSpeechSeq2Seq` and `tokenizer.apply_chat_template`; exact Plus system prompt; `<|audio|> ` prompt content; SAA tags `[Speaker N]:` before turns (numbered by first appearance); timestamp tags `[T:N]` are **end** times in centiseconds modulo 1000 (10 s rollover) with silences written `_`; "works well with audio segments up to 9 minutes long for ASR and SAA, and up to 3.5 minutes for timestamps"; "the plus model doesn't provide punctuation and capitalization"; KWB is appended as `Keywords: ...`; no numeric keyword cap is stated.
- `ibm-granite/granite-speech` source (`granite_speech/prompts.py`, `plus_output.py`): `prompts.py` confirms the exact prompt strings, keyword suffix formatting and separate `speaker_attributed` / `word_timestamps` prompt modes (no combined prompt is documented); `plus_output.py` confirms the tag/word-start parsing. The `[T:N]` rollover rule is from the model card, not `plus_output.py` (which has none). The entrant therefore chunks at 3.5 min (210 s, inside both evaluated limits) and runs both documented prompts per chunk, aligning the SAA turns onto the timestamped words.

**Granite entrant**

- `ibm-granite/...` routes to `run_granite`, which lazily imports torch/transformers, loads sequentially with `device_map=device` and fp16 on cuda (the model card uses bf16, which the homelab Pascal/Turing cards do not run natively), and offloads GPU tensors/chunks like the other local entrants. fp16 activations from bf16-trained weights can overflow; the first real run must be checked for empty or garbled chunks before trusting its WER.
- `parse_granite_timestamps` implements the card's 10 s rollover and drops `_` silences; `parse_granite_speakers` handles inline `[Speaker N]:` turns, missing tags (speaker `None`, no ids), and unclosed tags; `assign_granite_speakers` aligns the two prompt passes with a word-level SequenceMatcher.
- Text is scored through the existing `normalise_words`/`wer` normalisation; each Granite report entry records `text_style: "no punctuation or casing (model output; WER/agreement normalise case and punctuation)"`, `granite_bias`, `timing_source`, and the verdict caveat. The report label carries the arm setting: `(fp16, bias=none)` / `(fp16, bias=glossary)`.
- `--granite-biasing {none,glossary}` defaults to `none` and logs the default. `glossary` reuses the Qwen glossary lookup and `glossary_asr_bakeoff.inventory_of` vocabulary, appends `Keywords: ...` to both prompts, and caps at 60 unique terms (the docs give no numeric cap) while logging truncation. Arm labeling stays distinct in merged reports.

**Kaguya SDH reference finding and speaker metric**

- Checked the Kaguya SDH reference (`kaguya-sdh.srt`) with the corrected name-like parser: `has_cues=True`; 2,535 cues, 388 dash-prefixed turn lines (194 cues with multiple turns), 528 name-like leading labels, 315 sound tags, 2,243 parsed turns (297 labelled). It carries speaker cues, so the metric was added.
- `load_reference_speakers` parses dash-prefixed turn changes and name-like leading `[Name]` labels; sound tags such as `[sighs]`, `[music]`, `[door slams]` and `(sound)` are not speakers or cues. `speaker_metric` works for any entrant whose episode carries `speakers` turns or speaker-labelled words/segments (Gemini), regardless of family: reference boundaries are real speaker changes (dash turns or changed labels), a chunk needs at least two distinct labelled reference speakers, labelled coverage is reported, and speaker-attribution agreement uses a per-chunk best-case id mapping weighted by reference-labelled time. If chunk spans are absent the metric reports `within_chunks=False` and logs that fallback.
- Entrants without speaker ids and references without speaker cues are skipped with a logged `speaker metric: skipped ...` reason. `--report-only` with `--ref` recomputes and prints the metric in merged reports.

**Tests and evidence**

- Added tests cover the tag parsers (inline, missing, unclosed, rollover, silence), no-punctuation scoring, fake-stack Granite runs (two passes/chunk, keyword arm, cap/logging, glossary integration), the CI-only import, the hand-built SDH metrics (boundaries/tolerance, best-case ids per chunk), skip logging, and merged `--report-only` output.
- Merge of `origin/main` (`974d640`, publish-gate) resolved the `CHANGELOG.md` conflict keeping both Unreleased entries; no Gemini entrant had landed.
- Full suite (`.venv/bin` first on PATH): `5598 passed in 352.89s (0:05:52)`
- CI-only venv (Python 3.11.17 with `pytest`, `pysubs2`, `jellyfish`; no numpy/torch/transformers): `136 passed, 3 skipped in 2.35s` (includes the fresh-import no-heavy-module test).
- Gate: `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 198 hygiene finding(s) (0 blocking)` (the unformatted file is the pre-existing task file; only Result was edited here; 0 blocking).
- `git diff --stat origin/main...HEAD` lists only Owns files: `.procoder/todo/20261215-asr-bakeoff-granite.md`, `CHANGELOG.md`, `docs/asr-bakeoff/README.md`, `tests/test_asr_bakeoff.py`, `tools/asr_bakeoff.py`.
- No push.

**Merge note (merge commit `ca8cada`)**: merged `origin/main` `aa612a2` (Gemini entrant `fc715b0` and bake-off resilience `ad3a7c1`) keeping both sides of every conflict in `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py` and `CHANGELOG.md`. Granite now uses the existing `_reraise_if_fatal_cuda` classifier in both its load and per-episode handlers, and `_entrant_family` reports `granite-speech`; a sticky CUDA error therefore stops later GPU entrants through the new per-entrant loop instead of being swallowed as an episode error. Added `test_a_fatal_cuda_error_in_granite_stops_later_gpu_entrants` (real loop skips the later GPU entrant) and `test_granite_live_report_carries_bias_and_text_style` (live `--out` JSON keeps `granite_bias`/`text_style`). Full suite and gate after the merge are the lines above; no push.

**Round 2 note (fix commit `fbcdb21`; 0.4.1 merge commit `0399d99`)**: addressed every reviewer/critic finding against the code.

- K1/F2: reference boundaries are now real changes only (`_reference_change_boundaries`: dash turns or a changed name-like label); repeated same-label cues do not create one. `speaker_change_accuracy` is `matched / max(reference_boundaries, model_boundaries)`, so extra model boundaries lower it. Tests cover Alice 0-5 then Alice 5-10 (no boundary) and a model turning at every cue (accuracy and precision < 0.6).
- K2: leading labels count only when name-like; `[sighs]`, `[music]`, `[door slams]` and parenthesised tags are sound tags, are not speakers, and no longer make `has_cues` true. A chunk is scored only with at least two distinct labelled reference speakers; one labelled speaker gets a skip, never 1.0 attribution. The metric reports `labelled_coverage`, `chunk_skips` and each skip/note is logged once per entry across live-report rewrites.
- K3/F1: `_episode_speaker_turns` falls back to per-word/per-segment `speaker`/`speakerLabel` rows, and `run_gemini` now publishes chunk spans and speaker turns from Gemini's word labels. End-to-end Gemini `--ref` test scores 1.0 boundary accuracy and 1.0 attribution.
- F3: absent `chunks` now reports `within_chunks=False`, `chunks_source="whole-episode"` and logs the fallback instead of claiming within-chunk scoring.
- F5: fatal Granite partial entries preserve the labelled `(fp16, bias=...)` model label plus `text_style` and `granite_bias`.
- N1/F4: fake stack uses distinct `float16-dtype`/`float32-dtype` sentinels; tests assert cuda fp16, cpu fp32, and a load-time fatal CUDA error re-raises as `FatalCudaError`.
- I1/I2: Result corrected: `[T:N]` rollover is from the model card, not `plus_output.py`; fp16 on bf16-trained weights can overflow, so the first real run must be checked for empty or garbled chunks.
- Merged `origin/main` `fb4b01d` (0.4.1 release, whose `[Unreleased]` was emptied) and re-added the Granite/speaker-metric line under `## [Unreleased]` → `### Added`; merge commit `0399d99`.
- Full suite (`.venv/bin` first on PATH): `5613 passed in 318.97s (0:05:18)`
- Gate: `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 216 hygiene finding(s) (0 blocking)`
- No push.

**Round 3 note (removal commit `054da74`)**: per the lead's split, removed the optional speaker/SDH metric from this PR and kept the Granite entrant. Removed `speaker_metric`, `load_reference_speakers`, `_reference_change_boundaries`, `_reference_speaker_label`, `_match_boundaries`, metric-only episode helpers, `--report-only` recompute/report fields, Gemini metric bridge/data additions, metric tests, and the README/CHANGELOG metric text. Kept `run_granite`, `parse_granite_speakers`, `assign_granite_speakers`, episode `speakers`/`chunks` data, fatal partial-entry label/`text_style`/`granite_bias`, and the dtype and load-time fatal CUDA tests.

Design lessons for the follow-up speaker-metric issue:

- R1 label carry-forward: compare a new label with the last known speaker label across unlabelled cues, not just the immediately preceding turn; otherwise `[Alice] … [Bob] … [Alice]` hidden behind unlabelled cues loses all changes.
- R2 model boundaries: count model speaker-id changes, not every model turn start; a correct-id turn-per-cue model otherwise inflates boundary counts and destroys precision.
- R3 sound tags: the name-like filter must also reject `-ing` and descriptor tags (`[laughing]`, `[sighing]`, `[chuckling]`, `[whispering]`, `[groaning]`, `[panting]`, `[Gasping]`, `[crowd murmuring]`, `[phone ringing]`, `[Indistinct chatter]`, `[in Japanese]`, `[Speaking Japanese]`), and they must not set `has_cues` or count toward the two-labelled-speaker gate.
- I3 one-speaker baseline: report the one-id-per-chunk majority share beside attribution agreement, because a single-id model can still earn the majority baseline rather than 0.
- F1 Gemini speaker rows: derive turns from word/segment `speakerLabel` when an episode has no `speakers` list (or pass entry words) so row-only entrants are scorable.
- F2 repeated labels and dash semantics: consecutive same-label cues are not speaker changes; define dash-turn and `speaker=None` behaviour before counting boundaries.
- F3 missing chunk spans: never report `within_chunks=True` without explicit `chunks`; mark False and log it (or skip), because cross-chunk speaker ids reset and are not comparable.
- Full suite (`.venv/bin` first on PATH): `5598 passed in 352.89s (0:05:52)`
- Gate: `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 198 hygiene finding(s) (0 blocking)`
- No push.

## Review

2027025 critic @ critic: REJECT, verdict file reviews/20261215-asr-bakeoff-granite/critic-2027025.json

Checked: HEAD is 2027025 (matches REVIEW_SHA); the criteria hash matches. Full suite with `.venv/bin` first on PATH: `5603 passed in 302.37s (0:05:02)`. `tests/test_asr_bakeoff.py` → `211 passed`. A plain import of the tool loads none of torch, transformers, numpy, faster_whisper, nemo, ctranslate2 or pysubs2.

**The Granite entrant is right.** Checked against the model card and `granite_speech/prompts.py` and `plus_output.py`, fetched today:

- system prompt, SAA and timestamp instructions, `<|audio|> ` prefix and the `Keywords: ` suffix rule are verbatim;
- `max(256, tps × seconds)` with 16/48 tps, greedy decoding with `repetition_penalty=2.0`, and the decode slice match the card's `transcribe()`;
- the rollover loop matches the card's reference code, `_` silences are dropped, and start = previous end as in `plus_output.py`;
- the 210 s chunks are inside the card's 3.5-minute timestamp limit;
- fp16 on cuda is a disclosed change from the card's bf16;
- the 60-keyword cap and its `TRUNCATED` log line;
- the `text_style` field, the verdict CAVEAT and the README all say there is no punctuation or casing.

**Integration holds.** Granite re-raises fatal CUDA errors at load and per episode (`tools/asr_bakeoff.py:1876` and the episode handler), and `_entrant_family` knows it. The live report carries `granite_bias` and `text_style`. Routing still puts `gemini:` and then `api:` first. Every line main added is at HEAD, apart from six signature lines adapted to pass `speaker_refs`.

**The speaker/SDH metric does not measure what it reports.** I probed it with a six-cue SDH file using the reference's conventions:

- three plain cues from one speaker;
- `[sighs] Fine, whatever.`;
- a two-line dash cue;
- `[Narrator] Meanwhile...`.

- **K1 [should-fix] `tools/asr_bakeoff.py:386`: every reference cue start counts as a speaker change.** `ref_bounds` is the start of every reference turn after the first, whether or not the speaker changed. In SDH, a new cue without a dash may be the same speaker, and a dash's change is somewhere inside the cue but is timed at the cue start.
  - Probe: 6 "reference boundaries" where at most 3 changes are known.
  - A model that starts a new turn at each cue scores `speaker_change_accuracy 0.8333` and `boundary_precision 1.0`. A model with no changes at all scores 0.0.
  - The numbers measure cue segmentation, not speaker changes.
  - Fix: take reference changes only from dash turns and from a label that differs from the previous one. Score the within-cue dash changes with a tolerance that spans the cue, or by count.
- **K2 [should-fix] `tools/asr_bakeoff.py:255,269,406`: sound tags become speakers, and attribution can report a perfect score on nothing.**
  - The leading `[...]` parser makes `[sighs]` a speaker named `sighs`.
  - `has_cues` is true for any bracket or parenthesis tag, so a reference with only sound tags "carries speaker cues".
  - The Result's own Kaguya counts point the same way: 841 leading bracket "labels", of which only 355 left any text, and 2 parenthesised tags. That suggests Kaguya's brackets are mostly sound cues. The file isn't on this machine, so those counts are **unverified** here.
  - Attribution maps each model speaker to its best reference label, many-to-one. In a chunk with a single labelled reference speaker, any model scores 1.0.
  - So criterion 2's "the reference carries speaker cues" finding isn't shown, and the metric can report a good number on nothing.
  - Fix:
    - count only dash turns, and labels that look like names, as speaker cues;
    - score attribution only in chunks with at least two distinct labelled reference speakers, and report how much of the time was labelled;
    - log a skip otherwise.
- **K3 [should-fix] `tools/asr_bakeoff.py:280`: speaker ids carried only on words are ignored.** `_episode_speaker_turns` reads only `ep["speakers"]`. The Gemini entrant puts `speakerLabel` on each word (`wd["speaker"]`), so it is skipped with the false reason "no speaker ids returned". Criterion 2 says the metric works for any entrant that returns speaker ids. Fix: when `speakers` is absent, build turns from the episode's words' `speaker` field.
- [nit] N1: two claims have no test.
  - Removing the load-time fatal re-raise in `run_granite` (`:1876`): 211 passed.
  - Loading fp32 on cuda instead of fp16: 211 passed.
  - Mutations that do fail a test:

    | Mutation                 | Result   |
    | ------------------------ | -------- |
    | rollover off             | 1 failed |
    | `_` kept                 | 1 failed |
    | keyword cap removed      | 2 failed |
    | boundary tolerance 0     | 1 failed |
    | skip line removed        | 3 failed |
    | `TRUNCATED` note removed | 1 failed |
- [nit] N2: `_write_live_report` re-scores every entry on each write, so each non-speaker entrant's `speaker metric: skipped` line is printed again after every later entrant.
- [info] I1: the Result says the granite-speech source confirms the rollover rule. `plus_output.py` applies no rollover; the model card does. The code follows the card, which is right.
- [info] I2: fp16 on cuda for bf16-trained weights can overflow in activations. It's disclosed, but the first real run should be checked for empty or garbled chunks.

2027025 reviewer @ code-reviewer4: REJECT, verdict file reviews/20261215-asr-bakeoff-granite/reviewer-2027025.json

Checked: HEAD ref is 20270253f98c5b9b6f2abad7fc90b72a1160d896 (matches REVIEW_SHA); criteria hash matches `8145ab02a2127c8fb02bf4c58c2ec147ebd4adf003d719cf918525b063418daf`. `git diff --stat origin/main...2027025` lists only the five Owns files, origin/main `aa612a2` is an ancestor and the merge keeps both Gemini and resilience code/tests. I fetched the model card and `granite_speech/prompts.py`/`plus_output.py`; the system prompt, SAA and timestamp instructions, `<|audio|> ` prefix, `Keywords:` suffix rule, 16/48 tokens-per-second budgets, repetition penalty and 3.5-minute timestamp limit all match. `run_granite` chunks at 210 s, runs both documented prompts per chunk, uses fp16 on cuda, parses rollover/silences and speaker tags, aligns speakers to timestamp words, records chunk spans, logs the 60-term keyword cap/truncation, labels the bias arm and records `text_style`. The Kaguya parser handles dash turns, leading labels and sound tags; skips are logged.

- **F1 — tools/asr_bakeoff.py:280 (should-fix):** the speaker metric never sees Gemini's speaker ids. `parse_gemini_response` puts `speakerLabel` on words and segments (lines 2635-2656; `test_gemini_response_keeps_word_and_segment_speaker_ids` confirms), but `run_gemini` keeps them only in `run.words`/`run.segments` and entry `segment_rows`/`words`, and builds episodes with no `speakers` or `chunks` (lines 2911-3023). `speaker_metric` calls `_episode_speaker_turns(episode)`, which reads only `episode.get("speakers")`, returns `[]`, and `score_against_references` logs `no speaker ids returned` and attaches no metric for a Gemini timing run with `--ref`. This violates the requirement that the metric work for any entrant returning speaker ids (Gemini and MOSS later). Populate per-chunk `speakers` turns and `chunks` spans for Gemini from the speaker-labelled words/segments (or derive turns generically from words plus chunk offsets) and test a Gemini speaker-labelled `--ref` run.
- **F2 — tools/asr_bakeoff.py:386 (should-fix):** `ref_bounds = [r["start"] for r in ref_in[1:]]` counts every reference turn start as a speaker-change boundary regardless of whether the speaker changed. `load_reference_speakers` emits one turn per cue/group even when the same `[Name]` repeats, so two consecutive `[Alice]` cues at 0-5 s and 5-10 s create a reference boundary at 5 s; a model returning one continuous Alice turn 0-10 s scores `speaker_change_accuracy 0.0` while attribution is 1.0. Merge consecutive same-speaker reference turns or count only actual speaker changes (explicitly defining the speaker-None case), and add a repeated-label test.
- **F3 — tools/asr_bakeoff.py:318 (nit):** when `episode["chunks"]` is absent (documented optional), `_episode_chunk_spans` falls back to one span over min/max turn times; `speaker_metric` then reports `within_chunks: True, chunks_scored: 1` while the best-case id mapping spans the whole episode. For a chunked entrant with reset ids that omits chunk spans, this silently compares non-comparable ids and claims within-chunk scoring; require/propagate chunks or skip/log the fallback.
- **F4 — tests/test_asr_bakeoff.py:1464 (nit):** `_fake_granite_stack` sets `torch.float16 = torch.float32 = "dtype"`, so the test assertion on `processed["model_kwargs"]` cannot distinguish fp16 from fp32; loading fp32 on cuda would survive all visible tests. Give the dtypes distinct sentinels and assert the cuda dtype (and CPU float32).
- **F5 — tools/asr_bakeoff.py:3346 (nit):** `_fatal_cuda_entry` builds only generic fields from `partial.name`, so a fatal Granite live-report entry lacks `text_style` and `granite_bias` (set only on the successful `run_entrant` path at lines 3155-3159) and loses the `(fp16, bias=...)` label; preserve the entrant metadata/label on fatal partial entries.

Criterion 2 is not met because of F1 (with F2/F3 affecting the metric's definition). Tests and evidence otherwise check out: new tests use fake model seams/local fixtures with no network/model, the fresh-import test confirms no transformers/torch/numpy/pysubs2, Result pastes targeted `136 passed, 3 skipped in 2.35s`, full suite `5603 passed in 353.98s (0:05:53)`, and gate `4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 204 hygiene finding(s) (0 blocking)`; the unformatted file is the pre-existing task file per the Result.

2ed1b5e critic @ critic: REJECT, verdict file reviews/20261215-asr-bakeoff-granite/critic-2ed1b5e.json

**Checks:**

- HEAD is 2ed1b5e, matching REVIEW_SHA, and the criteria hash is unchanged.
- The full suite, run on a git-initialised snapshot with `.venv/bin` first on PATH: `5613 passed in 306.53s (0:05:06)`.
- `git diff --stat origin/main...HEAD` lists only Owns files. CHANGELOG has the Granite line once, under [Unreleased].

**Mutations (each one fails tests):**

- fp32 on cuda: 2 failed.
- Removing the load-time fatal re-raise: 1 failed.
- Dropping `text_style` on fatal partial entries: 1 failed.
- Counting every reference cue as a change: 1 failed.

**Fixed:**

- K3/F1: Gemini words now become speaker turns with chunk spans. In the probe, Gemini words scored against a labelled reference.
- F3: `within_chunks` is False when no chunk spans are given.
- F4/N1: distinct dtype sentinels, plus a load-time fatal CUDA test.
- F5: the label, `text_style` and `granite_bias` survive on a fatal partial entry.
- N2: each skip is logged once per entry and episode.
- I1/I2: the Result is corrected; the rollover comes from the card, and it carries the fp16 overflow note.
- F2: repeated same-label cues are no longer changes. Alice 0-5 s then Alice 5-10 s plus Bob 10-15 s gives 1 reference boundary, at 10 s. A model split at 5 s counts as a false positive. Alice-only skips with the logged reason.

**Still wrong (my probe, real SDH style, where a label appears only when the speaker changes):**

- R1 should-fix, `tools/asr_bakeoff.py:409-415`: `_reference_change_boundaries` compares each turn only with the turn just before it, and an unlabelled continuation has speaker None. So a change across an unlabelled cue is never counted.
  - Probe: 10 cues, `[Alice]` at 0 s, `[Bob]` at 12 s, `[Alice]` at 21 s, the rest unlabelled. It gives `reference_boundaries: 0`.
  - A perfect model scores `speaker_change_accuracy 0.0`, the same as a model that turns at every cue (0.0).
  - `[Alice]`, unlabelled, `[Bob]`, `[Alice]` counts only the 12 s change and misses the 8 s change.
  - Fix: compare against the last known label. Add a test where an unlabelled cue sits between two different labels.
- R2 should-fix, `tools/asr_bakeoff.py:500-502`: model boundaries are every model turn start, not changes of speaker id. The fixture with labels on every cue (`test_a_model_turning_at_every_cue_does_not_score_high`) does not reach this case.
  - In the same probe, a model with the correct ids but one turn per cue gets `model_boundaries 9` and `boundary_precision 0.0`.
  - Fix: count a model boundary only where the id changes. This is the model-side twin of F2.
- R3 should-fix, `tools/asr_bakeoff.py:233-245`: `_reference_speaker_label` rejects only the listed words. These all come back as speakers:
  - `[laughing]`, `[sighing]`, `[chuckling]`, `[whispering]`, `[groaning]`, `[panting]`, `[Gasping]`;
  - `[crowd murmuring]`, `[phone ringing]`, `[Indistinct chatter]`;
  - `[in Japanese]`, `[Speaking Japanese]`.
  - Each one sets `has_cues`. `[laughing] ha` alone gives `has_cues: True`, `label_turns: 1`.
  - It also counts toward the two-labelled-speakers gate, so a chunk with `[Alice]` and `[laughing]` is scored against a fake speaker.
  - Fix: reject -ing forms and descriptors such as `in <language>`, and widen the list (or require a label to recur). Test with these forms.
- I3 info, `tools/asr_bakeoff.py:520-526`: a model that gives one id for the whole chunk still scores the majority share of attribution (0.6667 in the probe). That is not 1.0, but a reader has nothing to compare it with. Consider reporting that one-speaker baseline next to `speaker_attribution_agreement`.

2ed1b5e reviewer @ code-reviewer4: REJECT, verdict file reviews/20261215-asr-bakeoff-granite/reviewer-2ed1b5e.json

Checked against commit 2ed1b5ebe95cee36f4a2e8f7c787cc9469586fc3 (matches REVIEW_SHA); criteria hash matches `8145ab02a2127c8fb02bf4c58c2ec147ebd4adf003d719cf918525b063418daf`. `git diff --name-only origin/main...2ed1b5e` lists only the five Owns files, and `CHANGELOG.md` has the Granite/speaker-metric line once under [Unreleased]. Prior fixes verified in code/tests: Gemini per-word speaker labels now become turns with chunk spans (and the end-to-end `--ref` test scores 1.0/1.0); sound examples `[sighs]`/`[music]`/`[door slams]` are rejected and do not set `has_cues`; chunks need at least two distinct labelled speakers, labelled coverage/chunk skips are recorded, and skip/note logs are deduplicated per entry; absent chunks report `within_chunks=False` and log the fallback; fatal Granite partial entries keep the `(fp16, bias=...)` label plus `text_style`/`granite_bias`; distinct dtype sentinels and a load-time fatal-CUDA test exist; Result attributes rollover to the model card and carries the fp16-overflow note.

The required probe traces check out: the model turning every second against the every-2-s reference scores accuracy and precision 0.4286 (<0.6); Alice 0-5 s then Alice 5-10 s produces no reference change boundary, and an Alice-only reference skips with the logged reason.

- **R1 — tools/asr_bakeoff.py:417 (should-fix):** `_reference_change_boundaries` compares each turn only to the immediately previous turn, and an unlabelled continuation has speaker `None`. For `[Alice]` 0-2 s, unlabelled 2-4 s, `[Bob]` 4-6 s (all non-dash), it returns `[]` because the previous speaker is `None` at Bob, even though the label changed from Alice to Bob; the docstring treats unlabelled continuations as non-changes. Compare against the last known labelled speaker (update it only on labelled turns) and add a test with an unlabelled cue between two different labels.
- **R2 — tools/asr_bakeoff.py:500 (should-fix):** `model_bounds` takes every model turn start after the first without checking for a speaker-id change. For an episode whose `speakers` rows have correct ids but one turn per cue (or a saved/other entrant splitting the same speaker), same-speaker continuations are counted as model boundaries: in the probe a correct-id model gets `model_boundaries 9` and `boundary_precision 0.0`. Count a model boundary only where the id differs from the previous model turn (or merge consecutive same-speaker turns), and test the repeated-id case.
- **R3 — tools/asr_bakeoff.py:243 (should-fix):** `_reference_speaker_label` rejects only the finite `_REFERENCE_SOUND_WORDS` list, so common SDH sound/descriptor tags are accepted as speakers and set `has_cues`: `[laughing]`, `[sighing]`, `[chuckling]`, `[whispering]`, `[crowd murmuring]`, `[phone ringing]`, `[in Japanese]`, `[Speaking Japanese]` all return a speaker. A reference with only `[laughing] ha` reports `has_cues=True, label_turns=1`, and `[Alice]` plus `[laughing]` passes the two-labelled-speakers gate. Reject -ing/descriptor tags or use a stricter name-like rule, and test these forms.

Tests/evidence otherwise check out: new tests use fake model seams/local fixtures with no network/model, the fresh-import test confirms no transformers/torch/numpy/pysubs2, Result pastes targeted `136 passed, 3 skipped in 2.35s`, full suite `5613 passed in 318.97s (0:05:18)`, and gate `4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 216 hygiene finding(s) (0 blocking)`. (The working tree was dirty during this read; verification is against commit 2ed1b5e.)

66a23d3 critic @ critic: PASS, verdict file reviews/20261215-asr-bakeoff-granite/critic-66a23d3.json

**Checks:**

- HEAD is 66a23d3 (matches REVIEW_SHA), one commit on fb4b01d. The criteria hash is unchanged.
- The full suite, run on a git-initialised snapshot with `.venv/bin` first on PATH: `5598 passed in 308.73s (0:05:08)`. `tests/test_asr_bakeoff.py`: `206 passed`. `ruff check` is clean on both files.
- A plain import of the tool loads none of torch, torchaudio, transformers, numpy, faster_whisper, nemo, ctranslate2 or pysubs2.
- The diff touches only the five Owns files.
- The commit message is one line, with no trailer, local path or personal name (`git log -p origin/main..HEAD`). The author is the noreply address.

**The metric is gone.**

- A grep of tools, tests, docs, CHANGELOG.md and README.md finds no `speaker_metric`, `load_reference_speakers`, `_reference_change_boundaries`, `_reference_speaker_label`, `has_cues`, `ref_bounds`, `speaker_refs`, `_episode_speaker_turns`, `_episode_chunk_spans` or `_match_boundaries`. The `SDH` and `--ref` hits are all text that was already on main.
- `score_against_references` and `_write_live_report` are unchanged from main.
- The Gemini changes from round 2 are gone. Only the README's "for the later speaker/SDH metric" phrase was dropped.
- The CHANGELOG has one Granite line under [Unreleased] and promises no metric.

**The entrant kept what it needs:**

- `parse_granite_speakers` and `assign_granite_speakers`.
- `ep["chunks"]` and `ep["speakers"]` (`tools/asr_bakeoff.py:1753-1754`).
- The shared fatal-CUDA classifier, at load and per episode.
- Fatal partial entries keep the label, `text_style` and `granite_bias` (`:3121-3143`).
- The test uses separate `float16-dtype` and `float32-dtype` values. There is a test for a fatal GPU error at load time.

**Mutations (each one fails a test):**

| Mutation                                              | Result   |
| ----------------------------------------------------- | -------- |
| partial entry uses the bare name instead of the label | 1 failed |
| partial entry drops `granite_bias`                    | 1 failed |
| episode drops `speakers`                              | 1 failed |

**Result:** the rollover is credited to the model card, and the fp16 overflow warning is at Result lines 46 and 49, and in the README section.

**Earlier findings:**

- My round-2 R1, R2, R3 and I3, and the reviewer's R1, R2 and R3, were all in the metric code. That code is removed, so they no longer apply. The round-3 note keeps the design lessons for the follow-up issue.

**Findings:**

- I1 info, for the lead, criteria section line 35: criterion 2 still describes the metric. The Kaguya reference does carry cues (Result line 55), so taken literally the criterion asks for a metric this branch no longer has. I count it as met because of the lead's split. The lead should record the deferral, with a link to the follow-up issue, before close-gate ticks it.
- N1 nit, task file Result lines 42 and 54-60: the round-1 Result still says the metric was implemented and describes it. The round-3 note at line 84 corrects this, but a reader of the opening line is misled.

66a23d3 reviewer @ code-reviewer4: PASS, verdict file reviews/20261215-asr-bakeoff-granite/reviewer-66a23d3.json

Checked against commit 66a23d369f233c18126c6a91c90b7d6179961d37 (matches REVIEW_SHA); criteria hash matches `8145ab02a2127c8fb02bf4c58c2ec147ebd4adf003d719cf918525b063418daf`. The metric is gone: grep across tools/, tests/, docs/ and CHANGELOG.md finds none of `speaker_metric`, `load_reference_speakers`, `_reference_change_boundaries`, `_reference_speaker_label`, `has_cues`, `ref_bounds`, `speaker_refs`, `_episode_speaker_turns`, `_episode_chunk_spans` or `_match_boundaries`; `score_against_references`/`_write_live_report` are back to their main shape, Gemini has no metric bridge, and README/CHANGELOG promise no metric. The entrant keeps `parse_granite_speakers`, `assign_granite_speakers`, `granite_speaker_turns`, episode `speakers`/`chunks`, the shared fatal-CUDA classifier (at load and per episode with the partial entry keeping label/`text_style`/`granite_bias`), and the distinct fp16/fp32 sentinels plus load-time fatal test. Result attributes rollover to the model card and notes the fp16-overflow caveat. `git diff --name-only origin/main...66a23d3` lists only the five Owns files; `CHANGELOG.md` has the Granite line once under `[Unreleased]`; the single commit has no trailer, personal name, local path or address beyond the noreply author. Local runs: `tests/test_asr_bakeoff.py` -> `206 passed in 2.65s`; both fresh-import tests (`-k importing_the_tool`) -> `2 passed in 0.13s`.

- **N1 — .procoder/todo/20261215-asr-bakeoff-granite.md:42 (nit):** the opening Result line still says the speaker/SDH metric was implemented and lines 54-57 still describe the Kaguya reference finding and `speaker_metric`, even though Round 3 note at line 84 removes the metric. Round 3 supersedes them, but a reader of the opening Result is misled; trim the old metric paragraphs or mark them historical. As with the critic info, criterion 2's metric remains deferred by the lead's split and should be recorded as such before close-gate ticks it.

4c3b726 critic @ critic: PASS, verdict file reviews/20261215-asr-bakeoff-granite/critic-4c3b726.json

- HEAD is 4c3b726 (matches REVIEW_SHA). The new criteria hash is 11eb4cdf…, read from close-gate.
- `git diff 66a23d3 4c3b726` touches only this task file: criterion 2, the superseded note at the top of the Result, and the 66a23d3 review notes. The code is byte-identical to 66a23d3, which I passed: no metric code, tests or docs, and the entrant still writes `ep["speakers"]` and `ep["chunks"]`. So the new criterion 2 is true.
- Issue #134 exists and is open: "ASR bake-off: speaker/SDH metric (deferred from the Granite entrant)".
- The commit message is one line, with no trailer and no local paths.
- My I1 and N1 from 66a23d3 are fixed by the new criterion and the superseded note.

4c3b726 reviewer @ code-reviewer4: PASS, verdict file reviews/20261215-asr-bakeoff-granite/reviewer-4c3b726.json

Micro re-check: `git diff 66a23d3 4c3b726` touches only this task file (new criterion 2, the superseded note at the top of Result, and the accumulated 66a23d3 review notes); the code is unchanged from 66a23d3, where no metric code/dead references or docs/CHANGELOG promises remain and the Granite entrant still emits `ep["speakers"]`/`ep["chunks"]`. Current criteria hash is `11eb4cdf0f3b64993055753bb7ed2cfe8ab6f273ec7de9f7541c989be9fa049d`; commit message is clean with no trailer or local path.
