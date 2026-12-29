"""Story #205: monthly spending limit and cost estimate for hosted speech services.

Only a fake provider runs here: no network, no GPU, no real service. The ledger lives under
a per-test CONFIG_DIR so no test touches /config.
"""

import calendar
import multiprocessing
import os
import ssl
import sys
import tempfile
import threading
import time
import types
import urllib.error

import pytest

if "faster_whisper" not in sys.modules:
    _fake_whisper = types.ModuleType("faster_whisper")

    class _UnusedWhisperModel:
        def __init__(self, *a, **kw):
            raise AssertionError("WhisperModel must not be instantiated by these tests")

    _fake_whisper.WhisperModel = _UnusedWhisperModel
    sys.modules["faster_whisper"] = _fake_whisper

import asr_provider  # noqa: E402
import asr_result  # noqa: E402
import generate  # noqa: E402
import settings_registry  # noqa: E402


def _word_result(cost_usd=None):
    return asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text="hello.",
                words=[asr_result.ASRWord(word="hello.", start=0.0, end=1.0, prob=None)],
            )
        ],
        confidence_source="none",
        cost_usd=cost_usd,
    )


class PricedProvider(asr_provider.ASRProvider):
    name = "priced"

    def __init__(self, *, estimate=1.0, cost_usd=None, fail=False, delay=0.0):
        self.estimate = estimate
        self.cost_usd = cost_usd
        self.fail = fail
        self.delay = delay
        self.calls = []

    def estimate_cost(self, request):
        return self.estimate

    def transcribe(self, request):
        self.calls.append(request.audio_path)
        if self.delay:
            time.sleep(self.delay)
        if self.fail and not request.audio_path.endswith("clip.wav"):
            raise RuntimeError("network broke after upload")
        return _word_result(self.cost_usd)


class UnknownPriceProvider(asr_provider.ASRProvider):
    name = "unknown"

    def __init__(self):
        self.calls = []

    def transcribe(self, request):
        self.calls.append(request.audio_path)
        return _word_result()


@pytest.fixture(autouse=True)
def _isolated_spend_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv("ASR_MONTHLY_LIMIT_USD", raising=False)
    monkeypatch.delenv("ASR_BACKEND", raising=False)


def test_monthly_limit_setting_defaults_to_five_and_is_editable():
    entry = settings_registry.REGISTRY["ASR_MONTHLY_LIMIT_USD"]
    assert entry["category"] == "transcription"
    assert entry["type"] == "float"
    assert entry["default"] == 5.0
    assert entry["editable"] is True and entry["first_wave"] is True
    assert entry["scope"] == ["gen"] and entry["applies"] == "next_show"
    assert entry["min"] == 0
    assert "0" in entry["help"] and "off" in entry["help"].lower()
    assert settings_registry.validate("ASR_MONTHLY_LIMIT_USD", 0) == 0.0
    assert settings_registry.validate("ASR_MONTHLY_LIMIT_USD", 12.5) == 12.5
    with pytest.raises(settings_registry.Invalid):
        settings_registry.validate("ASR_MONTHLY_LIMIT_USD", -1)


def test_monthly_limit_can_be_changed_or_turned_off_through_settings_api(monkeypatch, tmp_path):
    import review_auth
    import settings_api
    import settings_store

    monkeypatch.setattr(review_auth, "auth_on", lambda: True)
    monkeypatch.setattr(review_auth, "setup_required", lambda: False)
    env = {"CONFIG_DIR": str(tmp_path / "cfg"), "EFFECTIVE_ENV_FILE": str(tmp_path / "eff.env")}
    assert settings_api.handle("GET", "/api/settings", environ=env)[1]["values"]["ASR_MONTHLY_LIMIT_USD"]["value"] == 5.0
    revision = settings_store.load(env).rev
    status, payload = settings_api.handle(
        "PUT",
        "/api/settings",
        {"values": {"ASR_MONTHLY_LIMIT_USD": 0}, "revision": revision},
        environ=env,
    )
    assert status == 200 and payload["changed"] == ["ASR_MONTHLY_LIMIT_USD"]
    assert settings_api.handle("GET", "/api/settings", environ=env)[1]["values"]["ASR_MONTHLY_LIMIT_USD"]["value"] == 0.0


