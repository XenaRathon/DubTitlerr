#!/usr/bin/env python3
"""Separate the English dub track into a cached vocals stem for the ASR bake-off (#111, part 1).

The tool extracts the dub the way ``tools/asr_bakeoff.py`` does (imported, not copied), runs Demucs, and writes
``<out>/<key>.vocals.wav`` at 16 kHz mono plus a ``.vocals.cost.json`` sidecar with the timing, VRAM and version facts the
bake-off needs to judge whether vocal separation earns its cost. Audio longer than one window is separated in overlapping
windows streamed to disk, so peak RAM is bounded by the window; audio that fits one window uses the unchanged single-pass
path. ``key`` covers the video path, model, segment and chunking settings. The device is left out of the key on purpose:
CPU and CUDA stems for the same settings are equivalent for scoring, so they share one cache file instead of
forcing a pointless recompute.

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
from array import array

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import common  # noqa: E402
from tools.asr_bakeoff import _extract_dub_wav  # noqa: E402

MODEL_DEFAULT = "htdemucs"
DEVICE_DEFAULT = "cuda"
# htdemucs max segment is 7.8 s per the Demucs README; the same docs recommend 8 s for a 3 GB card, so 7.8 keeps the
# split small enough for 6 GB cards while respecting the model's maximum.
SEGMENT_DEFAULT = 7.8
CHUNK_MIN_DEFAULT = 10.0
CHUNK_OVERLAP_DEFAULT = 5.0
OUTPUT_RATE = 16000
_COPY_FRAMES = 65536
# A window stem may gain or lose a frame or two in Demucs's 44.1 kHz round trip and the ffmpeg resample back to
# 16 kHz (filter delay and resample rounding), so a stem within a few frames of the plan is padded with silence or
# trimmed instead of failing the episode. Eight frames are half a millisecond at 16 kHz — inaudible and far below
# any cue boundary — while a bigger gap means a wrong or truncated window, which padding would silently stretch,
# so it still fails loudly.
_WINDOW_FRAME_TOLERANCE = 8
FFMPEG_TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "1800"))
SIDECAR_SUFFIX = ".vocals.cost.json"
STEM_SUFFIX = ".vocals.wav"


class MissingDependencies(RuntimeError):
    """Demucs or torch is not installed in this venv."""


def cache_key(
    video: str,
    model: str = MODEL_DEFAULT,
    segment: float = SEGMENT_DEFAULT,
    chunk_min: float = CHUNK_MIN_DEFAULT,
    chunk_overlap: float = CHUNK_OVERLAP_DEFAULT,
) -> str:
    """The first 16 hex chars of sha256(abs path, model, segment, chunking), so stems for different settings never collide.

    chunk_min=0 is the unchunked mode and keys differently from any chunked setting."""
    descriptor = "\0".join((os.path.abspath(video), model, f"{segment:g}", f"{chunk_min:g}", f"{chunk_overlap:g}"))
    return hashlib.sha256(descriptor.encode("utf-8")).hexdigest()[:16]


def stem_paths(
    out_dir: str,
    video: str,
    model: str = MODEL_DEFAULT,
    segment: float = SEGMENT_DEFAULT,
    chunk_min: float = CHUNK_MIN_DEFAULT,
    chunk_overlap: float = CHUNK_OVERLAP_DEFAULT,
) -> tuple[str, str]:
    """The stem wav and its cost sidecar for one video."""
    base = os.path.join(out_dir, cache_key(video, model, segment, chunk_min, chunk_overlap))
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


def peak_rss_bytes() -> int:
    """This process's peak RSS in bytes (Linux reports ru_maxrss in KiB; macOS in bytes)."""
    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    except Exception:
        return 0
    return int(rss if sys.platform == "darwin" else rss * 1024)


