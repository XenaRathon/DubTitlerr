"""Story #206: choose what happens when a hosted speech service fails mid-run.

No network, no GPU: fake hosted providers and a fake local faster-whisper model only.
faster_whisper is stubbed before importing generate.py, as the other generate tests do.
"""

import json
import os
import sys
import tempfile
import types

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


def _word_result(cost_usd=None):
    return asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text="hello.",
                avg_logprob=-0.1,
                no_speech_prob=0.01,
                words=[asr_result.ASRWord(word=" hello.", start=0.0, end=1.0, prob=0.9)],
            )
        ],
        confidence_source="whisper",
        cost_usd=cost_usd,
    )


class _LocalWord:
    def __init__(self, text, start, end, prob):
        self.word, self.start, self.end, self.probability = text, start, end, prob


class _LocalSeg:
    def __init__(self, text=" local words.", start=0.0, end=1.0):
        self.text, self.start, self.end = text, start, end
        self.no_speech_prob, self.avg_logprob = 0.01, -0.1
        self.words = [_LocalWord(text, start, end, 0.9)]


class _LocalWhisper:
    instances = []

    def __init__(self, *args, **kwargs):
        self.args = args
        self.kwargs = kwargs
        self.calls = []
        _LocalWhisper.instances.append(self)

    def transcribe(self, wav, **kwargs):
        self.calls.append((wav, kwargs))
        return iter([_LocalSeg()]), object()


class _HostedProvider(asr_provider.ASRProvider):
    name = "failtest"

    def __init__(
        self,
        *,
        clip_path,
        fail_episode=None,
        fail_clip=None,
        untimed_episode=False,
        episode_estimate=0.25,
        clip_estimate=0.1,
        episode_cost_usd=0.01,
    ):
        self.clip_path = clip_path
        self.fail_episode = fail_episode
        self.fail_clip = fail_clip
        self.untimed_episode = untimed_episode
        self.episode_estimate = episode_estimate
        self.clip_estimate = clip_estimate
        self.episode_cost_usd = episode_cost_usd
        self.requests = []

    def estimate_cost(self, request):
        return self.clip_estimate if request.audio_path == self.clip_path else self.episode_estimate

    def transcribe(self, request):
        self.requests.append(request.audio_path)
        if request.audio_path == self.clip_path and self.fail_clip is not None:
            raise self.fail_clip
        if request.audio_path != self.clip_path and self.fail_episode is not None:
            raise self.fail_episode
        if request.audio_path != self.clip_path and self.untimed_episode:
            return asr_result.ASRResult(
                segments=[
                    asr_result.ASRSegment(
                        start=0.0,
                        end=1.0,
                        text="hello.",
                        avg_logprob=-0.1,
                        no_speech_prob=0.01,
                        words=[],
                    )
                ],
                confidence_source="none",
            )
        cost_usd = self.episode_cost_usd if request.audio_path != self.clip_path else 0.01
        return _word_result(cost_usd=cost_usd)


@pytest.fixture(autouse=True)
def _isolated_failure_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0")
    monkeypatch.delenv("ASR_BACKEND", raising=False)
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
    _LocalWhisper.instances = []

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)


@pytest.fixture
def hosted(monkeypatch, tmp_path):
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    monkeypatch.setenv("ASR_BACKEND", "failtest")
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    registered = []

    def _register(provider):
        asr_provider.register_provider("failtest", provider)
        registered.append("failtest")
        return provider

    yield _register
    for name in registered:
        asr_provider.unregister_provider(name)


def _episode(tmp_path, name="ep.mkv"):
    video = tmp_path / name
    video.write_bytes(b"x" * 1000)
    return video


def test_fallback_setting_is_registered_default_off_and_editable():
    entry = settings_registry.REGISTRY["ASR_FALLBACK_TO_LOCAL"]
    assert entry["category"] == "transcription"
    assert entry["type"] == "bool"
    assert entry["default"] is False
    assert entry["editable"] is True and entry["first_wave"] is True
    assert entry["scope"] == ["gen"] and entry["applies"] == "next_show"
    assert "fallback" in entry["help"].lower() and "local" in entry["help"].lower()
    assert settings_registry.validate("ASR_FALLBACK_TO_LOCAL", True) is True
    assert settings_registry.validate("ASR_FALLBACK_TO_LOCAL", False) is False


