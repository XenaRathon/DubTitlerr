"""Remote ffmpeg over SSH: opt-in resolution, host/path hardening, streamed output and
local fallback. No real ssh or ffmpeg needed."""

import os
import shlex
import subprocess
import sys
import types
import wave

import pytest

import common
import settings_registry


def _stub_faster_whisper():
    if "faster_whisper" in sys.modules:
        return
    fake = types.ModuleType("faster_whisper")

    class _UnusedWhisperModel:
        def __init__(self, *a, **kw):
            raise AssertionError("WhisperModel must never be instantiated by these tests")

    fake.WhisperModel = _UnusedWhisperModel
    sys.modules["faster_whisper"] = fake


_stub_faster_whisper()
import generate  # noqa: E402  (must follow the faster_whisper stub above)

_SSH_ENV = (
    "FFMPEG_SSH",
    "FFMPEG_SSH_MAP",
    "FFMPEG_SSH_HOST",
    "FFMPEG_SSH_LOCAL_PREFIX",
    "FFMPEG_SSH_REMOTE_PREFIX",
    "FFMPEG_SSH_CONNECT_TIMEOUT",
)


@pytest.fixture(autouse=True)
def _isolate_ssh(monkeypatch):
    for key in _SSH_ENV:
        monkeypatch.delenv(key, raising=False)
    common._SSH_LOGGED.clear()
    common.SSH_FALLBACK_COUNT = 0
    yield


def _episode(tmp_path):
    root = tmp_path / "media"
    show = root / "Show Name"
    show.mkdir(parents=True)
    video = show / "ep 01.mkv"
    video.write_bytes(b"video")
    return root, video


def test_off_by_default_returns_none_and_ignores_sshfs_mounts(tmp_path, monkeypatch):
    mount = tmp_path / "mnt"
    mount.mkdir()
    video = mount / "ep.mkv"
    video.write_bytes(b"video")
    mounts = tmp_path / "mounts"
    mounts.write_text(f"user@nas:/srv/media {mount} fuse.sshfs rw 0 0\n")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) is None
    monkeypatch.setenv("FFMPEG_SSH_HOST", "-oProxyCommand=bad")
    for off in ("0", "false", "no", "off", " "):
        monkeypatch.setenv("FFMPEG_SSH", off)
        assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) is None


def test_invalid_ffmpeg_ssh_value_names_the_variable(monkeypatch):
    monkeypatch.setenv("FFMPEG_SSH", "maybe")
    with pytest.raises(ValueError, match="FFMPEG_SSH"):
        common.ssh_enabled()


def test_off_default_never_runs_ssh_on_an_sshfs_path(tmp_path, monkeypatch):
    mount = tmp_path / "mnt"
    mount.mkdir()
    video = mount / "ep.mkv"
    video.write_bytes(b"video")
    mounts = tmp_path / "mounts"
    mounts.write_text(f"user@nas:/srv/media {mount} fuse.sshfs rw 0 0\n")
    real_resolve = common.resolve_ssh_remote
    monkeypatch.setattr(common, "resolve_ssh_remote", lambda v, **kw: real_resolve(v, mounts_path=str(mounts)))
    monkeypatch.setattr(generate, "_resolve_ssh_remote", lambda v: real_resolve(v, mounts_path=str(mounts)))
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0] == "ffmpeg":
            with open(cmd[-1], "wb") as f:
                f.write(b"x" * 2000)
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        raise AssertionError("ssh must not run when FFMPEG_SSH is off")

    monkeypatch.setattr(generate.subprocess, "run", fake_run)
    monkeypatch.setattr(common.subprocess, "run", fake_run)

    wav = tmp_path / "a.wav"
    assert generate.extract_wav(str(video), 1, str(wav)) is True
    assert [c[0] for c in calls] == ["ffmpeg"]
    calls.clear()
    sub = tmp_path / "a.ass"
    assert common.extract_sub(str(video), 1, str(sub)) is True
    assert [c[0] for c in calls] == ["ffmpeg"]


