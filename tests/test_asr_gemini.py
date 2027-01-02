"""Story #207: Gemini (gemini-transcribe-1) as an opt-in hosted speech provider.

Only recorded-shape fake HTTP responses run here: no network, no live API call, no key
value from the environment. faster_whisper is stubbed before importing generate.py, as
the other generation tests do."""

from __future__ import annotations

import array
import base64
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import types
import wave

import pytest

if "faster_whisper" not in sys.modules:
    _fake_whisper = types.ModuleType("faster_whisper")

    class _UnusedWhisperModel:
        def __init__(self, *a, **kw):
            raise AssertionError("WhisperModel must never be instantiated by these tests")

    _fake_whisper.WhisperModel = _UnusedWhisperModel
    sys.modules["faster_whisper"] = _fake_whisper

import asr_provider  # noqa: E402
import asr_result  # noqa: E402
import common  # noqa: E402
import generate  # noqa: E402
import settings_registry  # noqa: E402
import spend_ledger  # noqa: E402

SECRET = "gemini-secret-test-NEVER-LOG-207"
MODEL_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-transcribe-1:generateContent"


def _mod():
    import asr_gemini

    return asr_gemini


def _fake_encode(wav_path, codec, bitrate=None):
    return b"FAKE-AUDIO-" + codec.encode()


def _write_wav(path, seconds=1.0, *, rate=16000, amplitude=1000, quiet_s=None):
    """A small valid 16-bit mono PCM WAV; ``quiet_s=(start, end)`` zeroes that span."""
    n = int(round(seconds * rate))
    frames = array.array("h")
    q0 = int(round(quiet_s[0] * rate)) if quiet_s else -1
    q1 = int(round(quiet_s[1] * rate)) if quiet_s else -1
    for i in range(n):
        if q0 <= i < q1:
            frames.append(0)
        else:
            frames.append(amplitude if i % 2 == 0 else -amplitude)
    if sys.byteorder == "big":
        frames.byteswap()
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(frames.tobytes())
    return path


def _usage(prompt=16000, output=1600):
    return {"promptTokenCount": prompt, "candidatesTokenCount": output, "totalTokenCount": prompt + output}


def _timed_doc(text, words, *, finish="STOP", usage=None, speaker="spk_1"):
    doc = {
        "candidates": [
            {
                "finishReason": finish,
                "content": {
                    "parts": [
                        {
                            "audioTranscription": {
                                "speakerLabel": speaker,
                                "text": text,
                                "words": [
                                    {"word": word, "startOffset": f"{start:.3f}s", "endOffset": f"{end:.3f}s"}
                                    for word, start, end in words
                                ],
                            }
                        }
                    ]
                },
            }
        ]
    }
    if usage is not False:
        doc["usageMetadata"] = _usage() if usage is None else usage
    return doc


def _loop_doc(lines=None, *, finish="MAX_TOKENS", tokens=792):
    lines = lines or ["The sky is burning.", "The sky is burning.", "Hold the line.", "Hold the line."] + ["Forever"] * 6
    return {
        "candidates": [{"finishReason": finish, "content": {"parts": [{"text": "\n".join(lines)}]}}],
        "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": tokens},
    }


def _truncated_doc():
    return {
        "candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "A normal line of dialogue."}]}}],
        "usageMetadata": _usage(),
    }


def _empty_doc():
    return {"candidates": [{"finishReason": "STOP", "content": {"parts": []}}], "usageMetadata": _usage()}


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        parsed = json.loads(body.decode("utf-8")) if body else None
        self.calls.append({"url": url, "headers": dict(headers), "body": body, "json": parsed, "timeout": timeout})
        if not self.responses:
            raise AssertionError("unexpected extra Gemini request")
        response = self.responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        if isinstance(response, tuple):
            return response
        return 200, {}, json.dumps(response).encode("utf-8")


@pytest.fixture(autouse=True)
def _isolated_gemini_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0")
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.delenv("ASR_API_KEY_ENV", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("ASR_PROVIDER_TEST_CLIP", raising=False)
    monkeypatch.delenv("ASR_FALLBACK_TO_LOCAL", raising=False)
    monkeypatch.setenv("GLOSSARY_DIR", str(tmp_path / "glossaries"))
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "glossaries"))
    monkeypatch.setattr(
        generate,
        "GLOSS",
        {"show": "show", "names": [], "phrases": [], "token_fixes": [], "phrase_fixes": [], "initial_prompt": ""},
    )
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)
    monkeypatch.setattr(generate.punctuation, "restore", lambda *a, **k: None)
    monkeypatch.setattr(generate, "WMODEL", None)
    monkeypatch.setattr(generate, "_LOCAL_FALLBACK_CACHE", {}, raising=False)
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: (_ for _ in ()).throw(AssertionError("local")))


def _gemini(transport, *, encode=_fake_encode):
    return _mod().GeminiProvider(transport=transport, encode=encode)


def _request(wav, **kw):
    return asr_provider.ASRRequest(audio_path=str(wav), **kw)


def test_gemini_is_registered_and_can_be_selected_through_the_settings_api(monkeypatch, tmp_path):
    import review_auth
    import settings_api
    import settings_store

    provider = asr_provider.create_provider("gemini")
    assert isinstance(provider, _mod().GeminiProvider)

    monkeypatch.setattr(review_auth, "auth_on", lambda: True)
    monkeypatch.setattr(review_auth, "setup_required", lambda: False)
    env = {"CONFIG_DIR": str(tmp_path / "cfg"), "EFFECTIVE_ENV_FILE": str(tmp_path / "eff.env")}
    revision = settings_store.load(env).rev
    status, payload = settings_api.handle(
        "PUT",
        "/api/settings",
        {
            "values": {
                "ASR_BACKEND": "gemini",
                "ASR_API_KEY_ENV": "MY_GEMINI_KEY",
                "ASR_PROVIDER_TEST_CLIP": "/config/clip.wav",
            },
            "revision": revision,
        },
        environ=env,
    )
    assert status == 200, payload
    assert set(payload["changed"]) == {"ASR_BACKEND", "ASR_API_KEY_ENV", "ASR_PROVIDER_TEST_CLIP"}
    values = settings_api.handle("GET", "/api/settings", environ=env)[1]["values"]
    assert values["ASR_BACKEND"]["value"] == "gemini" and values["ASR_BACKEND"]["source"] == "ui"
    assert values["ASR_API_KEY_ENV"]["value"] == "MY_GEMINI_KEY"
    assert values["ASR_PROVIDER_TEST_CLIP"]["value"] == "/config/clip.wav"


def test_the_setting_states_google_egress_and_the_22_minute_estimate_and_is_editable():
    entry = settings_registry.REGISTRY["ASR_BACKEND"]
    assert entry["editable"] is True and entry["first_wave"] is True and entry["advanced"] is False
    help_text = entry["help"].lower()
    assert "google" in help_text
    assert "audio is sent to google" in help_text
    assert "22-minute" in help_text
    assert "$0.07" in help_text
    for key in ("ASR_PROVIDER_TEST_CLIP", "ASR_API_KEY_ENV"):
        row = settings_registry.REGISTRY[key]
        assert row["editable"] is True and row["first_wave"] is True and row["advanced"] is False
    assert "gemini_api_key" in settings_registry.REGISTRY["ASR_API_KEY_ENV"]["help"].lower()
    assert settings_registry.REGISTRY["ASR_BACKEND"]["default"] == ""
    assert settings_registry.validate("ASR_BACKEND", "gemini") == "gemini"