def test_by_default_a_failed_episode_gets_no_subtitle_is_retried_and_shows_its_reason(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted service busy: out of credit"),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "ERROR ASRProviderError" in out and "out of credit" in out
    assert not os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(stem + ".eng.dubtitles.ass")
    assert not os.path.exists(stem + ".dubtitles.words.json")
    assert not os.path.exists(stem + ".dubtitles.fail"), "the next sweep must retry the episode"
    assert _LocalWhisper.instances == [], "the local model must never be loaded without the setting"
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["exc_type"] == "ASRProviderError" and "out of credit" in crash["msg"]
    stages = common.read_stages(stem)
    assert stages["transcribe"]["outcome"] == "backend-unreachable"
    assert "out of credit" in stages["transcribe"]["detail"]
    assert common.failed_stage(stem) == "transcribe"

    # A later sweep retries it and succeeds once the hosted service is healthy again.
    provider.fail_episode = None
    generate.main()

    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(stem + ".dubtitles.crash.json")
    assert common.failed_stage(stem) is None, "a successful retry clears the failed transcribe record"
    words = json.loads(open(stem + ".dubtitles.words.json").read())
    assert "fallback" not in words


def test_fallback_setting_transcribes_with_local_turbo_and_records_it(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted service busy: out of credit"),
        )
    )
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.setattr(generate, "MODEL", "large-v3-turbo")
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "fallback" in out.lower() and "large-v3-turbo" in out
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert len(_LocalWhisper.instances) == 1
    local = _LocalWhisper.instances[0]
    assert local.args == ("large-v3-turbo",)
    assert local.kwargs["device"] == generate.ASR_DEVICE
    assert local.kwargs["compute_type"] == generate.COMPUTE
    assert len(local.calls) == 1
    assert "duration_seconds" not in local.calls[0][1], "local faster-whisper must not get a provider-only keyword"
    assert provider.requests[0] == str(clip)
    assert os.path.basename(provider.requests[1]) == "a.wav"

    words = json.loads(open(stem + ".dubtitles.words.json").read())
    assert words["fallback"]["used"] is True
    assert words["fallback"]["provider"] == "failtest"
    assert words["fallback"]["backend"] == "faster-whisper"
    assert words["fallback"]["model"] == "large-v3-turbo"
    assert "out of credit" in words["fallback"]["reason"]
    assert words["model"] == "large-v3-turbo"
    assert words["backend"] == "faster-whisper"
    assert common.read_words(stem, expect=generate.decoder_identity()) is None, (
        "a local fallback transcript must not be cached under the hosted provider's identity"
    )
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    assert common.read_words(stem, expect=generate.decoder_identity()) is not None, (
        "a local fallback transcript is cached under the local faster-whisper identity"
    )
    monkeypatch.setenv("ASR_BACKEND", "failtest")
    assert not os.path.exists(stem + ".dubtitles.crash.json")
    assert common.failed_stage(stem) is None
    qc_doc = json.loads(open(stem + ".dubtitles.qc.json").read())
    assert qc_doc["counters"]["asr_fallback"] == 1
    assert any(event.get("reason") == "asr_fallback" for event in qc_doc["events"])


def test_fallback_setting_also_handles_the_monthly_spending_limit(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("monthly ASR spending limit reached"),
            episode_estimate=1.0,
            clip_estimate=0.1,
        )
    )
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0.5")
    monkeypatch.setattr(generate, "MODEL", "large-v3-turbo")
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "FATAL" not in out
    assert "fallback" in out.lower()
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    words = json.loads(open(stem + ".dubtitles.words.json").read())
    assert words["fallback"]["used"] is True
    assert words["fallback"]["provider"] == "failtest"
    assert provider.requests == [str(clip)], "the spending limit refuses the episode request before it is sent"


