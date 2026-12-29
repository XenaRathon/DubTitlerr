import json
import os
import subprocess
import sys
import types
from unittest.mock import patch

import pytest

import asr_audiocpp
import asr_provider


def _stub_faster_whisper():
    """generate.py does `from faster_whisper import WhisperModel` at module scope; that package is not installed
    in the dev venv, so stub it before importing generate (a real instantiation in these tests is a bug)."""
    if "faster_whisper" in sys.modules:
        return
    fake = types.ModuleType("faster_whisper")

    class _UnusedWhisperModel:
        def __init__(self, *a, **kw):
            raise AssertionError("WhisperModel must never be instantiated by these tests")

    fake.WhisperModel = _UnusedWhisperModel
    sys.modules["faster_whisper"] = fake


_stub_faster_whisper()
import common  # noqa: E402
import generate  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_parse_audiocpp_words_splits_on_pause_and_sentence_end():
    data = [
        {"start_sample": 16000, "end_sample": 24000, "word": "Hello.", "confidence": 0},
        {"start_sample": 25600, "end_sample": 32000, "word": "World", "confidence": 0.85},
        {"start_sample": 33600, "end_sample": 40000, "word": "again", "confidence": 0},
        {"start_sample": 56000, "end_sample": 64000, "word": "Later", "confidence": 0},
    ]
    segs = asr_audiocpp.parse_audiocpp_words(data)
    assert len(segs) == 3

    assert segs[0].text == "Hello."
    assert segs[0].start == pytest.approx(1.0)
    assert segs[0].end == pytest.approx(1.5)
    assert segs[0].no_speech_prob is None and segs[0].avg_logprob is None
    assert segs[0].words[0].probability is None

    assert segs[1].text == "World again"
    assert segs[1].start == pytest.approx(1.6)
    assert segs[1].end == pytest.approx(2.5)
    assert segs[1].words[0].probability == pytest.approx(0.85)
    assert segs[1].words[1].probability is None

    assert segs[2].text == "Later"
    assert segs[2].start == pytest.approx(3.5)
    assert segs[2].end == pytest.approx(4.0)


def test_parse_audiocpp_words_ignores_empty_entries():
    assert asr_audiocpp.parse_audiocpp_words([]) == []
    assert asr_audiocpp.parse_audiocpp_words([{"start_sample": 0, "end_sample": 100, "word": "   "}]) == []


def test_build_command_uses_env_and_cpu_device(monkeypatch, tmp_path):
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")
    monkeypatch.setenv("AUDIOCPP_CLI_BIN", "/opt/audiocpp_cli")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    monkeypatch.delenv("AUDIOCPP_BACKEND", raising=False)

    m = asr_audiocpp.AudioCppModel(device="cpu")
    cmd = m.build_command("/tmp/a.wav", "/tmp/out.txt", "/tmp/out.words.json", language="en")
    assert cmd == [
        "/opt/audiocpp_cli",
        "--task",
        "asr",
        "--family",
        "cohere_asr2",
        "--model",
        str(model),
        "--backend",
        "cpu",
        "--audio",
        "/tmp/a.wav",
        "--request-option",
        "language=en",
        "--text-out",
        "/tmp/out.txt",
        "--words-out",
        "/tmp/out.words.json",
    ]


def test_transcribe_writes_and_parses_words_json(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    seen = {}

    def fake_run(cmd, **kwargs):
        seen["cmd"], seen["kwargs"] = cmd, kwargs
        words_out = cmd[cmd.index("--words-out") + 1]
        seen["tmp_dir"] = os.path.dirname(words_out)
        with open(words_out, "w", encoding="utf-8") as f:
            json.dump([{"start_sample": 0, "end_sample": 16000, "word": "Hi.", "confidence": 0}], f)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        segs, info = m.transcribe(
            "/tmp/a.wav",
            language="en",
            beam_size=7,
            initial_prompt="ignored",
            no_speech_threshold=0.9,
        )

    assert len(segs) == 1
    assert segs[0].text == "Hi."
    assert info.duration == pytest.approx(1.0)
    assert info.language == "en"
    assert isinstance(seen["cmd"], list) and "shell" not in seen["kwargs"]
    assert seen["kwargs"]["timeout"] == m.timeout
    assert not os.path.exists(seen["tmp_dir"]), "the per-chunk temp dir must be removed"


def test_transcribe_raises_runtime_error_on_gpu_failure(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "CUDA out of memory")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="CUDA out of memory"):
            m.transcribe("/tmp/a.wav")