def chunk_plan(total_frames: int, rate: int, chunk_min: float, chunk_overlap: float):
    """(start_frame, frames) windows and the crossfade frames, or None for the single-pass path.

    Audio that fits one window, and chunk_min=0 (unchunked), both take the single-pass path."""
    if chunk_overlap < 0:
        raise ValueError("chunk overlap must be non-negative")
    if chunk_min <= 0:
        return None
    window_frames = int(round(chunk_min * 60.0 * rate))
    overlap_frames = int(round(chunk_overlap * rate))
    if window_frames <= 0:
        raise ValueError("chunk window is too small for this sample rate")
    if overlap_frames * 2 > window_frames:
        raise ValueError("chunk overlap must be at most half the window (2 x overlap <= window)")
    if total_frames <= window_frames:
        return None
    stride = window_frames - overlap_frames
    windows = []
    start = 0
    while start < total_frames:
        frames = min(window_frames, total_frames - start)
        windows.append((start, frames))
        if start + frames >= total_frames:
            break
        start += stride
    return windows, overlap_frames


def _copy_window_frames(src_wav: str, dst_wav: str, start_frame: int, frames: int) -> None:
    """Copy one window out of the extracted wav without reading the whole file into memory."""
    with wave.open(src_wav, "rb") as src:
        channels, width, rate = src.getnchannels(), src.getsampwidth(), src.getframerate()
        bytes_per_frame = channels * width
        src.setpos(start_frame)
        with wave.open(dst_wav, "wb") as dst:
            dst.setnchannels(channels)
            dst.setsampwidth(width)
            dst.setframerate(rate)
            remaining = frames
            while remaining > 0:
                data = src.readframes(min(_COPY_FRAMES, remaining))
                if not data:
                    raise RuntimeError("window read past the end of the extracted wav")
                dst.writeframes(data)
                remaining -= len(data) // bytes_per_frame


def _crossfade(prev: bytes, nxt: bytes, frames: int) -> bytes:
    """A linear crossfade of two equally long s16le windows: 1 -> 0 and 0 -> 1."""
    a, b = array("h"), array("h")
    a.frombytes(prev)
    b.frombytes(nxt)
    if sys.byteorder != "little":
        a.byteswap()
        b.byteswap()
    if len(a) != frames or len(b) != frames:
        raise RuntimeError("crossfade windows do not match the overlap length")
    out = array("h", [0]) * frames
    for i in range(frames):
        weight = i / frames
        out[i] = max(-32768, min(32767, int(round(a[i] * (1.0 - weight) + b[i] * weight))))
    if sys.byteorder != "little":
        out.byteswap()
    return out.tobytes()


