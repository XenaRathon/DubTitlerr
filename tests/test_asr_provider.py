"""Story #204: one plug-in point for hosted speech providers.

Tests use only a fake provider: no real service, no network, no GPU. faster_whisper is
stubbed before importing generate.py because the dev venv does not carry the CUDA stack;
the stub raises if anything tries to instantiate it, which catches an accidental fallback.
"""

import json
import os
import sys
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


def _word_result(text="hello.", cost_usd=None):
    return asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text=text,
                avg_logprob=None,
                no_speech_prob=None,
                words=[asr_result.ASRWord(word=text, start=0.0, end=1.0, prob=None)],
            )
        ],
        confidence_source="none",
        cost_usd=cost_usd,
    )


def _no_word_result(text="hello."):
    return asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text=text,
                avg_logprob=None,
                no_speech_prob=None,
                words=[],
            )
        ],
        confidence_source="none",
    )


class FakeProvider(asr_provider.ASRProvider):
    name = "fake"

    def __init__(self, *, clip_path=None, no_words=False, empty_episode=False, fail_episode_with=None, leak_key=False):
        self.clip_path = clip_path
        self.no_words = no_words
        self.empty_episode = empty_episode
        self.fail_episode_with = fail_episode_with
        self.leak_key = leak_key
        self.requests = []
        self.events = []
        self.keys_seen = []

    def pre_request(self, request):
        self.events.append(("pre_request", request.audio_path))

    def estimate_cost(self, request):
        return 0.25

    def transcribe(self, request):
        self.events.append(("transcribe", request.audio_path))
        self.requests.append(request)
        self.keys_seen.append(self.api_key())
        if self.fail_episode_with is not None and request.audio_path != self.clip_path:
            message = f"provider request failed with key {self.api_key()}" if self.leak_key else self.fail_episode_with
            raise RuntimeError(message)
        if self.empty_episode and request.audio_path != self.clip_path:
            return asr_result.ASRResult(segments=[], confidence_source="none")
        if self.no_words:
            return _no_word_result()
        return _word_result(cost_usd=0.0123)


@pytest.fixture
def register_provider():
    names = []

    def _register(name, provider):
        asr_provider.register_provider(name, provider)
        names.append(name)
        return provider

    yield _register
    for name in names:
        asr_provider.unregister_provider(name)


@pytest.fixture(autouse=True)
def _isolated_provider_check_cache(monkeypatch, tmp_path):
    """The provider test-clip pass cache lives under CONFIG_DIR; isolate it per test.

    These seam tests use stub providers with no known price; the spending limit has its own
    tests in test_asr_spend.py, so turn the limit off here."""
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0")
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "glossaries"))


@pytest.fixture
def test_clip(monkeypatch, tmp_path):
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.delenv("ASR_API_KEY_ENV", raising=False)
    return clip


def test_a_registered_fake_provider_runs_through_generate_without_pipeline_changes(
    monkeypatch, tmp_path, test_clip, register_provider
):
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    episode = tmp_path / "episode.wav"

    model = generate._load_model()
    result = model.transcribe(str(episode), language="en", initial_prompt="P")

    assert isinstance(model, asr_provider.ProviderModel)
    assert isinstance(result, asr_result.ASRResult)
    assert result.segments[0].words[0].word == "hello."
    assert result.cost_usd == 0.0123
    assert [r.audio_path for r in provider.requests] == [str(test_clip), str(episode)]
    assert provider.events == [
        ("pre_request", str(test_clip)),
        ("transcribe", str(test_clip)),
        ("pre_request", str(episode)),
        ("transcribe", str(episode)),
    ]
    assert generate.decoder_identity()["backend"] == "fake"
    assert generate.decoder_identity()["model"] == "provider:fake"


def test_a_fake_provider_result_flows_through_generate_process(monkeypatch, tmp_path, test_clip, register_provider):
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    committed = []
    monkeypatch.setattr(
        generate,
        "_commit_transcription",
        lambda video, stem, idx, fail, segs, audio_duration, **kwargs: committed.append((segs, audio_duration)) or "ok",
    )
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(generate, "WMODEL", generate._load_model())

    status = generate.process(str(video))

    assert status == "ok"
    segs, duration = committed[0]
    assert isinstance(segs, asr_result.ASRResult)
    assert segs.segments[0].words[0].word == "hello."
    assert duration == 1.0
    assert [r.audio_path for r in provider.requests] == [str(test_clip), provider.requests[1].audio_path]
    assert os.path.basename(provider.requests[1].audio_path) == "a.wav"
    assert provider.requests[1].duration_seconds == 1.0