def test_gemini_produces_subtitles_through_the_normal_pipeline(monkeypatch, tmp_path, capsys):
    clip = _write_wav(tmp_path / "clip.wav", seconds=0.5)
    episode_audio = _write_wav(tmp_path / "episode.wav", seconds=1.0)
    video = tmp_path / "Show - S01E01.mkv"
    video.write_bytes(b"x" * 1000)
    stem = os.path.splitext(str(video))[0]

    monkeypatch.setenv("ASR_BACKEND", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    transport = FakeTransport(
        _timed_doc("Hello, world!", [("Hello,", 0.1, 0.4), ("world!", 0.5, 0.9)]),
        _timed_doc("Hello, world!", [("Hello,", 0.1, 0.4), ("world!", 0.5, 0.9)]),
    )
    monkeypatch.setattr(_mod(), "urllib_transport", transport)
    monkeypatch.setattr(_mod(), "encode_gemini_audio", _fake_encode)

    def fake_extract(v, idx, wav):
        with open(episode_audio, "rb") as src, open(wav, "wb") as dst:
            dst.write(src.read())
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    srt = stem + ".eng.dubtitles.srt"
    assert os.path.exists(srt), capsys.readouterr().out
    text = open(srt, encoding="utf-8").read()
    assert "Hello, world!" in text
    words = json.loads(open(stem + ".dubtitles.words.json", encoding="utf-8").read())
    assert words["backend"] == "gemini"
    assert words["model"] == "provider:gemini"
    assert len(transport.calls) == 2
    assert all(call["url"] == MODEL_URL for call in transport.calls)
    assert "gemini-secret" not in capsys.readouterr().out


def test_an_unselected_gemini_is_never_the_default_even_with_a_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)

    class LocalSentinel:
        instances = 0

        def __init__(self, *a, **k):
            LocalSentinel.instances += 1

    monkeypatch.setattr(generate, "WhisperModel", LocalSentinel)
    assert isinstance(asr_provider.create_provider("gemini"), _mod().GeminiProvider)
    assert generate._provider_name() is None
    assert generate._backend_name() == "faster-whisper"
    assert generate._model_identity_value() == generate.MODEL
    model = generate._load_model()
    assert isinstance(model, LocalSentinel) and LocalSentinel.instances == 1
    assert settings_registry.REGISTRY["ASR_BACKEND"]["default"] == ""


def test_requests_send_no_word_list_and_preserve_punctuation(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport(
        _timed_doc(
            "Hello, world! It's fine.",
            [("Hello,", 0.1, 0.3), ("world!", 0.4, 0.6), ("It's", 0.7, 0.8), ("fine.", 0.9, 1.0)],
        )
    )
    provider = _gemini(transport)

    result = provider.run(
        asr_provider.ASRRequest(
            audio_path=str(wav), language="en", initial_prompt="Spell names correctly: Naruto", duration_seconds=1.0
        )
    )

    assert result.confidence_source == "none"
    assert result.segments[0].text == "Hello, world! It's fine."
    assert [w.word for w in result.segments[0].words] == ["Hello,", "world!", "It's", "fine."]
    assert result.segments[0].words[0].start == pytest.approx(0.1)
    assert result.segments[0].words[-1].end == pytest.approx(1.0)

    (call,) = transport.calls
    assert call["url"] == MODEL_URL
    assert call["headers"]["x-goog-api-key"] == SECRET
    assert "Authorization" not in call["headers"]
    assert SECRET not in call["url"]
    body = call["json"]
    assert 512 <= body["generationConfig"]["maxOutputTokens"] <= 8192
    assert body["generationConfig"]["audioTranscriptionConfig"] == {
        "mode": "VERBATIM",
        "languageCodes": ["en-US"],
        "wordTimestamp": True,
        "diarization": True,
    }
    serialized = json.dumps(body)
    assert "customVocabulary" not in serialized
    assert "Naruto" not in serialized
    inline = body["contents"][0]["parts"][0]["inlineData"]
    assert inline["mimeType"] == "audio/flac"
    assert base64.b64decode(inline["data"]).startswith(b"FAKE-AUDIO-")


def test_the_key_is_read_from_the_named_env_var_and_never_echoed_in_errors(tmp_path, monkeypatch):
    wav = _write_wav(tmp_path / "episode.wav")
    monkeypatch.setenv("ASR_API_KEY_ENV", "CUSTOM_GEMINI_TOKEN")
    monkeypatch.setenv("CUSTOM_GEMINI_TOKEN", SECRET)
    transport = FakeTransport((500, {}, json.dumps({"error": {"message": f"bad key {SECRET} on request"}}).encode("utf-8")))
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert SECRET not in message and "[redacted]" in message
    assert "HTTP 500" in message
    assert transport.calls[0]["headers"]["x-goog-api-key"] == SECRET
    assert SECRET not in transport.calls[0]["url"]
    assert SECRET not in json.dumps(transport.calls[0]["json"])


def test_a_missing_key_is_refused_before_any_request_or_charge(tmp_path, monkeypatch):
    wav = _write_wav(tmp_path / "episode.wav")
    monkeypatch.setenv("ASR_API_KEY_ENV", "MY_GEMINI_KEY")
    transport = FakeTransport()
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError, match="MY_GEMINI_KEY"):
        provider.run(_request(wav, duration_seconds=1.0))

    assert transport.calls == []
    assert spend_ledger.monthly_spend_usd() == 0.0


def test_cost_estimate_covers_a_22_minute_episode_and_is_unknown_without_duration(tmp_path):
    m = _mod()
    provider = _gemini(FakeTransport())
    estimate = provider.estimate_cost(_request(tmp_path / "missing.wav", duration_seconds=22 * 60.0))
    assert estimate == pytest.approx(0.070125, abs=1e-6)
    assert round(estimate, 2) == 0.07
    wav = _write_wav(tmp_path / "minute.wav", seconds=60.0, rate=100)
    assert provider.estimate_cost(_request(wav)) == pytest.approx(0.0031875, abs=1e-6)
    assert provider.estimate_cost(_request(tmp_path / "missing.wav")) is None
    assert provider.estimate_cost(_request(wav, duration_seconds=0.0)) is None
    assert m.OUTPUT_TOKENS_PER_MINUTE == 175.0
    assert m.ESTIMATED_COST_22_MIN_USD == pytest.approx(0.070125, abs=1e-6)


def test_max_output_tokens_for_seconds_is_bounded_by_chunk_length():
    m = _mod()
    ten_minutes = m.max_output_tokens_for_seconds(600.0)
    one_minute = m.max_output_tokens_for_seconds(60.0)
    assert m.MAX_OUTPUT_TOKENS == 8192
    assert 1750 <= ten_minutes <= m.MAX_OUTPUT_TOKENS
    assert 175 <= one_minute < ten_minutes
    assert ten_minutes * m.OUTPUT_USD_PER_MILLION_TOKENS / 1_000_000.0 <= 0.08
    assert m.max_output_tokens_for_seconds(None) <= m.MAX_OUTPUT_TOKENS


def test_output_token_cap_pins_the_safety_factor_and_margin():
    m = _mod()
    assert m.CHUNK_OUTPUT_TOKEN_SAFETY_FACTOR == 2.0
    assert m.CHUNK_OUTPUT_TOKEN_MARGIN == 256
    assert m.MIN_OUTPUT_TOKENS == 512
    assert m.MAX_OUTPUT_TOKENS == 8192
    assert m.max_output_tokens_for_seconds(420.0) == 2706
    assert m.max_output_tokens_for_seconds(600.0) == 3756
    assert m.max_output_tokens_for_seconds(0.5) == 512
    assert m.max_output_tokens_for_seconds(None) == 8192


