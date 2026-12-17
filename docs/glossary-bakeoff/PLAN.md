# Glossary bake-off plan: full glossary pipeline vs a per-episode baseline

Decision 55: before more glossary work, measure what the full glossary pipeline (mine, acquire, arc tags, verify) adds
over a simple per-episode baseline. This file plans the measurement. Nothing here has been run: the runs need a GPU
and the real library, which a later homelab task provides.

Every claim cites `path:line` at `origin/main` 8f63707, or a Verbatim file at commit `52a72a4`. Anything not checked
is marked **unverified**.

## 0. What the glossary actually changes

This shapes every later section.

- **The decoder sees one string.** `generate.py:146` sets `INITIAL_PROMPT = glossary.prompt_for(GLOSS, show)`, and
  `generate.py:1013` passes it to `WMODEL.transcribe`.
  - `prompt_for` returns the glossary's stored `initial_prompt` when it has one. Otherwise it returns a neutral
    "This is {show}, a Japanese anime (English dub)…" sentence (`glossary.py:296-301`).
  - `glossary.py:308-311` states that this is the glossary's only route to the decoder.
- **Only mining writes that string, and only once.**
  - On a glossary with no prompt, `mine_glossary._mine` writes one from the 30 most frequent mined names: "This is
    {title}, a Japanese anime (English dub). Spell names correctly: …" (`mine_glossary.py:394-398`).
  - It never rewrites a prompt that already exists, so the prompt is frozen at the first mining pass. Later names never
    reach it.
  - Acquire keeps its names out of it on purpose (`glossary_acquire.py:868-872`).
  - Verify deep-copies it unchanged (`glossary_verify.py:707`).
  - `tools/glossary_doctor.py:77-100` can delete terms from it by hand-run command.
  - **No repo glossary uses mine's template.** None of the 15 in `glossaries/` was written by mine; they look hand-written. Checked with a
    one-off Python read: none contains "a Japanese anime (English dub). Spell names correctly:".
    - Example: One Pace's starts "This is One Piece (the One Pace edit). Spell names correctly: …" and ends
      "Attack names: …".
  - The deployed SAO and Digimon glossaries are not in the repo. Mining builds a glossary from nothing
    (`mine_glossary.py:352`), so they likely carry a mine-written prompt. This is **unverified**; R0 records it.
- **The machinery acts after the decoder.**
  - `glossary.correct()` runs on every card (`generate.py:813-817`), driven by `names` and the `hard_fixes` that
    acquire writes (`glossary_acquire.py:859-866`).
  - Glossary names are exempt from the repeat-loop drop (`generate.py:807`).
  - In repair, `name_suspect` picks target lines (`repair.py:320-325`) and the glossary terms are sent in the prompt
    (`repair.py:353`, `repair.py:446-448`).

**Consequence.** For a hand-written prompt, a decoder-only A/B (stored prompt vs Verbatim prompt) compares a person's
string against Verbatim's, and says almost nothing about the 6,800 lines. For a mine-written prompt, it measures one
first-pass output of mining, and nothing from acquire, arc tags or verify. Either way, most of the machinery acts after
the decoder. The plan therefore measures two layers:

1. **GPU layer:** one transcription per distinct prompt, saved as a word list.
2. **CPU layer:** a replay of the text tier from that word list, with the correction glossary swapped per arm. This
   needs no GPU: `process_text` already re-runs `text_stages` from a stored word list (`generate.py:939-962`).

The headline score is taken at card level, after correction and before repair (see section 3 for why repair is
excluded).

## 1. The existing tool, `tools/glossary_bakeoff.py`

- **What it measures:** LLM adjudication, not ASR output (`tools/glossary_bakeoff.py:4-8`). It covers two stages:
  - `glossary_verify.adjudicate`: which wiki title is the same entity as a mined term;
  - `glossary_acquire.adjudicate_merge`: whether two spellings are one entity.
- **How it works:** it builds a fixed `items.jsonl` from glossary and wiki-cache copies, and puts the items to model
  arms. Scoring lives in `tools/glossary_score.py` (verify stage only, gold labels; `tools/glossary_score.py:1-14`).
  Blind judging lives in `tools/glossary_judge.py:1-14`.