def test_requests_stop_at_the_monthly_limit_and_the_ledger_survives_restart(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "2.0")
    provider = PricedProvider(estimate=1.0)
    model = asr_provider.ProviderModel(provider)
    model.transcribe("a.wav")
    model.transcribe("b.wav")
    assert provider.calls == ["a.wav", "b.wav"]
    assert spend_ledger.monthly_spend_usd() == 2.0

    with pytest.raises(asr_provider.ASRProviderError) as refused:
        model.transcribe("c.wav")
    message = str(refused.value).lower()
    assert "limit" in message and "2.00" in message
    assert provider.calls == ["a.wav", "b.wav"], "no request is sent over the limit"

    # Restart: a brand-new provider/model reading the same ledger still refuses.
    restarted_provider = PricedProvider(estimate=1.0)
    restarted_model = asr_provider.ProviderModel(restarted_provider)
    with pytest.raises(asr_provider.ASRProviderError):
        restarted_model.transcribe("d.wav")
    assert restarted_provider.calls == []
    assert spend_ledger.monthly_spend_usd() == 2.0


def test_the_monthly_limit_rolls_over_to_a_new_month(monkeypatch):
    import spend_ledger

    january = calendar.timegm((2026, 1, 15, 12, 0, 0, 0, 0, 0))
    february = calendar.timegm((2026, 2, 15, 12, 0, 0, 0, 0, 0))
    monkeypatch.setattr(spend_ledger, "_now", lambda: january)
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    provider = PricedProvider(estimate=1.0)
    model = asr_provider.ProviderModel(provider)
    model.transcribe("jan.wav")
    with pytest.raises(asr_provider.ASRProviderError):
        model.transcribe("jan2.wav")
    assert spend_ledger.monthly_spend_usd() == 1.0

    monkeypatch.setattr(spend_ledger, "_now", lambda: february)
    february_provider = PricedProvider(estimate=1.0)
    asr_provider.ProviderModel(february_provider).transcribe("feb.wav")
    assert february_provider.calls == ["feb.wav"]
    assert spend_ledger.monthly_spend_usd() == 1.0
    assert spend_ledger.monthly_spend_usd(now=january) == 1.0


