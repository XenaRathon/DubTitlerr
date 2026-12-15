# feat(tools): separate_vocals.py, cached Demucs vocal stems with per-episode cost, for the bake-off (#111)

Status: open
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

- [ ] separate_vocals.py writes cached 16 kHz mono vocal stems keyed by path hash, plus a per-episode cost JSON (fields above), atomically, resumable, with per-episode error isolation; Demucs usage cited from current docs; Demucs/torch optional with a clear message.
- [ ] --summary table; tests pass in .venv and in a CI-only venv (outputs pasted); full suite and gate pass (pasted).
- [ ] docs/asr-bakeoff/demucs.md; tools/asr_bakeoff.py untouched; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