- **The spec it names:** its docstring names `specs/glossary-decision-bakeoff/spec.md` (`tools/glossary_bakeoff.py:8`).
  That file **does not exist**: `ls specs/glossary-decision-bakeoff` returns "No such file or directory", and
  `specs/` holds no glossary-decision-bakeoff entry.
- **Reusable here:** not the measurement, only patterns.
  - The resumable append-only results file: `_load_done` skips keys already done (`tools/glossary_bakeoff.py:754`).
  - The "an error is a row, never a guess" rule (`tools/glossary_bakeoff.py:54`).
  - Its item set answers "did the model pick the right wiki title". This bake-off asks "are names right in the
    subtitle", so neither the items nor the scorer carry over.
- **Where the size figure comes from:** the 6,800-line figure for "12 glossary modules" comes from the master-prompt
  report.
  - The report sits outside this repo, in the team's `master-prompt/dubtitlerr/report.md`, lines 65 and 269.
  - That report does not list the 12 modules. The figure is **unverified** here.
  - For comparison, `wc -l` of the obvious glossary modules gives:

    | Module                    | Lines     |
    | ------------------------- | --------- |
    | `glossary_acquire.py`     | 1,738     |
    | `glossary_verify.py`      | 1,727     |
    | `wiki_scope.py`           | 655       |
    | `glossary.py`             | 418       |
    | `mine_glossary.py`        | 408       |
    | `decisions.py`            | 406       |
    | `review_glossary.py`      | 356       |
    | `glossary_decision.py`    | 354       |
    | `adjudication_journal.py` | 232       |
    | `acquire_cache.py`        | 121       |
    | `glossary_lock.py`        | 111       |
    | **Total**                 | **6,526** |

## 2. Data

### Validated shows

- **The list.** `README.md:90` reads: "validated end to end on One Pace, Sword Art Online and Digimon".
- **A gap the run must close.** The repo has no glossary for Sword Art Online or Digimon.
  - `glossaries/` holds One Pace plus 14 `_curated` shows, none of them SAO or Digimon.
  - The glossaries those shows actually use live in the deployment's config volume, which drifts from the repo copy
    (`AGENTS.md`, "Glossaries are a shipped deliverable").
  - Whether SAO's and Digimon's deployed glossaries were mined, acquired or hand-curated is **unverified**.
  - The operator records it in step R0.
- **One Pace is the only repo glossary built by the machinery.** It has `acquired` and `known` keys and 74
  `hard_fixes`; the curated shows have 0 to 3.
- **One Pace is also the least representative show.** It holds nearly all the curated `hard_fixes`, and its seasons
  differ in whether a fansub track exists (`AGENTS.md`, "Validate on a spread of shows").
- **Planned set:**
  - One Pace: seasons with a fansub track, and seasons without one.
  - SAO and Digimon.
  - One repo `_curated` show with a fansub track, chosen from the library at R0, for example SPY x FAMILY: a curated
    glossary that was only mined, never acquired.

### Ground truth

- **Source:** the episode's own embedded English subtitle track, read with `mine_glossary.eng_sub_text`
  (`mine_glossary.py:84`).
- **Why that reader:**
  - It excludes DubTitlerr's own muxed track (`mine_glossary.py:85-90`, using `common.is_our_track`,
    `common.py:795`). The library is already muxed, so a plain "first English sub" pick could score the pipeline
    against its own output.
  - It skips signs/songs tracks (`mine_glossary.py:133-138`).
- **Three limits, stated up front:**
  1. **It is the fansub script, not the dub script.** The dub rewrites the dialogue (Verbatim `backend/app/pipeline/glossary.py:3-6`).
     So WER against it is not a valid absolute guard. Names do carry over, which is why name accuracy is the metric.
  2. **Leakage.** The baseline builds its terms from this same track, and the full glossary was largely mined from
     these same tracks (`mine_glossary.py:2-3`). Both arms are inflated. The baseline's term list is exactly what it
     would have in production, so this is a fair contest of what each arm knows. It is not a test of names that
     appear in no subtitle.
  3. **There is no reference where there is no fansub track.**
     - On those episodes the baseline's term list is empty, so it collapses into the None arm.
     - That is the case acquire exists for (`gen_loop.sh:115-116`).
     - Names there can only be scored against a human reference (see "No-fansub stratum" below).