def test_map_method_maps_longest_prefix(tmp_path, monkeypatch):
    root, video = _episode(tmp_path)
    monkeypatch.setenv("FFMPEG_SSH", "1")
    monkeypatch.setenv("FFMPEG_SSH_MAP", f"{root}=shorthost:/short,{root / 'Show Name'}=longhost:/long")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(tmp_path / "none")) == (
        "longhost",
        "/long/ep 01.mkv",
    )


def test_host_and_prefixes_method(tmp_path, monkeypatch):
    root, video = _episode(tmp_path)
    monkeypatch.setenv("FFMPEG_SSH", "1")
    monkeypatch.setenv("FFMPEG_SSH_HOST", "user@nas")
    monkeypatch.setenv("FFMPEG_SSH_LOCAL_PREFIX", str(root))
    monkeypatch.setenv("FFMPEG_SSH_REMOTE_PREFIX", "/srv/library")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(tmp_path / "none")) == (
        "user@nas",
        "/srv/library/Show Name/ep 01.mkv",
    )


def test_mounts_method_decodes_octal_escapes(tmp_path, monkeypatch):
    mount = tmp_path / "mnt with space"
    show = mount / "Show Name"
    show.mkdir(parents=True)
    video = show / "ep 01.mkv"
    video.write_bytes(b"video")
    mounts = tmp_path / "mounts"
    escaped_mount = str(mount).replace(" ", "\\040")
    mounts.write_text(f"user@nas:/srv/my\\040media {escaped_mount} fuse.sshfs rw 0 0\n")
    monkeypatch.setenv("FFMPEG_SSH", "1")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) == (
        "user@nas",
        "/srv/my media/Show Name/ep 01.mkv",
    )
    assert common._unescape_mount_field(r"/a\040b\011c") == "/a b\tc"


def test_longest_prefix_wins_across_all_three_methods(tmp_path, monkeypatch):
    root, video = _episode(tmp_path)
    show = root / "Show Name"
    mounts = tmp_path / "mounts"
    mounts.write_text(f"mounthost:/mnt {root} fuse.sshfs rw 0 0\n")
    monkeypatch.setenv("FFMPEG_SSH", "1")
    monkeypatch.setenv("FFMPEG_SSH_MAP", f"{root}=maphost:/map,{show}=longhost:/long")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) == (
        "longhost",
        "/long/ep 01.mkv",
    )
    monkeypatch.setenv("FFMPEG_SSH_MAP", f"{root}=maphost:/map")
    monkeypatch.setenv("FFMPEG_SSH_HOST", "hosthost")
    monkeypatch.setenv("FFMPEG_SSH_LOCAL_PREFIX", str(show))
    monkeypatch.setenv("FFMPEG_SSH_REMOTE_PREFIX", "/host")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) == (
        "hosthost",
        "/host/ep 01.mkv",
    )
    monkeypatch.delenv("FFMPEG_SSH_HOST")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) == (
        "maphost",
        "/map/Show Name/ep 01.mkv",
    )


@pytest.mark.parametrize("bad", ["-oProxyCommand=x", "bad host", "bad\nhost", "bad\thost"])
def test_bad_host_rejected_from_host_env(tmp_path, monkeypatch, bad):
    root, video = _episode(tmp_path)
    monkeypatch.setenv("FFMPEG_SSH", "1")
    monkeypatch.setenv("FFMPEG_SSH_HOST", bad)
    monkeypatch.setenv("FFMPEG_SSH_LOCAL_PREFIX", str(root))
    with pytest.raises(ValueError, match="FFMPEG_SSH_HOST"):
        common.resolve_ssh_remote(str(video), mounts_path=str(tmp_path / "none"))


def test_bad_host_with_control_char_rejected():
    with pytest.raises(ValueError, match="safe ssh host"):
        common.ssh_command("bad\x00host", ["ffmpeg"])


@pytest.mark.parametrize("bad", ["-oProxyCommand=x", "bad host", "bad\nhost"])
def test_bad_host_rejected_from_map(tmp_path, monkeypatch, bad):
    root, video = _episode(tmp_path)
    monkeypatch.setenv("FFMPEG_SSH", "1")
    monkeypatch.setenv("FFMPEG_SSH_MAP", f"{root}={bad}:/srv")
    with pytest.raises(ValueError, match="FFMPEG_SSH_MAP"):
        common.resolve_ssh_remote(str(video), mounts_path=str(tmp_path / "none"))