def test_fallback_setting_handles_a_provider_that_fails_the_setup_check(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), fail_clip=asr_provider.ASRProviderError("provider busy at setup")))
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.setattr(generate, "MODEL", "large-v3-turbo")
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    out = capsys.readouterr().out
    assert "FATAL" not in out
    assert "fallback" in out.lower()
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert provider.requests == [str(clip)]
    words = json.loads(open(stem + ".dubtitles.words.json").read())
    assert words["fallback"]["used"] is True
    assert "provider busy at setup" in words["fallback"]["reason"]


def test_local_backends_are_unaffected_by_the_fallback_setting(monkeypatch, tmp_path):
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.setattr(generate, "MODEL", "large-v3-turbo")
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    assert len(_LocalWhisper.instances) == 1
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    words = json.loads(open(stem + ".dubtitles.words.json").read())
    assert "fallback" not in words
    qc_doc = json.loads(open(stem + ".dubtitles.qc.json").read())
    assert qc_doc["counters"].get("asr_fallback", 0) == 0


def test_a_local_failure_is_never_retried_on_another_model(monkeypatch, tmp_path):
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.delenv("ASR_BACKEND", raising=False)

    class BrokenLocal:
        def __init__(self, *a, **kw):
            raise AssertionError("a second local model must never be constructed")

    monkeypatch.setattr(generate, "WhisperModel", BrokenLocal)

    class BrokenModel:
        def transcribe(self, wav, **kwargs):
            raise ValueError("local decode failed")

    monkeypatch.setattr(generate, "WMODEL", BrokenModel())
    video = _episode(tmp_path)

    with pytest.raises(ValueError, match="local decode failed"):
        generate.process(str(video))


def test_an_untimed_provider_is_not_billed_for_later_episodes_with_fallback_on(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), untimed_episode=True))
    monkeypatch.setenv("ASR_FALLBACK_TO_LOCAL", "1")
    monkeypatch.setattr(generate, "MODEL", "large-v3-turbo")
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    videos = [_episode(tmp_path, f"ep{i}.mkv") for i in range(4)]
    monkeypatch.setattr(sys, "argv", ["generate.py", *[str(v) for v in videos]])

    # Prime the test-clip pass cache so the run sends only episode requests to the hosted provider.
    generate._load_model()
    assert provider.requests == [str(clip)]
    provider.requests.clear()

    generate.main()

    assert len(provider.requests) == 1, "an untimed provider must not be sent later episodes in the same run"
    assert os.path.basename(provider.requests[0]) == "a.wav"
    assert len(_LocalWhisper.instances) == 1
    assert len(_LocalWhisper.instances[0].calls) == 4, "every episode falls back to the local model"
    for video in videos:
        stem = os.path.splitext(str(video))[0]
        assert os.path.exists(stem + ".eng.dubtitles.srt")
        words = json.loads(open(stem + ".dubtitles.words.json").read())
        assert words["fallback"]["used"] is True
        assert words["fallback"]["provider"] == "failtest"
        assert words["model"] == "large-v3-turbo"
        assert words["backend"] == "faster-whisper"
        assert common.failed_stage(stem) is None


def test_a_local_backend_failure_writes_no_transcribe_stage_record(monkeypatch, tmp_path):
    class FailingLocal:
        def __init__(self, *a, **kw):
            pass

        def transcribe(self, wav, **kwargs):
            raise ValueError("bad audio")

    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.setattr(generate, "WhisperModel", FailingLocal)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    generate.main()

    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["exc_type"] == "ValueError" and crash["msg"] == "bad audio"
    assert not os.path.exists(stem + ".dubtitles.fail")
    assert "transcribe" not in common.read_stages(stem), "local failures never wrote a stage record before this change"
    assert common.failed_stage(stem) is None


