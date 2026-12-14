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