- **A real dub reference exists for one title only:** the movie whose "SDH" track is the dub script
  (`docs/wiki/Choosing-an-ASR-Model.md:56-62`). `tools/asr_bakeoff.py:148-164` loads it.
  - Use it for absolute WER if it falls inside the chosen shows.
  - It is not one of the three validated shows, so it is a guard, not part of the headline.

### Strata

Results are reported per stratum and never only pooled.

| Stratum                     | What it is                                     | Baseline has terms?  | Reference                          |
| --------------------------- | ---------------------------------------------- | -------------------- | ---------------------------------- |
| **S1, fansub**              | Episodes with an English fansub track          | yes                  | the fansub track                   |
| **S2, simulated no-fansub** | S1 episodes with the baseline denied the track | no (baseline ≡ None) | the fansub track                   |
| **S3, real no-fansub**      | One Pace seasons without a fansub track        | no (baseline ≡ None) | human-checked name list (optional) |

- **S2 costs nothing extra.** It reuses S1's transcripts, so it is CPU only. It measures what the full glossary adds
  where the baseline has nothing.
- **S3 needs a human reference** to score at all, and it is optional (see the decision rule). A human-checked list of
  the names actually spoken is enough, for example from the review page. A full transcript is not needed.

### How many episodes

- **Minimum:** 8 episodes per show, from at least 2 seasons where a show has them; 32 episodes across 4 shows in S1.
- **Then size the set by noise, not by guess.**
  - Decoding is not fully deterministic. `generate.py:1001-1014` sets beam 7 and no `temperature`, so faster-whisper's
    temperature fallback can vary between runs.
  - Step R2 re-runs one arm on 8 episodes, to measure the run-to-run spread of name recall.
  - The rule: keep adding episodes (in batches of 8, spread across shows) until the 95% bootstrap CI of the
    paired Full−Baseline recall difference over episodes is narrower than ±2 points. Cap at 64 episodes in S1.
  - The R2 spread is the noise floor. A difference smaller than it is not a difference.
- **The 2-point and 64 figures are proposals.** They are judgement calls for the lead or user to confirm.

## 3. Metric

### The arms

Each arm is a pair: (decoder prompt, correction glossary).

| Arm          | Decoder prompt (GPU layer)                                                           | Correction glossary (CPU layer)                                                                    |
| ------------ | ------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| **Full**     | the show's stored `initial_prompt`, as `prompt_for` gives it (`glossary.py:296-301`) | the frozen deployed glossary: names, phrases, `hard_fixes`                                         |
| **Baseline** | "Names and terms used in this episode: …" (see below)                                | a glossary of only that episode's terms: `names` = the terms; no `hard_fixes`, phrases or arc tags |
| **None**     | the neutral `prompt_for` sentence, with an empty glossary (`glossary.py:298-300`)    | the empty glossary (`correct()` is a no-op, `generate.py:131-134`)                                 |

**Baseline prompt, Verbatim-style** (described from Verbatim `backend/app/pipeline/glossary.py:43-86`, not copied):

- Strip ASS override blocks and HTML tags from the sub text.
- Skip index and timecode lines.
- Split each line into sentences on `.`, `!` or `?`, and drop the first word of each sentence.
- Count capitalised words of 3 or more letters (`[A-Z][a-zA-Z'-]{2,}`) that are not on a stoplist of about 120 function
  words.
- Keep the 120 most frequent with at least 2 occurrences.
- Build the prompt "Names and terms used in this episode: " plus the first 60 terms, joined with ", ".

Two consequences of that design:

- Terms are single words, so "Monkey D. Luffy" enters as separate tokens.
- Verbatim wires this in at `backend/app/pipeline/runner.py:65-90` and passes the prompt as `initial_prompt`
  (`backend/app/pipeline/transcribe.py:69`).

**Why the baseline corrects with DubTitlerr's `glossary.correct()`:**

- Verbatim also corrects after decoding: its own difflib match at cutoff 0.82 against the same terms
  (`backend/app/pipeline/clean.py:175-211`).
- The baseline arm uses `glossary.correct()` with a terms-only glossary instead, because that is what DubTitlerr would
  keep after the cut: `glossary.py` stays, and mine/acquire/arc/verify go.
- Verbatim's own difflib correction is a cheap secondary CPU cell, reported but not decisive.

**Why None uses the neutral prompt and not an empty one:** a bare checkout with no glossary gets the neutral prompt,
so it is the honest floor.