def test_a_provider_creation_failure_with_the_setting_off_is_fatal_and_never_uses_local(monkeypatch, tmp_path, hosted, capsys):
    def broken_factory():
        raise RuntimeError("provider factory broke")

    hosted(broken_factory)
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    with pytest.raises(SystemExit) as exited:
        generate.main()

    out = capsys.readouterr().out
    assert exited.value.code == 2
    assert "FATAL" in out
    assert _LocalWhisper.instances == [], "the fallback setting is off, so no local model may be loaded"
    assert not os.path.exists(stem + ".eng.dubtitles.srt")


def test_a_batch_spend_limit_with_the_setting_off_still_raises(monkeypatch, tmp_path, hosted):
    hosted(_HostedProvider(clip_path=str(tmp_path / "clip.wav")))
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    td = tempfile.TemporaryDirectory()
    ready = [(str(video), stem, 0, stem + ".dubtitles.fail", str(tmp_path / "a.wav"), 1.0)]
    retried = []

    def spend_limit(wavs):
        raise asr_provider.ASRSpendLimitError("monthly limit reached")

    monkeypatch.setattr(generate, "_transcribe_batch_wavs", spend_limit)
    monkeypatch.setattr(generate, "_transcribe_one_batch_item", lambda item, results: retried.append(item))

    with pytest.raises(asr_provider.ASRSpendLimitError, match="monthly limit reached"):
        generate.process_batch([str(video)], prepared=(td, {}, ready))

    assert retried == [], "with the setting off a batch spend-limit refusal must not retry locally"


def _episode_requests(provider, clip):
    return [path for path in provider.requests if path != str(clip)]


def test_three_billed_failures_pause_the_episode_until_the_crash_record_is_removed(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted speech returned no usable text", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 3
    crash = json.loads(open(crash_path).read())
    assert crash["consecutive_failures"] == 3
    assert crash["msg"] == "hosted speech returned no usable text"
    detail = common.read_stages(stem)["transcribe"]["detail"]
    assert "paused until retried" in detail.lower()
    assert ".dubtitles.crash.json" in detail and "Last error: hosted speech returned no usable text" in detail
    assert not os.path.exists(stem + ".eng.dubtitles.srt")

    import review_server

    assert review_server._status_failure_reason({"stem": stem}) == detail

    generate.main()

    assert len(_episode_requests(provider, clip)) == 3, "a capped episode must not be sent to the hosted service again"

    os.remove(crash_path)
    provider.fail_episode = None
    generate.main()

    assert len(_episode_requests(provider, clip)) == 4, "deleting the crash record forces a retry"
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(crash_path)
    assert common.failed_stage(stem) is None


def test_a_changed_video_starts_the_hosted_failure_count_over(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()
    generate.main()
    assert len(_episode_requests(provider, clip)) == 3

    video.write_bytes(b"z" * 2000)
    generate.main()

    assert len(_episode_requests(provider, clip)) == 4
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["consecutive_failures"] == 1
    assert "paused" not in common.read_stages(stem)["transcribe"]["detail"]


@pytest.mark.parametrize("change", ["prompt", "audio_filter", "provider_model"])
def test_a_changed_speech_setting_starts_the_hosted_failure_count_over(monkeypatch, tmp_path, hosted, change):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()
    generate.main()
    assert len(_episode_requests(provider, clip)) == 3

    if change == "prompt":
        monkeypatch.setattr(generate, "INITIAL_PROMPT", "a different show prompt")
    elif change == "audio_filter":
        monkeypatch.setattr(generate, "AUDIO_FILTER", "")
    else:
        provider.model = "another-model"
    generate.main()

    assert len(_episode_requests(provider, clip)) == 4
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["consecutive_failures"] == 1
    assert "paused" not in common.read_stages(stem)["transcribe"]["detail"]


def test_unbilled_hosted_failures_do_not_count_as_strikes(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    unreachable = asr_provider.ASRProviderError("ASR provider 'failtest' request failed (ConnectionRefusedError)")
    provider = hosted(_HostedProvider(clip_path=str(clip), fail_episode=unreachable))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(4):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 4, "an unreachable service is tried again on the next sweep"
    assert json.loads(open(crash_path).read())["consecutive_failures"] == 0
    assert "paused" not in common.read_stages(stem)["transcribe"]["detail"]

    billed = asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02)
    provider.fail_episode = billed
    generate.main()
    generate.main()
    assert json.loads(open(crash_path).read())["consecutive_failures"] == 2

    provider.fail_episode = asr_provider.ASRProviderError("ASR provider 'failtest' request failed (gaierror)")
    generate.main()
    assert json.loads(open(crash_path).read())["consecutive_failures"] == 2, "an unbilled failure adds no strike"
    assert len(_episode_requests(provider, clip)) == 7

    provider.fail_episode = billed
    generate.main()
    assert len(_episode_requests(provider, clip)) == 8
    crash = json.loads(open(crash_path).read())
    assert crash["consecutive_failures"] == 3
    assert "paused until retried" in common.read_stages(stem)["transcribe"]["detail"].lower()

    generate.main()
    assert len(_episode_requests(provider, clip)) == 8


def test_a_spending_limit_refusal_is_not_a_strike(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    hosted(_HostedProvider(clip_path=str(clip)))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]

    generate._record_episode_failure(str(video), asr_provider.ASRSpendLimitError("monthly ASR spending limit reached"))

    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["consecutive_failures"] == 0
    assert "paused" not in common.read_stages(stem)["transcribe"]["detail"]


def test_local_failures_are_never_capped(monkeypatch, tmp_path):
    class FailingLocal:
        calls = 0

        def __init__(self, *a, **kw):
            pass

        def transcribe(self, wav, **kwargs):
            FailingLocal.calls += 1
            raise ValueError("bad audio")

    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.setattr(generate, "WhisperModel", FailingLocal)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(4):
        generate.main()

    assert FailingLocal.calls == 4, "local transcription keeps its existing retry behaviour"
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert "consecutive_failures" not in crash
    assert common.failed_stage(stem) is None


def test_a_failed_request_that_may_have_billed_still_counts_as_a_strike(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), fail_episode=RuntimeError("connection reset after upload")))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(4):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 3
    assert json.loads(open(stem + ".dubtitles.crash.json").read())["consecutive_failures"] == 3


