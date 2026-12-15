# Vocal separation with Demucs for the ASR bake-off (issue #111)

`tools/separate_vocals.py` extracts each episode's English dub track the way `tools/asr_bakeoff.py` does (it imports
the harness's `_extract_dub_wav`), runs Demucs, and caches a 16 kHz mono vocal stem plus a per-episode cost sidecar.
This is part 1 of #111: the stems and their cost. Part 2 — an option in `tools/asr_bakeoff.py` to read the stems — lands
after the open `asr_bakeoff.py` branches merge; `tools/asr_bakeoff.py` is untouched here.

## Install (optional, its own venv is fine)

Demucs and torch are **not** project dependencies. They are imported lazily by `separate_vocals.py`; when missing, it
prints one line and exits:

```text
separate_vocals: Demucs/torch are not installed; run `pip install -U demucs` in this venv (see docs/asr-bakeoff/demucs.md; ...)
```

Install Demucs in a venv of its own so its torch pin cannot disturb the production or bake-off environments:

```sh
python3.11 -m venv .venv-demucs
.venv-demucs/bin/pip install -U demucs
# If pip installs a CPU-only torch and this machine has CUDA, reinstall torch from the CUDA wheel index, e.g.:
# .venv-demucs/bin/pip install --force-reinstall torch torchaudio --index-url https://download.pytorch.org/whl/cu126
.venv-demucs/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

Sources read 2026-12-15 through the ctx7 docs CLI:

- **Demucs README** — https://github.com/adefossez/demucs/blob/main/README.md:
  - install: `pip install -U demucs` (or `uv tool install demucs` / `uvx demucs`);
  - v4.1.0 release notes (2026-07-11): packaging uses `pyproject.toml`; minimum supported Python is 3.10 and torch 2.1;
  - GPU memory: "you will need at least 3GB of RAM on your GPU for `demucs`. However, about 7GB of RAM will be required
    if you use the default arguments. Add `--segment SEGMENT` to change size of each split. If you only have 3GB memory,
    set SEGMENT to 8";
  - "the Hybrid Transformer models only support a maximum segment length of 7.8 seconds";
  - `PYTORCH_NO_CUDA_MEMORY_CACHING=1` is suggested for cards smaller than 3 GB, and `-d cpu` uses the CPU entirely.
- **Demucs Python API** — https://github.com/adefossez/demucs/blob/main/docs/api.md:
  - `demucs.api.Separator(model=..., device=..., segment=..., split=...)`;
  - `separator.separate_audio_file(wav)` returns `(origin, separated)` with `separated["vocals"]` and `separator.samplerate`;
  - `demucs.api.save_audio(source, path, samplerate=...)` writes a tensor to a wav;
  - `split=True` breaks the input into small chunks and predicts them separately, reducing memory;
  - `separator.update_parameter(segment=...)` is the documented fallback after a CUDA OOM.

The tool uses the **Python API**, not the CLI, in one process so `torch.cuda.max_memory_allocated()` can record the
per-episode peak VRAM. The output stem is then downmixed and resampled to 16 kHz mono s16le with ffmpeg, because the
entrants in the bake-off take the same 16 kHz mono wav format the harness extracts.

## Run

```sh
.venv-demucs/bin/python tools/separate_vocals.py --out DIR [--model htdemucs] [--device cuda|cpu] [--segment S] \
  [--chunk-min MIN] [--chunk-overlap S] VIDEO...
