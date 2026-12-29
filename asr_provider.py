#!/usr/bin/env python3
"""One plug-in interface for hosted speech-to-text providers.

A hosted provider implements :class:`ASRProvider` and registers a factory with
:func:`register_provider`. ``generate.py`` selects it through ``ASR_BACKEND`` and wraps
it in :class:`ProviderModel`, which presents the small ``transcribe`` surface the
pipeline already uses for faster-whisper and audio.cpp. Providers return the shared
:class:`asr_result.ASRResult` shape, with ``cost_usd`` carrying the per-request cost
when known.

The base class owns the policy every provider must obey:

* the API key is read from the environment variable *named* by ``api_key_env`` (or the
  ``ASR_API_KEY_ENV`` setting), never stored on the provider or put in a message;
* :meth:`ASRProvider.run` enforces the monthly spending limit through
  :mod:`spend_ledger` before every request: it reserves :meth:`ASRProvider.estimate_cost`
  under a durable lock and raises :class:`ASRSpendLimitError` for a request that would take
  the month's estimated spend over ``ASR_MONTHLY_LIMIT_USD`` (or a provider with no known
  price or a zero estimate while the limit is on); :meth:`ASRProvider.pre_request` remains
  the provider-specific pre-request hook;
* providers must not retry inside :meth:`ASRProvider.transcribe`: every retry is a
  separately billed request and must be routed through :meth:`ASRProvider.run` (``run()``)
  so the spending ledger reserves each attempt;
* :meth:`ASRProvider.check_word_timestamps` runs a short test clip at setup and refuses
  a service that returns no word timestamps, before any episode audio is sent;
* any provider failure becomes one :class:`ASRProviderError`; the pipeline never falls
  back to another model.
"""

from __future__ import annotations

import math
import os
import re
import socket
import urllib.error
import wave
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

import asr_result
import spend_ledger

PROVIDER_NAME_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_RESERVED_NAMES = frozenset(("audiocpp", "audio.cpp", "cohere", "faster-whisper", "whisper"))


class ASRProviderError(Exception):
    """The typed failure every hosted ASR provider raises or is wrapped in.

    The message is safe to log and persist: :meth:`ASRProvider.run` replaces any
    occurrence of the provider's API key with ``[redacted]``. ``cost_usd`` carries
    the known billed cost of a failed request when the provider can determine it,
    so the spending ledger can record the real charge instead of only the estimate.
    """

    def __init__(self, message="", *, cost_usd=None):
        super().__init__(message)
        self.cost_usd = cost_usd


class ASRWordTimestampsError(ASRProviderError):
    """A provider returned transcript text without timed words.

    This is a setup failure: the pipeline stops the show and drops any cached
    test-clip pass instead of re-billing episode audio on every sweep.
    """


class ASRSpendLimitError(ASRProviderError):
    """The monthly spending limit refused a request before it was sent.

    The generate loop stops the whole sweep on this error (clearing the in-flight
    marker without recording a failed episode), because cheaper later episodes
    could otherwise still spend while the limit is already reached.
    """


# A friendly alias for callers that just want the interface's error type.
ProviderError = ASRProviderError

# A spending reservation is released, and no retry strike counted, only when nothing can have
# been billed: the request never left this machine (connection refused, DNS failure, or a local
# refusal before sending), or Gemini answered with an HTTP 4xx or 5xx error, which Google does
# not bill (https://ai.google.dev/gemini-api/docs/billing, read 2026-12-29). Every other failure
# may have billed, including a connection that dropped. generate.py uses the same predicate for strikes, so the two
# decisions cannot drift.
_REQUEST_FAILED_RE = re.compile(r"^asr provider .+? request failed \((?P<kind>[A-Za-z_][\w.]*)\)$", re.IGNORECASE)
_NEVER_SENT_ERRORS = (ConnectionRefusedError, socket.gaierror)
_NEVER_SENT_KINDS = frozenset(error.__name__ for error in _NEVER_SENT_ERRORS)
_UNBILLED_PREFIX_RES = (
    re.compile(r"^gemini \S+ audio encode failed", re.IGNORECASE),  # local encode, no request sent
    re.compile(r"^gemini chunk request .* inline cap", re.IGNORECASE),  # refused before sending
    re.compile(r"^asr provider .+ has no api key$", re.IGNORECASE),  # config, no request sent
    re.compile(r"^asr provider .+ needs an api key", re.IGNORECASE),  # config, no request sent
    re.compile(r"^asr provider .+ audio file not found$", re.IGNORECASE),  # no request sent
    re.compile(r"^gemini api request failed \(http [45]\d\d\)", re.IGNORECASE),  # error reply, not billed
)