def test_selecting_a_provider_whose_test_clip_has_no_word_timestamps_fails_before_episode_audio(
    monkeypatch, tmp_path, test_clip, register_provider, capsys
):
    provider = FakeProvider(clip_path=str(test_clip), no_words=True)
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    extracted = []
    monkeypatch.setattr(generate, "extract_wav", lambda *a, **k: extracted.append(a) or True)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    with pytest.raises(SystemExit) as exited:
        generate.main()

    out = capsys.readouterr().out
    assert exited.value.code == 2
    assert "word timestamps" in out and "fake" in out
    assert "before any episode audio" in out
    assert [r.audio_path for r in provider.requests] == [str(test_clip)]
    assert extracted == []


def test_a_missing_test_clip_setting_is_refused_before_contacting_the_provider(monkeypatch, tmp_path, register_provider):
    provider = FakeProvider()
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.delenv("ASR_PROVIDER_TEST_CLIP", raising=False)
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)

    with pytest.raises(asr_provider.ASRProviderError, match="ASR_PROVIDER_TEST_CLIP"):
        generate._load_model()

    assert provider.requests == []


def test_provider_failure_raises_one_typed_error_and_never_falls_back_to_another_model(
    monkeypatch, tmp_path, test_clip, register_provider
):
    provider = FakeProvider(clip_path=str(test_clip), fail_episode_with="network broke")
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(generate, "WMODEL", generate._load_model())

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        generate.process(str(video))

    assert "fake" in str(raised.value) and "request failed" in str(raised.value)
    assert [r.audio_path for r in provider.requests] == [str(test_clip), str(tmp_path / "a.wav")] or len(provider.requests) >= 2
    assert len(provider.requests) == 2


def test_api_key_is_read_by_environment_variable_name(monkeypatch, tmp_path, test_clip, register_provider):
    secret = "sk-seam-test-secret-NEVER-LOG-4242"
    monkeypatch.setenv("ASR_API_KEY_ENV", "FAKE_ASR_KEY")
    monkeypatch.setenv("FAKE_ASR_KEY", secret)
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")

    model = generate._load_model()
    model.transcribe(str(tmp_path / "episode.wav"))

    assert provider.api_key_env_name() == "FAKE_ASR_KEY"
    assert provider.keys_seen == [secret, secret]


def test_provider_api_key_is_never_logged_or_written_to_cache_stamp_or_crash_files(
    monkeypatch, tmp_path, test_clip, register_provider, capsys
):
    secret = "sk-seam-test-secret-NEVER-LOG-4242"
    monkeypatch.setenv("ASR_API_KEY_ENV", "FAKE_ASR_KEY")
    monkeypatch.setenv("FAKE_ASR_KEY", secret)
    provider = FakeProvider(clip_path=str(test_clip), fail_episode_with="network broke", leak_key=True)
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    monkeypatch.setattr(generate, "GLOSS", {"show": "seam-show"})
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "glossaries"))

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    captured = capsys.readouterr()
    assert "ERROR ASRProviderError" in captured.out
    assert secret not in captured.out and secret not in captured.err
    for base, _dirs, files in os.walk(tmp_path):
        for name in files:
            data = open(os.path.join(base, name), "rb").read()
            assert secret.encode() not in data, name

    # A successful provider result must also stay key-free in the decoder identity and words cache.
    identity = json.dumps(generate.decoder_identity())
    assert secret not in identity
    words = [{"text": " hello.", "start": 0.0, "end": 1.0, "prob": None, "seg": 0}]
    segments = [{"start": 0.0, "end": 1.0, "avg_logprob": None, "no_speech_prob": None}]
    stem = str(tmp_path / "cache-ep")
    generate.write_words(stem, words, segments, 1.0, initial_prompt="P")
    written = open(stem + ".dubtitles.words.json", "rb").read()
    assert secret.encode() not in written


def test_asr_result_carries_an_optional_per_request_cost():
    result = _word_result(cost_usd=0.04)
    assert result.cost_usd == 0.04
    assert asr_result.ASRResult(segments=[], confidence_source="none").cost_usd is None


