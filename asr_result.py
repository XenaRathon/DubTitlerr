#!/usr/bin/env python3
"""Shared transcription-result shape and backend adapters.

Every ASR backend hands downstream stages an :class:`ASRResult` carrying an explicit
``confidence_source``:

* ``"whisper"`` — all three confidence signals are real: segment ``avg_logprob`` and
  ``no_speech_prob`` plus per-word ``prob``.
* ``"partial"`` — some confidence is present (for example audio.cpp per-word confidence
  with no segment fields, or a segment-only result with no word probabilities).
* ``"none"`` — the backend supplied no confidence at all.

Missing confidence is ``None``, never a neutral number such as 0.0 or 1.0: callers must
treat it as unknown instead of as full or zero confidence.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Literal

ConfidenceSource = Literal["whisper", "partial", "none"]
CONFIDENCE_SOURCES: tuple[str, ...] = ("whisper", "partial", "none")
CONFIDENCE_FIELDS: tuple[str, ...] = ("avg_logprob", "no_speech_prob", "prob")


@dataclass
class ASRWord:
    """One timed word. ``prob`` is a linear probability or ``None`` when unknown."""

    word: str
    start: float
    end: float
    prob: float | None = None


@dataclass
class ASRSegment:
    """One timed segment and its words; confidence fields are optional/unknown."""

    start: float
    end: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    words: list[ASRWord] = field(default_factory=list)
    compression_ratio: float | None = None


@dataclass
class ASRResult:
    """A transcription result with a required, explicit confidence provenance.

    ``cost_usd`` is the optional per-request cost reported by a hosted provider; local
    backends leave it ``None``.
    """

    segments: list[ASRSegment]
    confidence_source: ConfidenceSource
    cost_usd: float | None = None

    def __post_init__(self) -> None:
        if self.confidence_source not in CONFIDENCE_SOURCES:
            raise ValueError(f"confidence_source must be one of {', '.join(CONFIDENCE_SOURCES)}; got {self.confidence_source!r}")


def has_word_timestamps(result: ASRResult) -> bool:
    """True when the result carries at least one timed word with non-empty text."""
    return any(
        word.word.strip() and word.start is not None and word.end is not None
        for segment in result.segments
        for word in segment.words
    )


def _get(obj, name, default=None):
    if isinstance(obj, Mapping):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _word_prob(obj):
    if isinstance(obj, Mapping):
        if "probability" in obj:
            return obj.get("probability")
        return obj.get("prob")
    if hasattr(obj, "probability"):
        return obj.probability
    return getattr(obj, "prob", None)


def detect_confidence_source(segments: Iterable[ASRSegment]) -> ConfidenceSource:
    """Classify the confidence actually present in ``segments``.

    A field counts as present only when every applicable record carries a value (not
    ``None``). Any confidence value at all without all three fields complete is
    ``"partial"``; no values at all is ``"none"``. An empty result is ``"none"``.
    """
    segs = list(segments)
    words = [w for s in segs for w in s.words]

    def any_all(values):
        present = [v is not None for v in values]
        return any(present), bool(present) and all(present)

    checks = [
        any_all([s.avg_logprob for s in segs]),
        any_all([s.no_speech_prob for s in segs]),
        any_all([w.prob for w in words]),
    ]
    if all(all_present for _any_present, all_present in checks):
        return "whisper"
    if any(any_present for any_present, _all_present in checks):
        return "partial"
    return "none"


def missing_confidence_fields(result: ASRResult) -> list[str]:
    """Names of the confidence fields that are absent/unknown on this result.

    A field is listed when it is not fully present across the result's applicable
    records (or when there are no records for it at all).
    """
    segs = result.segments
    words = [w for s in segs for w in s.words]
    absent = {
        "avg_logprob": not segs or any(s.avg_logprob is None for s in segs),
        "no_speech_prob": not segs or any(s.no_speech_prob is None for s in segs),
        "prob": not words or any(w.prob is None for w in words),
    }
    return [name for name in CONFIDENCE_FIELDS if absent[name]]


def _adapt_segments(segments: Iterable, *, legacy_whisper_prob: bool = False) -> ASRResult:
    adapted: list[ASRSegment] = []
    for seg in segments or []:
        raw_words = _get(seg, "words", None) or []
        words: list[ASRWord] = []
        for w in raw_words:
            prob = _word_prob(w)
            if legacy_whisper_prob:
                # bb9e7d3's Whisper path: missing/None/0.0 probability coerced to 1.0.
                prob = prob or 1.0
            words.append(
                ASRWord(
                    word=_get(w, "word", ""),
                    start=_get(w, "start"),
                    end=_get(w, "end"),
                    prob=prob,
                )
            )
        adapted.append(
            ASRSegment(
                start=_get(seg, "start"),
                end=_get(seg, "end"),
                text=_get(seg, "text", ""),
                avg_logprob=_get(seg, "avg_logprob", None),
                no_speech_prob=_get(seg, "no_speech_prob", None),
                words=words,
                compression_ratio=_get(seg, "compression_ratio", None),
            )
        )
    return ASRResult(segments=adapted, confidence_source=detect_confidence_source(adapted))


def from_faster_whisper(segments: Iterable) -> ASRResult:
    """Adapt faster-whisper segments, preserving its legacy word-probability coercion.

    bb9e7d3 mapped a missing or 0.0 per-word probability to 1.0 (`getattr(...) or 1.0`);
    the Whisper golden contract keeps that byte-identical."""
    return _adapt_segments(segments, legacy_whisper_prob=True)


def from_audiocpp(segments: Iterable) -> ASRResult:
    """Adapt audio.cpp segments; missing fields stay ``None`` and the source is data-driven."""
    return _adapt_segments(segments)


# Friendly alias for tools/tests naming the backend with an underscore.
from_audio_cpp = from_audiocpp


def confidence_from_dicts(words: Iterable[Mapping], segments: Iterable[Mapping]) -> tuple[str, list[str]]:
    """Infer source/missing fields from persisted (JSON) word and segment dicts.

    Used for old words.json caches and direct ``text_stages`` calls that carry only the
    flat dicts. Segment ``avg_logprob`` is only considered represented when a segment
    dict actually carries that key (older sidecars never stored it, deriving card
    confidence from word probs instead).
    """
    word_list = list(words or [])
    seg_list = list(segments or [])
    has_avg_key = any("avg_logprob" in s for s in seg_list)

    prob_flags = [w.get("prob") is not None for w in word_list]
    nsp_flags = [s.get("no_speech_prob") is not None for s in seg_list]
    avg_flags = [s.get("avg_logprob") is not None for s in seg_list] if has_avg_key else []

    prob_all = bool(prob_flags) and all(prob_flags)
    nsp_all = bool(nsp_flags) and all(nsp_flags)
    avg_all = bool(avg_flags) and all(avg_flags)

    all_present = prob_all and nsp_all and (avg_all if has_avg_key else True)
    any_present = any(prob_flags) or any(nsp_flags) or any(avg_flags)
    if all_present:
        return "whisper", []
    if any_present:
        source = "partial"
    else:
        source = "none"
    absent = {
        "avg_logprob": (not avg_all) if has_avg_key else (source != "whisper"),
        "no_speech_prob": not nsp_all,
        "prob": not prob_all,
    }
    return source, [name for name in CONFIDENCE_FIELDS if absent[name]]