def test_concurrent_loops_cannot_spend_past_the_limit(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    provider = PricedProvider(estimate=1.0, delay=0.15)
    model = asr_provider.ProviderModel(provider)
    barrier = threading.Barrier(4)
    succeeded, refused = [], []

    def run(name):
        barrier.wait(timeout=5)
        try:
            model.transcribe(name)
            succeeded.append(name)
        except asr_provider.ASRProviderError as exc:
            refused.append(str(exc))

    threads = [threading.Thread(target=run, args=(f"{i}.wav",)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert len(succeeded) == 1 and len(refused) == 3
    assert len(provider.calls) == 1
    assert spend_ledger.monthly_spend_usd() == 1.0


def test_failed_requests_and_the_setup_clip_count_toward_the_limit(monkeypatch, tmp_path):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "2.0")
    provider = PricedProvider(estimate=1.0, fail=True)
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    provider.check_word_timestamps(str(clip), duration_seconds=1.0)
    assert spend_ledger.monthly_spend_usd() == 1.0, "the setup test clip was billed"

    with pytest.raises(asr_provider.ASRProviderError) as failed:
        provider.run(asr_provider.ASRRequest(audio_path="episode.wav"))
    assert "request failed" in str(failed.value)
    assert spend_ledger.monthly_spend_usd() == 2.0, "a failed request that may be billed still counts"

    calls_before = list(provider.calls)
    with pytest.raises(asr_provider.ASRProviderError, match="limit"):
        provider.run(asr_provider.ASRRequest(audio_path="episode2.wav"))
    assert provider.calls == calls_before, "the retry was refused before any request was sent"


def test_a_successful_result_replaces_the_reservation_with_its_reported_cost(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "5.0")
    provider = PricedProvider(estimate=0.5, cost_usd=0.01)
    asr_provider.ProviderModel(provider).transcribe("episode.wav")
    assert provider.calls == ["episode.wav"]
    assert spend_ledger.monthly_spend_usd() == pytest.approx(0.01)


def test_a_service_with_no_known_price_requires_the_limit_to_be_turned_off(monkeypatch, tmp_path):
    provider = UnknownPriceProvider()
    model = asr_provider.ProviderModel(provider)
    with pytest.raises(asr_provider.ASRProviderError) as refused:
        model.transcribe("episode.wav")
    message = str(refused.value)
    lowered = message.lower()
    assert "no known price" in lowered
    assert "cannot enforce" in lowered
    assert "ASR_MONTHLY_LIMIT_USD" in message
    assert "0" in message and "turn" in lowered
    assert provider.calls == []

    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    with pytest.raises(asr_provider.ASRProviderError):
        provider.check_word_timestamps(str(clip), duration_seconds=1.0)
    assert provider.calls == [], "the setup clip is refused before it is sent too"

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0")
    allowed = UnknownPriceProvider()
    asr_provider.ProviderModel(allowed).transcribe("episode.wav")
    assert allowed.calls == ["episode.wav"]


def test_before_a_sweep_the_log_shows_estimated_cost_and_how_many_episodes_fit(monkeypatch, capsys):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    monkeypatch.setattr(generate, "media_duration", lambda path: 10.0)
    provider = PricedProvider(estimate=0.25)
    generate._log_asr_sweep_estimate(provider, [f"/media/ep{i}.mkv" for i in range(1, 6)])
    out = capsys.readouterr().out
    assert "estimated cost $1.25" in out
    assert "4 of 5 episodes fit under the limit" in out
    assert "spent $0.00 of $1.00" in out

    asr_provider.ProviderModel(PricedProvider(estimate=0.5)).transcribe("spent.wav")
    generate._log_asr_sweep_estimate(provider, ["/media/a.mkv", "/media/b.mkv", "/media/c.mkv"])
    out = capsys.readouterr().out
    assert "estimated cost $0.75" in out
    assert "spent $0.50 of $1.00" in out
    assert "2 of 3 episodes fit under the limit" in out
    assert spend_ledger.monthly_spend_usd() == 0.5


def test_before_a_sweep_the_log_says_when_the_limit_cannot_be_enforced(capsys):
    generate._log_asr_sweep_estimate(UnknownPriceProvider(), ["/media/a.mkv", "/media/b.mkv"])
    out = capsys.readouterr().out
    assert "no known price" in out.lower()
    assert "cannot enforce" in out.lower()
    assert "ASR_MONTHLY_LIMIT_USD" in out and "0" in out
    assert "estimated cost unknown" in out.lower()


def test_main_logs_the_sweep_estimate_before_transcribing(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ASR_BACKEND", "priced")
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    monkeypatch.setattr(generate, "media_duration", lambda path: 10.0)
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    provider = PricedProvider(estimate=0.25)
    asr_provider.register_provider("priced", provider)
    try:
        videos = []
        for i in range(5):
            video = tmp_path / f"ep{i}.mkv"
            video.write_bytes(b"x" * 1000)
            videos.append(video)
        monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: (_ for _ in ()).throw(AssertionError("local")))
        monkeypatch.setattr(generate, "load_glossary", lambda: None)
        monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "glossaries"))
        monkeypatch.setattr(generate, "GLOSS", {"show": "show"})
        # Real process() triggers lazy model/provider setup after preflight; emulate that here.
        monkeypatch.setattr(generate, "process", lambda video: generate._ensure_model_loaded() or "ok")
        monkeypatch.setattr(sys, "argv", ["generate.py", *[str(video) for video in videos]])

        generate.main()
    finally:
        asr_provider.unregister_provider("priced")

    out = capsys.readouterr().out
    assert "hosted ASR sweep estimate" in out
    assert "estimated cost $1.25" in out
    assert "4 of 5 episodes fit under the limit" in out
    assert "FATAL" not in out