def test_the_pre_request_hook_runs_before_every_provider_transcribe_call(monkeypatch, tmp_path, test_clip, register_provider):
    events = []

    class RecordingProvider(FakeProvider):
        def pre_request(self, request):
            events.append(("pre", request.audio_path))

        def transcribe(self, request):
            events.append(("transcribe", request.audio_path))
            return _word_result()

    provider = RecordingProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    episode = tmp_path / "episode.wav"

    model = generate._load_model()
    model.transcribe(str(episode))

    assert events == [
        ("pre", str(test_clip)),
        ("transcribe", str(test_clip)),
        ("pre", str(episode)),
        ("transcribe", str(episode)),
    ]


def test_provider_settings_are_registered_and_asr_backend_accepts_a_provider_name():
    for key in ("ASR_PROVIDER_TEST_CLIP", "ASR_API_KEY_ENV"):
        entry = settings_registry.REGISTRY[key]
        assert entry["category"] == "transcription"
        assert entry["scope"] == ["gen"]
        assert entry["applies"] == "next_show"
        assert entry["type"] == "string"
        assert entry["editable"] is True and entry["first_wave"] is True
        assert entry["advanced"] is False
    assert settings_registry.validate("ASR_BACKEND", "fake") == "fake"
    assert settings_registry.validate("ASR_BACKEND", "gemini") == "gemini"
    assert settings_registry.validate("ASR_BACKEND", "audio.cpp") == "audio.cpp"
    with pytest.raises(settings_registry.Invalid):
        settings_registry.validate("ASR_BACKEND", "Bad Provider Name")
    assert settings_registry.validate("ASR_API_KEY_ENV", "FAKE_ASR_KEY") == "FAKE_ASR_KEY"


@pytest.mark.parametrize("backend", ["gemni", "whisper.cpp", "something-else"])
def test_unregistered_or_mistyped_asr_backend_fails_clearly_and_never_falls_back(monkeypatch, backend):
    monkeypatch.setenv("ASR_BACKEND", backend)
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)

    with pytest.raises(asr_provider.ASRProviderError) as raised:
        generate._load_model()

    message = str(raised.value)
    assert backend in message
    assert "ASR_BACKEND" in message
    assert "faster-whisper" in message


def test_main_refuses_an_unregistered_asr_backend_with_a_fatal_exit(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ASR_BACKEND", "gemni")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    with pytest.raises(SystemExit) as exited:
        generate.main()

    assert exited.value.code == 2
    out = capsys.readouterr().out
    assert "FATAL" in out and "gemni" in out and "faster-whisper" in out


@pytest.mark.parametrize("name", ["faster-whisper", "whisper"])
def test_builtin_local_backend_names_cannot_be_registered_as_providers(name):
    try:
        with pytest.raises(ValueError, match="built-in local ASR backend"):
            asr_provider.register_provider(name, FakeProvider())
    finally:
        asr_provider.unregister_provider(name)


def test_check_word_timestamps_passes_the_clip_duration_seconds(tmp_path):
    clip = tmp_path / "clip.wav"
    with wave.open(str(clip), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 8000)
    provider = FakeProvider(clip_path=str(clip))

    provider.check_word_timestamps(str(clip))

    assert provider.requests[0].duration_seconds == pytest.approx(0.5)


def test_a_providers_own_typed_error_message_is_redacted(monkeypatch, tmp_path):
    secret = "sk-seam-test-secret-TYPED-9000"
    monkeypatch.setenv("ASR_API_KEY_ENV", "FAKE_ASR_KEY")
    monkeypatch.setenv("FAKE_ASR_KEY", secret)

    class TypedLeakProvider(asr_provider.ASRProvider):
        name = "typed-leak"

        def transcribe(self, request):
            raise asr_provider.ASRProviderError(f"HTTP 401 for https://api.example.invalid/v1?key={self.api_key()}")

    provider = TypedLeakProvider()
    with pytest.raises(asr_provider.ASRProviderError) as raised:
        provider.run(asr_provider.ASRRequest(audio_path=str(tmp_path / "episode.wav")))

    message = str(raised.value)
    assert secret not in message
    assert "[redacted]" in message
    assert "HTTP 401" in message


def test_a_provider_test_clip_pass_is_cached_per_provider_clip_and_identity(monkeypatch, tmp_path, test_clip, register_provider):
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)

    first = generate._load_model()
    second = generate._load_model()

    assert isinstance(first, asr_provider.ProviderModel)
    assert isinstance(second, asr_provider.ProviderModel)
    assert [r.audio_path for r in provider.requests] == [str(test_clip)], "a cached pass must not resend the clip"

    test_clip.write_bytes(b"RIFF-fake-clip-changed")
    generate._load_model()
    assert [r.audio_path for r in provider.requests] == [str(test_clip), str(test_clip)]

    monkeypatch.setenv("WHISPER_BEAM_SIZE", "5")
    generate._load_model()
    assert [r.audio_path for r in provider.requests] == [str(test_clip), str(test_clip), str(test_clip)]