@pytest.mark.parametrize("bad", ["-oProxyCommand=x", "bad host"])
def test_bad_host_in_mounts_is_skipped(tmp_path, monkeypatch, bad):
    mount = tmp_path / "mnt"
    mount.mkdir()
    video = mount / "ep.mkv"
    video.write_bytes(b"video")
    mounts = tmp_path / "mounts"
    escaped_host = bad.replace(" ", "\\040")
    mounts.write_text(f"{escaped_host}:/srv {mount} fuse.sshfs rw 0 0\n")
    monkeypatch.setenv("FFMPEG_SSH", "1")
    assert common.resolve_ssh_remote(str(video), mounts_path=str(mounts)) is None


def test_helper_rejects_bad_host_and_puts_host_after_double_dash():
    with pytest.raises(ValueError, match="safe ssh host"):
        common.ssh_command("-oProxyCommand=x", ["ffmpeg"])
    cmd = common.ssh_command("user@nas", ["ffmpeg", "-i", "/srv/Show Name; rm -rf /tmp/$HOME/it's.mkv"])
    assert cmd[:6] == ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={common.SSH_DEFAULT_CONNECT_TIMEOUT}", "--"]
    assert cmd[6] == "user@nas"
    assert "StrictHostKeyChecking" not in " ".join(cmd)
    remote_items = shlex.split(cmd[7])
    assert remote_items[2] == "/srv/Show Name; rm -rf /tmp/$HOME/it's.mkv"


def test_connect_timeout_env_configures_and_validates(monkeypatch):
    monkeypatch.setenv("FFMPEG_SSH_CONNECT_TIMEOUT", "7")
    assert common.ssh_connect_timeout() == 7
    cmd = common.ssh_command("user@nas", ["ffmpeg"])
    assert "ConnectTimeout=7" in cmd
    for raw in ("0", "-1", "301", "abc"):
        monkeypatch.setenv("FFMPEG_SSH_CONNECT_TIMEOUT", raw)
        with pytest.raises(ValueError, match="FFMPEG_SSH_CONNECT_TIMEOUT"):
            common.ssh_connect_timeout()


def test_extract_wav_ssh_streams_pcm_and_writes_a_valid_wav_header(tmp_path, monkeypatch):
    monkeypatch.setenv("FFMPEG_SSH_CONNECT_TIMEOUT", "7")
    remote = "/srv/Show Name; rm -rf /tmp/$HOME/it's.mkv"
    pcm = b"\x02\x00" * 1000
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        kwargs["stdout"].write(pcm)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    wav = tmp_path / "out.wav"
    assert generate._extract_wav_ssh("user@nas", remote, 1, str(wav)) is True

    cmd, kwargs = calls[0]
    assert cmd[:7] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=7", "--", "user@nas"]
    assert shlex.split(cmd[7]) == [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        remote,
        "-map",
        "0:1",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        "-af",
        generate.AUDIO_FILTER,
        "-f",
        "s16le",
        "pipe:1",
    ]
    assert "capture_output" not in kwargs
    assert kwargs["stdout"] is not subprocess.PIPE
    with wave.open(str(wav), "rb") as wf:
        assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate()) == (1, 2, 16000)
        assert wf.readframes(wf.getnframes()) == pcm


def test_extract_wav_ssh_drops_odd_trailing_pcm_byte(tmp_path, monkeypatch):
    pcm = b"\x01\x00" * 600 + b"\x07"

    def fake_run(cmd, **kwargs):
        kwargs["stdout"].write(pcm)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    wav = tmp_path / "out.wav"
    assert generate._extract_wav_ssh("user@nas", "/srv/a.mkv", 1, str(wav)) is True
    with wave.open(str(wav), "rb") as wf:
        assert wf.readframes(wf.getnframes()) == pcm[:-1]
    assert os.path.getsize(wav) == 44 + len(pcm) - 1