def test_transcribe_raises_value_error_on_non_gpu_failure(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", "unknown model family")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="unknown model family"):
            m.transcribe("/tmp/a.wav")


def test_transcribe_maps_a_success_without_its_output_file_to_value_error(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, "", "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")


def test_transcribe_timeout_removes_its_temp_dir(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    seen = {}

    def fake_run(cmd, **kwargs):
        words_out = cmd[cmd.index("--words-out") + 1]
        seen["tmp_dir"] = os.path.dirname(words_out)
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(subprocess.TimeoutExpired):
            m.transcribe("/tmp/a.wav")
    assert not os.path.exists(seen["tmp_dir"])


def test_generate_model_version_for_audiocpp(monkeypatch):
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    assert generate._model_version() == "audio.cpp"


def test_transcribe_batch_runs_batch_audio_dir(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")
    wav1 = tmp_path / "ep1.wav"
    wav2 = tmp_path / "ep2.wav"
    wav1.write_text("w1")
    wav2.write_text("w2")

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))

    def fake_run(cmd, **kwargs):
        assert "--batch-audio-dir" in cmd
        audio_dir = cmd[cmd.index("--batch-audio-dir") + 1]
        assert sorted(os.listdir(audio_dir)) == ["0000.wav", "0001.wav"]
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        for stem, word in [("0000", "First."), ("0001", "Second.")]:
            with open(os.path.join(base_dir, f"words_{stem}.json"), "w", encoding="utf-8") as f:
                json.dump([{"start_sample": 0, "end_sample": 16000, "word": word, "confidence": 0}], f)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        res = m.transcribe_batch([str(wav1), str(wav2)], language="en")

    assert len(res) == 2
    assert res[0][0][0].text == "First."
    assert res[1][0][0].text == "Second."


def test_plan_quiet_energy_chunks_splits_at_quiet_window_and_guards_tail():
    sr = 16000
    # 40s of loud audio except a quiet 100ms window at 32.0s (inside [30s, 35s) search window)
    samples = [1000] * (40 * sr)
    quiet_start = 32 * sr
    samples[quiet_start : quiet_start + 1600] = [0] * 1600

    chunks = asr_audiocpp.plan_quiet_energy_chunks(samples, sample_rate=sr, chunk_seconds=35.0)
    assert chunks == [(0, quiet_start), (quiet_start, 40 * sr)]

    # Tail < 320 samples (20 ms) borrows from previous chunk so both stay >= 320 samples
    short_tail = [500] * (35 * sr + 100)
    chunks2 = asr_audiocpp.plan_quiet_energy_chunks(short_tail, sample_rate=sr, chunk_seconds=35.0)
    assert len(chunks2) == 2
    assert chunks2[1][1] - chunks2[1][0] >= 320
    assert chunks2[0][1] == chunks2[1][0]


def test_transcribe_splits_long_wav_and_batches_chunks(monkeypatch, tmp_path):
    import array
    import wave

    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")

    sr = 16000
    wav_path = tmp_path / "long.wav"
    samples = array.array("h", [0] * (40 * sr))
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())

    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    monkeypatch.setenv("AUDIOCPP_CHUNK_BATCH", "8")

    seen_cmds = []

    def fake_run(cmd, **kwargs):
        seen_cmds.append(cmd)
        assert "--batch-audio-dir" in cmd
        assert "audio_chunk_mode=none" in cmd
        audio_dir = cmd[cmd.index("--batch-audio-dir") + 1]
        files = sorted(os.listdir(audio_dir))
        assert files == ["0000.wav", "0001.wav"]
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        for stem, word in [("0000", "Start."), ("0001", "End.")]:
            with open(os.path.join(base_dir, f"words_{stem}.json"), "w", encoding="utf-8") as f:
                json.dump([{"start_sample": 0, "end_sample": 16000, "word": word, "confidence": 0}], f)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        segs, info = m.transcribe(str(wav_path), language="en")

    assert len(seen_cmds) == 1
    assert len(segs) == 2
    assert segs[0].text == "Start."
    assert segs[0].start == pytest.approx(0.0)
    assert segs[1].text == "End."
    assert segs[1].start == pytest.approx(30.0)
    assert info.duration == pytest.approx(31.0)


