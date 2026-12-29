#!/usr/bin/env python3
"""audio.cpp (`audiocpp_cli`) ASR backend for DubTitlerr.

Provides `AudioCppModel` with the same `.transcribe(...)` interface that
`generate.py` calls on `faster_whisper.WhisperModel`,
enabling Cohere Transcribe 2 (`--family cohere_asr2`) and other `audio.cpp`
models in the main pipeline.

Environment variables:
  AUDIOCPP_CLI_BIN     Path/name of the audio.cpp CLI binary (default: audiocpp_cli)
  AUDIOCPP_MODEL       Explicit path to the GGUF model file
  AUDIOCPP_FAMILY      Model family passed to `--family` (default: cohere_asr2)
  AUDIOCPP_BACKEND     Compute backend passed to `--backend` (default: cuda, or cpu when device=cpu)
  AUDIOCPP_SAMPLE_RATE Sample rate for converting start_sample/end_sample (default: 16000)
  AUDIOCPP_EXTRA_ARGS  Optional extra CLI flags (shlex-split)
  AUDIOCPP_CLI_TIMEOUT Subprocess timeout in seconds (default: 7200)
  AUDIOCPP_CHUNK_BATCH Chunks per `--batch-audio-dir` call for single-file `.transcribe()` (default: 8; 1 disables)
"""

from __future__ import annotations

import array
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass, field

try:
    import numpy as _np
except ImportError:  # pragma: no cover
    _np = None

__version__ = "audio.cpp"

SENTENCE_END_MARKS = ".。!！?？"
# Each branch needs a failure word on the same line as the backend: a start-up banner is not a GPU
# error, and a match stops the whole batch.
_GPU_BACKEND = r"(?:cuda|vulkan|opencl|hip|metal)"
_GPU_FAILURE = r"(?:error|failure|failed|fatal|assert(?:ion)?)"
_GPU_ERROR_RE = re.compile(
    r"(?:"
    rf"\b{_GPU_BACKEND}(?:[ \t]+(?:runtime|driver|launch|backend|device|kernel|initiali[sz]ation)){{0,2}}[ \t]+"
    rf"(?:{_GPU_FAILURE}|device[ \t]+lost|out[ \t]+of[ \t]+memory|oom)\b"
    rf"|\bfailed[ \t]+to[ \t]+(?:initiali[sz]e|init|create|allocate)[ \t]+{_GPU_BACKEND}\d*\b"
    rf"|\bggml_(?:backend_)?{_GPU_BACKEND}\w*[^\r\n]{{0,120}}\b{_GPU_FAILURE}\b"
    r"|\bout[ \t]+of[ \t]+memory\b"
    r"|\bdevice[ \t]+lost\b"
    r"|\bcuda[_-]?error\w*"
    r"|\bcuda(?:malloc|memcpy)\w*"
    r"|(?-i:\bhipError(?!Success)[A-Z]\w*)"
    r"|\bvk_error_\w+"
    r"|\bcl_out_of_\w+"
    r"|\b(?:cublas|cudnn)_(?:status|get_error|geterror)\w*\b"
    rf"|\b(?:cublas|cudnn)\b[^\r\n]{{0,80}}\b(?:{_GPU_FAILURE}|invalid|unsupported|out[ \t]+of[ \t]+memory)\b"
    r")",
    re.I,
)


@dataclass
class Word:
    word: str
    start: float
    end: float
    probability: float | None = None


@dataclass
class Segment:
    start: float
    end: float
    text: str
    no_speech_prob: float | None = None
    avg_logprob: float | None = None
    words: list[Word] = field(default_factory=list)


@dataclass
class TranscriptionInfo:
    language: str = "en"
    language_probability: float = 1.0
    duration: float = 0.0