def test_local_backends_never_use_the_spend_ledger(monkeypatch):
    import spend_ledger

    class FakeWhisper:
        def __init__(self, *a, **kw):
            self.args = (a, kw)

    monkeypatch.setattr(generate, "WhisperModel", FakeWhisper)
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    model = generate._load_model()
    assert isinstance(model, FakeWhisper)
    assert spend_ledger.monthly_spend_usd() == 0.0
    assert not os.path.exists(spend_ledger.ledger_path())


def test_audio_cpp_backend_never_uses_the_spend_ledger(monkeypatch):
    import spend_ledger

    class FakeAudioCpp:
        def __init__(self, *a, **kw):
            self.args = (a, kw)

    fake = types.ModuleType("asr_audiocpp")
    fake.AudioCppModel = FakeAudioCpp
    monkeypatch.setitem(sys.modules, "asr_audiocpp", fake)
    monkeypatch.setenv("ASR_BACKEND", "audio.cpp")
    model = generate._load_model()
    assert isinstance(model, FakeAudioCpp)
    assert spend_ledger.monthly_spend_usd() == 0.0
    assert not os.path.exists(spend_ledger.ledger_path())


class DurationPricedProvider(asr_provider.ASRProvider):
    name = "duration-priced"

    def __init__(self, clip_path=None, episode_estimate=0.5, clip_estimate=0.1, cost_usd=None):
        self.clip_path = clip_path
        self.episode_estimate = episode_estimate
        self.clip_estimate = clip_estimate
        self.cost_usd = cost_usd
        self.seen_durations = []
        self.calls = []

    def estimate_cost(self, request):
        self.seen_durations.append(request.duration_seconds)
        if self.clip_path and request.audio_path == self.clip_path:
            return self.clip_estimate
        if request.duration_seconds is None:
            return None
        return self.episode_estimate

    def transcribe(self, request):
        self.calls.append(request.audio_path)
        if request.audio_path == self.clip_path:
            return _word_result(cost_usd=self.cost_usd)
        return _word_result(cost_usd=self.cost_usd)


def test_sweep_estimate_uses_real_audio_duration(monkeypatch, capsys):
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    monkeypatch.setattr(generate, "media_duration", lambda path: 10.0 if path.endswith("a.mkv") else 20.0)
    provider = DurationPricedProvider()
    provider.estimate_cost = lambda request: None if request.duration_seconds is None else request.duration_seconds * 0.05
    seen = []
    real_estimate = provider.estimate_cost

    def recording(request):
        seen.append(request.duration_seconds)
        return real_estimate(request)

    provider.estimate_cost = recording
    generate._log_asr_sweep_estimate(provider, ["/media/a.mkv", "/media/b.mkv"])
    out = capsys.readouterr().out
    assert seen == [10.0, 20.0]
    assert "estimated cost $1.50" in out
    assert "1 of 2 episodes fit under the limit" in out