**Off-diagonal cells.** The CPU layer can cross every transcript with every correction glossary: 3 prompts × 3
glossaries, 9 cells for the price of 3 GPU runs. The off-diagonals split the effect of the prompt from the effect of the
correction, for example the Verbatim prompt with full correction. Report them; decide on the three diagonal arms.

**Repair is out of the headline.**

- Production repair runs the LLM only on lines that have a fansub anchor (`repair.py:21-22`, `repair.py:391-418`). It
  reads the very track used as the reference, so scoring after repair would score the reference against itself.
- An optional fourth layer may run repair on S3 (no anchor, `unanchored_repair` on) once S3 has a human reference.

### The score

All scoring runs on the corrected cards' text against the reference sub's plaintext, per episode. The primary metric
is name recall; the rest are guards.

**Name inventory, per show:**

- the union of the frozen full glossary's `names` and `phrases`, plus the canonical values of its `hard_fixes`;
- plus every Baseline term from the show's episodes.

**Primary: name recall.**

- For each inventory name n, let r(n) be its whole-word, case-insensitive occurrences in the reference, and h(n) its
  occurrences in the arm's cards.
- Recall = Σ min(r, h) / Σ r.
- Counts are capped because dub and fansub mention names a different number of times. The pairing over the same
  episode cancels that noise between arms.

**Guard: name precision.**

- Find the capitalised tokens in the arm's cards that are not ordinary English (`glossary.is_english`, `glossary.py:119`).
- A token counts as a false name when it is neither in the reference's vocabulary nor in the inventory.
- Rate = false names per 100 cards.
- This catches an arm that sprays names, as glossary-only repair once did (`repair.py:21-22`).

**Guard: relative WER.**

- Use `wer` and `cross_wer` from `tools/asr_bakeoff.py:140-178`. They apply leaderboard-style normalisation
  (`tools/asr_bakeoff.py:112-117`) and a difflib edit distance (`tools/asr_bakeoff.py:120-137`), and are already tested
  in `tests/test_asr_bakeoff.py`.
- **Report the difference, not the absolute value.** For each arm, give its WER against the fansub minus the None
  arm's WER against the same fansub. The fansub is not the dub, so the absolute WER is mostly script difference, but
  the reference is identical for every arm, so the difference is meaningful.
- Give absolute WER only where a real dub reference exists (`tools/asr_bakeoff.py:148-164`).

**Breakdown by source.** Recall is reported separately for names in both lists, Full-only names and Baseline-only
names. Each arm can then be seen winning on its own terms or not.

**Aggregation:**

- Per stratum.
- Each episode counts once: the average of per-episode values, not one large pool, so a long episode doesn't dominate.
- A 95% paired bootstrap CI over episodes, with 2,000 resamples and a fixed seed.

## 4. The run

Nothing below exists yet except the production modules it imports. The code is listed in section 6.

### R0, freeze inputs (CPU, about 30 minutes, homelab)

1. Copy the deployed glossaries for the chosen shows out of the config volume into a scratch directory, for example
   `/scratch/gbo/glossaries/`. For each show, record:
   - the SHA-256;
   - whether the glossary has `acquired` and `hard_fixes`;
   - whether its `initial_prompt` uses mine's template (`mine_glossary.py:398`) or is hand-written.

   This decides how to read the Full arm's GPU pass for that show. With a mine-written prompt, the off-diagonal cell
   (Full prompt with the Baseline correction) isolates "mining via the prompt" from "the machinery via `correct()`".

2. Write the episode list `/scratch/gbo/episodes.txt`, one path per line, with its stratum. Spread the episodes across
   seasons.
3. Record the whisper model the production image runs. It is **unverified** here:
   - The image bakes `WHISPER_MODEL` at build time (`generate.py:85-88`).
   - The fallback is large-v3-turbo (`generate.py:90-92`).
   - large-v3 is built for the 6 GB card (`generate.py:95-96`).
   - Run every arm with the production model, compute type and beam.

### R1, prepare (CPU)

```sh
python3 tools/glossary_asr_bakeoff.py prep \
  --episodes /scratch/gbo/episodes.txt --glossaries /scratch/gbo/glossaries \
  --out /scratch/gbo/prep.jsonl
```

For each episode, one row with:

- the reference plaintext (via `eng_sub_text`), or `no_reference`;
- the Baseline terms and prompt;
- the Full prompt (`prompt_for`) and the None prompt;
- the inventory.