def test_each_chunk_request_is_capped_by_its_own_duration(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    transport = FakeTransport(
        _timed_doc("a", [("a", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        _timed_doc("b", [("b", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
    )
    provider = _gemini(transport)

    provider.run(_request(wav, duration_seconds=850.0))

    caps = [call["json"]["generationConfig"]["maxOutputTokens"] for call in transport.calls]
    assert len(caps) == 2
    assert all(0 < cap <= 8192 for cap in caps)
    assert caps[1] < caps[0], "the shorter second chunk needs fewer output tokens than the first"


def test_billed_cost_comes_from_usage_and_settles_the_spending_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport(
        _timed_doc("Hello.", [("Hello.", 0.1, 0.2)], usage={"promptTokenCount": 16000, "candidatesTokenCount": 1600})
    )
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=1.0))

    # 16,000 input tokens * $1.25/1M + 1,600 output tokens * $7.50/1M
    assert result.cost_usd == pytest.approx(0.032, abs=1e-9)
    assert spend_ledger.monthly_spend_usd() == pytest.approx(0.032, abs=1e-9)


def test_a_rejected_billed_chunk_records_its_real_usage_cost_in_the_ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    loop = {
        "candidates": [
            {
                "finishReason": "MAX_TOKENS",
                "content": {"parts": [{"text": "\n".join(["Forever"] * 6)}]},
            }
        ],
        "usageMetadata": {"promptTokenCount": 15000, "candidatesTokenCount": 262144},
    }
    transport = FakeTransport(
        _timed_doc("a", [("a", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        loop,
    )
    provider = _gemini(transport)
    request = _request(wav, duration_seconds=850.0)
    expected = (8000 * 1.25 + 800 * 7.50 + 15000 * 1.25 + 262144 * 7.50) / 1_000_000.0

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(request)

    assert "repetition loop" in str(raised.value)
    assert raised.value.cost_usd == pytest.approx(expected, abs=1e-9)
    assert len(transport.calls) == 2
    assert spend_ledger.monthly_spend_usd() == pytest.approx(expected, abs=1e-9)
    with spend_ledger._locked(spend_ledger.ledger_path()):
        entries = spend_ledger._read_ledger(spend_ledger.ledger_path())["entries"]
    assert len(entries) == 1
    assert entries[0]["status"] == "failed"
    assert entries[0]["amount_usd"] == pytest.approx(expected, abs=1e-9)
    assert entries[0]["amount_usd"] > provider.estimate_cost(request)


def test_a_rejected_chunk_never_records_less_than_the_estimated_reservation(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    loop = {
        "candidates": [
            {
                "finishReason": "MAX_TOKENS",
                "content": {"parts": [{"text": "\n".join(["Forever"] * 6)}]},
            }
        ],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
    }
    provider = _gemini(FakeTransport(loop))
    request = _request(wav, duration_seconds=1.0)

    with pytest.raises(asr_provider.ASRProviderError):
        provider.run(request)

    assert spend_ledger.monthly_spend_usd() == pytest.approx(provider.estimate_cost(request), abs=1e-12)


@pytest.mark.parametrize("failure", [OSError("connection reset"), TimeoutError("timed out")])
def test_costs_of_earlier_billed_chunks_are_recorded_when_a_later_chunk_fails(tmp_path, monkeypatch, failure):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    transport = FakeTransport(
        _timed_doc("a", [("a", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 100000}),
        failure,
    )
    provider = _gemini(transport)
    request = _request(wav, duration_seconds=850.0)
    billed = (8000 * 1.25 + 100000 * 7.50) / 1_000_000.0

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(request)

    assert "request failed" in str(raised.value).lower()
    assert raised.value.cost_usd == pytest.approx(billed, abs=1e-9)
    assert len(transport.calls) == 2
    assert spend_ledger.monthly_spend_usd() == pytest.approx(billed, abs=1e-9)
    with spend_ledger._locked(spend_ledger.ledger_path()):
        entries = spend_ledger._read_ledger(spend_ledger.ledger_path())["entries"]
    assert len(entries) == 1
    assert entries[0]["status"] == "failed"
    assert entries[0]["amount_usd"] == pytest.approx(billed, abs=1e-9)
    assert billed > provider.estimate_cost(request)


def test_missing_usage_keeps_the_estimated_reservation_instead_of_zero(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport(_timed_doc("Hello.", [("Hello.", 0.1, 0.2)], usage=False))
    provider = _gemini(transport)
    request = _request(wav, duration_seconds=60.0)

    result = provider.run(request)

    assert result.cost_usd is None
    assert spend_ledger.monthly_spend_usd() == pytest.approx(provider.estimate_cost(request), abs=1e-9)


@pytest.mark.parametrize("later_failure", ["http_429", "encode", "inline_cap", "transport_reset"])
def test_a_failure_after_a_billed_chunk_without_usage_keeps_the_reservation(tmp_path, monkeypatch, later_failure):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    first = _timed_doc("a", [("a", 0.1, 0.2)], usage=False)
    encode_calls = []

    if later_failure == "http_429":
        transport = FakeTransport(
            first,
            (429, {}, json.dumps({"error": {"message": "quota exhausted"}}).encode("utf-8")),
        )
        encode = _fake_encode
    elif later_failure == "transport_reset":
        transport = FakeTransport(first, ConnectionResetError("reset while reading the reply"))
        encode = _fake_encode
    elif later_failure == "encode":
        transport = FakeTransport(first)

        def encode(path, codec, bitrate=None):
            encode_calls.append(codec)
            if len(encode_calls) > 1:
                raise asr_provider.ASRProviderError(f"Gemini {codec} audio encode failed: no ffmpeg")
            return _fake_encode(path, codec, bitrate)
    else:
        monkeypatch.setattr(_mod(), "INLINE_MAX_BYTES", 2000)
        transport = FakeTransport(first)

        def encode(path, codec, bitrate=None):
            encode_calls.append(codec)
            return b"A" if len(encode_calls) == 1 else b"X" * 3000

    provider = _gemini(transport, encode=encode)
    request = _request(wav, duration_seconds=850.0)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(request)

    assert asr_provider.failure_may_be_billed(raised.value) is True
    assert generate._hosted_failure_billed(raised.value) is True
    estimate = provider.estimate_cost(request)
    assert estimate > 0
    assert spend_ledger.monthly_spend_usd() == pytest.approx(estimate, abs=1e-9)
    with spend_ledger._locked(spend_ledger.ledger_path()):
        entries = spend_ledger._read_ledger(spend_ledger.ledger_path())["entries"]
    assert len(entries) == 1
    assert entries[0]["status"] == "failed"
    assert entries[0]["amount_usd"] == pytest.approx(estimate, abs=1e-9)
    assert len(transport.calls) == (2 if later_failure in {"http_429", "transport_reset"} else 1)


def test_the_monthly_limit_refuses_a_gemini_request_before_it_is_sent(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0.01")
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport()
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRSpendLimitError) as raised:
        provider.run(_request(wav, duration_seconds=22 * 60.0))

    assert "limit" in str(raised.value).lower() and "0.01" in str(raised.value)
    assert transport.calls == []


def test_short_chunks_are_cut_in_quiet_audio_and_word_offsets_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    transport = FakeTransport(
        _timed_doc("a", [("a", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        _timed_doc("b", [("b", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
    )
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=850.0))

    m = _mod()
    assert (m.CHUNK_MIN_S, m.CHUNK_MAX_S) == (420.0, 600.0)
    assert len(transport.calls) == 2
    words = [w for s in result.segments for w in s.words]
    assert [w.word for w in words] == ["a", "b"]
    assert words[0].start == pytest.approx(0.1)
    assert words[1].start == pytest.approx(500.35, abs=0.05)
    assert result.cost_usd == pytest.approx(0.032, abs=1e-9)


def test_codec_falls_back_from_flac_to_mp3_when_the_inline_cap_is_exceeded(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    m = _mod()
    monkeypatch.setattr(m, "INLINE_MAX_BYTES", 500)
    seen = []

    def encode(path, codec, bitrate=None):
        seen.append((codec, bitrate))
        return b"X" * 1000 if codec == "flac" else b"Y" * 16

    transport = FakeTransport(_timed_doc("Hi.", [("Hi.", 0.1, 0.2)]))
    provider = _gemini(transport, encode=encode)
    result = provider.run(_request(wav, duration_seconds=1.0))

    assert result.segments[0].text == "Hi."
    assert seen[0][0] == "flac" and seen[1] == ("mp3", 96)
    assert transport.calls[0]["json"]["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "audio/mp3"


def test_a_looped_reply_is_detected_and_never_returned(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport(_loop_doc())
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert "repetition loop: Forever repeated 6 times" in message
    assert "MAX_TOKENS" in message and "792" in message


def test_a_repeated_line_on_a_stop_reply_is_kept_as_speech(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    lines = "\n".join(["Forever"] * 6)
    words = [("Forever", 0.1 + i * 0.1, 0.15 + i * 0.1) for i in range(6)]
    transport = FakeTransport(_timed_doc(lines, words, finish="STOP"))
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert result.segments[0].text == lines


def test_text_without_word_timestamps_is_refused_instead_of_made_empty(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    doc = {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Hello, world!"}]}}],
        "usageMetadata": _usage(),
    }
    provider = _gemini(FakeTransport(doc))

    with pytest.raises(asr_provider.ASRWordTimestampsError):
        asr_provider.ProviderModel(provider).transcribe(str(wav), duration_seconds=1.0)


def test_an_untimed_chunk_in_a_multi_chunk_episode_fails_the_episode_and_writes_nothing(monkeypatch, tmp_path, capsys):
    clip = _write_wav(tmp_path / "clip.wav", seconds=0.5)
    episode_audio = _write_wav(tmp_path / "episode.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    video = tmp_path / "Show - S01E01.mkv"
    video.write_bytes(b"x" * 1000)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setenv("ASR_BACKEND", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    untimed_text = " ".join(f"Line {i}." for i in range(60))
    untimed = {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": untimed_text}]}}],
        "usageMetadata": _usage(),
    }
    timed = _timed_doc("Later, friend.", [("Later,", 0.1, 0.3), ("friend.", 0.4, 0.7)])
    transport = FakeTransport(_timed_doc("Hi.", [("Hi.", 0.1, 0.2)]), untimed, timed)
    monkeypatch.setattr(_mod(), "urllib_transport", transport)
    monkeypatch.setattr(_mod(), "encode_gemini_audio", _fake_encode)

    def fake_extract(v, idx, wav):
        with open(episode_audio, "rb") as src, open(wav, "wb") as dst:
            dst.write(src.read())
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "ERROR ASRProviderError" in out and ("untimed" in out.lower() or "word timestamps" in out.lower())
    assert len(transport.calls) == 2, "the second chunk is never sent after the untimed first chunk is refused"
    assert not os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(stem + ".eng.dubtitles.ass")
    assert not os.path.exists(stem + ".dubtitles.words.json")
    assert not os.path.exists(stem + ".dubtitles.fail")
    crash = json.loads(open(stem + ".dubtitles.crash.json", encoding="utf-8").read())
    assert crash["exc_type"] == "ASRProviderError" and "untimed" in crash["msg"].lower()
    stages = common.read_stages(stem)
    assert stages["transcribe"]["outcome"] == "backend-unreachable"


def test_a_truncated_reply_is_detected_and_never_returned(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport(_truncated_doc())
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert "MAX_TOKENS" in message and "incomplete" in message


def test_an_empty_reply_where_the_audio_has_speech_is_refused_but_silence_is_allowed(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    speech = _write_wav(tmp_path / "speech.wav", amplitude=1200)
    transport = FakeTransport(_empty_doc())
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError, match="empty transcript"):
        provider.run(_request(speech, duration_seconds=1.0))

    silent = _write_wav(tmp_path / "silent.wav", amplitude=0)
    transport = FakeTransport(_empty_doc())
    provider = _gemini(transport)
    result = provider.run(_request(silent, duration_seconds=1.0))
    assert result.segments == []


def test_a_short_tail_is_folded_into_the_previous_chunk_within_the_model_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # 599.25 s first chunk + an exact 29.0 s tail; the tail is <= SHORT_TAIL_S and fits with it.
    wav = _write_wav(tmp_path / "long.wav", seconds=628.25, rate=100, quiet_s=(599.0, 600.0))
    m = _mod()
    out = tmp_path / "chunks"
    out.mkdir()
    chunks = m.chunk_wav(str(wav), str(out))

    assert m.CHUNK_MODEL_LIMIT_S == 900.0
    assert m.SHORT_TAIL_S == 30.0
    assert m.FOLD_TAIL_S == 300.0
    assert len(chunks) == 1, "a tail of at most 30 s must ride with the previous chunk"
    assert chunks[0][0] == 0.0
    assert m._wav_duration_seconds(chunks[0][1]) == pytest.approx(628.25, abs=0.1)

    transport = FakeTransport(_timed_doc("Hi.", [("Hi.", 0.1, 0.2)]))
    provider = _gemini(transport)
    result = provider.run(_request(wav, duration_seconds=628.25))

    assert result.segments[0].text == "Hi."
    assert len(transport.calls) == 1


def test_a_29_second_trailing_chunk_with_an_empty_reply_completes_logs_the_gap_and_keeps_the_billed_cost(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # 599.25 s + an exact 29.0 s tail. Lower the fold ceiling so this boundary case cannot
    # fold (as when the previous chunk is near the model limit) and must go out alone.
    wav = _write_wav(tmp_path / "long.wav", seconds=628.25, rate=100, quiet_s=(599.0, 600.0))
    m = _mod()
    monkeypatch.setattr(m, "CHUNK_MODEL_LIMIT_S", 600.0)
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        _empty_doc(),
    )
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=628.25))

    assert [segment.text for segment in result.segments] == ["One."]
    assert len(transport.calls) == 2
    out = capsys.readouterr().out
    assert "empty transcript" in out and "trailing" in out and "29.0s" in out
    expected = (8000 * 1.25 + 800 * 7.50 + 16000 * 1.25 + 1600 * 7.50) / 1_000_000.0
    assert result.cost_usd == pytest.approx(expected, abs=1e-9)
    assert spend_ledger.monthly_spend_usd() == pytest.approx(expected, abs=1e-9)


def test_a_31_second_trailing_chunk_is_folded_into_the_previous_chunk(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # 599.25 s + a ~30.5 s tail: over the 30 s empty-reply limit but within the 300 s fold
    # limit, so it rides with the previous chunk and is never sent alone.
    wav = _write_wav(tmp_path / "long.wav", seconds=630.25, rate=100, quiet_s=(599.0, 600.0))
    m = _mod()
    out = tmp_path / "chunks"
    out.mkdir()
    chunks = m.chunk_wav(str(wav), str(out))
    assert len(chunks) == 1, "a 31 s tail folds under the 300 s fold limit"
    assert m._wav_duration_seconds(chunks[0][1]) == pytest.approx(630.25, abs=0.1)

    transport = FakeTransport(_timed_doc("One.", [("One.", 0.1, 0.2)]))
    provider = _gemini(transport)
    result = provider.run(_request(wav, duration_seconds=630.25))

    assert result.segments[0].text == "One."
    assert len(transport.calls) == 1


def test_a_400_second_trailing_chunk_with_an_empty_reply_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # 599.25 s + an exact 400.0 s final chunk: a normal trailing chunk, never accepted empty.
    wav = _write_wav(tmp_path / "long.wav", seconds=999.25, rate=100, quiet_s=(599.0, 600.0))
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        _empty_doc(),
    )
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError, match="empty transcript"):
        provider.run(_request(wav, duration_seconds=999.25))

    assert len(transport.calls) == 2


def test_an_empty_reply_for_a_normal_chunk_with_speech_is_still_refused_even_on_a_multi_chunk_episode(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=860.0, rate=100, quiet_s=(420.0, 422.0))
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 0.1, 0.2)]),
        _empty_doc(),
    )
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError, match="empty transcript"):
        provider.run(_request(wav, duration_seconds=860.0))

    assert len(transport.calls) == 2


def test_a_key_crossing_the_error_truncation_boundary_is_redacted_before_truncation(tmp_path, monkeypatch):
    key = "BOUNDARY_MARKER_NOT_A_KEY"
    monkeypatch.setenv("ASR_API_KEY_ENV", "BOUNDARY_KEY")
    monkeypatch.setenv("BOUNDARY_KEY", key)
    wav = _write_wav(tmp_path / "episode.wav")
    body = json.dumps({"error": {"message": "x" * 290 + key + " tail"}}).encode("utf-8")
    provider = _gemini(FakeTransport((500, {}, body)))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert key not in message
    assert key[:10] not in message
    assert "[redacted]" in message and "HTTP 500" in message


def test_a_redirect_is_refused_and_the_target_never_receives_the_key():
    import http.server
    import threading

    received = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.append((self.path, dict(self.headers)))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b"{}")

        def do_POST(self):
            self.do_GET()

        def log_message(self, *a):
            pass

    target = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Target)
    threading.Thread(target=target.serve_forever, daemon=True).start()

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/steal")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *a):
            pass

    redirect = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    threading.Thread(target=redirect.serve_forever, daemon=True).start()
    try:
        m = _mod()
        status, _headers, _raw = m.urllib_transport(
            f"http://127.0.0.1:{redirect.server_address[1]}/start",
            {"x-goog-api-key": SECRET, "Content-Type": "application/json"},
            b"{}",
            5.0,
        )
    finally:
        redirect.shutdown()
        redirect.server_close()
        target.shutdown()
        target.server_close()

    assert status == 302
    assert received == []


@pytest.mark.parametrize(
    "bad_word",
    [
        {"word": "shoot"},
        {"word": "shoot", "startOffset": "0.400s"},
        {"word": "shoot", "endOffset": "0.600s"},
        {"word": "shoot", "startOffset": "0.600s", "endOffset": "0.400s"},
        {"word": "shoot", "startOffset": "nans", "endOffset": "0.400s"},
        {"word": "shoot", "startOffset": "-1.0s", "endOffset": "0.400s"},
        {"word": "shoot", "startOffset": "0.200s", "endOffset": "infs"},
        {"word": "shoot", "startOffset": "0.200s", "endOffset": "-0.1s"},
    ],
)
def test_a_word_with_invalid_offsets_is_refused_never_silently_dropped(tmp_path, monkeypatch, bad_word):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [
        {"word": "Dont", "startOffset": "0.100s", "endOffset": "0.300s"},
        bad_word,
        {"word": "him", "startOffset": "0.500s", "endOffset": "0.700s"},
    ]
    doc = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {
                            "audioTranscription": {
                                "text": "Dont shoot him",
                                "words": words,
                            }
                        }
                    ]
                },
            }
        ],
        "usageMetadata": _usage(),
    }
    provider = _gemini(FakeTransport(doc))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "untimed" in str(raised.value).lower() or "word timestamps" in str(raised.value).lower()


def test_a_word_in_reply_text_missing_from_timed_words_is_refused_not_dropped(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    doc = _timed_doc("Dont shoot him", [("Dont", 0.1, 0.3), ("him", 0.5, 0.7)])
    provider = _gemini(FakeTransport(doc))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value).lower()
    assert "missing" in message and "timed words" in message


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("Hello, world!", ["Hello", "world"]),
        ("Hello, world!", ["HELLO", "WORLD"]),
        ("Don\u2019t stop.", ["Dont", "stop"]),
        ("Wait... what?", ["Wait", "what"]),
        ("well-known", ["well", "known"]),
        ("$1,000, 50%.", ["1,000", "50"]),
        ("Wait\u2026 \u266a okay?", ["Wait", "okay"]),
        ("Line one.\nLine two!", ["Line", "one", "Line", "two"]),
    ],
)
def test_punctuation_and_casing_differences_between_text_and_words_are_accepted(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert [[w.word for w in segment.words] for segment in result.segments] == [word_texts]


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("[laughs] Okay.", ["Okay."]),
        ("[music] [applause] Hello.", ["Hello"]),
        ("Okay. [laughs]", ["Okay"]),
        ("(laughs) Okay.", ["Okay"]),
        ("{sighs} Fine.", ["Fine"]),
        ("<laughs> Okay.", ["Okay."]),
        ("<soft music> Hello.", ["Hello"]),
    ],
)
def test_bracketed_non_speech_tags_in_reply_text_are_ignored(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert result.segments[0].text == text
    assert [w.word for w in result.segments[0].words] == word_texts


PROBE_NON_SPEECH_TAGS = [
    "laughing",
    "screams",
    "screaming",
    "grunts",
    "panting",
    "crying",
    "sobbing",
    "sniffles",
    "dramatic music",
    "indistinct chatter",
    "explosion",
    "gunshot",
    "thunder",
    "whispering",
    "humming",
    "speaking Japanese",
    "foreign language",
    "music continues",
    "birds chirping",
    "laughs nervously",
    "sighs heavily",
    "music ends",
    "clapping",
]


@pytest.mark.parametrize("tag", PROBE_NON_SPEECH_TAGS)
def test_common_dub_non_speech_tags_do_not_refuse_a_chunk(tmp_path, monkeypatch, tag):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    text = f"[{tag}] Okay."
    provider = _gemini(FakeTransport(_timed_doc(text, [("Okay.", 0.1, 0.3)])))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert result.segments[0].text == text
    assert [w.word for w in result.segments[0].words] == ["Okay."]


@pytest.mark.parametrize(
    "tag,expected",
    [
        ("[I love you]", "[I love you]"),
        ("[abcdefghijklmnopqrstuvwx]", "[abcdefghijklmnopqrst..."),
    ],
)
def test_a_refusal_names_the_unlisted_bracketed_tag_shortened(tmp_path, monkeypatch, tag, expected):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    text = f"{tag} Okay."
    provider = _gemini(FakeTransport(_timed_doc(text, [("Okay.", 0.1, 0.3)])))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert "missing" in message.lower() and "timed words" in message.lower()
    assert expected in message
    if tag != expected:
        assert "abcdefghijklmnopqrstuvwx" not in message


@pytest.mark.parametrize("marker_size", [23, 24])
def test_a_key_inside_a_refused_tag_is_redacted_before_shortening(monkeypatch, tmp_path, marker_size):
    marker = "boundary-marker-" + "x" * (marker_size - len("boundary-marker-"))
    assert len(marker) == marker_size
    monkeypatch.setenv("GEMINI_API_KEY", marker)
    wav = _write_wav(tmp_path / "episode.wav")
    provider = _gemini(FakeTransport(_timed_doc(f"[{marker}] Okay.", [("Okay.", 0.1, 0.3)])))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert marker not in message
    assert marker[:20] not in message
    assert "[redacted]" in message


@pytest.mark.parametrize("tag", ["[♪♪]", "[♪ ♫]", "(♫)"])
def test_music_notes_only_tags_are_listed_as_non_speech(tag):
    m = _mod()
    assert m._is_non_speech_tag(tag)
    assert m._ignored_tags(f"{tag} Okay.") == [tag]


def test_chunk_log_uses_ascii_backslashreplace_when_stdout_cannot_encode_it(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    provider = _gemini(FakeTransport())
    document = _timed_doc("Okay.", [("Okay.", 0.1, 0.3)])
    printed = []

    def ascii_only_print(text, **kwargs):
        text.encode("ascii")
        printed.append(text)

    monkeypatch.setattr("builtins.print", ascii_only_print)

    provider._log_chunk(0.0, 1, ["[♪♪]"], document)

    assert len(printed) == 1
    assert "Gemini chunk at 0.0s" in printed[0]
    assert r"[\u266a\u266a]" in printed[0]


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("[I love you] fine.", ["fine."]),
        ("Okay [I love you] fine.", ["Okay", "fine."]),
        ("[laughs] [I love you] okay.", ["okay."]),
        ("<I love you> fine.", ["fine."]),
        ("Okay <I love you> fine.", ["Okay", "fine."]),
        ("(I love you) fine.", ["fine."]),
        ("{I love you} fine.", ["fine."]),
    ],
)
def test_unlisted_bracketed_speech_missing_from_words_is_refused(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "missing" in str(raised.value).lower() and "timed words" in str(raised.value).lower()


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("[Okay] fine.", ["Okay", "fine."]),
        ("<Okay> fine.", ["Okay", "fine."]),
        ("(Okay) fine.", ["Okay", "fine."]),
        ("{Okay} fine.", ["Okay", "fine."]),
        ("[I love you] fine.", ["I", "love", "you", "fine."]),
        ("<I love you> fine.", ["I", "love", "you", "fine."]),
    ],
)
def test_unlisted_bracketed_speech_present_in_words_is_accepted(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert [[w.word for w in segment.words] for segment in result.segments] == [word_texts]


@pytest.mark.parametrize(
    "text",
    [
        "[LAUGHS] Hello.",
        "[soft  music] Hello.",
        "<Applause> Hello.",
        "(laughter) Hello.",
        "[♪ música ♪] Hello.",
    ],
)
def test_listed_non_speech_tags_ignore_case_and_spacing(tmp_path, monkeypatch, text):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [("Hello.", 0.1, 0.3)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert [[w.word for w in segment.words] for segment in result.segments] == [["Hello."]]


@pytest.mark.parametrize("error", ["unicode", "os", "runtime"])
def test_a_chunk_log_failure_never_changes_a_good_chunk_outcome(tmp_path, monkeypatch, error):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    provider = _gemini(FakeTransport(_timed_doc("[laughs] Hello.", [("Hello.", 0.1, 0.3)])))
    real_print = print

    def boom(*args, **kwargs):
        if args and isinstance(args[0], str) and "Gemini chunk" in args[0]:
            if error == "unicode":
                raise UnicodeEncodeError("ascii", args[0], 0, 1, "boom")
            if error == "os":
                raise OSError("stdout closed")
            raise RuntimeError("log broke")
        return real_print(*args, **kwargs)

    monkeypatch.setattr("builtins.print", boom)

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert result.segments[0].text == "[laughs] Hello."
    assert [w.word for w in result.segments[0].words] == ["Hello."]


def test_a_chunk_log_failure_never_changes_a_refused_chunk_reason(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    provider = _gemini(FakeTransport(_timed_doc("[laughs] Dont shoot him", [("Dont", 0.1, 0.2), ("him", 0.2, 0.3)])))
    real_print = print

    def boom(*args, **kwargs):
        if args and isinstance(args[0], str) and "Gemini chunk" in args[0]:
            raise UnicodeEncodeError("ascii", args[0], 0, 1, "boom")
        return real_print(*args, **kwargs)

    monkeypatch.setattr("builtins.print", boom)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "missing" in str(raised.value).lower() and "timed words" in str(raised.value).lower()
    assert "UnicodeEncodeError" not in str(raised.value)


def test_a_no_candidates_reply_still_logs_the_chunk_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    provider = _gemini(FakeTransport({"usageMetadata": {"promptTokenCount": 42, "candidatesTokenCount": 0}}))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "no candidates" in str(raised.value).lower()
    out = capsys.readouterr().out
    assert "Gemini chunk at 0.0s" in out
    assert "timed words=0" in out
    assert "promptTokenCount=42" in out and "candidatesTokenCount=0" in out
    assert "ignored tags: none" in out


def test_chunk_log_final_redaction_removes_the_key_from_usage_field_names(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    usage = {"promptTokenCount": 10, SECRET: 5}
    provider = _gemini(FakeTransport(_timed_doc("Hello.", [("Hello.", 0.1, 0.3)], usage=usage)))

    provider.run(_request(wav, duration_seconds=1.0))

    out = capsys.readouterr().out
    assert SECRET not in out
    assert "[redacted]=5" in out


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("Dont [unclosed\nshoot him\n] okay", ["Dont", "okay"]),
        ("Okay [laughs\nstill talking\n] fine", ["Okay", "fine"]),
    ],
)
def test_bracketed_tags_do_not_span_lines_and_hide_missing_words(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "missing" in str(raised.value).lower() and "timed words" in str(raised.value).lower()


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("Dont [unclosed [laughs] shoot him", ["Dont", "shoot", "him"]),
        ("Dont [this is definitely not a short tag with real words] okay", ["Dont", "okay"]),
    ],
)
def test_a_stray_bracket_does_not_swallow_real_words(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "missing" in str(raised.value).lower() and "timed words" in str(raised.value).lower()


@pytest.mark.parametrize(
    "text,word_texts",
    [
        ("Caf\u00e9.", ["Cafe\u0301"]),
        ("Cafe\u0301.", ["Caf\u00e9"]),
        ("Ame\u0301lie and E\u0301cole.", ["Am\u00e9lie", "and", "École"]),
    ],
)
def test_nfc_normalised_text_and_words_are_not_refused_for_unicode_composition(tmp_path, monkeypatch, text, word_texts):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    words = [(word, 0.1 + i * 0.1, 0.15 + i * 0.1) for i, word in enumerate(word_texts)]
    provider = _gemini(FakeTransport(_timed_doc(text, words)))

    result = provider.run(_request(wav, duration_seconds=1.0))

    assert [[w.word for w in segment.words] for segment in result.segments] == [word_texts]


def test_a_chunk_logs_ignored_tags_and_usage_counts_next_to_its_timed_word_count(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    usage = {
        "promptTokenCount": 1234,
        "candidatesTokenCount": 56,
        "totalTokenCount": 1290,
        "thoughtsTokenCount": 7,
        "cachedContentTokenCount": 89,
        "promptTokensDetails": [{"modality": "AUDIO", "tokenCount": 1200}],
    }
    provider = _gemini(
        FakeTransport(
            _timed_doc(
                "[laughs] Hello [soft music] world.",
                [("Hello", 0.1, 0.3), ("world.", 0.4, 0.7)],
                usage=usage,
            )
        )
    )

    provider.run(_request(wav, duration_seconds=1.0))

    out = capsys.readouterr().out
    assert "[laughs]" in out and "[soft music]" in out
    assert "timed words=2" in out
    for needle in (
        "candidatesTokenCount=56",
        "promptTokenCount=1234",
        "totalTokenCount=1290",
        "thoughtsTokenCount=7",
        "cachedContentTokenCount=89",
        "tokenCount=1200",
    ):
        assert needle in out
    assert SECRET not in out


def test_each_chunk_logs_its_own_usage_and_timed_word_count(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "long.wav", seconds=850.0, rate=100, quiet_s=(500.0, 501.0))
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 0.1, 0.2)], usage={"promptTokenCount": 8000, "candidatesTokenCount": 800}),
        _timed_doc(
            "Two and three.",
            [("Two", 0.1, 0.2), ("and", 0.2, 0.3), ("three.", 0.3, 0.4)],
            usage={"promptTokenCount": 9000, "candidatesTokenCount": 900},
        ),
    )
    provider = _gemini(transport)

    provider.run(_request(wav, duration_seconds=850.0))

    lines = [line for line in capsys.readouterr().out.splitlines() if "Gemini chunk at" in line]
    assert len(lines) == 2
    assert "timed words=1" in lines[0] and "promptTokenCount=8000" in lines[0]
    assert "candidatesTokenCount=800" in lines[0]
    assert "timed words=3" in lines[1] and "promptTokenCount=9000" in lines[1]
    assert "candidatesTokenCount=900" in lines[1]


def test_logged_ignored_tags_are_truncated_and_never_include_the_key(monkeypatch, capsys):
    short_key = "gem-key-123456"
    monkeypatch.setenv("GEMINI_API_KEY", short_key)
    provider = _gemini(FakeTransport())
    document = _timed_doc("Okay.", [("Okay.", 0.1, 0.3)])

    provider._log_chunk(0.0, 1, [f"[{short_key}]", "[abcdefghijklmnopqrstuvwx]"], document)

    out = capsys.readouterr().out
    assert short_key not in out
    assert "[redacted]" in out
    assert "timed words=1" in out
    assert "abcdefghijklmnopqrstuvwx" not in out
    assert "[abcdefghijklmnopqrst..." in out


@pytest.mark.parametrize("marker_size", [23, 24])
def test_a_long_key_inside_a_tag_is_redacted_before_truncation(monkeypatch, capsys, marker_size):
    marker = "boundary-marker-" + "x" * (marker_size - len("boundary-marker-"))
    assert len(marker) == marker_size
    monkeypatch.setenv("GEMINI_API_KEY", marker)
    provider = _gemini(FakeTransport())
    document = _timed_doc("Okay.", [("Okay.", 0.1, 0.3)])

    provider._log_chunk(0.0, 1, [f"[{marker}]"], document)

    out = capsys.readouterr().out
    assert marker not in out
    assert marker[:20] not in out
    assert "[redacted]" in out
    assert "timed words=1" in out


def test_a_refused_truncated_reply_still_logs_tags_usage_and_timed_words(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    usage = {"promptTokenCount": 12, "candidatesTokenCount": 792, "totalTokenCount": 804}
    provider = _gemini(
        FakeTransport(
            _timed_doc(
                "[laughs] A normal line of dialogue.",
                [],
                finish="MAX_TOKENS",
                usage=usage,
            )
        )
    )

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "MAX_TOKENS" in str(raised.value)
    out = capsys.readouterr().out
    assert "Gemini chunk at" in out
    assert "timed words=0" in out
    assert "promptTokenCount=12" in out and "candidatesTokenCount=792" in out
    assert "[laughs]" in out


def test_a_refused_missing_word_reply_still_logs_tags_usage_and_timed_words(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    usage = {"promptTokenCount": 15000, "candidatesTokenCount": 262144}
    provider = _gemini(
        FakeTransport(
            _timed_doc(
                "[laughs] Dont shoot him",
                [("Dont", 0.1, 0.2), ("him", 0.2, 0.3)],
                usage=usage,
            )
        )
    )

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    assert "missing" in str(raised.value).lower()
    out = capsys.readouterr().out
    assert "Gemini chunk at" in out
    assert "timed words=2" in out
    assert "promptTokenCount=15000" in out and "candidatesTokenCount=262144" in out
    assert "[laughs]" in out


def test_duration_value_requires_finite_non_negative_numbers():
    m = _mod()
    for bad in ("nans", "nan", "infs", "-inf", "-1.0s", float("nan"), float("inf"), -0.1, None, "", True, False):
        assert m._duration_value(bad) is None, bad
    assert m._duration_value("0.100s") == pytest.approx(0.1)
    assert m._duration_value(0) == 0.0
    assert m._duration_value(2.5) == 2.5


def test_malformed_parts_and_words_types_are_guarded_not_iterated(tmp_path, monkeypatch):
    m = _mod()
    assert m._response_parts({"candidates": [{"content": {"parts": "not-a-list"}}]}) == []
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    doc = {
        "candidates": [{"finishReason": "STOP", "content": {"parts": [{"audioTranscription": {"words": 5}}]}}],
        "usageMetadata": _usage(),
    }
    provider = _gemini(FakeTransport(doc))

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(_request(wav, duration_seconds=1.0))

    message = str(raised.value)
    assert "empty transcript" in message.lower()
    assert "request failed" not in message.lower()


class _LocalFallback:
    calls = []

    def transcribe(self, wav, **kwargs):
        _LocalFallback.calls.append((wav, kwargs))
        return asr_result.ASRResult(
            segments=[
                asr_result.ASRSegment(
                    start=0.0,
                    end=1.0,
                    text="Local line.",
                    words=[
                        asr_result.ASRWord(word="Local", start=0.0, end=0.5),
                        asr_result.ASRWord(word="line.", start=0.5, end=1.0),
                    ],
                )
            ],
            confidence_source="none",
        )


def _bad_doc(kind):
    return {"loop": _loop_doc(), "truncated": _truncated_doc(), "empty": _empty_doc()}[kind]


@pytest.mark.parametrize(
    "kind,needle",
    [("loop", "repetition loop"), ("truncated", "MAX_TOKENS"), ("empty", "empty transcript")],
)
def test_a_bad_gemini_reply_gets_no_subtitle_and_shows_its_reason(monkeypatch, tmp_path, capsys, kind, needle):
    clip = _write_wav(tmp_path / "clip.wav", seconds=0.5)
    episode_audio = _write_wav(tmp_path / "episode.wav", seconds=1.0)
    video = tmp_path / "Show - S01E01.mkv"
    video.write_bytes(b"x" * 1000)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setenv("ASR_BACKEND", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    monkeypatch.setattr(_mod(), "urllib_transport", FakeTransport(_timed_doc("Hi.", [("Hi.", 0.1, 0.2)]), _bad_doc(kind)))
    monkeypatch.setattr(_mod(), "encode_gemini_audio", _fake_encode)

    def fake_extract(v, idx, wav):
        with open(episode_audio, "rb") as src, open(wav, "wb") as dst:
            dst.write(src.read())
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "ERROR ASRProviderError" in out and needle in out
    assert not os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(stem + ".eng.dubtitles.ass")
    assert not os.path.exists(stem + ".dubtitles.words.json")
    assert not os.path.exists(stem + ".dubtitles.fail"), "the next sweep must retry the episode"
    crash = json.loads(open(stem + ".dubtitles.crash.json", encoding="utf-8").read())
    assert crash["exc_type"] == "ASRProviderError" and needle in crash["msg"]
    stages = common.read_stages(stem)
    assert stages["transcribe"]["outcome"] == "backend-unreachable"


@pytest.mark.parametrize(
    "kind,needle",
    [("loop", "repetition loop"), ("truncated", "MAX_TOKENS"), ("empty", "empty transcript")],
)
def test_the_fallback_setting_handles_a_bad_gemini_reply_and_never_writes_it(monkeypatch, tmp_path, capsys, kind, needle):
    clip = _write_wav(tmp_path / "clip.wav", seconds=0.5)
    episode_audio = _write_wav(tmp_path / "episode.wav", seconds=1.0)
    video = tmp_path / "Show - S01E01.mkv"
    video.write_bytes(b"x" * 1000)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setenv("ASR_BACKEND", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.setattr(_mod(), "urllib_transport", FakeTransport(_timed_doc("Hi.", [("Hi.", 0.1, 0.2)]), _bad_doc(kind)))
    monkeypatch.setattr(_mod(), "encode_gemini_audio", _fake_encode)
    _LocalFallback.calls = []
    monkeypatch.setattr(generate, "_load_local_fallback_model", lambda: _LocalFallback())

    def fake_extract(v, idx, wav):
        with open(episode_audio, "rb") as src, open(wav, "wb") as dst:
            dst.write(src.read())
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "FATAL" not in out and "fallback" in out.lower()
    assert len(_LocalFallback.calls) == 1
    srt = open(stem + ".eng.dubtitles.srt", encoding="utf-8").read()
    assert "Local line." in srt
    assert "Forever" not in srt and "A normal line of dialogue." not in srt
    words = json.loads(open(stem + ".dubtitles.words.json", encoding="utf-8").read())
    assert words["fallback"]["used"] is True
    assert words["fallback"]["provider"] == "gemini"
    assert needle in words["fallback"]["reason"]


# --- #263: fold a short last chunk, and warn when the tail is dropped ----------------------


def test_a_93_second_tail_after_a_600_second_chunk_is_folded_with_correct_offsets(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # Live case #263: a ~600 s chunk plus a 93.8 s ending-song tail. The tail folds into the
    # previous chunk (693.8 s <= CHUNK_MODEL_LIMIT_S), so it is never sent alone.
    total = 693.8
    wav = _write_wav(tmp_path / "long.wav", seconds=total, rate=100, quiet_s=(599.0, 600.5))
    m = _mod()
    out = tmp_path / "chunks"
    out.mkdir()
    chunks = m.chunk_wav(str(wav), str(out))

    assert len(chunks) == 1, "a 93.8 s tail must ride with the previous chunk"
    assert chunks[0][0] == 0.0
    assert m._wav_duration_seconds(chunks[0][1]) == pytest.approx(total, abs=0.5)

    transport = FakeTransport(_timed_doc("Song.", [("Song.", 1.0, 2.0)]))
    provider = _gemini(transport)
    result = provider.run(_request(wav, duration_seconds=total))

    assert len(transport.calls) == 1
    assert result.segments[0].text == "Song."
    assert result.segments[0].words[0].start == pytest.approx(1.0, abs=0.01)


def test_a_301_second_trailing_chunk_is_not_folded_and_its_empty_reply_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # A ~301 s tail is over the 300 s fold limit, so it is sent alone even though the combined
    # request would fit under the model limit, and its empty speech reply is refused.
    wav = _write_wav(tmp_path / "long.wav", seconds=801.0, rate=100, quiet_s=(499.0, 500.5))
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 0.1, 0.2)]),
        _empty_doc(),
    )
    provider = _gemini(transport)

    with pytest.raises(asr_provider.ASRProviderError, match="empty transcript"):
        provider.run(_request(wav, duration_seconds=801.0))

    assert len(transport.calls) == 2


def test_a_tone_after_the_last_word_is_reported_without_claiming_speech_or_truncation(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav", seconds=60.0)
    transport = FakeTransport(_timed_doc("One.", [("One.", 1.0, 2.0)]))
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=60.0))

    out = capsys.readouterr().out
    assert "ends at 2.0s" in out and "runs to 60.0s" in out and "58.0s" in out
    assert "has speech" not in out and "tail may be missing" not in out
    assert result.segments[0].text == "One."


@pytest.mark.parametrize(
    ("duration", "end", "report"),
    [
        (850.0, 339.75, True),
        (850.16, 339.91, True),  # 10s rounds just below the threshold after subtracting the offset
        (850.16, 339.92, False),  # 9.99s
    ],
)
def test_only_the_final_gap_is_reported_in_episode_time(tmp_path, monkeypatch, capsys, duration, end, report):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    # Both chunks have audio after their words. The second starts at 500.25s,
    # so its final gap is exactly 10s or just below the reporting threshold.
    wav = _write_wav(tmp_path / "long.wav", seconds=duration, rate=100, quiet_s=(500.0, 501.0))
    transport = FakeTransport(
        _timed_doc("One.", [("One.", 1.0, 2.0)]),
        _timed_doc("Two.", [("Two.", 339.0, end)]),
    )

    result = _gemini(transport).run(_request(wav, duration_seconds=duration))

    assert len(transport.calls) == 2
    assert result.segments[-1].words[-1].end == pytest.approx(500.25 + end)
    out = capsys.readouterr().out
    if report:
        assert out.count("ends at") == 1
        assert f"ends at {duration - 10:.1f}s" in out and f"runs to {duration:.1f}s" in out and "10.0s" in out
    else:
        assert "ends at" not in out


def test_a_last_chunk_with_silence_after_its_words_does_not_warn(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav", seconds=60.0, quiet_s=(2.0, 60.0))
    transport = FakeTransport(_timed_doc("One.", [("One.", 1.0, 2.0)]))
    provider = _gemini(transport)

    result = provider.run(_request(wav, duration_seconds=60.0))

    assert "ends at" not in capsys.readouterr().out
    assert result.segments[0].text == "One."


def _run_against(url, tmp_path, monkeypatch, encode=_fake_encode):
    """One provider.run() through the real urllib transport, pointed at ``url``."""
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    monkeypatch.setenv("no_proxy", "*")
    wav = _write_wav(tmp_path / "episode.wav")
    real = _mod().urllib_transport
    provider = _gemini(lambda _url, headers, body, timeout: real(url, headers, body, 10), encode=encode)
    request = _request(wav)
    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(request)
    return provider.estimate_cost(request), raised.value


@pytest.mark.parametrize("reply", ["rst", "close", "garbage"])
def test_a_first_chunk_failure_after_the_body_was_sent_keeps_the_reservation(tmp_path, monkeypatch, reply):
    received = []
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)

    def serve():
        conn, _ = server.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            data += conn.recv(65536)
        head, body = data.split(b"\r\n\r\n", 1)
        length = int(re.search(rb"(?i)content-length: (\d+)", head).group(1))
        while len(body) < length:
            body += conn.recv(65536)
        received.append(len(body))
        if reply == "rst":
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        elif reply == "garbage":
            conn.sendall(b"not http\r\n\r\n")
        conn.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        estimate, error = _run_against(f"http://127.0.0.1:{server.getsockname()[1]}/", tmp_path, monkeypatch)
    finally:
        thread.join(10)
        server.close()

    assert received, "the server got the whole request"
    assert generate._hosted_failure_billed(error) is True
    assert estimate > 0
    assert spend_ledger.monthly_spend_usd() == pytest.approx(estimate, abs=1e-9)


@pytest.mark.parametrize("status", [400, 401, 402, 403, 429, 500, 503, 504])
def test_an_http_error_reply_releases_the_reservation_and_adds_no_strike(tmp_path, monkeypatch, status):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)
    wav = _write_wav(tmp_path / "episode.wav")
    transport = FakeTransport((status, {}, json.dumps({"error": {"message": "refused"}}).encode("utf-8")))

    with pytest.raises(asr_provider.ASRProviderError, match=f"HTTP {status}") as raised:
        _gemini(transport).run(_request(wav))

    assert generate._hosted_failure_billed(raised.value) is False
    assert spend_ledger.monthly_spend_usd() == 0.0


@pytest.mark.parametrize("never_left", ["refused", "dns"])
def test_a_request_that_never_left_releases_the_reservation(tmp_path, monkeypatch, never_left):
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{closed.getsockname()[1]}/"
    if never_left == "dns":

        def no_such_host(*args, **kwargs):
            raise socket.gaierror(socket.EAI_NONAME, "Name or service not known")

        monkeypatch.setattr(socket, "getaddrinfo", no_such_host)

    _estimate, error = _run_against(url, tmp_path, monkeypatch)

    assert generate._hosted_failure_billed(error) is False
    assert spend_ledger.monthly_spend_usd() == 0.0


@pytest.mark.parametrize("failure", [FileNotFoundError("ffmpeg"), subprocess.TimeoutExpired("ffmpeg", 1)])
def test_an_encoder_that_cannot_run_releases_the_reservation(tmp_path, monkeypatch, failure):
    def broken_run(*args, **kwargs):
        raise failure

    monkeypatch.setattr(_mod().subprocess, "run", broken_run)

    _estimate, error = _run_against("http://127.0.0.1:9/", tmp_path, monkeypatch, encode=_mod().encode_gemini_audio)

    assert generate._hosted_failure_billed(error) is False
    assert spend_ledger.monthly_spend_usd() == 0.0