# --- ASR_BACKEND selection and the decoder identity (cache key) ------------------------------------------------


def test_default_and_explicit_local_backends_build_faster_whisper_with_the_same_arguments(monkeypatch):
    calls = []

    class FakeWhisper:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    monkeypatch.setattr(generate, "WhisperModel", FakeWhisper)
    for backend in (None, "", "faster-whisper", "whisper"):
        if backend is None:
            monkeypatch.delenv("ASR_BACKEND", raising=False)
        else:
            monkeypatch.setenv("ASR_BACKEND", backend)
        calls.clear()
        generate._load_model()
        assert calls == [
            (
                (generate.MODEL,),
                {"device": generate.ASR_DEVICE, "compute_type": generate.COMPUTE, "download_root": generate.MODEL_DIR},
            )
        ]


@pytest.mark.parametrize("backend", ["whisper.cpp", "something-else"])
def test_unknown_backends_fail_instead_of_falling_back_to_faster_whisper(monkeypatch, backend):
    calls = []

    class FakeWhisper:
        def __init__(self, *args, **kwargs):
            calls.append((args, kwargs))

    monkeypatch.setattr(generate, "WhisperModel", FakeWhisper)
    monkeypatch.setenv("ASR_BACKEND", backend)
    with pytest.raises(asr_provider.ASRProviderError, match="ASR_BACKEND"):
        generate._load_model()
    assert calls == []


@pytest.mark.parametrize("backend", ["audiocpp", "audio.cpp", "cohere"])
def test_audiocpp_aliases_build_audio_cpp_model(monkeypatch, tmp_path, backend):
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")
    monkeypatch.setenv("ASR_BACKEND", backend)
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    seen = []

    class FakeAudioCppModel:
        def __init__(self, *args, **kwargs):
            seen.append((args, kwargs))

    monkeypatch.setattr(asr_audiocpp, "AudioCppModel", FakeAudioCppModel)
    generate._load_model()
    assert seen == [
        (
            (str(model),),
            {"device": generate.ASR_DEVICE, "compute_type": generate.COMPUTE, "download_root": generate.MODEL_DIR},
        )
    ]


def test_audiocpp_without_model_env_uses_the_default_model_name(monkeypatch):
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.delenv("AUDIOCPP_MODEL", raising=False)
    seen = []

    class FakeAudioCppModel:
        def __init__(self, *args, **kwargs):
            seen.append((args, kwargs))

    monkeypatch.setattr(asr_audiocpp, "AudioCppModel", FakeAudioCppModel)
    generate._load_model()
    assert seen[0][0] == (generate.AUDIOCPP_DEFAULT_MODEL,)


def test_audiocpp_model_path_reports_env_or_default_source(monkeypatch, tmp_path):
    monkeypatch.setattr(generate, "MODEL_DIR", str(tmp_path))
    monkeypatch.delenv("AUDIOCPP_MODEL", raising=False)
    assert generate._audiocpp_model_path() == (
        os.path.join(str(tmp_path), generate.AUDIOCPP_DEFAULT_MODEL),
        "default",
    )
    model = tmp_path / "custom.gguf"
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    assert generate._audiocpp_model_path() == (str(model), "env AUDIOCPP_MODEL")