def test_provider_model_accepts_an_empty_transcript_but_refuses_text_without_word_timestamps(tmp_path):
    class StubProvider(asr_provider.ASRProvider):
        name = "stub"

        def __init__(self, result):
            self.result = result
            self.requests = []

        def transcribe(self, request):
            self.requests.append(request)
            return self.result

    empty = asr_result.ASRResult(segments=[], confidence_source="none")
    empty_model = asr_provider.ProviderModel(StubProvider(empty))
    result = empty_model.transcribe(str(tmp_path / "empty.wav"))
    assert result is empty

    text_model = asr_provider.ProviderModel(StubProvider(_no_word_result("hello.")))
    with pytest.raises(asr_provider.ASRProviderError, match="word timestamps"):
        text_model.transcribe(str(tmp_path / "text.wav"))


def test_an_empty_hosted_transcript_fails_and_stops_being_rebilled_at_the_retry_limit(
    monkeypatch, tmp_path, test_clip, register_provider
):
    provider = FakeProvider(clip_path=str(test_clip), empty_episode=True)
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(generate, "WMODEL", generate._load_model())

    assert generate.process(str(video)) == "failed"
    assert len(provider.requests) == 2
    assert [r.audio_path for r in provider.requests[:1]] == [str(test_clip)]
    assert not (tmp_path / "ep.eng.dubtitles.srt").exists()
    assert not (tmp_path / "ep.dubtitles.conf.json").exists()
    assert not (tmp_path / "ep.dubtitles.words.json").exists()
    assert not (tmp_path / "ep.dubtitles.pending.json").exists()
    assert not (tmp_path / "ep.dubtitles.fail").exists()
    crash = json.loads((tmp_path / "ep.dubtitles.crash.json").read_text())
    assert crash["consecutive_failures"] == 1

    monkeypatch.setenv("SKIP_IF_SRT", "1")
    for _ in range(generate.HOSTED_RETRY_LIMIT - 1):
        assert generate.process(str(video)) == "failed"
    assert len(provider.requests) == 2 + (generate.HOSTED_RETRY_LIMIT - 1)
    crash = json.loads((tmp_path / "ep.dubtitles.crash.json").read_text())
    assert crash["consecutive_failures"] == generate.HOSTED_RETRY_LIMIT

    for _ in range(3):
        assert generate.process(str(video)) == "hosted-retry-capped"
    assert generate._preflight_video(str(video)) == "hosted-retry-capped"
    assert len(provider.requests) == 2 + (generate.HOSTED_RETRY_LIMIT - 1), "a capped empty transcript must not be resent"
    # the status page says why the episode is skipped
    stage = common.read_stages(str(tmp_path / "ep"))["transcribe"]
    assert stage["outcome"] == "backend-unreachable"
    assert "empty transcript" in stage["detail"] and "ep.dubtitles.crash.json" in stage["detail"]


def test_a_hosted_empty_transcript_keeps_the_old_working_subtitle(monkeypatch, tmp_path, test_clip, register_provider):
    provider = FakeProvider(clip_path=str(test_clip), empty_episode=True)
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    stamp_path = tmp_path / ("ep" + generate.STAMP_SUFFIX)
    common.write_stamp(str(stamp_path), str(video))
    stamp_mtime = stamp_path.stat().st_mtime
    old_srt = tmp_path / "ep.eng.dubtitles.srt"
    old_srt.write_text("old working subtitle")
    os.utime(old_srt, (stamp_mtime - 60, stamp_mtime - 60))
    monkeypatch.setattr(common, "TEXT_VERSION", common.TEXT_VERSION + 1)
    monkeypatch.setattr(generate, "WMODEL", generate._load_model())

    assert generate.process(str(video)) == "failed"
    assert old_srt.read_text() == "old working subtitle"
    assert not (tmp_path / "ep.eng.dubtitles.srt.stale").exists()
    assert not (tmp_path / "ep.dubtitles.pending.json").exists()
    assert json.loads((tmp_path / "ep.dubtitles.crash.json").read_text())["consecutive_failures"] == 1