### R2, transcribe (GPU), one pass per prompt arm

```sh
for arm in full baseline none; do
  python3 tools/glossary_asr_bakeoff.py transcribe --prep /scratch/gbo/prep.jsonl \
    --arm $arm --out /scratch/gbo/words/$arm/ \
    --model "$WHISPER_MODEL" --compute-type "$COMPUTE_TYPE"
done
# noise floor: a repeat of one arm on 8 episodes
python3 tools/glossary_asr_bakeoff.py transcribe --prep /scratch/gbo/prep.jsonl \
  --arm full --replicate 2 --limit 8 --out /scratch/gbo/words/full-r2/
```

- It uses the production audio path (`generate.eng_audio_index`, `generate.py:217`; `generate.extract_wav`,
  `generate.py:340`) and the production `transcribe` arguments (`generate.py:1001-1014`). Only `initial_prompt`
  varies.
- It writes one words file per episode, as soon as that episode finishes, to the scratch directory and never next to
  the media.
- It is resumable, and holds one model load per arm.
- On episodes with no reference, the Baseline prompt equals the None prompt, so that pass is skipped and reused.
- **One worker per library** (`AGENTS.md`): do not run this while a gen_loop worker transcribes the same library.
  Stop the worker or wait for an idle window.

### R3, replay and score (CPU, minutes)

```sh
python3 tools/glossary_asr_bakeoff.py replay --prep /scratch/gbo/prep.jsonl \
  --words /scratch/gbo/words --glossaries /scratch/gbo/glossaries --out /scratch/gbo/cards/
python3 tools/glossary_asr_bakeoff.py score --prep /scratch/gbo/prep.jsonl \
  --cards /scratch/gbo/cards --out /scratch/gbo/report.md --json /scratch/gbo/report.json --seed 0
```

**Replay:**

- Runs `generate.text_stages` (`generate.py:789`) with `generate.GLOSS` swapped per correction glossary
  (`generate.py:134`, `generate.py:807`, `generate.py:816`).
- Writes to a scratch stem, because `text_stages` writes its srt and conf beside the stem (`generate.py:851-852`).
- `generate` imports faster_whisper at module scope (`generate.py:54`), so the CPU box needs it installed.

**Score:** writes the stratified report.

**Publishing:**

- Only metrics enter the repo, as `docs/glossary-bakeoff/<card>.json` plus a short README.
- Transcripts and reference text stay out: they are a commercial dub's and a fansub's script (`docs/asr-bakeoff/README.md`, "Metrics only").

### GPU time

This is an **estimate**, computed from measured per-episode `wall_s` in `docs/asr-bakeoff/*.json`. Those runs used
`asr_bakeoff`'s production-like settings with beam 7 (`tools/asr_bakeoff.py:469-481`).

| Card, model                    | Measured per episode (`wall_s`)                           | Planning figure                     |
| ------------------------------ | --------------------------------------------------------- | ----------------------------------- |
| GTX 1060, large-v3-turbo int8  | 88.8 s (Solo Leveling S02E04), 186.0 s (Fate/Zero S01E01) | about 2.5 min per 24-minute episode |
| GTX 1060, large-v3 int8        | 187.6 s, 395.3 s                                          | about 5 min                         |
| RTX 2070S, large-v3-turbo int8 | 93.9 s, 115.3 s                                           | about 1.7 min                       |
| RTX 2070S, large-v3 int8       | 113.0 s, 205.2 s                                          | about 2.5 min                       |

- Model load is extra, once per arm (`load_s` 7 to 74 s).
- Per S1 episode there are 3 prompt passes. S3 episodes need 2, because Baseline ≡ None there.
- **Worst case for the minimum set** (32 S1 + 8 replicate passes, GTX 1060 with large-v3):
  - Arithmetic: (32 × 3 + 8) × 5 min ≈ 520 min ≈ 8.7 h.
  - With large-v3-turbo the same set takes ≈ 4.3 h.
- **At the 64-episode cap:** about 17 h (large-v3) or 8.5 h (turbo) on the 1060.
- These are estimates. The measured episodes are not from the validated shows. Fate/Zero S01E01 is a double-length
  premiere, which is why its time is about twice the other.

## 5. Decision rule

**Definitions:**

