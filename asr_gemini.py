#!/usr/bin/env python3
"""Google Gemini (gemini-transcribe-1) as an opt-in hosted speech provider.

The provider plugs into :mod:`asr_provider`: the key is read from the environment variable
named by ``ASR_API_KEY_ENV`` (default ``GEMINI_API_KEY``), every request is priced and
reserved through the monthly spending ledger, and failures surface as one typed
:class:`asr_provider.ASRProviderError` so the failure setting can leave the episode for a
later sweep or use local faster-whisper.

Request shape and limits (docs read 2026-12-23):
  * https://ai.google.dev/gemini-api/docs/generate-content/transcribe -- batch
    ``POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent``
    with ``x-goog-api-key``; ``generationConfig.audioTranscriptionConfig`` takes
    ``languageCodes``, ``wordTimestamp``, ``diarization``, ``customVocabulary`` and ``mode``;
    response ``candidates[0].content.parts[].audioTranscription`` carries ``speakerLabel``,
    ``text`` and timed ``words`` (``startOffset``/``endOffset`` strings such as ``0.100s``).
  * https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1 -- up to 15
    minutes with speaker diarization (including with word-level timestamps); word timestamps
    are force-aligned; ``VERBATIM`` is the default mode. No custom vocabulary is sent here
    because a word list disables word timestamps.
  * https://ai.google.dev/gemini-api/docs/audio -- inline request limit 20 MB; FLAC is
    preferred, with MP3 96 kbps and 64 kbps fallbacks for the inline cap.
  * https://ai.google.dev/gemini-api/docs/pricing -- paid tier $1.25 per 1M input audio
    tokens ($0.0019/min) and $7.50 per 1M output text tokens ($0.0013/min). The estimate
    assumes 25 audio tokens/second (1,500/min) and 175 output text tokens/min, giving about
    $0.0031875/min and $0.07 for a 22-minute episode. The free tier is not used as the
    estimate because Google may use unpaid data to improve its products
    (https://ai.google.dev/gemini-api/docs/logs-policy).
  * Chunks follow the second bake-off run's 420-600 s silence-cut window
    (``docs/asr-bakeoff/README.md``): each chunk is at most 10 minutes and cut at the
    quietest 0.5 s gap between 7 and 10 minutes, well below the 15-minute timing limit.
    Each request caps ``maxOutputTokens`` to twice Google's 175 output tokens/min for
    that chunk's length (bounded to 512..8192) so a bad reply cannot overshoot the
    monthly spending limit far.
"""

from __future__ import annotations

import array
import base64
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import urllib.error
import urllib.request
import wave
from dataclasses import dataclass, field

import asr_provider
import asr_result

PROVIDER_NAME = "gemini"
MODEL = "gemini-transcribe-1"
API_BASE = "https://generativelanguage.googleapis.com/v1beta"
API_KEY_ENV_DEFAULT = "GEMINI_API_KEY"
LANGUAGE = "en-US"
MODE = "VERBATIM"
# A bad reply cannot run past the cap below; per-chunk caps scale with chunk length.
MAX_OUTPUT_TOKENS = 8192
MIN_OUTPUT_TOKENS = 512
CHUNK_OUTPUT_TOKEN_SAFETY_FACTOR = 2.0
CHUNK_OUTPUT_TOKEN_MARGIN = 256
INLINE_MAX_BYTES = 20_000_000
TIMEOUT_S = 600.0
FFMPEG_TIMEOUT = 1800

# The short chunks that worked in the second Gemini bake-off run (420-600 s, silence-cut).
CHUNK_MIN_S = 420.0
CHUNK_MAX_S = 600.0
CHUNK_GAP_S = 0.5
# gemini-transcribe-1 accepts up to 15 min with diarization; fold a last chunk of at most
# FOLD_TAIL_S into the previous one while the merged request stays within the limit.
CHUNK_MODEL_LIMIT_S = 900.0
# Only a truly short final piece (at most 30 s) may return an empty transcript when it
# cannot be folded. This is the empty-reply accept limit, not the fold limit.
SHORT_TAIL_S = 30.0
# A last chunk up to this long folds into the previous chunk whenever the merged request
# stays within CHUNK_MODEL_LIMIT_S, so it is never sent alone. Kept separate from
# SHORT_TAIL_S: the empty-reply accept limit stays at 30 s.
FOLD_TAIL_S = 300.0
# Report a gap this long after the final timed word only if the audio is not quiet.
# Loudness alone cannot distinguish missed dialogue from an ending song or a preview.
TAIL_GAP_S = 10.0