def plan_quiet_energy_chunks(
    samples,
    *,
    sample_rate: int = 16000,
    chunk_seconds: float = 35.0,
    boundary_context_samples: int | None = None,
    min_energy_window_samples: int = 1600,
) -> list[tuple[int, int]]:
    """Port of `audio::plan_quiet_energy_audio_chunks` + 20ms tail guard.

    Returns `(start_sample, end_sample)` spans of at most `chunk_seconds` length,
    splitting at the lowest-RMS-energy 100 ms window inside the trailing 5 s
    context of each chunk.
    """
    total = len(samples)
    if total <= 0:
        return []
    chunk_samples = max(1, int(chunk_seconds * sample_rate))
    if boundary_context_samples is None:
        boundary_context_samples = min(80000, chunk_samples // 2)
    win = max(1, min_energy_window_samples)

    chunks: list[tuple[int, int]] = []
    index = 0
    while index < total:
        if index + chunk_samples >= total:
            chunks.append((index, total))
            break
        search_start = max(index, index + chunk_samples - boundary_context_samples)
        search_end = min(index + chunk_samples, total)
        split = index + chunk_samples
        if search_end > search_start:
            if search_end - search_start <= win:
                split = (search_start + search_end) // 2
            elif _np is not None:
                region = _np.asarray(samples[search_start:search_end], dtype=_np.float64)
                n_wins = len(region) // win
                if n_wins > 0:
                    trimmed = region[: n_wins * win].reshape(n_wins, win)
                    energies = _np.sum(trimmed * trimmed, axis=1)
                    best = int(_np.argmin(energies))
                    split = search_start + best * win
            else:
                min_energy = float("inf")
                region_len = search_end - search_start
                for i in range(0, region_len - win + 1, win):
                    seg = samples[search_start + i : search_start + i + win]
                    energy = sum(float(v) * float(v) for v in seg)
                    if energy < min_energy:
                        min_energy = energy
                        split = search_start + i
        split = max(index + 1, min(split, total))
        chunks.append((index, split))
        index = split

    if len(chunks) > 1 and (chunks[-1][1] - chunks[-1][0]) < 320:
        prev_s, prev_e = chunks[-2]
        tail_s, tail_e = chunks[-1]
        transfer = 320 - (tail_e - tail_s)
        if (prev_e - prev_s) - transfer >= 320:
            chunks[-2] = (prev_s, prev_e - transfer)
            chunks[-1] = (tail_s - transfer, tail_e)

    return chunks


def _read_wav_pcm16_mono(path: str) -> tuple[int, array.array] | None:
    """Read a 16-bit mono PCM WAV into `(sample_rate, array('h'))`, or `None` if another format."""
    try:
        with wave.open(path, "rb") as wf:
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                return None
            sr = wf.getframerate()
            raw = wf.readframes(wf.getnframes())
    except (OSError, wave.Error):
        return None
    samples = array.array("h")
    samples.frombytes(raw)
    return sr, samples


def _write_wav_pcm16_mono(path: str, sample_rate: int, samples) -> None:
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes() if hasattr(samples, "tobytes") else bytes(samples))


def parse_audiocpp_words(
    data: list[dict],
    *,
    sample_rate: int = 16000,
    pause_split_s: float = 0.5,
    sample_offset: int = 0,
) -> list[Segment]:
    """Convert `audiocpp_cli --words-out` JSON into `Segment` objects.

    `audiocpp_cli` emits a flat list of `{start_sample, end_sample, word, confidence}`
    objects. Consecutive words are grouped into segments at pauses (> `pause_split_s`)
    or sentence-ending punctuation so downstream `reflow.py` can treat segment
    boundaries as natural utterance breaks.
    """
    if not isinstance(data, list):
        return []

    parsed: list[Word] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        raw_word = str(item.get("word", "")).strip()
        if not raw_word:
            continue

        if "start_sample" in item and "end_sample" in item:
            start = max(0.0, (float(item["start_sample"]) + sample_offset) / sample_rate)
            end = max(start, (float(item["end_sample"]) + sample_offset) / sample_rate)
        elif "start" in item and "end" in item:
            offset_s = sample_offset / sample_rate
            start = max(0.0, float(item["start"]) + offset_s)
            end = max(start, float(item["end"]) + offset_s)
        else:
            continue

        conf = item.get("confidence")
        try:
            prob = float(conf) if conf is not None and float(conf) > 0.0 else None
        except (TypeError, ValueError):
            prob = None
        parsed.append(Word(word=raw_word, start=start, end=end, probability=prob))

    if not parsed:
        return []

    segments: list[Segment] = []
    cur: list[Word] = []
    for w in parsed:
        if cur:
            prev = cur[-1]
            gap = w.start - prev.end
            ends_sentence = prev.word.rstrip()[-1] in SENTENCE_END_MARKS
            if gap > pause_split_s or ends_sentence:
                segments.append(
                    Segment(
                        start=cur[0].start,
                        end=cur[-1].end,
                        text=" ".join(x.word for x in cur),
                        words=cur,
                    )
                )
                cur = []
        cur.append(w)

    if cur:
        segments.append(
            Segment(
                start=cur[0].start,
                end=cur[-1].end,
                text=" ".join(x.word for x in cur),
                words=cur,
            )
        )

    return segments