- Δ = Full − Baseline name recall, with its 95% CI, per stratum.
- ε = the larger of 2 points and the run-to-run spread from R2.
- The guards fail when an arm's false-name rate is above Full's by more than its CI, or its relative WER is worse than
  None's by more than 1 point.

**Drop the full pipeline** (proceed with the cut toward glossary.py plus a per-episode/fansub term list) when all of
these hold:

- S1: the upper end of Δ's CI ≤ ε. The baseline is within a few points.
- S2: Full − None recall ≤ ε. Where the baseline has nothing, the full glossary adds little either.
  - Or S2 is above ε, but the user accepts losing that recall on no-fansub releases. That is an explicit sign-off.
- The baseline passes both guards.

**Keep it** when either of these holds:

- S1: the lower end of Δ's CI > ε. Full wins even where the baseline has the fansub.
- S2: Full − None > ε, and the no-fansub share of the library is material. The share is counted at R0, and the
  threshold is for the user to set.

**Measure more** when either of these holds:

- Δ's CI straddles ε.
- The strata disagree, for example S1 says drop and S2 says keep. Then:
  - add episodes, up to the cap;
  - if S2 decides it, run S3 with a human name reference before deciding.
  - The likely middle outcome is "keep acquire for no-fansub shows, drop the rest". The off-diagonal cells show
    whether that would hold.

ε, the 1-point WER margin and the "material share" are judgement calls. Confirm them before the run, so the rule cannot
bend to the result.

## 6. Missing code, sized as a follow-up coding task

The task is one new tool, `tools/glossary_asr_bakeoff.py`, with tests. It reuses rather than rewrites:

- from `tools/asr_bakeoff.py`: `normalise_words`, `edit_distance`, `wer` and `cross_wer` (`tools/asr_bakeoff.py:112-178`), plus the lazy-GPU-import pattern (`tools/asr_bakeoff.py:27-31`);
- from production: `mine_glossary.eng_sub_text`, `generate.eng_audio_index`, `generate.extract_wav`,
  `generate.text_stages`, and `glossary.load`, `prompt_for` and `correct`;
- from `tools/glossary_bakeoff.py:754-770`: the resumable JSONL pattern.

`tools/asr_bakeoff.run_whisper` hard-codes `initial_prompt=generate.INITIAL_PROMPT` (`tools/asr_bakeoff.py:480`), so it
cannot take a per-episode prompt as it stands. The new tool needs its own transcribe loop.

| Part                                              | What                                                                                                                                                                                              | Size (estimate) |
| ------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| `verbatim_terms(text)` / `verbatim_prompt(terms)` | The Baseline extractor, written fresh from section 3's description. Cite Verbatim (MIT, © 2026 wastedpadre) in the docstring.                                                                     | ~60 lines       |
| `prep`                                            | Per episode: reference via `eng_sub_text`, Baseline terms, three prompts, inventory. JSONL, resumable.                                                                                            | ~90             |
| `transcribe`                                      | One model load per arm, production `transcribe` arguments with the arm's prompt, and a per-episode words file written on finish. Resumable; `--replicate`, `--limit`. Lazy faster_whisper import. | ~130            |
| `replay`                                          | Swaps `generate.GLOSS`, runs `text_stages` into a scratch stem, collects card text. 3×3 cells, plus the Verbatim difflib cell.                                                                    | ~90             |
| `score`                                           | Name recall, false-name rate, relative WER, the by-source split, the per-stratum paired bootstrap, and markdown plus JSON output.                                                                 | ~180            |
| CLI and docstring                                 |                                                                                                                                                                                                   | ~50             |

**Tests: `tests/test_glossary_asr_bakeoff.py`, about 300 lines, all runnable without CUDA.**

- The extractor on a hand-written ASS/SRT sample: tag stripping, the sentence-first drop, the stoplist, the minimum of
  2, the 120/60 caps.
- Recall with min-capped counts.
- A false name is counted; an ordinary word is not.
- Relative WER against the None arm.
- Bootstrap determinism for a fixed seed.
- Resumability: a second `prep` and `transcribe` run skips finished episodes.
- `replay` restores `generate.GLOSS` afterwards and writes nothing beside a fake media stem.
- The muxed-track guard: a sample whose only English track is our own dubtitle yields `no_reference`.

**Total:** about 600 lines of tool and 300 of tests; one coder task of about a day.

A redacted `docs/glossary-bakeoff/README.md` is added after the run, not by the coding task.