def failure_may_be_billed(exc) -> bool:
    """Whether a hosted failure may have billed and therefore keeps its reservation.

    Decided from the error type and its ``cost_usd`` field, plus the provider layer's own
    structured transport wrapper -- never by scanning the whole message, which can carry
    transcript text or tags. Spending-limit refusals, requests that never left this machine
    and Gemini HTTP 4xx/5xx replies bill nothing; anything else counts, because it may have
    been billed."""
    if isinstance(exc, ASRSpendLimitError):
        return False
    if not isinstance(exc, ASRProviderError):
        return False
    reported = getattr(exc, "cost_usd", None)
    if isinstance(reported, (int, float)) and not isinstance(reported, bool):
        if math.isfinite(reported) and reported > 0:
            return True
    msg = str(exc)
    wrapped = _REQUEST_FAILED_RE.match(msg)
    if wrapped is not None:
        return wrapped.group("kind") not in _NEVER_SENT_KINDS
    return not any(pattern.match(msg) for pattern in _UNBILLED_PREFIX_RES)


def _wav_duration_seconds(path: str) -> float | None:
    """Duration of a WAV test clip in seconds, or None when the file is not a readable WAV."""
    try:
        with wave.open(path, "rb") as wav:
            rate = wav.getframerate()
            frames = wav.getnframes()
    except (OSError, EOFError, wave.Error):
        return None
    return frames / rate if rate > 0 else None


@dataclass(frozen=True)
class ASRRequest:
    """One transcription request handed to a provider."""

    audio_path: str
    language: str = "en"
    initial_prompt: str = ""
    duration_seconds: float | None = None