def test_extract_wav_falls_back_to_local_with_reason_and_count(tmp_path, monkeypatch, capsys):
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"video")
    remote = "/srv/secret/Show Name/ep.mkv"
    monkeypatch.setattr(generate, "_resolve_ssh_remote", lambda v: ("user@nas", remote))
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if cmd[0] == "ssh":
            kwargs["stdout"].write(b"\x00" * 500)
            kwargs["stderr"].write(f"ssh: cannot open {remote}: no route to host\n".encode())
            return subprocess.CompletedProcess(cmd, 255)
        with open(cmd[-1], "wb") as f:
            f.write(b"w" * 2000)
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(generate.subprocess, "run", fake_run)
    wav = tmp_path / "a.wav"
    assert generate.extract_wav(str(video), 1, str(wav)) is True

    assert [c[0][0] for c in calls] == ["ssh", "ffmpeg"]
    assert calls[0][0][6] == "user@nas"
    out = capsys.readouterr().out
    assert out.count("ffmpeg over ssh on user@nas") == 1
    assert "exit 255" in out and "no route to host" in out and "falling back to local ffmpeg" in out
    assert remote not in out
    assert common.SSH_FALLBACK_COUNT == 1


def test_extract_sub_falls_back_after_both_ssh_modes_and_logs_once_per_episode(tmp_path, monkeypatch, capsys):
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"video")
    monkeypatch.setattr(common, "resolve_ssh_remote", lambda v: ("user@nas", "/srv/Show Name/ep.mkv"))
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        if cmd[0] == "ssh":
            kwargs["stdout"].write(b"partial")
            kwargs["stderr"].write(b"ssh: Permission denied\n")
            return subprocess.CompletedProcess(cmd, 255)
        with open(cmd[-1], "wb") as f:
            f.write(b"[Script Info]\n")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    out = tmp_path / "s.ass"
    assert common.extract_sub(str(video), 1, str(out)) is True
    assert [c[0][0] for c in calls] == ["ssh", "ssh", "ffmpeg"]
    assert common.SSH_FALLBACK_COUNT == 1
    logged = capsys.readouterr().out
    assert logged.count("ffmpeg over ssh on user@nas") == 1
    assert "exit 255" in logged and "Permission denied" in logged and "falling back to local ffmpeg" in logged


def test_extract_sub_ssh_streams_output_and_quotes_remote_path(tmp_path, monkeypatch, capsys):
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"video")
    remote = "/srv/Show Name; touch /tmp/x/ep's.mkv"
    monkeypatch.setattr(common, "resolve_ssh_remote", lambda v: ("user@nas", remote))
    payload = b"[Script Info]\n"
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        kwargs["stdout"].write(payload)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    out = tmp_path / "s.ass"
    assert common.extract_sub(str(video), 1, str(out)) is True

    assert len(calls) == 1
    assert out.read_bytes() == payload
    cmd, kwargs = calls[0]
    assert cmd[:7] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "--", "user@nas"]
    assert shlex.split(cmd[7]) == [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        remote,
        "-map",
        "0:1",
        "-c:s",
        "copy",
        "-f",
        "ass",
        "pipe:1",
    ]
    assert "capture_output" not in kwargs
    assert capsys.readouterr().out == "ffmpeg over ssh on user@nas\n"


def test_extract_sub_ssh_removes_partial_output_on_failure(tmp_path, monkeypatch):
    out = tmp_path / "s.ass"

    def fake_run(cmd, **kwargs):
        kwargs["stdout"].write(b"partial")
        kwargs["stderr"].write(b"boom")
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    assert common.extract_sub_ssh("user@nas", "/srv/a.mkv", 1, str(out)) is False
    assert not out.exists()


def test_extract_wav_ssh_with_a_real_child_writes_header_after_streamed_pcm(tmp_path, monkeypatch):
    script = "import sys; sys.stdout.buffer.write(bytes((i * 7 + 3) % 256 for i in range(2048))); sys.stdout.buffer.flush()"
    monkeypatch.setattr(common, "ssh_command", lambda host, remote, timeout=None: [sys.executable, "-c", script])
    pcm = bytes((i * 7 + 3) % 256 for i in range(2048))
    wav = tmp_path / "out.wav"
    assert generate._extract_wav_ssh("user@nas", "/srv/a.mkv", 1, str(wav)) is True
    assert os.path.getsize(wav) == 44 + len(pcm)
    assert wav.read_bytes()[:4] == b"RIFF"
    with wave.open(str(wav), "rb") as wf:
        assert (wf.getnchannels(), wf.getsampwidth(), wf.getframerate()) == (1, 2, 16000)
        assert wf.getnframes() == len(pcm) // 2
        assert wf.readframes(wf.getnframes()) == pcm
    assert list(tmp_path.iterdir()) == [wav]