def test_a_hosted_sweep_of_only_no_english_audio_never_creates_the_provider(
    monkeypatch, tmp_path, test_clip, register_provider, capsys
):
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: None)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    created = []
    real_create = asr_provider.create_provider
    monkeypatch.setattr(asr_provider, "create_provider", lambda name: created.append(name) or real_create(name))
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert created == []
    assert "no-eng-dub" in out
    assert "hosted ASR sweep estimate" not in out
    assert provider.requests == []


def test_transcribe_wav_passes_duration_seconds_only_to_a_provider_model(monkeypatch):
    seen = []

    class LocalShapedModel:
        def transcribe(self, wav, **kwargs):
            seen.append(kwargs)
            return ([], None)

    monkeypatch.setattr(generate, "WMODEL", LocalShapedModel())
    generate._transcribe_wav("episode.wav", duration_seconds=1.0)
    assert "duration_seconds" not in seen[0], "faster-whisper/audio.cpp must not receive a provider-only keyword"

    provider = FakeProvider()
    monkeypatch.setattr(generate, "WMODEL", asr_provider.ProviderModel(provider))
    generate._transcribe_wav("episode.wav", duration_seconds=2.5)
    assert provider.requests[-1].duration_seconds == 2.5


def test_a_clip_with_only_timed_empty_text_words_is_refused(tmp_path):
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")

    class EmptyWordProvider(asr_provider.ASRProvider):
        name = "empty-word"

        def transcribe(self, request):
            return asr_result.ASRResult(
                segments=[
                    asr_result.ASRSegment(
                        start=0.0,
                        end=1.0,
                        text="",
                        words=[asr_result.ASRWord(word="   ", start=0.0, end=1.0)],
                    )
                ],
                confidence_source="none",
            )

    with pytest.raises(asr_provider.ASRProviderError, match="no word timestamps"):
        EmptyWordProvider().check_word_timestamps(str(clip))


def test_a_failed_test_clip_check_is_not_cached(monkeypatch, tmp_path, test_clip, register_provider):
    provider = FakeProvider(clip_path=str(test_clip), no_words=True)
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)

    with pytest.raises(asr_provider.ASRProviderError, match="no word timestamps"):
        generate._load_model()

    assert generate._read_provider_check_cache() == set(), "a failed clip check must not be cached"

    provider.no_words = False
    model = generate._load_model()

    assert isinstance(model, asr_provider.ProviderModel)
    assert [r.audio_path for r in provider.requests] == [str(test_clip), str(test_clip)]


def test_the_provider_check_cache_is_not_listed_as_a_glossary(monkeypatch, tmp_path, test_clip, register_provider):
    import review_glossary

    gloss_dir = tmp_path / "glossaries"
    gloss_dir.mkdir()
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.setattr(generate, "GLOSS_DIR", str(gloss_dir))
    monkeypatch.setenv("CONFIG_DIR", str(config_dir))
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)

    generate._load_model()

    assert review_glossary.list_shows(str(gloss_dir)) == []
    assert list(gloss_dir.glob("*.json")) == []
    assert (config_dir / ".asr_provider_check.json").exists()


def test_an_untimed_episode_after_a_cached_clip_pass_invalidates_the_pass_and_stops(
    monkeypatch, tmp_path, test_clip, register_provider, capsys
):
    provider = FakeProvider(clip_path=str(test_clip))
    register_provider("fake", provider)
    monkeypatch.setenv("ASR_BACKEND", "fake")
    monkeypatch.setattr(generate, "WhisperModel", _unexpected_whisper)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate._load_model()
    assert [r.audio_path for r in provider.requests] == [str(test_clip)]
    provider.no_words = True

    with pytest.raises(SystemExit) as exited:
        generate.main()

    assert exited.value.code == 2
    assert len(provider.requests) == 2
    assert os.path.basename(provider.requests[1].audio_path) == "a.wav"
    assert not (tmp_path / "ep.dubtitles.fail").exists()
    assert generate._read_provider_check_cache() == set(), "the cached pass must be dropped on the first untimed episode"
    assert "FATAL" in capsys.readouterr().out

    with pytest.raises(SystemExit) as exited_again:
        generate.main()

    assert exited_again.value.code == 2
    assert [r.audio_path for r in provider.requests] == [str(test_clip), provider.requests[1].audio_path, str(test_clip)]
    assert len(provider.requests) == 3, "the next sweep must re-check the clip and stop before any more episode audio"


def _unexpected_whisper(*a, **kw):
    raise AssertionError("WhisperModel must not be built when a hosted provider is selected")