def test_mid_sweep_limit_refusal_stops_the_sweep_and_marks_nothing_failed(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ASR_BACKEND", "priced")
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0.35")
    clip = tmp_path / "clip.wav"
    clip.write_bytes(b"RIFF-fake-clip")
    monkeypatch.setenv("ASR_PROVIDER_TEST_CLIP", str(clip))
    provider = DurationPricedProvider(clip_path=str(clip), episode_estimate=0.5, clip_estimate=0.1, cost_usd=0.1)
    asr_provider.register_provider("priced", provider)
    try:
        videos = []
        for i in range(2):
            video = tmp_path / f"ep{i}.mkv"
            video.write_bytes(b"x" * 1000)
            videos.append(video)
        extracted = []
        failures = []

        def fake_extract(video, idx, wav):
            extracted.append(os.path.basename(video))
            with open(wav, "wb") as f:
                f.write(b"RIFF")
            return True

        monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: (_ for _ in ()).throw(AssertionError("local")))
        monkeypatch.setattr(generate, "load_glossary", lambda: None)
        monkeypatch.setattr(generate, "eng_audio_index", lambda video: 0)
        monkeypatch.setattr(generate, "media_duration", lambda path: 1.0)
        monkeypatch.setattr(generate, "extract_wav", fake_extract)
        monkeypatch.setattr(generate, "_record_episode_failure", lambda video, exc: failures.append(video))
        monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "glossaries"))
        monkeypatch.setattr(generate, "GLOSS", {"show": "show"})
        monkeypatch.setattr(sys, "argv", ["generate.py", *[str(video) for video in videos]])

        with pytest.raises(SystemExit) as exited:
            generate.main()
    finally:
        asr_provider.unregister_provider("priced")

    out = capsys.readouterr().out
    assert exited.value.code == 2
    assert extracted == ["ep0.mkv"], "later episodes are not extracted after the limit is hit"
    assert failures == [], "nothing is marked failed"
    assert provider.calls == [str(clip)], "no episode request was sent"
    assert "FATAL" in out and "limit" in out.lower()
    assert out.count("limit") >= 1
    for video in videos:
        stem = os.path.splitext(str(video))[0]
        assert not os.path.exists(stem + ".dubtitles.fail")
        assert not os.path.exists(stem + ".dubtitles.crash.json")


def test_a_ledger_write_failure_after_a_billed_call_returns_the_result_and_keeps_the_reservation(monkeypatch, capsys):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "5.0")
    provider = PricedProvider(estimate=0.5, cost_usd=0.01)
    real_write = spend_ledger._write_ledger
    writes = []

    def flaky_write(path, ledger):
        writes.append(path)
        if len(writes) > 1:
            raise spend_ledger.SpendLimitError("disk full after upload")
        return real_write(path, ledger)

    monkeypatch.setattr(spend_ledger, "_write_ledger", flaky_write)
    result = asr_provider.ProviderModel(provider).transcribe("episode.wav")

    out = capsys.readouterr().out
    assert result.segments[0].words[0].word == "hello."
    assert provider.calls == ["episode.wav"]
    assert len(writes) == 2, "reserve wrote once and settle attempted once"
    assert spend_ledger.monthly_spend_usd() == 0.5, "the durable estimated reservation is not lost"
    assert "WARNING" in out and "ledger" in out.lower()


def test_cost_usd_zero_or_non_numeric_is_not_believed_and_never_erases_the_reservation(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "5.0")
    provider = PricedProvider(estimate=2.0, cost_usd=0.0)
    asr_provider.ProviderModel(provider).transcribe("zero-cost.wav")
    assert spend_ledger.monthly_spend_usd() == 2.0, "cost_usd=0.0 means unknown, never zero spend"

    with spend_ledger._locked(spend_ledger.ledger_path()):
        ledger = spend_ledger._read_ledger(spend_ledger.ledger_path())
        first_id = ledger["entries"][0]["id"]
    spend_ledger.settle(first_id, cost_usd="0.5")
    assert spend_ledger.monthly_spend_usd() == 2.0, "a numeric string is not a reported cost"

    bad_provider = PricedProvider(estimate="0.5", cost_usd=None)
    with pytest.raises(asr_provider.ASRProviderError):
        asr_provider.ProviderModel(bad_provider).transcribe("bad-estimate.wav")
    assert bad_provider.calls == []


def _reserve_in_separate_process(path, now, count, barrier, queue):
    import spend_ledger

    barrier.wait(timeout=15)
    accepted = 0
    refused = 0
    for _ in range(count):
        try:
            spend_ledger.reserve("priced", 0.01, now=now, path=path)
            accepted += 1
        except spend_ledger.SpendLimitError:
            refused += 1
    queue.put((accepted, refused))