def test_extract_wav_ssh_removes_partial_on_real_timeout_and_logs_stderr_tail(tmp_path, monkeypatch, capsys):
    script = (
        "import sys, time; sys.stdout.write('abc'); sys.stdout.flush(); "
        "sys.stderr.write('ssh timed out\\n'); sys.stderr.flush(); time.sleep(30)"
    )
    monkeypatch.setattr(common, "ssh_command", lambda host, remote, timeout=None: [sys.executable, "-c", script])
    monkeypatch.setattr(generate, "FFMPEG_TIMEOUT", 1)
    wav = tmp_path / "a.wav"
    assert generate._extract_wav_ssh("user@nas", "/srv/a.mkv", 1, str(wav)) is False
    assert not wav.exists()
    assert list(tmp_path.iterdir()) == []
    assert common.SSH_FALLBACK_COUNT == 1
    out = capsys.readouterr().out
    assert "timeout" in out and "ssh timed out" in out and "falling back to local ffmpeg" in out


def test_extract_sub_logs_empty_output_when_both_ssh_attempts_exit_zero_with_no_output(tmp_path, monkeypatch, capsys):
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"video")
    monkeypatch.setattr(common, "resolve_ssh_remote", lambda v: ("user@nas", "/srv/Show Name/ep.mkv"))
    monkeypatch.setattr(common, "ssh_command", lambda host, remote, timeout=None: [sys.executable, "-c", "pass"])
    real_run = subprocess.run

    def fake_run(cmd, *args, **kwargs):
        if cmd[0] == "ffmpeg":
            with open(cmd[-1], "wb") as f:
                f.write(b"[Script Info]\n")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(common.subprocess, "run", fake_run)
    out = tmp_path / "s.ass"
    assert common.extract_sub(str(video), 1, str(out)) is True
    assert common.SSH_FALLBACK_COUNT == 1
    logged = capsys.readouterr().out
    assert "(empty output)" in logged
    assert "exit 0" not in logged
    assert "falling back to local ffmpeg" in logged


def test_ffmpeg_ssh_settings_registered_and_validated():
    for key, kind in (
        ("FFMPEG_SSH", "bool"),
        ("FFMPEG_SSH_MAP", "string"),
        ("FFMPEG_SSH_HOST", "string"),
        ("FFMPEG_SSH_LOCAL_PREFIX", "string"),
        ("FFMPEG_SSH_REMOTE_PREFIX", "string"),
        ("FFMPEG_SSH_CONNECT_TIMEOUT", "int"),
    ):
        assert settings_registry.REGISTRY[key]["type"] == kind
    assert settings_registry.REGISTRY["FFMPEG_SSH"]["default"] is False
    assert settings_registry.REGISTRY["FFMPEG_SSH_CONNECT_TIMEOUT"]["default"] == 15
    assert settings_registry.REGISTRY["FFMPEG_SSH_CONNECT_TIMEOUT"]["min"] == 1
    assert settings_registry.REGISTRY["FFMPEG_SSH_CONNECT_TIMEOUT"]["max"] == 300
    assert settings_registry.validate("FFMPEG_SSH", True) is True
    assert settings_registry.validate("FFMPEG_SSH_CONNECT_TIMEOUT", 15) == 15
    assert settings_registry.validate("FFMPEG_SSH_HOST", "user@nas") == "user@nas"
    with pytest.raises(settings_registry.Invalid):
        settings_registry.validate("FFMPEG_SSH_CONNECT_TIMEOUT", 0)
    with pytest.raises(settings_registry.Invalid):
        settings_registry.validate("FFMPEG_SSH_HOST", "-oProxyCommand=x")