def test_the_retry_key_matches_before_and_after_the_model_load_for_a_custom_provider(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip)))
    provider.model = "custom-v2"
    video = _episode(tmp_path)
    monkeypatch.setattr(generate, "WMODEL", None)
    before = generate._hosted_retry_key(str(video))
    monkeypatch.setattr(generate, "WMODEL", asr_provider.ProviderModel(provider))
    after = generate._hosted_retry_key(str(video))

    assert before is not None
    assert before == after, "the retry key must not depend on whether WMODEL has been loaded"


def test_the_retry_key_is_identical_in_a_fresh_process_for_a_second_provider(tmp_path):
    import subprocess

    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    video = _episode(tmp_path)
    script = r"""
import json, os, sys, types
fake = types.ModuleType("faster_whisper")
class _W:
    def __init__(self, *a, **k):
        raise AssertionError("no local model")
fake.WhisperModel = _W
sys.modules["faster_whisper"] = fake
sys.path.insert(0, sys.argv[1])
import asr_provider, generate
class OtherProvider(asr_provider.ASRProvider):
    name = "otherhosted"
    model = "other-v3"
    def transcribe(self, request):
        raise AssertionError("not called")
asr_provider.register_provider("otherhosted", OtherProvider())
generate.WMODEL = None
before = generate._hosted_retry_key(sys.argv[2])
generate.WMODEL = asr_provider.ProviderModel(asr_provider.create_provider("otherhosted"))
after = generate._hosted_retry_key(sys.argv[2])
print(json.dumps({"before": before, "after": after}))
"""
    env = dict(os.environ)
    env["ASR_BACKEND"] = "otherhosted"
    env["CONFIG_DIR"] = str(tmp_path / "config")
    out = subprocess.run([sys.executable, "-c", script, repo, str(video)], env=env, capture_output=True, text=True, check=True)
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["before"] is not None
    assert got["before"] == got["after"], got