## Decision arm: Celeris (`celeris`)

`run --arm celeris` (and `celeris@v2`) adds `celeris-1.1-decision` next to `jev` on the same items. It sends the same
verify/acquire fields as the other decision arms to `POST https://inference.celeris.ai/celeris-1-decision/v1/decisions`
with the key from `CELERIS_API_KEY` and no fallback between providers. The endpoint uses Celeris's OpenAI Decisions API
format (`input` as a serialized string, an ordered `questions` list with `choice`/`choices`, `noul` as `predicate`, and
`score`/`levels`); `decision_client` maps the ordered `answers` list back to the internal shape and validates it strictly.
A 429 streak trips the run's breaker; a 402 (`insufficient_quota`, prepaid credit exhausted) stops the run at that row
with exit 4 and no retry. The price is US$0.004 per million input tokens and output is free
(https://docs.celeris.ai/pricing); the score report adds per-arm tokens in/out, estimated cost where a price is known,
and latency. The key comes only from the environment variable and is never written to results or logs; without it the
run prints a NOT-RUN line naming the variable.

`run --arm celeris --explain` (and `celeris@v2`) adds the optional top-level `x_celeris: {"explain": true}` request
field and stores the returned sentence in the row's `explanation` field; without the flag the request is unchanged and
the field is absent. The client accepts the OpenAI Decisions API's list of `x_celeris.explanations` in answer order (and
an object keyed by question name), caps explanations at 500 characters and strips control characters. A missing or
malformed `x_celeris` leaves the answer in place with an empty explanation and is counted at the end of the run. Plain
and explain runs use separate results files: a file holding the other mode is rejected, and the resumable key includes
the mode.

## OpenRouter decision arms (refresh 2026-12-16)

The live probe found `perplexity/pplx-decider-v1.3:free` and `perplexity/pplx-decider-v1.2` answering, so
`pplx-decider-1.3-free` and `pplx-decider-1.2` join the OpenRouter arms, and `jev-openrouter` puts OpenRouter's
`typesafe/jev-1.13` next to CommandCode's `jev` (all three use `OPENROUTER_JEV_API_KEY`). `mercury-decide` and
`pplx-decider` (v1.1-27b) stay selectable and their old result files still score, but they are marked retired: a run
says so up front and stops at the first HTTP 404 with "model id not found, likely retired" (exit 5) instead of retrying
the dead model id per item. A 429 still honours `Retry-After` and trips the existing breaker, including for the `:free`
arm.

## Rule-explicit framing (`@rule`)

`run --arm <choice decision arm>@rule` (for example `celeris@rule`, `jev@rule`, `jev-openrouter@rule`) is the rule-explicit framing arm: it asks the v1 verify question (candidate titles plus `none`, parsed as v1) with a frozen instruction stating the maintainer's rule (a full or partial name counts as a match; a common word or a truncated non-name does not). It covers verify items on choice decision arms only: acquire items are skipped, `--explain` works on `celeris@rule`, and its rows carry the full arm name and `"framing": "rule"`. It is reported next to v1 (and `@v2`), never instead of them.

## CC-track answer key (`tools/glossary_cc_key.py`)

`derive --items items.jsonl --cc FILE.srt --show-prefix "One Piece" --out gold-cc.jsonl --unsure unsure.jsonl` builds
a gold key for one show's verify items from an embedded human English CC track given by path (never committed),
cleaning tags, music-note lines and bracketed sound cues first. Attestation is about the term: a candidate is
attested when the term itself, or a safe spelling variant of it, occurs capitalised mid-sentence in the CC (lowercase
not the majority usage) and is a name part of the candidate title or the whole title; a generic title word never
attests. A safe variant needs 6+ letters on both sides and edit distance at most 1 (at most 2 when both are 9+);
shorter words match only exactly. Every attested candidate is accepted in a gold row, with the best by candidate
order as `gold` and the attesting CC word as its `basis`. Gold `none` needs the term only lowercase: no capitalised
non-sentence-initial occurrence and no variant attestation. Every other case goes to the unsure file with a reason.
`score --items items.jsonl --gold gold-cc.jsonl --results FILE ...` reports correct, wrong title, missed and
over-matched picks per arm over the gold items with Wilson 95% intervals, counts failed or missing rows as misses and
lists them, and ignores an `explanation` field.