# Gemini API paid-tier list prices read 2026-12-23:
# input audio $1.25/1M tokens ($0.0019/min), output text $7.50/1M tokens ($0.0013/min).
INPUT_USD_PER_MILLION_TOKENS = 1.25
OUTPUT_USD_PER_MILLION_TOKENS = 7.50
AUDIO_INPUT_TOKENS_PER_SECOND = 25.0
OUTPUT_TOKENS_PER_MINUTE = 175.0
PRICE_PER_MINUTE_USD = (
    AUDIO_INPUT_TOKENS_PER_SECOND * 60.0 * INPUT_USD_PER_MILLION_TOKENS / 1_000_000.0
    + OUTPUT_TOKENS_PER_MINUTE * OUTPUT_USD_PER_MILLION_TOKENS / 1_000_000.0
)
ESTIMATED_COST_22_MIN_USD = PRICE_PER_MINUTE_USD * 22.0

CODECS = (("flac", None, "audio/flac"), ("mp3", 96, "audio/mp3"), ("mp3", 64, "audio/mp3"))
LOOP_MIN_REPEAT = 6
TAG_LOG_LIMIT = 24


@dataclass
class _ParsedChunk:
    """One chunk response's timed segments plus any untimed text (for the empty check)."""

    segments: list[asr_result.ASRSegment]
    text: str
    untimed: bool = False
    ignored_tags: list[str] = field(default_factory=list)


def _wav_duration_seconds(path: str) -> float | None:
    try:
        with wave.open(path, "rb") as wav:
            rate = wav.getframerate()
            frames = wav.getnframes()
    except (OSError, EOFError, wave.Error):
        return None
    return frames / rate if rate > 0 else None