def test_a_custom_provider_model_keeps_the_cap_without_wmodel_loaded(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    provider.model = "custom-v2"
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()
    assert len(_episode_requests(provider, clip)) == 3

    monkeypatch.setattr(generate, "WMODEL", None)
    assert generate._hosted_retry_capped(stem, str(video)) is True, "a fresh sweep must see the cap before loading the model"
    created = []
    real_create = asr_provider.create_provider
    monkeypatch.setattr(asr_provider, "create_provider", lambda name: created.append(name) or real_create(name))
    generate.main()
    assert created == [], "a capped episode must not create the provider or load the model"
    assert len(_episode_requests(provider, clip)) == 3


def test_the_crash_record_is_written_with_write_json_atomic(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    hosted(_HostedProvider(clip_path=str(clip)))
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    written = []
    real_write = common.write_json_atomic

    def spy(path, obj, **kwargs):
        written.append(path)
        return real_write(path, obj, **kwargs)

    monkeypatch.setattr(common, "write_json_atomic", spy)
    generate._record_episode_failure(str(video), asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02))

    assert crash_path in written, written
    doc = json.loads(open(crash_path).read())
    assert doc["msg"] == "hosted reply refused"
    assert doc["consecutive_failures"] == 1


# --- Round 3: a failure after a billed transcription, and type/field classification -------


def test_a_text_stage_failure_after_a_billed_transcription_counts_as_a_strike(monkeypatch, tmp_path, hosted, capsys):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip)))  # succeeds, billed at cost_usd=0.01
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)

    def boom(*args, **kwargs):
        raise ValueError("text stage exploded")

    monkeypatch.setattr(generate, "text_stages", boom)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 3
    crash = json.loads(open(crash_path).read())
    assert crash["consecutive_failures"] == 3
    detail = common.read_stages(stem)["transcribe"]["detail"]
    assert "paused until retried" in detail.lower()
    assert "text stage exploded" in detail

    generate.main()
    assert len(_episode_requests(provider, clip)) == 3, "a capped episode must not be re-billed"


def test_a_repetition_loop_message_that_mentions_a_limit_is_still_billed():
    e = asr_provider.ASRProviderError("Gemini repeated a line: Time is up, the limit reached!")
    assert generate._hosted_failure_billed(e) is True


def test_a_word_check_tag_is_not_treated_as_an_unbilled_marker():
    e = asr_provider.ASRProviderError("Gemini returned untimed text alongside timed words; tag [timeout]")
    assert generate._hosted_failure_billed(e) is True


def test_a_read_timeout_after_send_counts_as_a_possible_bill():
    e = asr_provider.ASRProviderError("ASR provider 'gemini' request failed (TimeoutError)")
    assert generate._hosted_failure_billed(e) is True


@pytest.mark.parametrize(
    "message",
    [
        "ASR provider 'gemini' has no API key",
        "ASR provider 'gemini' needs an API key: set the environment variable GEMINI_KEY",
        "ASR provider 'gemini' audio file not found",
        "Gemini mp3 audio encode failed: no ffmpeg",
        "Gemini chunk request (2000000 bytes) exceeds the 1048576 byte inline cap",
    ],
)
def test_a_pre_request_refusal_is_not_a_strike(message):
    assert generate._hosted_failure_billed(asr_provider.ASRProviderError(message)) is False


def test_an_error_reply_from_the_service_counts_as_a_strike():
    e = asr_provider.ASRProviderError("Gemini API request failed (HTTP 503): overloaded")
    assert generate._hosted_failure_billed(e) is True


def test_a_spending_limit_error_is_never_a_strike():
    assert generate._hosted_failure_billed(asr_provider.ASRSpendLimitError("monthly limit reached")) is False


def test_a_non_provider_error_is_never_a_strike():
    assert generate._hosted_failure_billed(ValueError("bad audio")) is False


def test_a_same_size_replacement_video_starts_the_count_over(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()
    assert len(_episode_requests(provider, clip)) == 3

    st = video.stat()
    os.utime(video, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))  # same size, new mtime
    generate.main()

    assert len(_episode_requests(provider, clip)) == 4
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["consecutive_failures"] == 1


