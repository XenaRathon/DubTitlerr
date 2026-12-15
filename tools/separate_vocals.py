#!/usr/bin/env python3
"""Separate the English dub track into a cached vocals stem for the ASR bake-off (#111, part 1).

The tool extracts the dub the way ``tools/asr_bakeoff.py`` does (imported, not copied), runs Demucs, and writes
``<out>/<sha256(abspath)[:16]>.vocals.wav`` at 16 kHz mono plus a ``.vocals.cost.json`` sidecar with the timing, VRAM
and version facts the bake-off needs to judge whether vocal separation earns its cost.

Demucs docs read 2026-12-15 (ctx7 /adefossez/demucs and /facebookresearch/demucs):

- API used: https://github.com/adefossez/demucs/blob/main/docs/api.md
  - ``Separator(model=..., device=..., segment=..., split=True)``;
  - ``separator.separate_audio_file(wav)`` returns ``(origin, separated)`` where ``separated["vocals"]`` is the tensor;
  - ``separator.samplerate`` is the model's sample rate (44.1 kHz);
  - ``demucs.api.save_audio(source, path, samplerate=...)`` writes a tensor to a wav file.
- Memory / splitting: https://github.com/adefossez/demucs/blob/main/README.md
  - GPU acceleration needs at least 3 GB; "about 7GB of RAM will be required if you use the default arguments";
  - ``--segment SEGMENT`` reduces the split length ("If you only have 3GB memory, set SEGMENT to 8");
  - "the Hybrid Transformer models only support a maximum segment length of 7.8 seconds";
  - ``PYTORCH_NO_CUDA_MEMORY_CACHING=1`` helps smaller cards, and ``-d cpu`` avoids VRAM entirely.
  - ``split`` breaks the input into small chunks and predicts each separately (API docs); it stays True here.

Demucs and torch are optional: they are imported lazily in ``load_demucs``; a missing install prints one install line
and exits without importing them at module load.
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import wave

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import common  # noqa: E402
from tools.asr_bakeoff import _extract_dub_wav  # noqa: E402

MODEL_DEFAULT = "htdemucs"
DEVICE_DEFAULT = "cuda"
# htdemucs max segment is 7.8 s per the Demucs README; the same docs recommend 8 s for a 3 GB card, so 7.8 keeps the
# split small enough for 6 GB cards while respecting the model's maximum.
SEGMENT_DEFAULT = 7.8
FFMPEG_TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "1800"))
SIDECAR_SUFFIX = ".vocals.cost.json"
STEM_SUFFIX = ".vocals.wav"


class MissingDependencies(RuntimeError):
    """Demucs or torch is not installed in this venv."""


def cache_key(video: str) -> str:
    """The first 16 hex chars of sha256(os.path.abspath(video)), the cache key shared with part 2."""
    return hashlib.sha256(os.path.abspath(video).encode("utf-8")).hexdigest()[:16]


def stem_paths(out_dir: str, video: str) -> tuple[str, str]:
    """The stem wav and its cost sidecar for one video."""
    base = os.path.join(out_dir, cache_key(video))
    return base + STEM_SUFFIX, base + SIDECAR_SUFFIX


def load_demucs():
    """Import Demucs and torch lazily, or raise MissingDependencies with one install line."""
    try:
        import demucs
        import demucs.api as demucs_api
        import torch
    except ImportError as e:
        raise MissingDependencies(
            "separate_vocals: Demucs/torch are not installed; run `pip install -U demucs` in this venv "
            f"(see docs/asr-bakeoff/demucs.md; {e})"
        ) from None
    return demucs, demucs_api, torch


def make_separator(api, *, model: str, device: str, segment: float):
    """Build the Demucs Separator (Python API, docs/api.md) with splitting enabled and the segment setting."""
    return api.Separator(model=model, device=device, segment=segment, split=True, progress=False)


def _package_version(module, dist_name: str) -> str:
    version = getattr(module, "__version__", None)
    if isinstance(version, str) and version:
        return version
    try:
        import importlib.metadata

        return importlib.metadata.version(dist_name)
    except Exception:
        return "unknown"


def _gpu_name(torch, device: str) -> str | None:
    if device != "cuda":
        return None
    try:
        if torch.cuda.is_available():
            return torch.cuda.get_device_name(0)
    except Exception:
        return None
    return None


def _reset_peak(torch, device: str) -> None:
    if device != "cuda":
        return
    try:
        if torch.cuda.is_available():
            torch.cuda.reset_peak_memory_stats()
    except Exception:
        pass


def _peak_vram_bytes(torch, device: str) -> int:
    if device != "cuda":
        return 0
    try:
        if torch.cuda.is_available():
            return int(torch.cuda.max_memory_allocated())
    except Exception:
        return 0
    return 0


def audio_duration_s(wav_path: str) -> float:
    with wave.open(wav_path, "rb") as w:
        rate = w.getframerate()
        return w.getnframes() / rate if rate else 0.0


def _ffmpeg_to_16k_mono(src: str, dst: str) -> None:
    """Downmix and resample a Demucs stem to the 16 kHz mono s16le format the entrants take."""
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", src, "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", dst]
    r = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "replace")[:200] if isinstance(r.stderr, bytes) else str(r.stderr)[:200]
        raise RuntimeError(f"ffmpeg 16k mono conversion failed: {err}")


def write_vocals_wav(vocals, samplerate: int, out_path: str, save_audio, convert) -> None:
    """Save the vocals stem to a temp file, convert to 16 kHz mono, then atomically replace ``out_path``."""
    out_dir = os.path.dirname(out_path) or "."
    os.makedirs(out_dir, exist_ok=True)
    raw_tmp = None
    out_tmp = None
    try:
        fd, raw_tmp = tempfile.mkstemp(dir=out_dir, prefix=".vocals-raw-", suffix=".wav")
        os.close(fd)
        save_audio(vocals, raw_tmp, samplerate=samplerate)
        fd, out_tmp = tempfile.mkstemp(dir=out_dir, prefix=".vocals-16k-", suffix=".wav")
        os.close(fd)
        convert(raw_tmp, out_tmp)
        os.chmod(out_tmp, common.SIDECAR_MODE)
        os.replace(out_tmp, out_path)
        out_tmp = None
    finally:
        for tmp in (raw_tmp, out_tmp):
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass


def _cost_ok(cost_path: str) -> bool:
    try:
        with open(cost_path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(doc, dict) and "error" not in doc


def separate_episodes(
    videos: list[str],
    out_dir: str,
    *,
    model: str,
    device: str,
    segment: float,
    force: bool = False,
    separator,
    demucs,
    demucs_api,
    torch,
    extract=None,
    convert=None,
) -> int:
    """Process each video independently, writing a stem + cost sidecar per episode; return the failure count."""
    os.makedirs(out_dir, exist_ok=True)
    extract = extract or _extract_dub_wav
    convert = convert or _ffmpeg_to_16k_mono
    torch_version = _package_version(torch, "torch")
    demucs_version = _package_version(demucs, "demucs")
    gpu_name = _gpu_name(torch, device)
    failures = 0
    for video in videos:
        key = cache_key(video)
        basename = os.path.basename(video)
        stem_file, cost_file = stem_paths(out_dir, video)
        if not force and os.path.exists(stem_file) and os.path.exists(cost_file) and _cost_ok(cost_file):
            print(f"{key} {basename}: cached (stem and cost exist); use --force to redo", flush=True)
            continue
        t0 = time.monotonic()
        cost = {
            "input": os.path.abspath(video),
            "model": model,
            "device": device,
            "gpu_name": gpu_name,
            "torch_version": torch_version,
            "demucs_version": demucs_version,
            "audio_s": None,
            "wall_s": None,
            "peak_vram_bytes": 0,
            "segment": segment,
        }
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = extract(str(video), td)
                if wav is None:
                    raise RuntimeError("no-eng-dub-or-extract-failed")
                cost["audio_s"] = round(audio_duration_s(wav), 3)
                _reset_peak(torch, device)
                _, separated = separator.separate_audio_file(wav)
                cost["peak_vram_bytes"] = _peak_vram_bytes(torch, device)
                write_vocals_wav(separated["vocals"], separator.samplerate, stem_file, demucs_api.save_audio, convert)
            cost["wall_s"] = round(time.monotonic() - t0, 3)
            common.write_json_atomic(cost_file, cost, indent=2, trailing_newline=True)
            print(
                f"{key} {basename}: ok audio={cost['audio_s']}s wall={cost['wall_s']}s peak_vram={cost['peak_vram_bytes']}B",
                flush=True,
            )
        except Exception as e:
            failures += 1
            cost["wall_s"] = round(time.monotonic() - t0, 3)
            try:
                cost["peak_vram_bytes"] = _peak_vram_bytes(torch, device)
            except Exception:
                pass
            cost["error"] = f"{type(e).__name__}: {e}"
            try:
                common.write_json_atomic(cost_file, cost, indent=2, trailing_newline=True)
            except Exception as we:
                print(f"{key} {basename}: ERROR writing cost file: {type(we).__name__}: {we}", flush=True)
            print(f"{key} {basename}: ERROR: {cost['error']}", flush=True)
    return failures


def _md(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _fmt(value: object, digits: int) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "n/a"
    return f"{value:.{digits}f}"


def _rtf(cost: dict) -> float | None:
    audio, wall = cost.get("audio_s"), cost.get("wall_s")
    if isinstance(audio, (int, float)) and audio > 0 and isinstance(wall, (int, float)):
        return wall / audio
    return None


def _mean(values: list[object]) -> float | None:
    nums = [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return sum(nums) / len(nums) if nums else None


def load_cost_files(out_dir: str) -> list[dict]:
    entries = []
    for path in sorted(glob.glob(os.path.join(out_dir, "*.cost.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(doc, dict):
            entries.append({**doc, "_file": path})
    return entries


def summary_table(out_dir: str) -> str:
    """Markdown table of every cost file: per-episode rows, then a mean row, grouped by device."""
    entries = load_cost_files(out_dir)
    if not entries:
        return f"No cost files in {out_dir}"
    lines = [
        "| Episode | Device | GPU | Audio s | Wall s | RTF | Peak VRAM MiB | Segment | Error |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    by_device: dict[str, list[dict]] = {}
    for entry in entries:
        by_device.setdefault(str(entry.get("device") or "unknown"), []).append(entry)
    for device in sorted(by_device):
        rows = sorted(by_device[device], key=lambda e: (str(e.get("input", "")), str(e.get("_file", ""))))
        for cost in rows:
            name = os.path.basename(str(cost.get("_file", "")))
            if name.endswith(SIDECAR_SUFFIX):
                key = name[: -len(SIDECAR_SUFFIX)]
            elif name.endswith(".cost.json"):
                key = name[: -len(".cost.json")]
            else:
                key = name
            label = f"{os.path.basename(str(cost.get('input') or '?'))} [{key}]"
            peak = cost.get("peak_vram_bytes")
            peak_mib = peak / 1024 / 1024 if isinstance(peak, (int, float)) and not isinstance(peak, bool) else None
            seg = cost.get("segment")
            seg_text = f"{seg:g}" if isinstance(seg, (int, float)) and not isinstance(seg, bool) else "n/a"
            lines.append(
                f"| {_md(label)} | {_md(device)} | {_md(cost.get('gpu_name') or '')} | {_fmt(cost.get('audio_s'), 1)} | "
                f"{_fmt(cost.get('wall_s'), 2)} | {_fmt(_rtf(cost), 2)} | {_fmt(peak_mib, 1)} | {seg_text} | "
                f"{_md(cost.get('error', ''))} |"
            )
        ok = [c for c in rows if "error" not in c]
        if ok:
            mean_audio = _mean([c.get("audio_s") for c in ok])
            mean_wall = _mean([c.get("wall_s") for c in ok])
            mean_rtf = _mean([_rtf(c) for c in ok])
            mean_peak = _mean([c.get("peak_vram_bytes") for c in ok])
            mean_peak_mib = mean_peak / 1024 / 1024 if mean_peak is not None else None
            lines.append(
                f"| **mean ({_md(device)})** | {_md(device)} | | {_fmt(mean_audio, 1)} | {_fmt(mean_wall, 2)} | "
                f"{_fmt(mean_rtf, 2)} | {_fmt(mean_peak_mib, 1)} | | |"
            )
        else:
            lines.append(f"| **mean ({_md(device)})** | {_md(device)} | | n/a | n/a | n/a | n/a | | |")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Cache Demucs vocal stems for the ASR bake-off.")
    ap.add_argument("--out", required=True, help="directory for <sha[:16]>.vocals.wav and .vocals.cost.json")
    ap.add_argument("--model", default=None, help=f"Demucs model (default: {MODEL_DEFAULT})")
    ap.add_argument("--device", choices=("cuda", "cpu"), default=None, help=f"torch device (default: {DEVICE_DEFAULT})")
    ap.add_argument("--segment", type=float, default=None, help=f"Demucs split length in seconds (default: {SEGMENT_DEFAULT:g})")
    ap.add_argument("--force", action="store_true", help="redo episodes even when stem and cost already exist")
    ap.add_argument("--summary", action="store_true", help="print a markdown cost table from --out and exit")
    ap.add_argument("videos", nargs="*", help="video files to separate")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.summary:
        print(summary_table(args.out), flush=True)
        return 0
    if not args.videos:
        ap.error("at least one VIDEO is required (or use --summary)")
    model = args.model if args.model is not None else MODEL_DEFAULT
    device = args.device if args.device is not None else DEVICE_DEFAULT
    segment = args.segment if args.segment is not None else SEGMENT_DEFAULT
    if segment <= 0:
        ap.error("--segment must be positive")
    try:
        demucs, demucs_api, torch = load_demucs()
    except MissingDependencies as e:
        print(str(e), file=sys.stderr, flush=True)
        return 1
    if args.model is None:
        print(f"--model unset: using the default {MODEL_DEFAULT}", flush=True)
    if args.device is None:
        print(f"--device unset: using the default {DEVICE_DEFAULT}", flush=True)
    if args.segment is None:
        print(f"--segment unset: using the default {SEGMENT_DEFAULT:g} s", flush=True)
    try:
        separator = make_separator(demucs_api, model=model, device=device, segment=segment)
    except Exception as e:
        print(f"separate_vocals: failed to load Demucs separator: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
        return 1
    failures = separate_episodes(
        args.videos,
        args.out,
        model=model,
        device=device,
        segment=segment,
        force=args.force,
        separator=separator,
        demucs=demucs,
        demucs_api=demucs_api,
        torch=torch,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