def _wav_has_signal(path: str, start_s: float = 0.0, end_s: float | None = None) -> bool:
    """True when the PCM audio in [start_s, end_s) carries a signal above a quiet noise floor.

    ``end_s=None`` reads to the end. An unreadable chunk is treated as non-quiet so an empty
    reply is refused rather than silently accepted."""
    try:
        with wave.open(path, "rb") as wav:
            rate = wav.getframerate() or 1
            total = wav.getnframes()
            width = wav.getsampwidth()
            channels = wav.getnchannels() or 1
            first = max(0, min(total, int(round(start_s * rate))))
            last = total if end_s is None else max(first, min(total, int(round(end_s * rate))))
            if last <= first:
                return False
            wav.setpos(first)
            remaining = last - first
            while remaining > 0:
                raw = wav.readframes(min(16000, remaining))
                if not raw:
                    return False
                remaining -= len(raw) // (width * channels)
                if width == 2:
                    samples = array.array("h")
                    samples.frombytes(raw[: len(raw) // 2 * 2])
                    if sys.byteorder == "big":
                        samples.byteswap()
                    if any(abs(sample) > 32 for sample in samples):
                        return True
                elif any(byte not in (0, 128) for byte in raw):
                    return True
            return False
    except (OSError, EOFError, wave.Error):
        return True


def _last_word_end(segments) -> float | None:
    """The absolute end time of the final timed word, or None when there is none."""
    for segment in reversed(segments):
        for word in reversed(segment.words):
            if isinstance(word.end, (int, float)) and not isinstance(word.end, bool):
                return float(word.end)
    return None


def _log_tail_gap(chunk_path: str, offset: float, parsed: _ParsedChunk) -> None:
    """Read the WAV in chunk time and report the gap in episode time."""
    last_word_end = _last_word_end(parsed.segments)
    chunk_seconds = _wav_duration_seconds(chunk_path)
    if last_word_end is None or chunk_seconds is None:
        return
    relative_end = last_word_end - offset
    gap = chunk_seconds - relative_end
    # Subtracting the chunk offset can put an exact 10s gap just below the threshold.
    if gap < TAIL_GAP_S and not math.isclose(gap, TAIL_GAP_S, rel_tol=0.0, abs_tol=1e-9):
        return
    if not _wav_has_signal(chunk_path, relative_end):
        return
    print(
        f"Gemini's last timed word ends at {last_word_end:.1f}s. Episode audio runs to "
        f"{offset + chunk_seconds:.1f}s. Check the final {gap:.1f}s for dialogue, music or a preview.",
        flush=True,
    )


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: N802 - stdlib signature
        return None


def urllib_transport(url: str, headers: dict, body: bytes, timeout: float):
    """POST JSON with redirects refused; returns ``(status, headers, raw_bytes)``.

    HTTP error statuses come back as data so the caller can report a safe message; network
    failures raise OSError and are wrapped by :meth:`asr_provider.ASRProvider.run`."""
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout) as response:
            return response.status, dict(response.headers.items()), response.read()
    except urllib.error.HTTPError as exc:
        try:
            data = exc.read()
        except OSError:
            data = b""
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, data


def encode_gemini_audio(wav_path: str, codec: str, bitrate: int | None = None) -> bytes:
    """Encode one chunk as 16 kHz mono FLAC, or MP3 at ``bitrate`` kbps, through ffmpeg."""
    suffix = ".flac" if codec == "flac" else ".mp3"
    fd, out_path = tempfile.mkstemp(prefix="gemini-chunk-", suffix=suffix)
    os.close(fd)
    command = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", wav_path, "-ac", "1", "-ar", "16000"]
    if codec == "flac":
        command += ["-c:a", "flac"]
    else:
        bitrate = 64 if bitrate is None else int(bitrate)
        command += ["-c:a", "libmp3lame", "-b:a", f"{bitrate}k"]
    command.append(out_path)
    try:
        result = subprocess.run(command, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
        if result.returncode != 0:
            error = result.stderr.decode("utf-8", "replace")[:200]
            raise asr_provider.ASRProviderError(f"Gemini {codec} audio encode failed: {error}")
        with open(out_path, "rb") as encoded:
            return encoded.read()
    except (OSError, subprocess.SubprocessError) as exc:
        # Nothing has been sent yet: report it as a local encode failure, which bills nothing.
        raise asr_provider.ASRProviderError(f"Gemini {codec} audio encode failed ({type(exc).__name__})") from None
    finally:
        try:
            os.remove(out_path)
        except OSError:
            pass


def max_output_tokens_for_seconds(seconds: float | None) -> int:
    """Output-token cap for a chunk of ``seconds``: 2x Google's 175/min plus a margin, bounded.

    Unknown or unusable durations get the hard ceiling; every cap is at most MAX_OUTPUT_TOKENS."""
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool):
        return MAX_OUTPUT_TOKENS
    seconds = float(seconds)
    if not math.isfinite(seconds) or seconds <= 0:
        return MAX_OUTPUT_TOKENS
    needed = seconds / 60.0 * OUTPUT_TOKENS_PER_MINUTE * CHUNK_OUTPUT_TOKEN_SAFETY_FACTOR + CHUNK_OUTPUT_TOKEN_MARGIN
    return max(MIN_OUTPUT_TOKENS, min(MAX_OUTPUT_TOKENS, math.ceil(needed)))


def _request_body(audio: bytes, mime_type: str, max_output_tokens: int) -> bytes:
    document = {
        "contents": [{"parts": [{"inlineData": {"mimeType": mime_type, "data": base64.b64encode(audio).decode("ascii")}}]}],
        "generationConfig": {
            "maxOutputTokens": max_output_tokens,
            "audioTranscriptionConfig": {
                "mode": MODE,
                "languageCodes": [LANGUAGE],
                "wordTimestamp": True,
                "diarization": True,
            },
        },
    }
    return json.dumps(document).encode("utf-8")


def gemini_chunk_body(wav_path: str, encode=None, max_output_tokens: int | None = None) -> tuple[bytes, str]:
    """Encode one chunk, preferring FLAC then MP3 96/64 kbps until the request fits 20 MB."""
    encoder = encode or encode_gemini_audio
    if max_output_tokens is None:
        max_output_tokens = max_output_tokens_for_seconds(_wav_duration_seconds(wav_path))
    last_size = 0
    for codec, bitrate, mime in CODECS:
        audio = encoder(wav_path, codec, bitrate)
        body = _request_body(audio, mime, max_output_tokens)
        if len(body) <= INLINE_MAX_BYTES:
            label = "flac" if codec == "flac" else f"mp3-{bitrate}k"
            return body, label
        last_size = len(body)
    raise asr_provider.ASRProviderError(
        f"Gemini chunk request ({last_size} bytes) exceeds the {INLINE_MAX_BYTES} byte inline cap"
    )


def find_repetition(text: str) -> tuple[str, int] | None:
    """The longest run of the same trimmed non-empty line repeated ``LOOP_MIN_REPEAT`` times.

    Blank lines are skipped. Returns ``(line, count)`` with the longest run first, or None."""
    best: tuple[str, int] | None = None
    current_line: str | None = None
    current_count = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == current_line:
            current_count += 1
            continue
        if current_line is not None and current_count >= LOOP_MIN_REPEAT:
            if best is None or current_count > best[1]:
                best = (current_line, current_count)
        current_line, current_count = line, 1
    if current_line is not None and current_count >= LOOP_MIN_REPEAT:
        if best is None or current_count > best[1]:
            best = (current_line, current_count)
    return best


def _duration_value(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
    elif isinstance(value, str):
        text = value.strip()
        if text.endswith("s"):
            text = text[:-1]
        try:
            number = float(text)
        except ValueError:
            return None
    else:
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _usage_cost_usd(document: dict) -> float | None:
    usage = document.get("usageMetadata") if isinstance(document, dict) else None
    if not isinstance(usage, dict):
        return None
    prompt = usage.get("promptTokenCount")
    output = usage.get("candidatesTokenCount")
    for value in (prompt, output):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value < 0:
            return None
    return prompt * INPUT_USD_PER_MILLION_TOKENS / 1_000_000.0 + output * OUTPUT_USD_PER_MILLION_TOKENS / 1_000_000.0


def _finish_reason(document: dict) -> str | None:
    candidates = document.get("candidates") or []
    if not isinstance(candidates, list) or not candidates:
        raise asr_provider.ASRProviderError("Gemini response has no candidates")
    for candidate in candidates:
        finish = candidate.get("finishReason") if isinstance(candidate, dict) else None
        if finish != "STOP":
            return finish if isinstance(finish, str) and finish else "missing"
    return None


def _output_tokens(document: dict) -> int | float | None:
    usage = document.get("usageMetadata")
    if not isinstance(usage, dict):
        return None
    tokens = usage.get("candidatesTokenCount", usage.get("totalTokenCount"))
    if isinstance(tokens, (int, float)) and not isinstance(tokens, bool):
        return tokens
    return None


def _loop_message(document: dict, loop: tuple[str, int], reason: str) -> str:
    line, count = loop
    short = line if len(line) <= 80 else line[:77] + "..."
    tokens = _output_tokens(document)
    token_text = f"{tokens}" if tokens is not None else "unknown"
    return f"repetition loop: {short} repeated {count} times (finishReason {reason}, {token_text} output tokens)"


def _parse_part(part: dict, offset: float) -> tuple[list[asr_result.ASRWord], str, bool]:
    tx = part.get("audioTranscription") or part.get("audio_transcription") or {}
    if not isinstance(tx, dict):
        tx = {}
    raw_words_value = tx.get("words")
    raw_words = raw_words_value if isinstance(raw_words_value, list) else []
    words: list[asr_result.ASRWord] = []
    untimed = False
    for raw in raw_words:
        if not isinstance(raw, dict):
            continue
        word = str(raw.get("word", "")).strip()
        if not word:
            continue
        start = _duration_value(raw.get("startOffset", raw.get("start_offset")))
        end = _duration_value(raw.get("endOffset", raw.get("end_offset")))
        if start is None or end is None or end < start:
            untimed = True
            continue
        words.append(asr_result.ASRWord(word=word, start=start + offset, end=end + offset, prob=None))
    part_text = str(part.get("text") or tx.get("text") or "").strip()
    if not part_text:
        part_text = " ".join(str(w.get("word", "")).strip() for w in raw_words if isinstance(w, dict)).strip()
    return words, part_text, untimed


_TAG_BODY = r"[^\[\](){}<>\r\n]{1,24}"
_BRACKET_TAG_RE = re.compile(rf"\[{_TAG_BODY}\]|\({_TAG_BODY}\)|\{{{_TAG_BODY}\}}|<{_TAG_BODY}>")
# Explicit non-speech tags transcribers emit. Anything else in brackets is speech and must match words[].
NON_SPEECH_TAGS = frozenset(
    {
        "applause",
        "applause and laughter",
        "background music",
        "background noise",
        "beep",
        "birds chirping",
        "breathing",
        "cheering",
        "cheers",
        "clapping",
        "clears throat",
        "chuckle",
        "chuckles",
        "cough",
        "coughs",
        "crosstalk",
        "crying",
        "door closes",
        "door opens",
        "door slam",
        "door slams",
        "dramatic music",
        "explosion",
        "footsteps",
        "foreign language",
        "gasp",
        "gasps",
        "groan",
        "groans",
        "grunts",
        "gunshot",
        "humming",
        "inaudible",
        "indistinct chatter",
        "laughing",
        "laughter",
        "laughter and applause",
        "laughs",
        "laughs nervously",
        "music",
        "music continues",
        "music ends",
        "music playing",
        "musica",
        "música",
        "noise",
        "panting",
        "phone ringing",
        "screams",
        "screaming",
        "sigh",
        "sighs",
        "sighs heavily",
        "silence",
        "snickers",
        "sniffles",
        "sobbing",
        "soft music",
        "speaking japanese",
        "static",
        "thunder",
        "unintelligible",
        "upbeat music",
        "whispering",
    }
)


def _tag_body(tag: str) -> str:
    body = tag[1:-1] if len(tag) >= 2 and tag[0] in "[({<" and tag[-1] in "])}>" else tag
    return unicodedata.normalize("NFC", body).strip()


def _is_non_speech_tag(tag: str) -> bool:
    body = _tag_body(tag)
    if body and all(char in "♪♫ " for char in body):
        return True
    key = re.sub(r"\s+", " ", body.strip("♪♫ ").strip().casefold())
    return bool(key) and key in NON_SPEECH_TAGS


def _ignored_tags(text: str) -> list[str]:
    """Listed non-speech tags that the word check strips from ``text``."""
    normalised = unicodedata.normalize("NFC", text)
    return [match.group(0) for match in _BRACKET_TAG_RE.finditer(normalised) if _is_non_speech_tag(match.group(0))]


def _unlisted_tag(text: str) -> str | None:
    """The first bracketed span that is not a listed non-speech tag."""
    normalised = unicodedata.normalize("NFC", text)
    for match in _BRACKET_TAG_RE.finditer(normalised):
        if not _is_non_speech_tag(match.group(0)):
            return match.group(0)
    return None


def _short_tag(tag: str, limit: int = TAG_LOG_LIMIT) -> str:
    """Keep logged tag text short without dropping the opening bracket marker."""
    if len(tag) <= limit:
        return tag
    return tag[: limit - 3] + "..."


def _usage_numbers(value, prefix: str = "") -> list[str]:
    """Every numeric usageMetadata field, including nested token details, as name=value."""
    numbers: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            name = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(item, (dict, list)):
                numbers.extend(_usage_numbers(item, name))
            elif isinstance(item, (int, float)) and not isinstance(item, bool):
                numbers.append(f"{name}={item}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            name = f"{prefix}[{index}]"
            if isinstance(item, (dict, list)):
                numbers.extend(_usage_numbers(item, name))
            elif isinstance(item, (int, float)) and not isinstance(item, bool):
                numbers.append(f"{name}={item}")
    return numbers


def _word_fingerprint(text: str) -> str:
    """NFC-normalised, case- and punctuation-insensitive letters, ignoring only listed non-speech tags."""
    text = unicodedata.normalize("NFC", text)
    text = _BRACKET_TAG_RE.sub(
        lambda match: " " if _is_non_speech_tag(match.group(0)) else match.group(0),
        text,
    )
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _response_parts(document: dict) -> list:
    parts: list = []
    for candidate in document.get("candidates") or []:
        if not isinstance(candidate, dict):
            continue
        content = candidate.get("content") or {}
        if isinstance(content, dict):
            raw_parts = content.get("parts")
            if isinstance(raw_parts, list):
                parts.extend(raw_parts)
    return parts


def _parse_response(document: dict, offset: float, log_chunk=None, redact=None) -> _ParsedChunk:
    segments: list[asr_result.ASRSegment] = []
    texts: list[str] = []
    ignored_tags: list[str] = []
    timed_words = 0
    untimed = False

    def emit_chunk_log() -> None:
        if log_chunk is not None:
            log_chunk(offset, timed_words, ignored_tags, document)

    try:
        unfinished = _finish_reason(document)
    except asr_provider.ASRProviderError:
        emit_chunk_log()
        raise
    parts = _response_parts(document)
    for part in parts:
        if not isinstance(part, dict):
            continue
        words, part_text, part_untimed = _parse_part(part, offset)
        ignored_tags.extend(_ignored_tags(part_text))
        if words and not part_untimed and part_text:
            if _word_fingerprint(part_text) != _word_fingerprint(" ".join(word.word for word in words)):
                timed_words += len(words)
                emit_chunk_log()
                message = "Gemini reply text has words missing from the timed words"
                tag = _unlisted_tag(part_text)
                if tag is not None:
                    safe_tag = redact(tag) if redact is not None else tag
                    message += f" (offending tag {_short_tag(safe_tag)})"
                message += "; refusing a partial transcript"
                raise asr_provider.ASRProviderError(message)
        if part_text:
            texts.append(part_text)
        if words:
            segment_text = part_text or " ".join(word.word for word in words)
            segments.append(
                asr_result.ASRSegment(
                    start=min(word.start for word in words),
                    end=max(word.end for word in words),
                    text=segment_text,
                    words=words,
                )
            )
            timed_words += len(words)
        elif part_text:
            part_untimed = True
        if part_untimed:
            untimed = True
    loop_text = "\n".join(texts)
    if unfinished is not None:
        emit_chunk_log()
        loop = find_repetition(loop_text)
        if loop is not None:
            raise asr_provider.ASRProviderError(_loop_message(document, loop, unfinished))
        raise asr_provider.ASRProviderError(f"Gemini finishReason {unfinished}: chunk is incomplete")
    parsed = _ParsedChunk(segments=segments, text=" ".join(texts).strip(), untimed=untimed, ignored_tags=ignored_tags)
    emit_chunk_log()
    return parsed


def _safe_error_message(raw: bytes, key: str) -> str:
    message = ""
    try:
        document = json.loads(raw.decode("utf-8", "replace"))
        error = document.get("error") if isinstance(document, dict) else None
        if isinstance(error, dict):
            message = str(error.get("message") or "")
        elif error:
            message = str(error)
    except (ValueError, UnicodeError):
        pass
    if not message:
        message = raw.decode("utf-8", "replace") if raw else "empty response"
    if key:
        message = message.replace(key, "[redacted]")
    return message[:300]


def _quietest_cut_frame(
    src, *, search_start: int, search_end: int, rate: int, channels: int, sampwidth: int, gap_s: float
) -> int:
    """The centre of the quietest ``gap_s`` window in [search_start, search_end), as a frame index."""
    if search_end <= search_start or sampwidth != 2:
        return search_end
    src.setpos(search_start)
    raw = src.readframes(search_end - search_start)
    values = array.array("h")
    values.frombytes(raw)
    if sys.byteorder == "big":
        values.byteswap()
    if channels > 1:
        values = array.array("h", values[0::channels])
    gap_frames = max(1, int(round(gap_s * rate)))
    step_frames = max(1, int(round(0.05 * rate)))
    if len(values) <= gap_frames or len(values) < step_frames:
        return search_end
    n_blocks = len(values) // step_frames
    energies = [sum(x * x for x in values[i * step_frames : (i + 1) * step_frames]) for i in range(n_blocks)]
    gap_blocks = max(1, int(round(gap_frames / step_frames)))
    if len(energies) < gap_blocks:
        return search_end
    window = sum(energies[:gap_blocks])
    best, best_i = window, 0
    for i in range(1, len(energies) - gap_blocks + 1):
        window += energies[i + gap_blocks - 1] - energies[i - 1]
        if window < best:
            best, best_i = window, i
    cut = search_start + best_i * step_frames + gap_frames // 2
    return max(search_start, min(search_end, cut))


def _silence_chunk_wav(wav_path: str, chunk_s: float, out_dir: str, min_s: float, gap_s: float) -> list[tuple[float, str]]:
    """Split a wav at the quietest gap in each [min_s, chunk_s] window (chunk_s is the maximum)."""
    chunks: list[tuple[float, str]] = []
    with wave.open(wav_path, "rb") as src:
        rate, channels, sampwidth, nframes = (
            src.getframerate(),
            src.getnchannels(),
            src.getsampwidth(),
            src.getnframes(),
        )
        max_frames = max(1, int(round(chunk_s * rate)))
        min_frames = max(0, int(round(min_s * rate)))
        if min_frames >= max_frames:
            min_frames = int(max_frames * 0.8)
        start, index = 0, 0
        while start < nframes:
            is_tail = nframes - start <= max_frames
            if is_tail:
                end = nframes
            else:
                end = _quietest_cut_frame(
                    src,
                    search_start=start + min_frames,
                    search_end=start + max_frames,
                    rate=rate,
                    channels=channels,
                    sampwidth=sampwidth,
                    gap_s=gap_s,
                )
                if end <= start:
                    end = min(nframes, start + max_frames)
            tail_seconds = (end - start) / rate
            if is_tail and index > 0 and tail_seconds <= FOLD_TAIL_S:
                prev_start_frame = int(round(chunks[-1][0] * rate))
                combined_seconds = (end - prev_start_frame) / rate
                if combined_seconds <= CHUNK_MODEL_LIMIT_S:
                    src.setpos(prev_start_frame)
                    frames = src.readframes(end - prev_start_frame)
                    with wave.open(chunks[-1][1], "wb") as dst:
                        dst.setnchannels(channels)
                        dst.setsampwidth(sampwidth)
                        dst.setframerate(rate)
                        dst.writeframes(frames)
                    print(
                        f"Gemini tail at {start / rate:.1f}s ({tail_seconds:.1f}s) folded into the previous chunk "
                        f"({combined_seconds:.1f}s)",
                        flush=True,
                    )
                    start = end
                    break
            src.setpos(start)
            frames = src.readframes(end - start)
            out_path = os.path.join(out_dir, f"chunk_{index:03d}.wav")
            with wave.open(out_path, "wb") as dst:
                dst.setnchannels(channels)
                dst.setsampwidth(sampwidth)
                dst.setframerate(rate)
                dst.writeframes(frames)
            chunks.append((start / rate, out_path))
            start, index = end, index + 1
    return chunks


def chunk_wav(wav_path: str, out_dir: str) -> list[tuple[float, str]]:
    """Split one extracted wav into the provider's short silence-cut chunks."""
    return _silence_chunk_wav(wav_path, CHUNK_MAX_S, out_dir, CHUNK_MIN_S, CHUNK_GAP_S)


class GeminiProvider(asr_provider.ASRProvider):
    """Google Gemini ``gemini-transcribe-1`` through the hosted ASR seam."""

    name = PROVIDER_NAME
    model = MODEL

    def __init__(self, *, transport=None, encode=None, timeout_s: float = TIMEOUT_S):
        self._transport = transport or urllib_transport
        self._encode = encode or encode_gemini_audio
        self.timeout_s = float(timeout_s)

    def api_key_env_name(self) -> str:
        """The env var NAME holding the key: ASR_API_KEY_ENV when set, else GEMINI_API_KEY."""
        configured = os.environ.get("ASR_API_KEY_ENV", "").strip()
        return configured or API_KEY_ENV_DEFAULT

    def pre_request(self, request: asr_provider.ASRRequest) -> None:
        name = self.api_key_env_name()
        if not self.api_key():
            raise asr_provider.ASRProviderError(
                f"ASR provider {self.label()!r} needs an API key: set the environment variable {name} "
                "(or set ASR_API_KEY_ENV to the name of the variable that holds it)"
            )
        if not os.path.isfile(request.audio_path):
            raise asr_provider.ASRProviderError(f"ASR provider {self.label()!r} audio file not found")

    def estimate_cost(self, request: asr_provider.ASRRequest) -> float | None:
        duration = request.duration_seconds
        if duration is None:
            duration = _wav_duration_seconds(request.audio_path)
        if not isinstance(duration, (int, float)) or isinstance(duration, bool):
            return None
        duration = float(duration)
        if not math.isfinite(duration) or duration <= 0:
            return None
        cost = duration / 60.0 * PRICE_PER_MINUTE_USD
        return cost if math.isfinite(cost) and cost > 0 else None

    def _post_chunk(self, chunk_path: str, key: str) -> tuple[dict, float | None]:
        body, _codec = gemini_chunk_body(chunk_path, self._encode)
        headers = {
            "x-goog-api-key": key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        url = f"{API_BASE}/models/{MODEL}:generateContent"
        status, _headers, raw = self._transport(url, headers, body, self.timeout_s)
        if status != 200:
            message = _safe_error_message(raw, key)
            raise asr_provider.ASRProviderError(f"Gemini API request failed (HTTP {status}): {self._redact(message)}")
        try:
            document = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeError):
            raise asr_provider.ASRProviderError("Gemini API response was not valid JSON") from None
        if not isinstance(document, dict):
            raise asr_provider.ASRProviderError("Gemini API response was not a JSON object")
        if document.get("error"):
            message = _safe_error_message(raw, key)
            raise asr_provider.ASRProviderError(f"Gemini API error: {self._redact(message)}")
        return document, _usage_cost_usd(document)

    def _log_chunk(self, offset: float, timed_words: int, ignored_tags: list[str], document: dict) -> None:
        # Logging is diagnostic only: no failure here may raise or change a billed chunk's outcome.
        try:
            usage = ", ".join(_usage_numbers(document.get("usageMetadata"))) or "none"
            tags = ", ".join(_short_tag(self._redact(tag)) for tag in ignored_tags) or "none"
            message = f"Gemini chunk at {offset:.1f}s: timed words={timed_words}; usageMetadata: {usage}; ignored tags: {tags}"
            message = self._redact(message)
            try:
                print(message, flush=True)
            except (UnicodeError, ValueError):
                try:
                    print(message.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
                except (OSError, UnicodeError, ValueError):
                    pass
            except OSError:
                pass
        except Exception:
            pass

    def _parse_and_log(self, document: dict, offset: float) -> _ParsedChunk:
        logged = [False]

        def log_chunk(chunk_offset: float, timed_words: int, ignored_tags: list[str], doc: dict) -> None:
            logged[0] = True
            self._log_chunk(chunk_offset, timed_words, ignored_tags, doc)

        try:
            return _parse_response(document, offset, log_chunk=log_chunk, redact=self._redact)
        except asr_provider.ASRProviderError:
            if not logged[0]:
                self._log_chunk(offset, 0, [], document)
            raise

    def transcribe(self, request: asr_provider.ASRRequest) -> asr_result.ASRResult:
        key = self.api_key()
        if not key:
            raise asr_provider.ASRProviderError(f"ASR provider {self.label()!r} has no API key")
        segments: list[asr_result.ASRSegment] = []
        total_cost = 0.0
        billed_cost = 0.0
        earlier_chunk_billed = False
        cost_known = True
        with tempfile.TemporaryDirectory(prefix="gemini-chunks-") as work_dir:
            chunks = chunk_wav(request.audio_path, work_dir)
            try:
                for chunk_index, (offset, chunk_path) in enumerate(chunks):
                    document, cost = self._post_chunk(chunk_path, key)
                    if cost is not None:
                        billed_cost += cost
                    parsed = self._parse_and_log(document, offset)
                    if not parsed.segments and not parsed.text:
                        chunk_seconds = _wav_duration_seconds(chunk_path)
                        is_short_tail = (
                            len(chunks) > 1
                            and chunk_index == len(chunks) - 1
                            and chunk_seconds is not None
                            and chunk_seconds <= SHORT_TAIL_S
                        )
                        if is_short_tail:
                            print(
                                f"Gemini returned an empty transcript at {offset:.1f}s for the short trailing "
                                f"chunk ({chunk_seconds:.1f}s); accepting the gap",
                                flush=True,
                            )
                        elif _wav_has_signal(chunk_path):
                            raise asr_provider.ASRProviderError(
                                f"Gemini returned an empty transcript where the audio has speech (chunk at {offset:.1f}s)"
                            )
                    if parsed.untimed and parsed.segments:
                        raise asr_provider.ASRProviderError(
                            "Gemini returned untimed text alongside timed words; refusing a partial transcript"
                        )
                    if parsed.untimed and len(chunks) > 1:
                        raise asr_provider.ASRProviderError(
                            "Gemini returned an untimed chunk in a multi-chunk episode; refusing the whole episode "
                            "because word timestamps are required"
                        )
                    if parsed.untimed:
                        # Keep the text on the result so ProviderModel/check_word_timestamps
                        # refuses it as missing word timestamps instead of writing an empty episode.
                        segments.append(asr_result.ASRSegment(start=offset, end=offset, text=parsed.text))
                    else:
                        segments.extend(parsed.segments)
                    if chunk_index == len(chunks) - 1:
                        _log_tail_gap(chunk_path, offset, parsed)
                    if cost is None:
                        cost_known = False
                    else:
                        total_cost += cost
                    earlier_chunk_billed = True
            except asr_provider.ASRProviderError as exc:
                if billed_cost > 0:
                    exc.cost_usd = max(getattr(exc, "cost_usd", None) or 0.0, billed_cost)
                elif earlier_chunk_billed:
                    # An earlier chunk's HTTP 200 reply may have billed even when its
                    # usageMetadata was absent, so a later failure keeps the estimate.
                    raise asr_provider.ASRProviderError(
                        f"Gemini request failed after an earlier billed chunk: {self._redact(str(exc))}",
                        cost_usd=getattr(exc, "cost_usd", None),
                    ) from None
                raise
            except Exception as exc:
                if billed_cost > 0 or earlier_chunk_billed:
                    raise asr_provider.ASRProviderError(
                        f"Gemini request failed after an earlier billed chunk ({type(exc).__name__})",
                        cost_usd=billed_cost if billed_cost > 0 else None,
                    ) from None
                raise
        return asr_result.ASRResult(
            segments=segments,
            confidence_source="none",
            cost_usd=total_cost if cost_known and chunks else None,
        )