def test_cross_process_loops_cannot_spend_past_the_limit(monkeypatch):
    """Separate processes (not threads) must serialise the ledger through flock."""
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    january = calendar.timegm((2026, 1, 15, 12, 0, 0, 0, 0, 0))
    path = spend_ledger.ledger_path()
    workers = 6
    attempts = 60
    ctx = multiprocessing.get_context("fork")
    barrier = ctx.Barrier(workers)
    queue = ctx.Queue()
    processes = [
        ctx.Process(target=_reserve_in_separate_process, args=(path, january, attempts, barrier, queue)) for _ in range(workers)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(timeout=30)
    assert all(process.exitcode == 0 for process in processes), [process.exitcode for process in processes]
    results = [queue.get(timeout=5) for _ in range(workers)]
    queue.close()
    accepted = sum(item[0] for item in results)
    refused = sum(item[1] for item in results)
    assert accepted == 100, f"accepted {accepted} reservations against a $1.00 limit at $0.01 each"
    assert refused == workers * attempts - accepted
    spent = spend_ledger.monthly_spend_usd(now=january, path=path)
    assert spent <= 1.0 + 1e-9
    with spend_ledger._locked(path):
        ledger = spend_ledger._read_ledger(path)
    entries = [entry for entry in ledger["entries"] if entry.get("month") == "2026-01"]
    assert len(entries) == accepted, "every accepted request has exactly one ledger entry"
    assert spent == pytest.approx(accepted * 0.01)


def test_an_unreadable_or_invalid_ledger_refuses_instead_of_resetting_spend(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    path = spend_ledger.ledger_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("{not json")
    provider = PricedProvider(estimate=0.5)
    with pytest.raises(asr_provider.ASRProviderError, match="ledger"):
        asr_provider.ProviderModel(provider).transcribe("corrupt.wav")
    assert provider.calls == []
    with open(path, encoding="utf-8") as f:
        assert f.read() == "{not json", "a corrupt ledger is left intact, never reset to $0"

    with open(path, "w", encoding="utf-8") as f:
        f.write('{"version": 1, "entries": "not a list"}')
    with pytest.raises(asr_provider.ASRProviderError, match="invalid shape"):
        asr_provider.ProviderModel(provider).transcribe("shape.wav")
    assert provider.calls == []
    with open(path, encoding="utf-8") as f:
        assert f.read() == '{"version": 1, "entries": "not a list"}'

    os.unlink(path)
    os.mkdir(path)  # opening a directory raises OSError: unreadable ledger
    with pytest.raises(asr_provider.ASRProviderError, match="unreadable"):
        asr_provider.ProviderModel(provider).transcribe("unreadable.wav")
    assert provider.calls == []


def test_batch_path_stops_the_sweep_on_the_spending_limit(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    vids = []
    for i in range(4):
        video = tmp_path / f"ep{i}.mkv"
        video.write_bytes(b"x" * 1000)
        vids.append(str(video))
    markers = [os.path.splitext(v)[0] + ".dubtitles.fail" for v in vids]
    for marker in markers:
        open(marker, "w").close()
    prepared_batches = []
    calls = []
    failures = []

    def fake_prepare(batch):
        prepared_batches.append([os.path.basename(v) for v in batch])
        return tempfile.TemporaryDirectory(prefix="spend-batch-"), {}, []

    def fake_process_batch(batch, *, prepared=None):
        calls.append([os.path.basename(v) for v in batch])
        raise asr_provider.ASRSpendLimitError("monthly ASR spending limit reached")

    monkeypatch.setattr(generate, "_prepare_batch", fake_prepare)
    monkeypatch.setattr(generate, "process_batch", fake_process_batch)
    monkeypatch.setattr(generate, "_run_status", lambda v, sweep: None)
    monkeypatch.setattr(generate, "_record_episode_failure", lambda v, exc: failures.append(v))

    with pytest.raises(SystemExit) as exited:
        generate._batch_transcribe(vids, 2, "")

    out = capsys.readouterr().out
    assert exited.value.code == 2
    assert calls == [["ep0.mkv", "ep1.mkv"]], "later batches are not processed after the limit is hit"
    assert failures == [], "nothing is marked failed"
    assert not os.path.exists(markers[0]) and not os.path.exists(markers[1])
    assert os.path.exists(markers[2]) and os.path.exists(markers[3])
    assert "FATAL" in out and "limit" in out.lower()


def test_a_zero_estimate_is_treated_as_unknown_while_the_limit_is_on(monkeypatch):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")
    provider = PricedProvider(estimate=0.0)
    with pytest.raises(asr_provider.ASRProviderError) as refused:
        asr_provider.ProviderModel(provider).transcribe("zero-estimate.wav")
    message = str(refused.value).lower()
    assert "no known price" in message and "cannot enforce" in message
    assert provider.calls == []
    assert spend_ledger.monthly_spend_usd() == 0.0
    assert not os.path.exists(spend_ledger.ledger_path()), "no zero-dollar reservation is written"

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "0")
    allowed = PricedProvider(estimate=0.0)
    asr_provider.ProviderModel(allowed).transcribe("free.wav")
    assert allowed.calls == ["free.wav"]
    assert spend_ledger.monthly_spend_usd() == 0.0


def test_provider_contract_documents_no_internal_retries():
    doc = " ".join((asr_provider.ASRProvider.__doc__ or "").split()).lower()
    assert "retry" in doc and "run()" in doc


@pytest.mark.parametrize(
    "message",
    [
        "Gemini mp3 audio encode failed: no ffmpeg",
        "Gemini chunk request (2000000 bytes) exceeds the 1048576 byte inline cap",
        "ASR provider 'priced' request failed (ConnectionRefusedError)",
        "ASR provider 'priced' request failed (gaierror)",
        "ASR provider 'priced' has no API key",
        "ASR provider 'priced' audio file not found",
    ],
)
def test_unbilled_provider_failures_release_their_reservation(monkeypatch, message):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")

    class RefusingProvider(PricedProvider):
        def __init__(self):
            super().__init__(estimate=1.0)

        def transcribe(self, request):
            self.calls.append(request.audio_path)
            raise asr_provider.ASRProviderError(message)

    provider = RefusingProvider()
    with pytest.raises(asr_provider.ASRProviderError):
        provider.run(asr_provider.ASRRequest(audio_path="episode.wav"))

    assert spend_ledger.monthly_spend_usd() == 0.0, "an unbilled refusal must not reduce the monthly limit"

    ok = PricedProvider(estimate=1.0, cost_usd=0.5)
    asr_provider.ProviderModel(ok).transcribe("episode2.wav")
    assert ok.calls == ["episode2.wav"], "the released reservation leaves room for the next request"
    assert spend_ledger.monthly_spend_usd() == pytest.approx(0.5)


@pytest.mark.parametrize(
    "failure",
    [
        asr_provider.ASRProviderError("hosted reply refused"),
        asr_provider.ASRProviderError("Gemini API request failed (HTTP 429): quota exhausted"),
        asr_provider.ASRProviderError("Gemini API request failed (HTTP 503): overloaded"),
        ConnectionResetError(),
        ConnectionAbortedError(),
        ConnectionError(),
        OSError(),
        ssl.SSLError(),
        urllib.error.URLError(ConnectionResetError()),
        TimeoutError(),
    ],
    ids=repr,
)
def test_an_unknown_cost_provider_failure_keeps_its_reservation(monkeypatch, failure):
    import spend_ledger

    monkeypatch.setenv("ASR_MONTHLY_LIMIT_USD", "1.0")

    class UnknownCostFailureProvider(PricedProvider):
        def __init__(self):
            super().__init__(estimate=1.0)

        def transcribe(self, request):
            self.calls.append(request.audio_path)
            raise failure

    provider = UnknownCostFailureProvider()
    with pytest.raises(asr_provider.ASRProviderError):
        provider.run(asr_provider.ASRRequest(audio_path="episode.wav"))

    assert spend_ledger.monthly_spend_usd() == 1.0, "an unknown-cost failure keeps the estimate"
    with pytest.raises(asr_provider.ASRProviderError, match="limit"):
        PricedProvider(estimate=0.01).run(asr_provider.ASRRequest(audio_path="episode2.wav"))
