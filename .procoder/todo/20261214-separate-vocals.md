# feat(tools): separate_vocals.py, cached Demucs vocal stems with per-episode cost, for the bake-off (#111)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder2)
Reason: user (2026-12-14): Demucs might help accuracy with any model; decide the default on numbers. Part 1 of #111: the stems and their cost. Part 2, the harness option to read them, follows once the open asr_bakeoff.py branches merge.
Issue: XenaRathon/DubTitlerr#111
Owns: tools/separate_vocals.py (new), tests/test_separate_vocals.py (new), docs/asr-bakeoff/demucs.md (new), .procoder/todo/20261214-separate-vocals.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-demucs, branch `feat/separate-vocals`, from origin/main 1454d00

## Description

A standalone tool. **Don't edit `tools/asr_bakeoff.py`**: two open branches are changing it.

Usage: `separate_vocals.py --out <dir> [--model htdemucs] [--device cuda|cpu] [--segment S] VIDEO...`.

1. **Extract** the English dub track the way the harness does. Reuse its extraction function by import (`tools/asr_bakeoff.py` or production's `extract_wav`); don't copy it.
2. **Separate** with Demucs. Read the current Demucs docs (ctx7, or the repo README) and cite the API you use: the Python API, or the `demucs` CLI via subprocess.
   - `--segment` and the split option keep 6 GB of VRAM (GTX 1060) workable. Cite what the docs say about memory.
   - Demucs and torch are optional: import them lazily, and if missing, exit with one clear install line. Don't add them to the project's required dependencies. If you add an extra, name it.
3. **Write** `<out>/<sha256(abspath)[:16]>.vocals.wav` (16 kHz mono, the format the entrants take) and a sidecar `<same>.cost.json` with:
   - the input path, model, device and GPU name;
   - torch and demucs versions;
   - audio_s and wall_s;
   - peak VRAM (`torch.cuda.max_memory_allocated`, reset per episode);
   - the segment setting.
     Write atomically (`common.write_json_atomic`, or temp plus `os.replace` for the wav).
4. **Persist per episode**, and skip episodes whose stem and cost already exist, unless `--force` is given. A failure on one episode is logged in its cost file as an error and doesn't stop the rest.
5. **`--summary`** prints a markdown table from the cost files: per episode, then the mean, for each device.
6. **Tests** without a GPU or Demucs:
   - stub the separator;
   - the cache key and skip logic;
   - atomic writes;
   - the per-episode error path;
   - the cost fields;
   - the summary;
   - the lazy-import error message.
     Run them in a CI-only venv (pytest, pysubs2, jellyfish) and paste the output.
7. **Docs:** `docs/asr-bakeoff/demucs.md` covers how homelab installs Demucs (its own venv is fine), the commands for the 1060 and the 2070S, and how the stems will feed the bake-off (part 2, after merge).

## Acceptance criteria

- [x] separate_vocals.py writes cached 16 kHz mono vocal stems keyed by path hash, plus a per-episode cost JSON (fields above), atomically, resumable, with per-episode error isolation; Demucs usage cited from current docs; Demucs/torch optional with a clear message.
- [x] --summary table; tests pass in .venv and in a CI-only venv (outputs pasted); full suite and gate pass (pasted).
- [x] docs/asr-bakeoff/demucs.md; tools/asr_bakeoff.py untouched; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=ded4961b89520439cc282291165a3c60dc432183f2e16f935598f128a70a5a31 -->

Head: 78b8574a1d3aa4352ee433b6ebbc73b21b3484f5
Criteria sha256: 3f7b7b0fe77b2519dea944de8410cdb8d324e8fd4d8867431f9e06984f56a896

- reviewer: code-reviewer2; review_sha 6fdcda343a1e1f41187b70494cef8ca862f571c1; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-separate-vocals/reviewer-6fdcda3.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 3bc2bf9b59a47528efc2f3efb025bcdbee9616ac; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-separate-vocals/critic-3bc2bf9.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49435131187/job/152169967531 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49435131187/job/152169967137 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49435131187/job/152169967534 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49435131187/job/152169967506 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49435131187/job/152169967554 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Committed as 5a9005b on `feat/separate-vocals`, not pushed. No GPU run and no Demucs install were made; tests use a stub separator.

**What changed**

- `tools/separate_vocals.py` (new): `separate_vocals.py --out DIR [--model htdemucs] [--device cuda|cpu] [--segment 7.8] [--force] [--summary] VIDEO...`.
  - Reuses `tools.asr_bakeoff._extract_dub_wav` by import (identity asserted in a test); `tools/asr_bakeoff.py` is untouched.
  - Demucs/torch imported lazily in `load_demucs()`; missing install exits with one line naming `pip install -U demucs` and `docs/asr-bakeoff/demucs.md`.
  - Uses the Demucs Python API: `Separator(model=..., device=..., segment=..., split=True, progress=False)`, `separator.separate_audio_file(wav)`, `separated["vocals"]`, `separator.samplerate`, `demucs.api.save_audio`; then ffmpeg `-ac 1 -ar 16000 -c:a pcm_s16le`.
  - Writes `<out>/<sha256(abspath)[:16]>.vocals.wav` atomically (temp in `--out` + `os.replace`) and `<same>.vocals.cost.json` via `common.write_json_atomic`, with `input` (absolute path), `model`, `device`, `gpu_name`, `torch_version`, `demucs_version`, `audio_s`, `wall_s`, `peak_vram_bytes` (`torch.cuda.max_memory_allocated()`, reset per episode), and `segment`.
  - Per-episode isolation: extraction/separator/conversion errors are written as `error` in that episode's cost file and the rest continue; exit is nonzero if any failed. A failed episode (no stem) is retried next run; skip requires both stem and error-free cost, overridden by `--force`.
  - `--summary` prints a markdown table from `*.cost.json` grouped by device: per-episode rows then a `**mean (device)**` row; error rows are listed and excluded from the mean. Defaults (`htdemucs`, `cuda`, `7.8` s) are logged when unset.
- `tests/test_separate_vocals.py` (new, 15 tests): extraction import identity; path-hash cache key; stub separator run and all cost fields; per-episode peak reset; cache skip/missing-half/`--force`; atomic wav write preserving the old target and leaving no temp files; ffmpeg 16 kHz mono args; per-episode error isolation and retry; summary rows/means; one-line lazy-import error; `make_separator` split/segment kwargs; logged flag defaults.
- `docs/asr-bakeoff/demucs.md` (new): own-venv install, the Demucs API and memory citations, GTX 1060 (card 0) and RTX 2070 Super (card 1) commands, output/cost/resume behaviour, `--summary`, and how part 2 will feed the stems into the bake-off.

**Docs read (2026-12-15, ctx7 `/adefossez/demucs` and `/facebookresearch/demucs`)**

- Demucs API docs, https://github.com/adefossez/demucs/blob/main/docs/api.md: `Separator(model, device, segment, split, ...)`, `separate_audio_file` returns `(origin, separated)` with `separated["vocals"]`, `separator.samplerate`, `save_audio(source, path, samplerate=...)`, `split=True` splits into chunks, `update_parameter(segment=...)` for CUDA OOM.
- Demucs README, https://github.com/adefossez/demucs/blob/main/README.md: GPU needs "at least 3GB", "about 7GB ... with the default arguments", "`--segment SEGMENT`" reduces split size, "If you only have 3GB memory, set SEGMENT to 8", "Hybrid Transformer models only support a maximum segment length of 7.8 seconds", `PYTORCH_NO_CUDA_MEMORY_CACHING=1`, `-d cpu`; install `pip install -U demucs`; v4.1.0 needs Python 3.10+ and torch 2.1+.

**Evidence**

- **Red first:** `tests/test_separate_vocals.py` was written before the tool and failed at collection: `ImportError: cannot import name 'separate_vocals' from 'tools'`.
- **Green (`.venv`):** `.venv/bin/python -m pytest tests/test_separate_vocals.py` → `15 passed in 0.08s`.
- **CI-only venv** (`uv venv --python 3.11` + `pytest pysubs2 jellyfish`; `import numpy` → `ModuleNotFoundError: No module named 'numpy'`): importing `tools.separate_vocals` → `import ok; heavy modules loaded: []`; `pytest -q -rs tests/test_separate_vocals.py` → `15 passed in 0.12s`.
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5390 passed in 301.71s`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/separate_vocals.py tests/test_separate_vocals.py docs/asr-bakeoff/demucs.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 28 hygiene finding(s) (0 blocking)`. `procoder lint tools/separate_vocals.py tests/test_separate_vocals.py` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only `tools/separate_vocals.py`, `tests/test_separate_vocals.py`, `docs/asr-bakeoff/demucs.md` and this task file (all in Owns); `git diff -- tools/asr_bakeoff.py` is empty.

**Escalations:** none. No dependency file was added; homelab installs Demucs in its own venv per `docs/asr-bakeoff/demucs.md`. Note the docs quote segment 8 for 3 GB while htdemucs caps at 7.8 s, so the tool defaults to 7.8 s and documents smaller values if the 1060 OOMs.

## Review

6fdcda3 reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-separate-vocals/reviewer-6fdcda3.json

Checked: HEAD is 6fdcda3 (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only the four Owns files, and `git diff -- tools/asr_bakeoff.py` is empty.

- Demucs API matches the current docs: `Separator(model, device, segment, split=True, progress=False)`, `separate_audio_file(wav)` returning `(origin, separated)` with `separated["vocals"]`, `separator.samplerate`, and `demucs.api.save_audio(source, path, samplerate=...)`; the README memory/segment quotes and the 7.8 s htdemucs maximum are accurate. Demucs/torch import lazily; a missing install prints one line and exits 1.
- Writes are atomic: the stem goes through a temp wav and ffmpeg conversion to 16 kHz mono s16le, then chmod to `common.SIDECAR_MODE` and `os.replace` in `--out`; the cost JSON uses `common.write_json_atomic`. A failed conversion leaves the old target untouched and no temp file (tested). All required cost fields are present and peak VRAM is reset per episode.
- Cache key is `sha256(os.path.abspath(video))[:16]`; skip requires both stem and an error-free cost file, `--force` overrides it, and a failure writes an error cost without stopping later videos and is retried next run.
- `--summary` prints per-episode rows and a mean row per device, excluding error rows from means; error rows stay in the table.
- `.venv/bin/python -m pytest -q tests/test_separate_vocals.py` → 15 passed. Fresh Python 3.11.17 CI-only venv (pytest, pysubs2, jellyfish; no numpy): import succeeds with none of numpy/torch/demucs loaded, and the 15 tests pass. `procoder check` on the three files with `.venv/bin` first on PATH exits 0: `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 28 hygiene finding(s) (0 blocking)`. No findings.

3bc2bf9 critic @ critic: PASS, verdict file reviews/20261214-separate-vocals/critic-3bc2bf9.json

Checked:

- HEAD is 3bc2bf9 (matches REVIEW_SHA); the criteria hash matches. 6fdcda3..3bc2bf9 touches only this task file.
- `git diff --stat origin/main...HEAD` lists the tool, its test, `docs/asr-bakeoff/demucs.md` and this task file; `tools/asr_bakeoff.py` is untouched.
- `tests/test_separate_vocals.py` → `15 passed`.
- Without Demucs, `separate_vocals.py --out … x.mkv` prints the one install line naming `pip install -U demucs` and the doc, then exits 1.

- **Demucs API, checked against the published 4.1.0 wheel's `demucs/api.py`** (PyPI, 2026-07-11; 4.0.1 has no `api` module, so `pip install -U demucs` is the right instruction):
  - `Separator(model, device, split, segment, progress)` exists with those keywords;
  - `separate_audio_file` returns `(wav, {source: tensor})`, so `separated["vocals"]` is right;
  - `samplerate` is a property;
  - `save_audio` is re-exported from `demucs.audio`.
  - Segment 7.8 is within htdemucs's maximum.
- **VRAM on a 6 GB card:**
  - With `split=True`, `apply_model` moves only each padded chunk to `device` and accumulates the full tracks on `mix.device`, the CPU (`apply.py:259`, `:313`; the docstring says "only local computations will be on `device`").
  - So VRAM is set by `--segment`, not episode length. The 7.8 s default and the `PYTORCH_NO_CUDA_MEMORY_CACHING` / smaller-segment fallback in the doc are the right levers.
  - `get_device_name(0)` names the right card under `CUDA_VISIBLE_DEVICES`.
- **Atomic writes and resume:**
  - The stem goes raw temp → ffmpeg temp → chmod → `os.replace` in `--out`, and the cost file goes through `write_json_atomic`.
  - Skip needs both files and an error-free cost, so a crash between the stem and the cost redoes the episode.
  - The two cards use separate `--out` directories in the doc.
- **Per-episode isolation:** any exception becomes that episode's error cost; the loop continues and the exit code is nonzero.
- [info] I1: host RAM, not VRAM, is the limit on long inputs. The full track and every source stay on the CPU as float32 at 44.1 kHz stereo, roughly 2.6 GB per hour per tensor; the four-source output is 4× that, and `apply_model`/`separate_tensor` hold more than one copy. **Estimated, unverified:** a 142-minute film needs tens of GB of host RAM. An OOM kill there is a process death, not an exception, so isolation doesn't cover it, though the next run resumes past finished episodes. Worth a line in the doc before homelab runs films.
- [info] I2: the input is the harness's 16 kHz mono extraction (as the spec requires), which Demucs upsamples to 44.1 kHz stereo. The stems are therefore separated from band-limited audio. That's fine for an ASR bake-off on 16 kHz entrants, but say so in the part-2 results.
- [info] I3:
  - The cache skip doesn't compare `model`/`segment` with the existing cost file. Rerunning into the same `--out` with another `--model` silently reuses the old stems; `--force` or a per-setting `--out` avoids it.
  - A SIGKILL mid-episode leaves `.vocals-raw-*.wav` / `.vocals-16k-*.wav` temps in `--out`, which nothing sweeps.