def _model_identity(backend, extra_env=None):
    env = {k: v for k, v in os.environ.items() if k not in ("ASR_BACKEND", "AUDIOCPP_MODEL", "MODEL_DIR", "WHISPER_MODEL")}
    if backend is not None:
        env["ASR_BACKEND"] = backend
    env.update(extra_env or {})
    code = (
        "import json, sys, types\n"
        "fake = types.ModuleType('faster_whisper')\n"
        "fake.WhisperModel = type('W', (), {})\n"
        "sys.modules['faster_whisper'] = fake\n"
        "import generate\n"
        "print(json.dumps({'model': generate.MODEL, 'identity_model': generate.decoder_identity()['model'], "
        "'version': generate._model_version()}))\n"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_backend_switches_the_decoder_identity_and_model_key(tmp_path):
    default = _model_identity(None)
    assert default == {"model": "large-v3-turbo", "identity_model": "large-v3-turbo", "version": "unknown"}
    model = tmp_path / "cohere.gguf"
    for alias in ("audiocpp", "audio.cpp", "cohere"):
        got = _model_identity(alias, {"AUDIOCPP_MODEL": str(model)})
        assert got == {
            "model": f"audiocpp:{model}",
            "identity_model": f"audiocpp:{model}",
            "version": "audio.cpp",
        }
        assert got["identity_model"] != default["identity_model"]
    assert _model_identity("faster-whisper") == default
    assert _model_identity("whisper") == default
    with pytest.raises(subprocess.CalledProcessError) as failed:
        _model_identity("something-else")
    assert "something-else" in failed.value.stderr and "ASR_BACKEND" in failed.value.stderr


def test_switching_backend_rejects_cached_words_from_the_other_decoder(tmp_path, monkeypatch):
    import qc

    monkeypatch.setattr(generate, "INITIAL_PROMPT", "P")
    words = [{"text": " Hi", "start": 0.0, "end": 0.5, "prob": 0.9, "seg": 0}]
    segments = [{"start": 0.0, "end": 0.5, "no_speech_prob": 0.01}]
    stem = str(tmp_path / "ep")
    generate.write_words(stem, words, segments, 1.0, initial_prompt="P")

    rec = qc.Recorder()
    expect = dict(generate.decoder_identity(), model="audiocpp:some-model.gguf")
    assert common.read_words(stem, rec=rec, expect=expect) is None
    assert rec.counters["words_config_mismatch"] == 1


def test_audiocpp_log_line_names_backend_model_and_source(monkeypatch, tmp_path, capsys):
    model = tmp_path / "cohere.gguf"
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))
    monkeypatch.setattr(sys, "argv", ["generate.py"])
    monkeypatch.setattr(generate, "load_glossary", lambda: None)

    generate.main()

    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if ln.startswith("asr backend=")]
    assert len(lines) == 1
    assert "backend=audiocpp" in lines[0]
    assert str(model) in lines[0]
    assert "source=env AUDIOCPP_MODEL" in lines[0]


def test_audiocpp_log_line_reports_the_default_model_path_when_env_is_unset(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.delenv("AUDIOCPP_MODEL", raising=False)
    monkeypatch.setattr(generate, "MODEL_DIR", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["generate.py"])
    monkeypatch.setattr(generate, "load_glossary", lambda: None)

    generate.main()

    expected = os.path.join(str(tmp_path), generate.AUDIOCPP_DEFAULT_MODEL)
    out = capsys.readouterr().out
    assert f"asr backend=audiocpp model={expected} source=default" in out


def test_a_valid_done_stamp_is_kept_when_the_backend_changes(tmp_path, monkeypatch):
    """The done stamp has no backend/model field (existing design, as with WHISPER_MODEL): switching ASR_BACKEND
    leaves a stamped episode alone. To force a re-transcription, delete .dubtitles.done and its sidecars, as in
    README "ASR backend" and docs/wiki/How-To-Guides.md "Redo an episode from scratch"."""
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    common.write_stamp(str(tmp_path / ("ep" + generate.STAMP_SUFFIX)), str(video), mode="mux")
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(tmp_path / "cohere.gguf"))
    monkeypatch.setattr(generate, "MODEL", f"audiocpp:{tmp_path / 'cohere.gguf'}")

    assert generate.process(str(video)) == "already-muxed"
    needs_work = next(
        types.FunctionType(const, vars(generate))
        for const in generate.main.__code__.co_consts
        if isinstance(const, type(generate.main.__code__)) and const.co_name == "needs_work"
    )
    assert needs_work(str(video)) is False