def load_audiocpp_words(
    path: str,
    *,
    sample_rate: int = 16000,
    pause_split_s: float = 0.5,
    sample_offset: int = 0,
) -> list[Segment]:
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return parse_audiocpp_words(
        data,
        sample_rate=sample_rate,
        pause_split_s=pause_split_s,
        sample_offset=sample_offset,
    )


def _single_request_silent(output: str) -> bool:
    """True when a single-request run's status output shows an empty transcript and no words-out line."""
    lines = [line.rstrip("\r") for line in output.splitlines()]
    texts = [line[len("text_output=") :] for line in lines if line.startswith("text_output=")]
    if not texts or any(text.strip() for text in texts):
        return False
    return not any(line.startswith("words_out=") for line in lines)


def _batch_request_blocks(output: str) -> list[dict]:
    """Split batch status output into per-request blocks keyed by request_id/request_index."""
    blocks: list[dict] = []
    current: dict | None = None
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r")
        if line.startswith("request_index="):
            if current is not None:
                blocks.append(current)
            current = {"index": line[len("request_index=") :].strip(), "id": None, "text_outputs": [], "words_out": 0}
            continue
        if line.startswith("request_id="):
            if current is None or current["id"] is not None:
                if current is not None:
                    blocks.append(current)
                current = {"index": None, "id": None, "text_outputs": [], "words_out": 0}
            current["id"] = line[len("request_id=") :].strip()
            continue
        if current is None:
            continue
        if line.startswith("text_output="):
            current["text_outputs"].append(line[len("text_output=") :])
        elif line.startswith("words_out="):
            current["words_out"] += 1
    if current is not None:
        blocks.append(current)
    return blocks


def _env_int(name: str, default: int, *, lo: int, hi: int) -> int:
    """Read one integer environment setting once, validating it against the registry's range."""
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be a whole number between {lo} and {hi} (got {raw!r})") from None
    if not lo <= value <= hi:
        raise ValueError(f"{name} must be between {lo} and {hi} (got {value})")
    return value