def _append_window_wav(out, win_path, carry, overlap_frames, *, first, last, expected_frames=None, warned=None) -> bytes:
    """Stream one converted 16 kHz mono window into ``out``; return the tail to crossfade with the next window.

    ``expected_frames`` is the plan's frame count for this window: a stem within ``_WINDOW_FRAME_TOLERANCE`` of it
    is padded with silence or trimmed back to the plan (logged once per episode through ``warned``), so the
    44.1 kHz round trip cannot shift later windows or fail a last window that is only a few frames short.
    """
    with wave.open(win_path, "rb") as win:
        if (win.getnchannels(), win.getsampwidth(), win.getframerate()) != (1, 2, OUTPUT_RATE):
            raise RuntimeError("window stem is not 16 kHz mono s16le")
        actual = win.getnframes()
        frames = actual if expected_frames is None else expected_frames
        pad_left = 0
        if expected_frames is not None and actual != expected_frames:
            delta = expected_frames - actual
            if abs(delta) > _WINDOW_FRAME_TOLERANCE:
                raise RuntimeError(
                    f"window stem has {actual} frames, expected {expected_frames}: "
                    f"beyond the {_WINDOW_FRAME_TOLERANCE}-frame round-trip tolerance"
                )
            pad_left = max(0, delta)
            if warned is not None and not warned[0]:
                print(
                    f"window stem frame count adjusted to the plan ({actual} -> {frames} frames; "
                    f"within the {_WINDOW_FRAME_TOLERANCE}-frame tolerance)",
                    flush=True,
                )
                warned[0] = True
        head = 0 if first else overlap_frames
        tail = 0 if last else overlap_frames
        if frames < head + tail:
            raise RuntimeError("window stem is shorter than its crossfade overlap")
        if head:
            if len(carry) != overlap_frames * 2:
                raise RuntimeError("missing the previous window's crossfade tail")
            head_data = win.readframes(head)
            if len(head_data) < head * 2:
                need = head - len(head_data) // 2
                if need > pad_left:
                    raise RuntimeError("window stem ended early")
                head_data += b"\0\0" * need
                pad_left -= need
            out.writeframes(_crossfade(carry, head_data, overlap_frames))
        remaining = frames - head - tail
        while remaining > 0:
            data = win.readframes(min(_COPY_FRAMES, remaining))
            if not data:
                if pad_left <= 0:
                    raise RuntimeError("window stem ended early")
                take = min(remaining, pad_left)
                out.writeframes(b"\0\0" * take)
                remaining -= take
                pad_left -= take
            else:
                out.writeframes(data)
                remaining -= len(data) // 2
        if tail:
            data = win.readframes(tail)
            if len(data) < tail * 2:
                need = tail - len(data) // 2
                if need > pad_left:
                    raise RuntimeError("window stem ended before its crossfade tail")
                data += b"\0\0" * need
                pad_left -= need
            if len(data) != tail * 2:
                raise RuntimeError("window stem ended before its crossfade tail")
            return data
    return b""