class ASRProvider(ABC):
    """The single interface a hosted speech service implements to join the pipeline.

    Provider contract:
    * ``estimate_cost`` returns a positive finite USD estimate, or ``None`` when it cannot
      price the request; never return ``0`` as a placeholder (a zero estimate is refused
      like an unknown price while the monthly limit is on).
    * ``transcribe`` must not retry internally: each retry is a separately billed request
      and must be routed through ``run()`` so the spending ledger reserves it before it is
      sent.
    """

    name: str = ""
    #: Fixed environment variable NAME holding this provider's API key. When empty,
    #: the generic ``ASR_API_KEY_ENV`` setting names the variable.
    api_key_env: str = ""

    def api_key_env_name(self) -> str | None:
        """The environment variable NAME to read the API key from, or None."""
        fixed = (getattr(self, "api_key_env", "") or "").strip()
        if fixed:
            return fixed
        generic = os.environ.get("ASR_API_KEY_ENV", "").strip()
        return generic or None

    def api_key(self) -> str | None:
        """Read the API key value from the named environment variable at request time."""
        name = self.api_key_env_name()
        if not name:
            return None
        value = os.environ.get(name, "").strip()
        return value or None

    def estimate_cost(self, request: ASRRequest) -> float | None:
        """Estimate one request's cost in USD, or None when it cannot be priced.

        Return a positive finite number, or ``None`` when the duration or rate is unknown.
        Never return ``0`` as a placeholder: while the monthly limit is on, a zero estimate
        is treated as unknown and the request is refused like a missing price."""
        return None

    def pre_request(self, request: ASRRequest) -> None:
        """Provider-specific pre-request hook.

        Called before every :meth:`transcribe`. Raising :class:`ASRProviderError`
        refuses the request before it is sent. The monthly spending limit itself is
        enforced by :meth:`run` after this hook and before ``transcribe``, so it cannot
        be bypassed by a provider that overrides this method."""
        return None

    @abstractmethod
    def transcribe(self, request: ASRRequest) -> asr_result.ASRResult:
        """Transcribe one request and return the shared ASRResult shape with word timestamps.

        Do not retry inside this method: each attempt is a separately billed request and
        must be routed through :meth:`ASRProvider.run` (``run()``) so the spending ledger
        reserves it before it is sent."""

    def label(self) -> str:
        """The provider's display name for safe log and error messages."""
        name = (getattr(self, "name", "") or "").strip()
        return name or type(self).__name__

    def _redact(self, text: str) -> str:
        """Remove the API key value from a message (keys are never logged or persisted)."""
        name = self.api_key_env_name()
        if not name:
            return text
        raw = os.environ.get(name, "")
        for secret in (raw, raw.strip()):
            if secret:
                text = text.replace(secret, "[redacted]")
        return text

    def _settle_quietly(self, reservation, *, cost_usd=None, failed: bool = False) -> None:
        """Settle a reservation without letting a ledger write failure lose a billed result.

        The reservation is already durable on disk at its estimated cost; if updating it
        fails after the call, warn and keep that estimate rather than raising and making
        the caller re-send (and double-bill) the request."""
        if not reservation:
            return
        try:
            spend_ledger.settle(reservation, cost_usd=cost_usd, failed=failed)
        except (spend_ledger.SpendLimitError, OSError) as exc:
            print(
                f"WARNING: could not update the ASR spending ledger for {self.label()!r}; "
                f"the reserved estimate stays recorded: {self._redact(str(exc))}",
                flush=True,
            )

    def _release_quietly(self, reservation) -> None:
        """Release a reservation for a request the code classifies as unbilled.

        The ledger is the same durable file spend_ledger.settle updates; a write failure is
        warned about and leaves the reservation in place rather than dropping the failure."""
        if not reservation:
            return
        try:
            target = spend_ledger.ledger_path()
            with spend_ledger._locked(target):
                ledger = spend_ledger._read_ledger(target)
                found = False
                for entry in ledger.get("entries", []):
                    if not isinstance(entry, dict) or entry.get("id") != reservation:
                        continue
                    entry["status"] = "released"
                    entry["amount_usd"] = 0.0
                    found = True
                    break
                if found:
                    spend_ledger._write_ledger(target, ledger)
        except (spend_ledger.SpendLimitError, OSError) as exc:
            print(
                f"WARNING: could not release the ASR spending reservation for {self.label()!r}; "
                f"the reserved estimate stays recorded: {self._redact(str(exc))}",
                flush=True,
            )

    def run(self, request: ASRRequest) -> asr_result.ASRResult:
        """Invoke one provider request with the shared spending ledger, pre-checks and typed error boundary.

        The reservation is durable before the request is sent and kept when the request
        fails, covering retries, possibly-billed failures and the setup test clip; a failure
        that cannot have billed (see :func:`failure_may_be_billed`) releases it. A refund/actual-cost
        update that cannot be written is warned about and leaves the reservation in place instead of
        dropping the already-billed result. Providers
        must report ``ASRResult.cost_usd=None`` (not ``0.0``) when the actual cost is
        unknown; zero and non-numeric values keep the estimated reservation."""
        reservation = None
        try:
            self.pre_request(request)
            reservation = spend_ledger.reserve(self.label(), self.estimate_cost(request))
            result = self.transcribe(request)
        except spend_ledger.SpendLimitError as exc:
            raise ASRSpendLimitError(self._redact(str(exc))) from None
        except ASRSpendLimitError as exc:
            self._release_quietly(reservation)
            raise ASRSpendLimitError(self._redact(str(exc))) from None
        except ASRProviderError as exc:
            reported = getattr(exc, "cost_usd", None)
            if failure_may_be_billed(exc):
                self._settle_quietly(reservation, cost_usd=reported, failed=True)
            else:
                self._release_quietly(reservation)
            raise ASRProviderError(self._redact(str(exc)), cost_usd=reported) from None
        except Exception as exc:  # noqa: BLE001 - every provider failure becomes one typed error
            # Never include the underlying message: an HTTP/client exception can echo a
            # key or request URL. Only the exception class name is safe diagnostics.
            # urllib wraps a refused connection or DNS failure in URLError; name the cause.
            cause = exc
            if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, _NEVER_SENT_ERRORS):
                cause = exc.reason
            error = ASRProviderError(self._redact(f"ASR provider {self.label()!r} request failed ({type(cause).__name__})"))
            if failure_may_be_billed(error):
                self._settle_quietly(reservation, failed=True)
            else:
                self._release_quietly(reservation)
            raise error from None
        if not isinstance(result, asr_result.ASRResult):
            self._settle_quietly(reservation, failed=True)
            raise ASRProviderError(f"ASR provider {self.label()!r} returned an invalid result (expected ASRResult)")
        self._settle_quietly(reservation, cost_usd=result.cost_usd)
        return result

    def check_word_timestamps(self, clip_path: str, duration_seconds: float | None = None) -> None:
        """Verify the provider returns word timestamps using a short clip, at setup."""
        path = (clip_path or "").strip()
        if not path:
            raise ASRProviderError(
                f"ASR provider {self.label()!r} requires ASR_PROVIDER_TEST_CLIP: set it to a short speech clip "
                "so word timestamps are checked before any episode audio is sent or billed"
            )
        if not os.path.isfile(path):
            raise ASRProviderError(
                f"ASR provider {self.label()!r} test clip does not exist: {path!r}; set ASR_PROVIDER_TEST_CLIP "
                "to a short speech clip"
            )
        if duration_seconds is None:
            duration_seconds = _wav_duration_seconds(path)
        result = self.run(ASRRequest(audio_path=path, duration_seconds=duration_seconds))
        if not asr_result.has_word_timestamps(result):
            raise ASRWordTimestampsError(
                f"ASR provider {self.label()!r} returned no word timestamps for the test clip; it is refused "
                "before any episode audio is sent or billed (word timestamps are required; a local alignment "
                "model is not implemented yet)"
            )