@pytest.mark.parametrize("var", ["AUDIOCPP_CLI_TIMEOUT", "AUDIOCPP_SAMPLE_RATE", "AUDIOCPP_CHUNK_BATCH"])
@pytest.mark.parametrize("raw", ["not-an-int", "0", "-5", "1.5"])
def test_audiocpp_int_env_settings_reject_bad_values_naming_the_variable(monkeypatch, var, raw):
    for name in ("AUDIOCPP_CLI_TIMEOUT", "AUDIOCPP_SAMPLE_RATE", "AUDIOCPP_CHUNK_BATCH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(var, raw)
    with pytest.raises(ValueError, match=var):
        asr_audiocpp.AudioCppModel()


@pytest.mark.parametrize(
    "var, raw",
    [
        ("AUDIOCPP_CLI_TIMEOUT", "86401"),
        ("AUDIOCPP_SAMPLE_RATE", "384001"),
        ("AUDIOCPP_CHUNK_BATCH", "65"),
    ],
)
def test_audiocpp_int_env_settings_reject_values_above_the_registry_max(monkeypatch, var, raw):
    for name in ("AUDIOCPP_CLI_TIMEOUT", "AUDIOCPP_SAMPLE_RATE", "AUDIOCPP_CHUNK_BATCH"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(var, raw)
    with pytest.raises(ValueError, match=var):
        asr_audiocpp.AudioCppModel()


def test_audiocpp_int_env_settings_accept_the_registry_bounds(monkeypatch):
    monkeypatch.setenv("AUDIOCPP_CLI_TIMEOUT", "86400")
    monkeypatch.setenv("AUDIOCPP_SAMPLE_RATE", "384000")
    monkeypatch.setenv("AUDIOCPP_CHUNK_BATCH", "64")
    model = asr_audiocpp.AudioCppModel()
    assert (model.timeout, model.sample_rate, model.chunk_batch) == (86400, 384000, 64)


@pytest.mark.parametrize("use_numpy", [True, False])
def test_plan_quiet_energy_chunks_includes_the_last_analysis_window(monkeypatch, use_numpy):
    if use_numpy and asr_audiocpp._np is None:
        pytest.skip("numpy is not installed")
    if not use_numpy:
        monkeypatch.setattr(asr_audiocpp, "_np", None)
    sr = 16000
    chunk_seconds = 35.0
    chunk_samples = int(chunk_seconds * sr)
    quiet_start = chunk_samples - 1600  # the last 100 ms of the trailing 5 s search window
    samples = [1] * (40 * sr)
    samples[quiet_start : quiet_start + 1600] = [0] * 1600

    chunks = asr_audiocpp.plan_quiet_energy_chunks(samples, sample_rate=sr, chunk_seconds=chunk_seconds)

    assert chunks == [(0, quiet_start), (quiet_start, 40 * sr)]


# --- silent audio.cpp requests: missing words-out with an empty transcript -----------------------------------------


def _write_silent_wav(path, seconds, sr=16000):
    import array
    import wave

    samples = array.array("h", [0] * int(seconds * sr))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def _fake_cli_env(monkeypatch, tmp_path):
    cli = tmp_path / "audiocpp_cli"
    cli.write_text("#!/bin/sh\n")
    model = tmp_path / "cohere.gguf"
    model.write_text("stub")
    monkeypatch.setenv("AUDIOCPP_CLI_BIN", str(cli))
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model))


def _batch_stdout(entries):
    lines = ["family=asr\ntask=asr\nmode=offline\n"]
    for index, (stem, text, words_path) in enumerate(entries):
        lines.append(f"request_index={index}\n")
        lines.append(f"request_id={stem}\n")
        lines.append(f"[TIMING] request.{stem}.wall_ms 1\n")
        if words_path is not None:
            lines.append(f"words_out={words_path}\n")
        lines.append(f"text_output={text}\n")
    return "".join(lines)


def _write_words(path, word):
    with open(path, "w", encoding="utf-8") as f:
        json.dump([{"start_sample": 0, "end_sample": 16000, "word": word, "confidence": 0}], f)