class AudioCppModel:
    """Drop-in `WhisperModel`-compatible wrapper around `audiocpp_cli`."""

    def __init__(
        self,
        model_size_or_path: str = "",
        device: str = "cuda",
        compute_type: str = "default",
        download_root: str | None = None,
        **kwargs,
    ):
        self.device = device or "cuda"
        self.cli_bin = os.environ.get("AUDIOCPP_CLI_BIN", "audiocpp_cli").strip() or "audiocpp_cli"
        self.family = os.environ.get("AUDIOCPP_FAMILY", "cohere_asr2").strip() or "cohere_asr2"
        self.timeout = _env_int("AUDIOCPP_CLI_TIMEOUT", 7200, lo=1, hi=86400)
        self.sample_rate = _env_int("AUDIOCPP_SAMPLE_RATE", 16000, lo=1, hi=384000)
        self.chunk_batch = _env_int("AUDIOCPP_CHUNK_BATCH", 8, lo=1, hi=64)

        env_backend = os.environ.get("AUDIOCPP_BACKEND", "").strip()
        if env_backend:
            self.backend = env_backend
        elif self.device.lower() == "cpu":
            self.backend = "cpu"
        else:
            self.backend = "cuda"

        env_model = os.environ.get("AUDIOCPP_MODEL", "").strip()
        if env_model:
            self.model_path = env_model
        elif model_size_or_path and os.path.isfile(model_size_or_path):
            self.model_path = model_size_or_path
        elif download_root and model_size_or_path:
            self.model_path = os.path.join(download_root, model_size_or_path)
        else:
            self.model_path = model_size_or_path

    def build_command(
        self,
        audio: str,
        text_out: str,
        words_out: str,
        *,
        language: str = "en",
    ) -> list[str]:
        cmd = [
            self.cli_bin,
            "--task",
            "asr",
            "--family",
            self.family,
            "--model",
            self.model_path,
            "--backend",
            self.backend,
            "--audio",
            audio,
        ]
        if language:
            cmd.extend(["--request-option", f"language={language}"])
        cmd.extend(["--text-out", text_out, "--words-out", words_out])

        extra = os.environ.get("AUDIOCPP_EXTRA_ARGS", "").strip()
        if extra:
            cmd.extend(shlex.split(extra))
        return cmd

    def build_batch_command(
        self,
        audio_dir: str,
        words_out: str,
        *,
        language: str = "en",
        chunk_mode: str | None = None,
    ) -> list[str]:
        """Build an `audiocpp_cli --batch-audio-dir` command for multi-file offline batching."""
        cmd = [
            self.cli_bin,
            "--task",
            "asr",
            "--family",
            self.family,
            "--model",
            self.model_path,
            "--backend",
            self.backend,
            "--batch-audio-dir",
            audio_dir,
        ]
        if language:
            cmd.extend(["--request-option", f"language={language}"])
        if chunk_mode:
            cmd.extend(["--request-option", f"audio_chunk_mode={chunk_mode}"])
        cmd.extend(["--words-out", words_out])

        extra = os.environ.get("AUDIOCPP_EXTRA_ARGS", "").strip()
        if extra:
            cmd.extend(shlex.split(extra))
        return cmd

    def _validate_runtime(self) -> None:
        if not shutil.which(self.cli_bin) and not os.path.isfile(self.cli_bin):
            raise FileNotFoundError(
                f"audio.cpp CLI binary {self.cli_bin!r} not found on PATH (set AUDIOCPP_CLI_BIN to the full path of audiocpp_cli)"
            )
        if not self.model_path or not os.path.isfile(self.model_path):
            raise FileNotFoundError(f"audio.cpp GGUF model not found at {self.model_path!r} (set AUDIOCPP_MODEL)")

    def _run_cli(
        self,
        cmd: list[str],
        expected_files: list[str],
        *,
        request_ids: list[str] | None = None,
    ) -> set[str]:
        """Run the CLI and return missing words paths confirmed as silently empty requests."""
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=self.timeout,
            stdin=subprocess.DEVNULL,
        )
        missing = [p for p in expected_files if not os.path.isfile(p)]
        if proc.returncode != 0:
            stderr_tail = (proc.stderr or proc.stdout or "").strip()[-1000:]
            msg = f"audiocpp_cli failed (exit {proc.returncode}): {stderr_tail}"
            if _GPU_ERROR_RE.search(stderr_tail) or proc.returncode < 0:
                raise RuntimeError(msg)
            raise ValueError(msg)
        if not missing:
            return set()

        output = proc.stdout or ""
        if request_ids is None:
            silent = set(missing) if _single_request_silent(output) else set()
        else:
            silent = self._batch_silent_paths(output, missing, expected_files, request_ids)
        failed = [p for p in missing if p not in silent]
        if failed:
            stderr_tail = (proc.stderr or proc.stdout or "").strip()[-1000:]
            raise ValueError(
                f"audiocpp_cli failed (exit 0): missing {failed[0]} without an empty transcript for that request: {stderr_tail}"
            )
        return silent

    @staticmethod
    def _batch_silent_paths(
        output: str,
        missing: list[str],
        expected_files: list[str],
        request_ids: list[str],
    ) -> set[str]:
        blocks = _batch_request_blocks(output)
        silent: set[str] = set()
        for ordinal, path in enumerate(expected_files):
            if path not in missing or ordinal >= len(request_ids):
                continue
            request_id = request_ids[ordinal]
            candidates = [b for b in blocks if b["id"] == request_id]
            if not candidates:
                candidates = [b for b in blocks if b["id"] is None and b["index"] == str(ordinal)]
            if len(candidates) != 1:
                continue
            block = candidates[0]
            texts = block["text_outputs"]
            if texts and all(not text.strip() for text in texts) and block["words_out"] == 0:
                silent.add(path)
        return silent

    def _transcribe_chunked(
        self,
        sr: int,
        samples,
        chunks: list[tuple[int, int]],
        *,
        language: str = "en",
        chunk_batch: int = 8,
    ) -> tuple[list[Segment], TranscriptionInfo]:
        all_segments: list[Segment] = []
        silent_chunks = 0
        for group_start in range(0, len(chunks), chunk_batch):
            group = chunks[group_start : group_start + chunk_batch]
            with tempfile.TemporaryDirectory(prefix="audiocpp_chunks_") as td:
                audio_dir = os.path.join(td, "audio")
                os.makedirs(audio_dir, exist_ok=True)
                words_base = os.path.join(td, "words.json")
                expected_words: list[tuple[str, int]] = []
                request_ids: list[str] = []
                for idx, (s_idx, e_idx) in enumerate(group):
                    stem = f"{idx:04d}"
                    request_ids.append(stem)
                    wav_path = os.path.join(audio_dir, f"{stem}.wav")
                    _write_wav_pcm16_mono(wav_path, sr, samples[s_idx:e_idx])
                    expected_words.append((os.path.join(td, f"words_{stem}.json"), s_idx))

                cmd = self.build_batch_command(
                    audio_dir,
                    words_base,
                    language=language,
                    chunk_mode="none",
                )
                silent_paths = self._run_cli(cmd, [p for p, _ in expected_words], request_ids=request_ids)

                for words_path, offset in expected_words:
                    if words_path in silent_paths:
                        silent_chunks += 1
                        continue
                    chunk_segments = load_audiocpp_words(words_path, sample_rate=sr, sample_offset=offset)
                    if not chunk_segments:
                        silent_chunks += 1
                    all_segments.extend(chunk_segments)

        print(f"audiocpp: silent chunks={silent_chunks} of {len(chunks)}", flush=True)
        duration = all_segments[-1].end if all_segments else 0.0
        info = TranscriptionInfo(language=language or "en", language_probability=1.0, duration=duration)
        return all_segments, info

    def transcribe(
        self,
        audio: str,
        *,
        language: str = "en",
        **kwargs,
    ) -> tuple[list[Segment], TranscriptionInfo]:
        """Run `audiocpp_cli` on `audio` and return `(segments, info)` matching `faster_whisper`."""
        self._validate_runtime()

        chunk_batch = self.chunk_batch
        if chunk_batch > 1:
            wav_data = _read_wav_pcm16_mono(audio)
            if wav_data is not None:
                sr, samples = wav_data
                chunks = plan_quiet_energy_chunks(samples, sample_rate=sr)
                if len(chunks) > 1:
                    return self._transcribe_chunked(sr, samples, chunks, language=language, chunk_batch=chunk_batch)

        with tempfile.TemporaryDirectory(prefix="audiocpp_") as td:
            text_out = os.path.join(td, "out.txt")
            words_out = os.path.join(td, "out.words.json")
            cmd = self.build_command(audio, text_out, words_out, language=language)
            silent_paths = self._run_cli(cmd, [words_out])
            if words_out in silent_paths:
                segments = []
            else:
                segments = load_audiocpp_words(words_out, sample_rate=self.sample_rate)

        print(f"audiocpp: silent chunks={1 if not segments else 0} of 1", flush=True)
        duration = segments[-1].end if segments else 0.0
        info = TranscriptionInfo(language=language or "en", language_probability=1.0, duration=duration)
        return segments, info

    def transcribe_batch(
        self,
        audio_paths: list[str],
        *,
        language: str = "en",
        **kwargs,
    ) -> list[tuple[list[Segment], TranscriptionInfo]]:
        """Run `audiocpp_cli --batch-audio-dir` over `audio_paths` in one session."""
        if not audio_paths:
            return []
        if len(audio_paths) == 1:
            return [self.transcribe(audio_paths[0], language=language, **kwargs)]

        self._validate_runtime()

        with tempfile.TemporaryDirectory(prefix="audiocpp_batch_") as td:
            audio_dir = os.path.join(td, "audio")
            os.makedirs(audio_dir, exist_ok=True)
            words_base = os.path.join(td, "words.json")
            expected_words: list[str] = []
            request_ids: list[str] = []

            for idx, src in enumerate(audio_paths):
                stem = f"{idx:04d}"
                request_ids.append(stem)
                dst = os.path.join(audio_dir, f"{stem}.wav")
                os.symlink(os.path.abspath(src), dst)
                expected_words.append(os.path.join(td, f"words_{stem}.json"))

            cmd = self.build_batch_command(audio_dir, words_base, language=language)
            silent_paths = self._run_cli(cmd, expected_words, request_ids=request_ids)

            out: list[tuple[list[Segment], TranscriptionInfo]] = []
            silent_requests = 0
            for words_path in expected_words:
                if words_path in silent_paths:
                    segments = []
                else:
                    segments = load_audiocpp_words(words_path, sample_rate=self.sample_rate)
                if not segments:
                    silent_requests += 1
                duration = segments[-1].end if segments else 0.0
                info = TranscriptionInfo(language=language or "en", language_probability=1.0, duration=duration)
                out.append((segments, info))
            print(f"audiocpp: silent chunks={silent_requests} of {len(audio_paths)}", flush=True)
            return out


def to_asr_result(segments: list[Segment]):
    """Adapt these audio.cpp segments to the shared ASRResult (missing confidence is None)."""
    import asr_result

    return asr_result.from_audiocpp(segments)


WhisperModel = AudioCppModel