def _result_has_text(result: asr_result.ASRResult) -> bool:
    """True when a result carries any non-empty transcript text (segment or word)."""
    return any(
        (segment.text or "").strip() or any((word.word or "").strip() for word in segment.words) for segment in result.segments
    )


class ProviderModel:
    """WhisperModel-shaped adapter that hands a hosted provider to ``generate.py``."""

    def __init__(self, provider: ASRProvider):
        if not isinstance(provider, ASRProvider):
            raise TypeError("ProviderModel needs an ASRProvider")
        self.provider = provider

    def transcribe(self, audio_path: str, **kwargs) -> asr_result.ASRResult:
        """Run one request; returns an ASRResult directly (no generator/info tuple)."""
        request = ASRRequest(
            audio_path=audio_path,
            language=str(kwargs.get("language") or "en"),
            initial_prompt=str(kwargs.get("initial_prompt") or ""),
            duration_seconds=kwargs.get("duration_seconds"),
        )
        result = self.provider.run(request)
        if not asr_result.has_word_timestamps(result) and _result_has_text(result):
            raise ASRWordTimestampsError(
                f"ASR provider {self.provider.label()!r} returned no word timestamps for {audio_path!r}; refusing "
                "the result (word timestamps are required; a local alignment model is not implemented yet)"
            )
        return result


_PROVIDERS: dict[str, ASRProvider | Callable[[], ASRProvider]] = {}


def normalize_provider_name(name: str) -> str:
    return (name or "").strip().lower()


def register_provider(name: str, provider_or_factory: ASRProvider | Callable[[], ASRProvider]) -> None:
    """Register a hosted provider under ``name`` (a class/factory or an instance)."""
    key = normalize_provider_name(name)
    if not PROVIDER_NAME_RE.fullmatch(key):
        raise ValueError("provider name must be lowercase letters, digits, dots, dashes or underscores (1-64 chars)")
    if key in _RESERVED_NAMES:
        raise ValueError(f"{key!r} is a built-in local ASR backend")
    _PROVIDERS[key] = provider_or_factory


def unregister_provider(name: str) -> None:
    """Remove a registered provider (used by tests and future provider unloads)."""
    _PROVIDERS.pop(normalize_provider_name(name), None)


def is_registered(name: str) -> bool:
    return normalize_provider_name(name) in _PROVIDERS


def create_provider(name: str) -> ASRProvider:
    """Instantiate (or return) the registered provider for ``name``."""
    key = normalize_provider_name(name)
    entry = _PROVIDERS.get(key)
    if entry is None:
        raise ASRProviderError(f"unknown hosted ASR provider {name!r}")
    try:
        provider = entry() if callable(entry) and not isinstance(entry, ASRProvider) else entry
    except Exception as exc:  # noqa: BLE001 - setup failure is one typed error, details omitted to keep keys safe
        raise ASRProviderError(f"ASR provider {key!r} could not be created ({type(exc).__name__})") from None
    if not isinstance(provider, ASRProvider):
        raise ASRProviderError(f"ASR provider {key!r} factory did not return an ASRProvider")
    if not (getattr(provider, "name", "") or "").strip():
        provider.name = key
    return provider


def get_provider(name: str) -> ASRProvider:
    """Alias for :func:`create_provider`, for callers reading by name."""
    return create_provider(name)


def _builtin_gemini_provider() -> ASRProvider:
    """Lazy factory for the built-in Gemini provider (keeps asr_provider stdlib-only at import)."""
    import asr_gemini

    return asr_gemini.GeminiProvider()


# Register the built-in hosted provider after the public helpers above exist.
register_provider("gemini", _builtin_gemini_provider)