def test_chunked_silent_chunk_in_middle_leaves_later_offsets_and_logs_count(monkeypatch, tmp_path, capsys):
    _fake_cli_env(monkeypatch, tmp_path)
    monkeypatch.setenv("AUDIOCPP_CHUNK_BATCH", "8")
    wav_path = tmp_path / "long.wav"
    _write_silent_wav(wav_path, 70)

    def fake_run(cmd, **kwargs):
        assert "--batch-audio-dir" in cmd
        audio_dir = cmd[cmd.index("--batch-audio-dir") + 1]
        assert sorted(os.listdir(audio_dir)) == ["0000.wav", "0001.wav", "0002.wav"]
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        words = {}
        for stem, word in [("0000", "First."), ("0002", "Last.")]:
            path = os.path.join(base_dir, f"words_{stem}.json")
            _write_words(path, word)
            words[stem] = path
        stdout = _batch_stdout(
            [
                ("0000", "First.", words["0000"]),
                ("0001", "", None),
                ("0002", "Last.", words["0002"]),
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        segs, info = m.transcribe(str(wav_path), language="en")

    assert [s.text for s in segs] == ["First.", "Last."]
    assert segs[0].start == pytest.approx(0.0)
    assert segs[0].end == pytest.approx(1.0)
    assert segs[1].start == pytest.approx(60.0)
    assert segs[1].end == pytest.approx(61.0)
    assert info.duration == pytest.approx(61.0)
    assert "audiocpp: silent chunks=1 of 3" in capsys.readouterr().out


def test_chunked_silent_chunk_at_the_end_returns_earlier_words_and_logs_count(monkeypatch, tmp_path, capsys):
    _fake_cli_env(monkeypatch, tmp_path)
    monkeypatch.setenv("AUDIOCPP_CHUNK_BATCH", "8")
    wav_path = tmp_path / "long.wav"
    _write_silent_wav(wav_path, 40)

    def fake_run(cmd, **kwargs):
        assert "--batch-audio-dir" in cmd
        audio_dir = cmd[cmd.index("--batch-audio-dir") + 1]
        assert sorted(os.listdir(audio_dir)) == ["0000.wav", "0001.wav"]
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        words_path = os.path.join(base_dir, "words_0000.json")
        _write_words(words_path, "Start.")
        stdout = _batch_stdout(
            [
                ("0000", "Start.", words_path),
                ("0001", "", None),
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        segs, info = m.transcribe(str(wav_path), language="en")

    assert [s.text for s in segs] == ["Start."]
    assert segs[0].start == pytest.approx(0.0)
    assert segs[0].end == pytest.approx(1.0)
    assert info.duration == pytest.approx(1.0)
    assert "audiocpp: silent chunks=1 of 2" in capsys.readouterr().out


def test_transcribe_entirely_silent_file_returns_zero_segments_and_logs_count(monkeypatch, tmp_path, capsys):
    _fake_cli_env(monkeypatch, tmp_path)
    monkeypatch.setenv("AUDIOCPP_CHUNK_BATCH", "8")

    def fake_run(cmd, **kwargs):
        assert "--audio" in cmd
        stdout = "CUDA device 0 ready\nfamily=asr\ntask=asr\nmode=offline\ntext_output=\n"
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        segs, info = m.transcribe("/tmp/a.wav", language="en")

    assert segs == []
    assert info.duration == 0.0
    assert info.language == "en"
    assert "audiocpp: silent chunks=1 of 1" in capsys.readouterr().out


def test_transcribe_batch_with_one_silent_input_keeps_the_other_inputs(monkeypatch, tmp_path, capsys):
    _fake_cli_env(monkeypatch, tmp_path)
    wavs = [tmp_path / f"ep{i}.wav" for i in range(3)]
    for wav in wavs:
        wav.write_text("w")

    def fake_run(cmd, **kwargs):
        assert "--batch-audio-dir" in cmd
        audio_dir = cmd[cmd.index("--batch-audio-dir") + 1]
        assert sorted(os.listdir(audio_dir)) == ["0000.wav", "0001.wav", "0002.wav"]
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        words = {}
        for stem, word in [("0000", "First."), ("0002", "Third.")]:
            path = os.path.join(base_dir, f"words_{stem}.json")
            _write_words(path, word)
            words[stem] = path
        stdout = _batch_stdout(
            [
                ("0000", "First.", words["0000"]),
                ("0001", "", None),
                ("0002", "Third.", words["0002"]),
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        res = m.transcribe_batch([str(w) for w in wavs], language="en")

    assert len(res) == 3
    assert [seg.text for seg in res[0][0]] == ["First."]
    assert res[0][1].duration == pytest.approx(1.0)
    assert res[1][0] == []
    assert res[1][1].duration == 0.0
    assert res[1][1].language == "en"
    assert [seg.text for seg in res[2][0]] == ["Third."]
    assert res[2][1].duration == pytest.approx(1.0)
    assert "audiocpp: silent chunks=1 of 3" in capsys.readouterr().out


def test_missing_words_with_non_empty_text_still_fails(monkeypatch, tmp_path):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, "family=asr\ntext_output=Hello there\n", "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")


def test_batch_missing_words_for_request_with_text_still_fails(monkeypatch, tmp_path):
    _fake_cli_env(monkeypatch, tmp_path)
    wav1 = tmp_path / "ep1.wav"
    wav2 = tmp_path / "ep2.wav"
    wav1.write_text("w1")
    wav2.write_text("w2")

    def fake_run(cmd, **kwargs):
        words_base = cmd[cmd.index("--words-out") + 1]
        base_dir = os.path.dirname(words_base)
        words_path = os.path.join(base_dir, "words_0000.json")
        _write_words(words_path, "First.")
        stdout = _batch_stdout(
            [
                ("0000", "First.", words_path),
                ("0001", "Second.", None),
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe_batch([str(wav1), str(wav2)], language="en")


@pytest.mark.parametrize(
    "stdout",
    [
        "",
        "family=asr\ntask=asr\nmode=offline\n",
        "family=asr\ntext_output=\nwords_out=/tmp/out.words.json\n",
    ],
    ids=["empty", "no-transcript-line", "words-out-claimed"],
)
def test_missing_words_without_empty_transcript_evidence_still_fails(monkeypatch, tmp_path, stdout):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")


def test_exit_zero_missing_output_with_cuda_startup_lines_is_not_a_gpu_error(monkeypatch, tmp_path):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        stdout = "CUDA device 0 ready\nvulkan backend unavailable\nfamily=asr\ntext_output=Hello\n"
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")


def test_nonzero_exit_with_cuda_error_is_still_a_gpu_error(monkeypatch, tmp_path):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "family=asr\n", "CUDA out of memory\n")

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="CUDA out of memory"):
            m.transcribe("/tmp/a.wav")


@pytest.mark.parametrize(
    "stderr",
    [
        "CUDA device 0 ready\nCUDA backend initialized\nerror: unknown request option\n",
        "error: unknown request option --room\n",
        "error: could not open hip_hop_track.wav\n",
        "error: could not open ship_metal_ep1.wav\n",
        "error: championship decode failed\n",
        "error: opencl plugin unavailable\n",
        "error: --metal-mode unsupported\n",
        "error: started with cuda backend and found no room\n",
        "error: no room left for one more request\n",
        "using CUDA\nerror: unknown request option\n",
        "ggml_cuda_init: found 1 CUDA devices\nerror: unknown request option\n",
        "ggml_backend_cuda_init: using CUDA0\nerror: unknown request option\n",
    ],
)
def test_nonzero_exit_with_non_gpu_output_is_an_ordinary_value_error(monkeypatch, tmp_path, stderr):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", stderr)

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")


@pytest.mark.parametrize(
    "stderr",
    [
        "CUDA out of memory",
        "CUDA error: out of memory",
        "out of memory allocating audio buffer",
        "CUDA device lost",
        "GPU device lost",
        "cublas initialization failed",
        "cudaMalloc failed",
        "vulkan error: device lost",
        "hip error: out of memory",
        "metal error: command buffer failed",
        "cublas_status_alloc_failed",
        "cudnn error: bad input",
        "CUDA runtime error: no kernel image is available for execution on the device",
        "CUDA driver error: insufficient driver",
        "CUDA launch failure",
        "hipErrorOutOfMemory",
        "CUDA backend failed to initialize",
        "ggml_cuda_init: failed to initialize CUDA",
        "ggml_vulkan: vkCreateDevice failed",
        "vkQueueSubmit returned VK_ERROR_DEVICE_LOST",
        "clEnqueueNDRangeKernel: CL_OUT_OF_RESOURCES",
        "CUDA OOM",
        "failed to initialize Vulkan",
        "ggml_backend_cuda_init: failed to allocate context",
        "ggml_gallocr_reserve_n: failed to allocate CUDA0 buffer of size 123",
        "ggml_gallocr_reserve_n: failed to allocate Vulkan0 buffer of size 123",
        "CUDA initialization failed",
        "CUDA initialization error",
        "CUDA kernel launch failed",
    ],
)
def test_real_gpu_failure_messages_are_still_gpu_errors(monkeypatch, tmp_path, stderr):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", stderr)

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(RuntimeError, match="failed"):
            m.transcribe("/tmp/a.wav")


@pytest.mark.parametrize(
    "stderr",
    [
        "cuBLAS initialized\nerror: unknown request option\n",
        "ggml_backend: using cuDNN\nerror: bad input file\n",
        "cuBLAS initialized\n",
        "ggml_backend: using cuDNN\n",
    ],
)
def test_bare_cublas_or_cudnn_banner_lines_are_not_gpu_errors(monkeypatch, tmp_path, stderr):
    _fake_cli_env(monkeypatch, tmp_path)

    def fake_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, "", stderr)

    m = asr_audiocpp.AudioCppModel(device="cuda")
    with patch("asr_audiocpp.subprocess.run", side_effect=fake_run):
        with pytest.raises(ValueError, match="failed"):
            m.transcribe("/tmp/a.wav")
