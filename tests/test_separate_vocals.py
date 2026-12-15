"""Tests for tools/separate_vocals.py: no GPU and no Demucs are needed."""

import json
import os
import subprocess
import sys
import wave

import pytest

from tools import asr_bakeoff as ab
from tools import separate_vocals as sv


def _write_wav(path, seconds=2.0, rate=16000, channels=1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\0\0" * int(rate * channels * seconds))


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


def _run(tmp_path, videos, extract=None, convert=None, force=False, separator=None, torch=None, api=None):
    out = tmp_path / "out"
    return sv.separate_episodes(
        [str(v) for v in videos],
        str(out),
        model="htdemucs",
        device="cuda",
        segment=7.8,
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
    assert ka == __import__("hashlib").sha256(os.path.abspath(str(a)).encode("utf-8")).hexdigest()[:16]
    assert sv.cache_key(os.path.relpath(a)) == ka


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
    assert cost["segment"] == 7.8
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
            "segment",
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

    def fake_make(api, **kwargs):
        seen.update(kwargs)
        return FakeSeparator()

    monkeypatch.setattr(sv, "make_separator", fake_make)
    monkeypatch.setattr(sv, "separate_episodes", lambda *a, **k: 0)
    rc = sv.main(["--out", str(tmp_path), "ep.mkv"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "--model unset: using the default htdemucs" in out
    assert "--device unset: using the default cuda" in out
    assert "--segment unset: using the default 7.8 s" in out
    assert seen["model"] == "htdemucs" and seen["device"] == "cuda" and seen["segment"] == 7.8