def _separate_in_windows(
    wav: str,
    stem_file: str,
    windows: list[tuple[int, int]],
    overlap_frames: int,
    *,
    separator,
    save_audio,
    convert,
    td: str,
) -> None:
    """Run the separator one window at a time and stream the crossfaded stem into an atomic output file."""
    out_dir = os.path.dirname(stem_file) or "."
    os.makedirs(out_dir, exist_ok=True)
    fd, out_tmp = tempfile.mkstemp(dir=out_dir, prefix=".vocals-16k-", suffix=".wav")
    os.close(fd)
    carry = b""
    warned = [False]  # the frame-count adjustment logs once per episode, not once per window
    try:
        with wave.open(out_tmp, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(OUTPUT_RATE)
            for index, (start, frames) in enumerate(windows):
                win_in = os.path.join(td, f"window-{index:04d}.wav")
                raw = os.path.join(td, f"window-{index:04d}.raw.wav")
                win16 = os.path.join(td, f"window-{index:04d}.16k.wav")
                try:
                    _copy_window_frames(wav, win_in, start, frames)
                    # Drop the origin tensor immediately (index the returned pair instead of unpacking it) and
                    # release the four stems as soon as vocals is written, so the next separator call never
                    # runs while this window's tensors are still referenced.
                    separated = separator.separate_audio_file(win_in)[1]
                    try:
                        save_audio(separated["vocals"], raw, samplerate=separator.samplerate)
                    finally:
                        del separated
                    convert(raw, win16)
                    carry = _append_window_wav(
                        out,
                        win16,
                        carry,
                        overlap_frames,
                        first=index == 0,
                        last=index == len(windows) - 1,
                        expected_frames=frames,
                        warned=warned,
                    )
                finally:
                    for path in (win_in, raw, win16):
                        try:
                            os.unlink(path)
                        except OSError:
                            pass
        os.chmod(out_tmp, common.SIDECAR_MODE)
        os.replace(out_tmp, stem_file)
        out_tmp = None
    finally:
        if out_tmp is not None:
            try:
                os.unlink(out_tmp)
            except OSError:
                pass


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
    chunk_min: float = CHUNK_MIN_DEFAULT,
    chunk_overlap: float = CHUNK_OVERLAP_DEFAULT,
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
        key = cache_key(video, model, segment, chunk_min, chunk_overlap)
        basename = os.path.basename(video)
        stem_file, cost_file = stem_paths(out_dir, video, model, segment, chunk_min, chunk_overlap)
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
            "peak_rss_bytes": 0,
            "segment": segment,
            "chunk_min": chunk_min,
            "chunk_overlap": chunk_overlap,
            "windows": 0,
        }
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = extract(str(video), td)
                if wav is None:
                    raise RuntimeError("no-eng-dub-or-extract-failed")
                with wave.open(wav, "rb") as extracted:
                    rate = extracted.getframerate()
                    total_frames = extracted.getnframes()
                cost["audio_s"] = round(total_frames / rate if rate else 0.0, 3)
                plan = chunk_plan(total_frames, rate, chunk_min, chunk_overlap)
                _reset_peak(torch, device)
                if plan is None:
                    cost["windows"] = 1
                    _, separated = separator.separate_audio_file(wav)
                    cost["peak_vram_bytes"] = _peak_vram_bytes(torch, device)
                    write_vocals_wav(separated["vocals"], separator.samplerate, stem_file, demucs_api.save_audio, convert)
                else:
                    windows, overlap_frames = plan
                    cost["windows"] = len(windows)
                    _separate_in_windows(
                        wav,
                        stem_file,
                        windows,
                        overlap_frames,
                        separator=separator,
                        save_audio=demucs_api.save_audio,
                        convert=convert,
                        td=td,
                    )
                    cost["peak_vram_bytes"] = _peak_vram_bytes(torch, device)
                cost["peak_rss_bytes"] = peak_rss_bytes()
            cost["wall_s"] = round(time.monotonic() - t0, 3)
            common.write_json_atomic(cost_file, cost, indent=2, trailing_newline=True)
            print(
                f"{key} {basename}: ok audio={cost['audio_s']}s wall={cost['wall_s']}s "
                f"peak_vram={cost['peak_vram_bytes']}B windows={cost['windows']} "
                f"peak_rss_bytes={cost['peak_rss_bytes']}",
                flush=True,
            )
        except Exception as e:
            failures += 1
            cost["wall_s"] = round(time.monotonic() - t0, 3)
            try:
                cost["peak_vram_bytes"] = _peak_vram_bytes(torch, device)
            except Exception:
                pass
            try:
                cost["peak_rss_bytes"] = peak_rss_bytes()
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
    ap.add_argument(
        "--chunk-min",
        type=float,
        default=None,
        help=f"minutes of audio per window (default: {CHUNK_MIN_DEFAULT:g}; 0 disables chunking)",
    )
    ap.add_argument(
        "--chunk-overlap",
        "--overlap",
        dest="chunk_overlap",
        type=float,
        default=None,
        help=f"seconds of linear crossfade between windows (default: {CHUNK_OVERLAP_DEFAULT:g})",
    )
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
    chunk_min = args.chunk_min if args.chunk_min is not None else CHUNK_MIN_DEFAULT
    chunk_overlap = args.chunk_overlap if args.chunk_overlap is not None else CHUNK_OVERLAP_DEFAULT
    if segment <= 0:
        ap.error("--segment must be positive")
    if chunk_min < 0:
        ap.error("--chunk-min must be non-negative (0 disables chunking)")
    if chunk_overlap < 0:
        ap.error("--chunk-overlap must be non-negative")
    if chunk_min > 0 and chunk_overlap * 2 > chunk_min * 60:
        ap.error("--chunk-overlap must be at most half the --chunk-min window (2 x overlap <= window)")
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
    if args.chunk_min is None:
        print(f"--chunk-min unset: using the default {CHUNK_MIN_DEFAULT:g} min", flush=True)
    if args.chunk_overlap is None:
        print(f"--chunk-overlap unset: using the default {CHUNK_OVERLAP_DEFAULT:g} s", flush=True)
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
        chunk_min=chunk_min,
        chunk_overlap=chunk_overlap,
        force=args.force,
        separator=separator,
        demucs=demucs,
        demucs_api=demucs_api,
        torch=torch,
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