@pytest.mark.parametrize("change", ["beam_size", "api_key_env"])
def test_a_changed_retry_setting_starts_the_count_over(monkeypatch, tmp_path, hosted, change):
    clip = tmp_path / "clip.wav"
    provider = hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()
    assert len(_episode_requests(provider, clip)) == 3

    if change == "beam_size":
        monkeypatch.setenv("WHISPER_BEAM_SIZE", "5")
    else:
        monkeypatch.setenv("ASR_API_KEY_ENV", "OTHER_ASR_KEY")
    generate.main()

    assert len(_episode_requests(provider, clip)) == 4
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert crash["consecutive_failures"] == 1


def test_preflight_video_reports_a_capped_episode(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    hosted(
        _HostedProvider(
            clip_path=str(clip),
            fail_episode=asr_provider.ASRProviderError("hosted reply refused", cost_usd=0.02),
        )
    )
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()

    assert generate._preflight_video(str(video)) == "hosted-retry-capped"


# --- Round 4: an unknown hosted cost still counts as billed --------------------------------


def test_a_text_stage_failure_after_a_hosted_result_with_unknown_cost_counts_as_a_strike(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), episode_cost_usd=None))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)

    def boom(*args, **kwargs):
        raise ValueError("text stage exploded")

    monkeypatch.setattr(generate, "text_stages", boom)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 3
    crash = json.loads(open(crash_path).read())
    assert crash["consecutive_failures"] == 3
    detail = common.read_stages(stem)["transcribe"]["detail"]
    assert "paused until retried" in detail.lower()

    generate.main()
    assert len(_episode_requests(provider, clip)) == 3, "an unknown hosted cost still caps after three strikes"


def test_an_explicit_zero_cost_hosted_result_is_not_counted_as_billed(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), episode_cost_usd=0.0))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)

    def boom(*args, **kwargs):
        raise ValueError("text stage exploded")

    monkeypatch.setattr(generate, "text_stages", boom)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(3):
        generate.main()

    assert len(_episode_requests(provider, clip)) == 3, "an explicit zero cost never reaches the retry cap"
    crash = json.loads(open(stem + ".dubtitles.crash.json").read())
    assert "consecutive_failures" not in crash


def test_an_unknown_cost_result_is_billed_only_without_local_fallback(tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    hosted(_HostedProvider(clip_path=str(clip)))

    assert generate._result_billed(_word_result(cost_usd=None), fallback=None) is True
    assert generate._result_billed(_word_result(cost_usd=None), fallback={"used": True}) is False
    assert generate._result_billed(_word_result(cost_usd=0.0), fallback=None) is False


def test_a_local_unknown_cost_result_is_not_billed(monkeypatch):
    monkeypatch.delenv("ASR_BACKEND", raising=False)

    assert generate._result_billed(_word_result(cost_usd=None), fallback=None) is False


def test_an_untimed_episode_counts_three_billed_strikes_and_then_stays_capped(monkeypatch, tmp_path, hosted):
    clip = tmp_path / "clip.wav"
    provider = hosted(_HostedProvider(clip_path=str(clip), untimed_episode=True))
    monkeypatch.setattr(generate, "WhisperModel", _LocalWhisper)
    video = _episode(tmp_path)
    stem = os.path.splitext(str(video))[0]
    crash_path = stem + ".dubtitles.crash.json"
    monkeypatch.setattr(sys, "argv", ["generate.py", str(video)])

    for _ in range(generate.HOSTED_RETRY_LIMIT):
        with pytest.raises(SystemExit) as exited:
            generate.main()
        assert exited.value.code == 2

    assert len(_episode_requests(provider, clip)) == generate.HOSTED_RETRY_LIMIT
    crash = json.loads(open(crash_path).read())
    assert crash["consecutive_failures"] == generate.HOSTED_RETRY_LIMIT

    before = list(provider.requests)
    generate.main()
    assert provider.requests == before, "a capped untimed episode must not be sent again"
