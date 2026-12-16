"""Tests for tools/separate_vocals.py: no GPU and no Demucs are needed."""

import gc
import json
import os
import shutil
import subprocess
import sys
import tracemalloc
import wave
import weakref
from array import array

import pytest

from tools import asr_bakeoff as ab
from tools import separate_vocals as sv


def _write_wav(path, seconds=2.0, rate=16000, channels=1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\0\0" * int(rate * channels * seconds))


def _read_samples(path):
    with wave.open(str(path), "rb") as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
        samples = array("h")
        samples.frombytes(w.readframes(w.getnframes()))
    if sys.byteorder != "little":
        samples.byteswap()
    return samples


class FakeCuda:
    def __init__(self, available=True, name="Fake GPU", peaks=None):
        self.available = available
        self.name = name
        self.peaks = list(peaks or [])
        self.reset_calls = 0

    def is_available(self):
        return self.available

    def get_device_name(self, index=0):
        return self.name

    def reset_peak_memory_stats(self):
        self.reset_calls += 1

    def max_memory_allocated(self):
        return self.peaks.pop(0) if self.peaks else 0


class FakeTorch:
    __version__ = "2.1.0+cu118"

    def __init__(self, cuda=None):
        self.cuda = cuda or FakeCuda()


class FakeDemucs:
    __version__ = "4.1.0"


class FakeDemucsApi:
    def __init__(self):
        self.saved = []

    def save_audio(self, wav, path, samplerate=None):
        self.saved.append((wav, path, samplerate))
        with open(path, "wb") as f:
            f.write(b"RAW-44K")


class FakeSeparator:
    def __init__(self, fail_on=None):
        self.samplerate = 44100
        self.fail_on = fail_on
        self.calls = []

    def separate_audio_file(self, wav):
        self.calls.append(wav)
        if self.fail_on is not None and len(self.calls) == self.fail_on:
            raise RuntimeError("separator exploded")
        return object(), {"vocals": "VOCALS"}


def make_extract(seconds=2.0, failures=(), calls=None):
    failures = set(failures)

    def extract(video, td):
        if calls is not None:
            calls.append(video)
        if os.path.basename(video) in failures or video in failures:
            return None
        path = os.path.join(td, "a.wav")
        _write_wav(path, seconds)
        return path

    return extract


def fake_convert(src, dst):
    _write_wav(dst, 0.5)


class PassThroughSeparator:
    """A CPU stand-in for Demucs that hands the window's audio back as its vocals stem."""

    samplerate = 44100

    def __init__(self, fail_on=None):
        self.fail_on = fail_on
        self.calls = []
        self.window_frames = []

    def separate_audio_file(self, wav):
        self.calls.append(wav)
        with wave.open(wav, "rb") as w:
            self.window_frames.append(w.getnframes())
        if self.fail_on is not None and len(self.calls) == self.fail_on:
            raise RuntimeError("separator exploded")
        return object(), {"vocals": wav}


class CopyingApi:
    def __init__(self):
        self.saved = []

    def save_audio(self, wav, path, samplerate=None):
        self.saved.append(path)
        shutil.copyfile(wav, path)


def copy_convert(src, dst):
    shutil.copyfile(src, dst)


def _run(
    tmp_path,
    videos,
    extract=None,
    convert=None,
    force=False,
    separator=None,
    torch=None,
    api=None,
    chunk_min=sv.CHUNK_MIN_DEFAULT,
    chunk_overlap=sv.CHUNK_OVERLAP_DEFAULT,
    device="cuda",
):
    out = tmp_path / "out"
    return sv.separate_episodes(
        [str(v) for v in videos],
        str(out),
        model="htdemucs",
        device=device,
        segment=7.8,
        chunk_min=chunk_min,
        chunk_overlap=chunk_overlap,
        force=force,
        separator=separator or FakeSeparator(),
        demucs=FakeDemucs(),
        demucs_api=api or FakeDemucsApi(),
        torch=torch or FakeTorch(FakeCuda(peaks=[123456789])),
        extract=extract or make_extract(),
        convert=convert or fake_convert,
    )


def test_extraction_is_imported_from_the_bakeoff_harness():
    assert sv._extract_dub_wav is ab._extract_dub_wav


def test_cache_key_is_the_absolute_path_hash_not_the_basename(tmp_path):
    a = tmp_path / "a" / "S01E01.mkv"
    b = tmp_path / "b" / "S01E01.mkv"
    ka, kb = sv.cache_key(str(a)), sv.cache_key(str(b))
    assert ka != kb and len(ka) == 16 and len(bytes.fromhex(ka)) == 8
    assert sv.cache_key(os.path.relpath(a)) == ka
    assert sv.cache_key(str(a), model="other") != ka
    assert sv.cache_key(str(a), segment=8.0) != ka
    assert sv.cache_key(str(a), chunk_min=5.0) != ka
    assert sv.cache_key(str(a), chunk_overlap=1.0) != ka
    assert sv.cache_key(str(a), chunk_min=0) != ka  # unchunked is its own key


def test_separation_writes_a_stem_and_a_cost_file_with_all_fields(tmp_path):
    video = tmp_path / "Show - S01E01.mkv"
    extract_calls = []
    sep = FakeSeparator()
    api = FakeDemucsApi()
    cuda = FakeCuda(peaks=[123456789])
    failures = _run(
        tmp_path,
        [video],
        extract=make_extract(seconds=2.0, calls=extract_calls),
        separator=sep,
        torch=FakeTorch(cuda),
        api=api,
    )
    assert failures == 0
    wav, cost_path = sv.stem_paths(str(tmp_path / "out"), str(video))
    assert wav == str(tmp_path / "out" / f"{sv.cache_key(str(video))}.vocals.wav")
    assert cost_path == str(tmp_path / "out" / f"{sv.cache_key(str(video))}.vocals.cost.json")
    assert os.path.exists(wav) and os.path.exists(cost_path)
    assert len(extract_calls) == 1 and len(sep.calls) == 1
    assert extract_calls[0] == str(video)
    assert api.saved[0][0] == "VOCALS" and api.saved[0][2] == 44100
    cost = json.loads(open(cost_path, encoding="utf-8").read())
    assert cost["input"] == os.path.abspath(str(video))
    assert cost["model"] == "htdemucs"
    assert cost["device"] == "cuda"
    assert cost["gpu_name"] == "Fake GPU"
    assert cost["torch_version"] == "2.1.0+cu118"
    assert cost["demucs_version"] == "4.1.0"
    assert cost["audio_s"] == pytest.approx(2.0)
    assert cost["wall_s"] >= 0
    assert cost["peak_vram_bytes"] == 123456789
    assert cost["peak_rss_bytes"] > 0
    assert cost["segment"] == 7.8
    assert cost["chunk_min"] == sv.CHUNK_MIN_DEFAULT
    assert cost["chunk_overlap"] == sv.CHUNK_OVERLAP_DEFAULT
    assert cost["windows"] == 1
    assert "error" not in cost
    assert cuda.reset_calls == 1


def test_peak_vram_is_reset_for_each_episode(tmp_path):
    cuda = FakeCuda(peaks=[100, 200])
    failures = _run(
        tmp_path,
        [tmp_path / "a.mkv", tmp_path / "b.mkv"],
        torch=FakeTorch(cuda),
    )
    assert failures == 0
    assert cuda.reset_calls == 2
    costs = [json.loads(p.read_text()) for p in sorted((tmp_path / "out").glob("*.cost.json"))]
    assert sorted(c["peak_vram_bytes"] for c in costs) == [100, 200]


def test_cached_episode_is_skipped_unless_force_is_given(tmp_path):
    video = tmp_path / "ep.mkv"
    extract_calls = []
    sep = FakeSeparator()
    extract = make_extract(calls=extract_calls)
    assert _run(tmp_path, [video], extract=extract, separator=sep) == 0
    assert _run(tmp_path, [video], extract=extract, separator=sep) == 0
    assert len(extract_calls) == 1 and len(sep.calls) == 1
    assert _run(tmp_path, [video], extract=extract, separator=sep, force=True) == 0
    assert len(extract_calls) == 2 and len(sep.calls) == 2


def test_missing_half_of_the_cache_pair_is_not_skipped(tmp_path):
    video = tmp_path / "ep.mkv"
    extract_calls = []
    sep = FakeSeparator()
    extract = make_extract(calls=extract_calls)
    assert _run(tmp_path, [video], extract=extract, separator=sep) == 0
    wav, cost = sv.stem_paths(str(tmp_path / "out"), str(video))
    os.remove(cost)
    assert _run(tmp_path, [video], extract=extract, separator=sep) == 0
    assert len(sep.calls) == 2 and os.path.exists(cost)
    os.remove(wav)
    assert _run(tmp_path, [video], extract=extract, separator=sep) == 0
    assert len(sep.calls) == 3 and os.path.exists(wav)


def test_wav_write_is_atomic_and_leaves_no_temp_file(tmp_path):
    target = tmp_path / "out.vocals.wav"
    target.write_bytes(b"OLD")

    def failing_convert(src, dst):
        raise RuntimeError("convert failed")

    with pytest.raises(RuntimeError):
        sv.write_vocals_wav("VOCALS", 44100, str(target), FakeDemucsApi().save_audio, failing_convert)
    assert target.read_bytes() == b"OLD"
    assert sorted(os.listdir(tmp_path)) == ["out.vocals.wav"]


def test_wav_write_replaces_with_a_temp_in_the_same_dir(tmp_path, monkeypatch):
    target = tmp_path / "out.vocals.wav"
    real_replace = os.replace
    replaces = []

    def spy_replace(src, dst):
        replaces.append((src, dst))
        return real_replace(src, dst)

    monkeypatch.setattr(sv.os, "replace", spy_replace)
    sv.write_vocals_wav("VOCALS", 44100, str(target), FakeDemucsApi().save_audio, fake_convert)
    assert target.exists()
    assert len(replaces) == 1
    assert os.path.dirname(replaces[0][0]) == str(tmp_path) and replaces[0][1] == str(target)
    assert sorted(os.listdir(tmp_path)) == ["out.vocals.wav"]


def test_ffmpeg_conversion_asks_for_16k_mono(tmp_path):
    calls = []

    class Result:
        returncode = 0
        stderr = b""

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return Result()

    monkeypatch = pytest.MonkeyPatch()
    try:
        monkeypatch.setattr(sv.subprocess, "run", fake_run)
        sv._ffmpeg_to_16k_mono("in.wav", str(tmp_path / "out.wav"))
    finally:
        monkeypatch.undo()
    cmd, kwargs = calls[0]
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[cmd.index("-ar") + 1] == "16000"
    assert cmd[-1] == str(tmp_path / "out.wav")
    assert kwargs["stdin"] is subprocess.DEVNULL


def test_one_episode_failure_is_logged_and_does_not_stop_the_rest(tmp_path, capsys):
    videos = [tmp_path / "a.mkv", tmp_path / "b.mkv", tmp_path / "c.mkv"]
    failures = _run(
        tmp_path,
        videos,
        separator=FakeSeparator(fail_on=2),
        extract=make_extract(failures={"c.mkv"}),
    )
    assert failures == 2
    out = tmp_path / "out"
    wa, ca = sv.stem_paths(str(out), str(videos[0]))
    wb, cb = sv.stem_paths(str(out), str(videos[1]))
    wc, cc = sv.stem_paths(str(out), str(videos[2]))
    assert os.path.exists(wa) and "error" not in json.loads(open(ca).read())
    assert not os.path.exists(wb) and "separator exploded" in json.loads(open(cb).read())["error"]
    assert not os.path.exists(wc) and "no-eng-dub-or-extract-failed" in json.loads(open(cc).read())["error"]
    for path in (ca, cb, cc):
        cost = json.loads(open(path).read())
        for field in (
            "input",
            "model",
            "device",
            "gpu_name",
            "torch_version",
            "demucs_version",
            "audio_s",
            "wall_s",
            "peak_vram_bytes",
            "peak_rss_bytes",
            "segment",
            "chunk_min",
            "chunk_overlap",
            "windows",
        ):
            assert field in cost
    assert "b.mkv" in capsys.readouterr().out


def test_a_failed_episode_is_retried_on_the_next_run(tmp_path):
    video = tmp_path / "ep.mkv"
    assert _run(tmp_path, [video], separator=FakeSeparator(fail_on=1)) == 1
    wav, cost = sv.stem_paths(str(tmp_path / "out"), str(video))
    assert not os.path.exists(wav)
    assert "error" in json.loads(open(cost).read())
    # Simulate a stale stem next to an error cost: still not skipped.
    open(wav, "wb").write(b"STALE")
    sep = FakeSeparator()
    assert _run(tmp_path, [video], separator=sep) == 0
    assert len(sep.calls) == 1 and "error" not in json.loads(open(cost).read())


def test_summary_table_prints_rows_then_a_mean_for_each_device(tmp_path, capsys):
    out = tmp_path / "out"
    out.mkdir()
    rows = [
        (
            "1111111111111111",
            {
                "input": "/lib/a.mkv",
                "device": "cuda",
                "gpu_name": "GTX 1060",
                "audio_s": 100.0,
                "wall_s": 50.0,
                "peak_vram_bytes": 2 * 1024 * 1024,
                "segment": 7.8,
            },
        ),
        (
            "2222222222222222",
            {
                "input": "/lib/b.mkv",
                "device": "cuda",
                "gpu_name": "GTX 1060",
                "audio_s": 200.0,
                "wall_s": 100.0,
                "peak_vram_bytes": 4 * 1024 * 1024,
                "segment": 7.8,
            },
        ),
        (
            "3333333333333333",
            {
                "input": "/lib/c.mkv",
                "device": "cpu",
                "gpu_name": None,
                "audio_s": 50.0,
                "wall_s": 150.0,
                "peak_vram_bytes": 0,
                "segment": 7.8,
            },
        ),
        (
            "4444444444444444",
            {
                "input": "/lib/d.mkv",
                "device": "cuda",
                "gpu_name": "GTX 1060",
                "audio_s": None,
                "wall_s": 1.0,
                "peak_vram_bytes": 1,
                "segment": 7.8,
                "error": "RuntimeError: bad",
            },
        ),
    ]
    for key, doc in rows:
        (out / f"{key}.vocals.cost.json").write_text(json.dumps(doc))
    table = sv.summary_table(str(out))
    lines = table.splitlines()
    assert lines[0].startswith("| Episode | Device |")
    assert "a.mkv" in table and "d.mkv" in table and "RuntimeError: bad" in table
    cuda_mean = next(line for line in lines if "**mean (cuda)**" in line)
    cpu_mean = next(line for line in lines if "**mean (cpu)**" in line)
    assert "150.0" in cuda_mean and "75.00" in cuda_mean and "0.50" in cuda_mean and "3.0" in cuda_mean
    assert "50.0" in cpu_mean and "150.00" in cpu_mean and "3.00" in cpu_mean
    assert sv.main(["--out", str(out), "--summary"]) == 0
    assert "**mean (cuda)**" in capsys.readouterr().out


def test_missing_demucs_exits_with_one_clear_install_line(monkeypatch, tmp_path, capsys):
    monkeypatch.setitem(sys.modules, "demucs", None)
    monkeypatch.setitem(sys.modules, "demucs.api", None)
    monkeypatch.setitem(sys.modules, "torch", None)
    rc = sv.main(["--out", str(tmp_path), str(tmp_path / "ep.mkv")])
    err = capsys.readouterr().err.strip().splitlines()
    assert rc != 0 and len(err) == 1
    assert "pip install -U demucs" in err[0] and "docs/asr-bakeoff/demucs.md" in err[0]


def test_make_separator_uses_split_and_the_segment_setting():
    seen = {}

    class Api:
        def Separator(self, **kwargs):
            seen.update(kwargs)
            return object()

    sv.make_separator(Api(), model="htdemucs", device="cpu", segment=7.8)
    assert seen["model"] == "htdemucs" and seen["device"] == "cpu"
    assert seen["segment"] == 7.8 and seen["split"] is True


def test_unset_flags_log_their_defaults(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(
        sv,
        "load_demucs",
        lambda: (FakeDemucs(), FakeDemucsApi(), FakeTorch(FakeCuda(available=False))),
    )
    seen = {}
    seen_sep = {}

    def fake_make(api, **kwargs):
        seen.update(kwargs)
        return FakeSeparator()

    def fake_separate(*a, **k):
        seen_sep.update(k)
        return 0

    monkeypatch.setattr(sv, "make_separator", fake_make)
    monkeypatch.setattr(sv, "separate_episodes", fake_separate)
    rc = sv.main(["--out", str(tmp_path), "ep.mkv"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "--model unset: using the default htdemucs" in out
    assert "--device unset: using the default cuda" in out
    assert "--segment unset: using the default 7.8 s" in out
    assert "--chunk-min unset: using the default 10 min" in out
    assert "--chunk-overlap unset: using the default 5 s" in out
    assert seen["model"] == "htdemucs" and seen["device"] == "cuda" and seen["segment"] == 7.8
    assert seen_sep["chunk_min"] == sv.CHUNK_MIN_DEFAULT and seen_sep["chunk_overlap"] == sv.CHUNK_OVERLAP_DEFAULT


def test_short_audio_takes_the_single_pass_path_byte_for_byte(tmp_path):
    video = tmp_path / "short.mkv"
    sep = FakeSeparator()
    api = FakeDemucsApi()
    expected = tmp_path / "expected.vocals.wav"
    sv.write_vocals_wav("VOCALS", 44100, str(expected), api.save_audio, fake_convert)

    assert _run(tmp_path, [video], separator=sep, api=api, extract=make_extract(seconds=2.0), convert=fake_convert) == 0

    wav, cost_path = sv.stem_paths(str(tmp_path / "out"), str(video))
    assert open(wav, "rb").read() == expected.read_bytes()
    assert len(sep.calls) == 1 and os.path.basename(sep.calls[0]) == "a.wav", "the whole extracted wav is the one call"
    assert json.loads(open(cost_path, encoding="utf-8").read())["windows"] == 1


def test_chunk_min_zero_keeps_long_audio_on_the_single_pass_path(tmp_path):
    video = tmp_path / "long.mkv"
    sep = FakeSeparator()
    assert _run(tmp_path, [video], separator=sep, extract=make_extract(seconds=12.0), chunk_min=0) == 0
    assert len(sep.calls) == 1 and os.path.basename(sep.calls[0]) == "a.wav"
    _, cost_path = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0)
    assert json.loads(open(cost_path, encoding="utf-8").read())["windows"] == 1


def test_long_audio_is_separated_in_overlapping_windows_and_streamed_to_disk(tmp_path, capsys):
    video = tmp_path / "long.mkv"
    sep = PassThroughSeparator()
    api = CopyingApi()
    failures = _run(
        tmp_path,
        [video],
        separator=sep,
        api=api,
        extract=make_extract(seconds=12.0),
        convert=copy_convert,
        chunk_min=0.1,  # 6 s windows, 1 s overlap -> [0,6], [5,11], [10,12]
        chunk_overlap=1.0,
        torch=FakeTorch(FakeCuda(available=False)),
    )
    assert failures == 0
    assert sep.window_frames == [96000, 96000, 32000]
    assert all(os.path.basename(path).startswith("window-") for path in sep.calls)
    wav, cost_path = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0.1, chunk_overlap=1.0)
    assert len(_read_samples(wav)) == 12 * 16000
    cost = json.loads(open(cost_path, encoding="utf-8").read())
    assert cost["windows"] == 3 and cost["chunk_min"] == 0.1 and cost["chunk_overlap"] == 1.0
    out = capsys.readouterr().out
    assert "windows=3" in out and "peak_rss_bytes=" in out
    assert not any(os.path.exists(path) for path in sep.calls + api.saved)
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == sorted([os.path.basename(wav), os.path.basename(cost_path)])


class _ReturnedStem:
    """A stand-in for a returned stem tensor that supports weak references."""

    def __init__(self, path):
        self.path = path


class WeakrefSeparator:
    """Records weakrefs to everything it returns, noting any previous-window object still alive at the next call."""

    samplerate = 44100

    def __init__(self):
        self.calls = []
        self.refs = []
        self.leaks = []

    def separate_audio_file(self, wav):
        gc.collect()
        if self.refs:
            alive = sum(1 for r in self.refs[-1] if r() is not None)
            if alive:
                self.leaks.append(alive)
        origin = _ReturnedStem(wav)
        separated = {name: _ReturnedStem(wav) for name in ("drums", "bass", "other", "vocals")}
        self.refs.append([weakref.ref(origin), *(weakref.ref(v) for v in separated.values())])
        self.calls.append(wav)
        return origin, separated


class StemFileApi:
    """Writes a stem file without retaining the returned stem object."""

    def __init__(self):
        self.saved = []

    def save_audio(self, vocals, path, samplerate=None):
        shutil.copyfile(vocals.path, path)
        self.saved.append(path)


def test_previous_window_stems_are_collected_before_the_next_separator_call(tmp_path):
    """Only one window's tensors may be alive: each window's returned objects must be released once its stem
    is written, before the next separator call runs."""
    sep = WeakrefSeparator()
    failures = _run(
        tmp_path,
        [tmp_path / "long.mkv"],
        separator=sep,
        api=StemFileApi(),
        extract=make_extract(seconds=12.0),
        convert=copy_convert,
        chunk_min=0.1,  # 6 s windows, 1 s overlap -> 3 windows
        chunk_overlap=1.0,
        torch=FakeTorch(FakeCuda(available=False)),
    )
    gc.collect()
    assert failures == 0 and len(sep.calls) == 3
    assert sep.leaks == [], "previous window's returned objects were still alive when the next call started"
    assert all(r() is None for refs in sep.refs for r in refs), "every window's returned objects are collected"


def test_chunk_plan_rejects_an_overlap_bigger_than_half_the_window():
    with pytest.raises(ValueError, match="at most half"):
        sv.chunk_plan(12 * 16000, 16000, 0.1, 5.0)
    assert sv.chunk_plan(12 * 16000, 16000, 0.1, 3.0) is not None  # exactly half is still fine


def test_main_rejects_an_overlap_bigger_than_half_the_window(tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        sv.main(["--out", str(tmp_path), "--chunk-min", "0.1", "--chunk-overlap", "5", "ep.mkv"])
    assert exc.value.code == 2
    assert "at most half" in capsys.readouterr().err


class AlternatingSeparator:
    """Hands each window back as a different constant tone, so a missing crossfade shows up."""

    samplerate = 44100
    TONES = (8000, -8000)

    def __init__(self):
        self.calls = []

    def separate_audio_file(self, wav):
        self.calls.append(wav)
        with wave.open(wav, "rb") as w:
            duration_s = w.getnframes() / w.getframerate()
        value = self.TONES[(len(self.calls) - 1) % len(self.TONES)]
        return object(), {"vocals": (value, int(round(duration_s * self.samplerate)))}


class Constant44kApi:
    """Writes the vocals the way demucs.api.save_audio does: 44.1 kHz stereo s16."""

    def __init__(self):
        self.saved = []

    def save_audio(self, vocals, path, samplerate=None):
        assert samplerate == 44100
        value, frames = vocals
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(44100)
            w.writeframes((array("h", [int(value)]) * (frames * 2)).tobytes())
        self.saved.append(path)


def resample_44k_stereo_to_16k_mono(src, dst, seen=None):
    """A pure-Python stand-in for the ffmpeg step: downmix 44.1 kHz stereo to 16 kHz mono."""
    with wave.open(src, "rb") as w:
        channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
        if seen is not None:
            seen.append((channels, width, rate))
        assert (channels, width, rate) == (2, 2, 44100)
        frames = w.getnframes()
        raw = array("h")
        raw.frombytes(w.readframes(frames))
    if sys.byteorder != "little":
        raw.byteswap()
    out_frames = int(round(frames * sv.OUTPUT_RATE / rate))
    out = array("h", [0]) * out_frames
    for i in range(out_frames):
        pos = i * frames / out_frames
        j = int(pos)
        frac = pos - j
        a = (raw[2 * j] + raw[2 * j + 1]) // 2
        if j + 1 < frames:
            b = (raw[2 * (j + 1)] + raw[2 * (j + 1) + 1]) // 2
            out[i] = int(round(a * (1.0 - frac) + b * frac))
        else:
            out[i] = a
    if sys.byteorder != "little":
        out.byteswap()
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sv.OUTPUT_RATE)
        w.writeframes(out.tobytes())


def test_crossfade_blends_different_adjacent_windows_at_the_overlap_midpoint(tmp_path):
    seconds = 12.0
    video = tmp_path / "tones.mkv"
    seen_rates = []

    def extract(_video, td):
        path = os.path.join(td, "a.wav")
        _write_wav(path, seconds)
        return path

    def convert(src, dst):
        resample_44k_stereo_to_16k_mono(src, dst, seen_rates)

    assert (
        _run(
            tmp_path,
            [video],
            separator=AlternatingSeparator(),
            api=Constant44kApi(),
            extract=extract,
            convert=convert,
            chunk_min=0.1,  # 6 s windows, 1 s overlap -> tones +8000, -8000, +8000
            chunk_overlap=1.0,
            torch=FakeTorch(FakeCuda(available=False)),
        )
        == 0
    )
    assert len(seen_rates) == 3, "every window goes through the convert step"
    assert all(rate == (2, 2, 44100) for rate in seen_rates), "the convert step sees 44.1 kHz stereo"
    wav, _ = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0.1, chunk_overlap=1.0)
    got = _read_samples(wav)
    assert len(got) == int(seconds * 16000)
    overlap = int(1.0 * 16000)
    # Each seam blends +8000 into -8000 or back; the midpoint must be the 50/50 blend.
    assert abs(int(got[80000 + overlap // 2])) <= 2
    assert abs(int(got[160000 + overlap // 2])) <= 2
    assert abs(int(got[80000]) - 8000) <= 2
    assert abs(int(got[160000]) - (-8000)) <= 2
    for seam in (80000, 160000):
        steps = [abs(int(got[i]) - int(got[i - 1])) for i in range(seam, seam + overlap)]
        assert max(steps) <= 4, "no step discontinuity across the crossfade"


def test_peak_traced_memory_stays_flat_as_the_input_length_doubles(tmp_path):
    def trial(name, seconds):
        root = tmp_path / name
        root.mkdir()

        def extract(_video, td):
            path = os.path.join(td, "a.wav")
            with wave.open(path, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                left = int(seconds * 16000)
                chunk = b"\0\0" * 65536
                while left:
                    frames = min(left, 65536)
                    w.writeframes(chunk[: frames * 2])
                    left -= frames
            return path

        class WindowModel:
            samplerate = 44100

            def separate_audio_file(self, wav):
                with wave.open(wav, "rb") as w:
                    frames = w.getnframes()
                    w.readframes(frames)  # what the model holds in RAM is the window, never the film
                return object(), {"vocals": frames}

        class BlankApi:
            def save_audio(self, frames, path, samplerate=None):
                with wave.open(path, "wb") as w:
                    w.setnchannels(1)
                    w.setsampwidth(2)
                    w.setframerate(16000)
                    chunk = b"\0\0" * 65536
                    left = frames
                    while left:
                        n = min(left, 65536)
                        w.writeframes(chunk[: n * 2])
                        left -= n

        tracemalloc.start()
        try:
            failures = sv.separate_episodes(
                [str(root / "synthetic.mkv")],
                str(root / "out"),
                model="htdemucs",
                device="cpu",
                segment=7.8,
                chunk_min=0.5,
                chunk_overlap=0.5,
                separator=WindowModel(),
                demucs=FakeDemucs(),
                demucs_api=BlankApi(),
                torch=FakeTorch(FakeCuda(available=False)),
                extract=extract,
                convert=copy_convert,
            )
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert failures == 0
        return peak

    short, long = trial("short", 300.0), trial("long", 600.0)
    assert long - short < 2 * 1024 * 1024, f"peak traced memory grew with input length: short={short} long={long}"


def test_window_temp_files_are_removed_on_success_and_failure(tmp_path, monkeypatch):
    td = tmp_path / "td"

    class KeepTd:
        def __enter__(self):
            td.mkdir(exist_ok=True)
            return str(td)

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(sv.tempfile, "TemporaryDirectory", KeepTd)

    def extract(_video, td_path):
        path = os.path.join(td_path, "a.wav")
        _write_wav(path, 12.0)
        return path

    sep, api = PassThroughSeparator(), CopyingApi()
    assert (
        _run(
            tmp_path,
            [tmp_path / "ok.mkv"],
            separator=sep,
            api=api,
            extract=extract,
            convert=copy_convert,
            chunk_min=0.1,
            chunk_overlap=1.0,
            torch=FakeTorch(FakeCuda(available=False)),
        )
        == 0
    )
    assert not any(os.path.exists(path) for path in sep.calls + api.saved)
    assert not list(td.glob("window-*"))
    assert not [p for p in (tmp_path / "out").iterdir() if p.name.startswith(".vocals-")]

    sep2, api2 = PassThroughSeparator(fail_on=2), CopyingApi()
    assert (
        _run(
            tmp_path,
            [tmp_path / "fails.mkv"],
            separator=sep2,
            api=api2,
            extract=extract,
            convert=copy_convert,
            chunk_min=0.1,
            chunk_overlap=1.0,
            torch=FakeTorch(FakeCuda(available=False)),
        )
        == 1
    )
    assert not any(os.path.exists(path) for path in sep2.calls + api2.saved)
    assert not list(td.glob("window-*"))
    assert not [p for p in (tmp_path / "out").iterdir() if p.name.startswith(".vocals-")]


class ShiftConvert:
    """A stand-in for the 44.1 kHz round trip gaining or losing a few frames per window stem."""

    def __init__(self, delta, only_index=None):
        self.delta = delta
        self.only_index = only_index
        self.calls = []

    def __call__(self, src, dst):
        index = len(self.calls)
        self.calls.append(src)
        with wave.open(src, "rb") as w:
            channels, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            frames = w.getnframes()
            data = w.readframes(frames)
        if self.only_index is None or index == self.only_index:
            if self.delta < 0:
                data = data[: (frames + self.delta) * 2]
            elif self.delta > 0:
                data = data + b"\0\0" * self.delta
        with wave.open(dst, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(width)
            w.setframerate(rate)
            w.writeframes(data)


@pytest.mark.parametrize("delta", [2, -2])
def test_window_stem_a_couple_frames_off_blends_to_the_planned_length(tmp_path, capsys, delta):
    video = tmp_path / "long.mkv"
    failures = _run(
        tmp_path,
        [video],
        separator=PassThroughSeparator(),
        api=CopyingApi(),
        extract=make_extract(seconds=12.0),
        convert=ShiftConvert(delta),
        chunk_min=0.1,  # 6 s windows, 1 s overlap -> [96000, 96000, 32000] frames
        chunk_overlap=1.0,
        torch=FakeTorch(FakeCuda(available=False)),
    )
    assert failures == 0
    wav, _ = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0.1, chunk_overlap=1.0)
    assert len(_read_samples(wav)) == 12 * 16000, "the blend pads/trims back to the plan"
    assert capsys.readouterr().out.count("frame count adjusted") == 1, "one log line per episode"


def test_last_window_a_few_frames_short_of_the_overlap_still_succeeds(tmp_path, capsys):
    total = 176001  # windows [96000, 96000, 16001]: the last is one frame over the 16000-frame overlap

    def extract(_video, td):
        path = os.path.join(td, "a.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(b"\0\0" * total)
        return path

    video = tmp_path / "long.mkv"
    failures = _run(
        tmp_path,
        [video],
        separator=PassThroughSeparator(),
        api=CopyingApi(),
        extract=extract,
        convert=ShiftConvert(-2, only_index=2),  # the round trip eats two frames of the last window
        chunk_min=0.1,
        chunk_overlap=1.0,
        torch=FakeTorch(FakeCuda(available=False)),
    )
    assert failures == 0
    wav, _ = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0.1, chunk_overlap=1.0)
    assert len(_read_samples(wav)) == total
    assert "frame count adjusted" in capsys.readouterr().out


def test_window_stem_far_off_the_plan_still_fails_loudly(tmp_path):
    video = tmp_path / "long.mkv"
    failures = _run(
        tmp_path,
        [video],
        separator=PassThroughSeparator(),
        api=CopyingApi(),
        extract=make_extract(seconds=12.0),
        convert=ShiftConvert(-1000, only_index=1),
        chunk_min=0.1,
        chunk_overlap=1.0,
        torch=FakeTorch(FakeCuda(available=False)),
    )
    assert failures == 1
    _, cost_path = sv.stem_paths(str(tmp_path / "out"), str(video), chunk_min=0.1, chunk_overlap=1.0)
    assert "tolerance" in json.loads(open(cost_path, encoding="utf-8").read())["error"]


def test_cpu_and_cuda_share_one_cache_file_by_design(tmp_path):
    import inspect

    assert "device" not in inspect.signature(sv.cache_key).parameters
    assert "device" not in inspect.signature(sv.stem_paths).parameters
    video = tmp_path / "ep.mkv"
    extract_calls = []
    sep = FakeSeparator()
    extract = make_extract(seconds=2.0, calls=extract_calls)
    assert _run(tmp_path, [video], separator=sep, extract=extract, device="cuda") == 0
    wav, _ = sv.stem_paths(str(tmp_path / "out"), str(video))
    assert os.path.exists(wav)
    assert _run(tmp_path, [video], separator=sep, extract=extract, device="cpu") == 0
    assert len(extract_calls) == 1 and len(sep.calls) == 1, "the cpu run reused the cuda stem"