```

- `--model` defaults to `htdemucs`, `--device` to `cuda`, and `--segment` to `7.8` (the htdemucs maximum and the
  split size the README's low-memory note points at). Each unset default is logged.
- `--chunk-min` is the length of each separation window in minutes (default `10`; `0` disables chunking and keeps the
  single-pass path). `--chunk-overlap` (alias `--overlap`) is the linear crossfade in seconds (default `5`). Audio that
  fits one window takes the unchanged single-pass path.
- `--force` redoes episodes whose stem and cost file already exist.
- `--summary` prints a markdown table from the `*.vocals.cost.json` files in `--out`: one row per episode, then a mean
  row for each device. It needs no Demucs/torch import.

**Peak RAM.** A default 10-minute window at 16 kHz mono s16 is `600 s × 16000 samples/s × 2 bytes = 18.3 MiB` of PCM;
the extracted input and each window stem are streamed from disk, so peak memory follows one window (plus Demucs's own
working set), not the film. A 142-minute film does not add its ~272 MB of PCM to the peak. The CPU-stub test
`test_peak_traced_memory_stays_flat_as_the_input_length_doubles` measured less than 2 MiB of traced-memory growth when the
input doubled from 300 s to 600 s. A real Demucs run at the defaults under the 6 GiB cap is unverified here.

### GTX 1060 6 GB and RTX 2070 Super 8 GB

Use the card index in `CUDA_VISIBLE_DEVICES` for the two homelab cards:

```sh
# GTX 1060, 6 GB (card 0): keep splits small; docs say default args need ~7 GB, 3 GB works with segment 8.
CUDA_VISIBLE_DEVICES=0 .venv-demucs/bin/python tools/separate_vocals.py \
  --out /scratch/demucs/gtx1060 --model htdemucs --device cuda --segment 7.8 \
  "episode-1.mkv" "episode-2.mkv" "episode-3.mkv"

# RTX 2070 Super, 8 GB (card 1): the same command on the other card.
CUDA_VISIBLE_DEVICES=1 .venv-demucs/bin/python tools/separate_vocals.py \
  --out /scratch/demucs/rtx2070s --model htdemucs --device cuda --segment 7.8 \
  "episode-1.mkv" "episode-2.mkv" "episode-3.mkv"
```

If the 1060 runs out of memory, try `PYTORCH_NO_CUDA_MEMORY_CACHING=1` (README) and/or a smaller `--segment 4`. The
split stays on (`split=True`); `--device cpu` avoids VRAM at roughly 1.5× track duration per the README.

## Outputs and resume

For each video, with
`key = sha256(os.path.abspath(video), model, segment, chunk_min, chunk_overlap)[:16]`
(the absolute path plus the separation settings, so a chunked stem, an unchunked stem, another model or another segment
size never reuse each other's cache entry; `chunk_min=0` is the unchunked mode):

- `<out>/<key>.vocals.wav` — 16 kHz mono s16le WAV, the format the entrants take; written through a temp file in
  `--out` and `os.replace`. Long audio is streamed window by window and joined with the configured linear crossfade.
- `<out>/<key>.vocals.cost.json` — written with `common.write_json_atomic`; fields:
  `input` (absolute path), `model`, `device`, `gpu_name`, `torch_version`, `demucs_version`, `audio_s`, `wall_s`,
  `peak_vram_bytes` (`torch.cuda.max_memory_allocated()`, reset per episode), `peak_rss_bytes`, `segment`, `chunk_min`,
  `chunk_overlap`, and `windows` (separator calls for that episode; `1` for the single-pass path).

A run skips an episode only when both files exist and the cost file has no `error`; `--force` redoes it. A failure on
one episode (missing English dub, extraction failure, separator error, conversion error) is written as `error` in that
episode's cost file and the remaining videos still run; the episode is retried on the next run because no stem exists.
The process exits non-zero if any episode failed.

## Summary

```sh
.venv-demucs/bin/python tools/separate_vocals.py --out /scratch/demucs/gtx1060 --summary
```

Prints a markdown table grouped by device with columns Episode, Device, GPU, Audio s, Wall s, RTF (wall/audio),
Peak VRAM MiB, Segment and Error; error rows are listed but excluded from the mean.

## Feeding the stems into the bake-off (part 2, after merge)

Part 2 will add a harness option that, for an episode whose video path hashes to `key`, substitutes
`<stems-dir>/<key>.vocals.wav` for the extracted dub wav and sends the 16 kHz mono stem to the entrants instead of the
raw mix. The same cache key and cost fields let a run resume per episode and compare each model's WER against the raw
audio on the same episodes, beside the separation wall time and VRAM. Whether vocal separation becomes a default is a
decision for those numbers, not for this tool.
