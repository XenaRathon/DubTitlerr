"""The review-ui job's cached static ffmpeg: nothing from the cache runs, or reaches PATH, unverified.

The step scripts are lifted out of ci.yml and run for real under `bash -e` (the runner's default shell)
against stand-in binaries. Stdlib parsing only: CI installs no YAML library."""

import hashlib
import os
import re
import subprocess
import tarfile
from pathlib import Path

CI = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text(encoding="utf-8")
PINS = ("CI_FFMPEG_TAG", "CI_FFMPEG_VERSION", "CI_FFMPEG_TAR_SHA256", "CI_FFMPEG_SHA256", "CI_FFPROBE_SHA256")


def _job() -> str:
    return CI.split("\n  review-ui:\n", 1)[1].split("\n  osv-scan:\n", 1)[0]


def _steps() -> list[str]:
    return re.split(r"(?m)^      - ", _job())[1:]


def _step(fragment: str) -> str:
    (step,) = [s for s in _steps() if fragment in s.split("\n", 1)[0]]
    return step


def _script(fragment: str) -> str:
    body = _step(fragment).split("        run: |\n", 1)[1]
    return "".join(line[10:] + "\n" for line in body.splitlines() if not line or line.startswith(" " * 10))


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _binary(name: str) -> bytes:
    return f'#!/bin/sh\necho "{name} version stub"\n'.encode()


def _run(fragment: str, tmp_path: Path, **env: str) -> tuple[subprocess.CompletedProcess, str]:
    github_path = tmp_path / "github_path"
    github_path.touch()
    full_env = {
        **os.environ,
        "HOME": str(tmp_path),
        "GITHUB_PATH": str(github_path),
        "CI_FFMPEG_SHA256": _sha(_binary("ffmpeg")),
        "CI_FFPROBE_SHA256": _sha(_binary("ffprobe")),
        **env,
    }
    result = subprocess.run(["bash", "-e", "-c", _script(fragment)], env=full_env, capture_output=True, text=True)
    return result, github_path.read_text()


def _restored_cache(tmp_path: Path) -> Path:
    cache = tmp_path / ".local/ffmpeg"
    cache.mkdir(parents=True)
    for name in ("ffmpeg", "ffprobe"):
        (cache / name).write_bytes(_binary(name))
        (cache / name).chmod(0o755)
    return cache


def test_verified_cache_is_put_on_path(tmp_path):
    cache = _restored_cache(tmp_path)

    result, github_path = _run("on PATH", tmp_path)

    assert result.returncode == 0, result.stderr
    assert github_path == f"{cache}\n"


def test_tampered_binary_is_never_executed(tmp_path):
    cache = _restored_cache(tmp_path)
    marker = tmp_path / "executed"
    (cache / "ffprobe").write_text(f"#!/bin/sh\ntouch {marker}\n")

    result, github_path = _run("on PATH", tmp_path)

    assert result.returncode == 0, "the apt fallback still has to run"
    assert not marker.exists()
    assert github_path == ""
    assert not cache.exists()


def test_extra_file_beside_the_binaries_keeps_the_dir_off_path(tmp_path):
    cache = _restored_cache(tmp_path)
    (cache / "npm").write_text("#!/bin/sh\n")
    (cache / "npm").chmod(0o755)

    result, github_path = _run("on PATH", tmp_path)

    assert result.returncode == 0
    assert github_path == ""
    assert not cache.exists()


def test_missing_binary_falls_through(tmp_path):
    cache = _restored_cache(tmp_path)
    (cache / "ffprobe").unlink()

    result, github_path = _run("on PATH", tmp_path)

    assert result.returncode == 0
    assert github_path == ""


def _fake_release(tmp_path: Path) -> dict[str, str]:
    """A tarball shaped like the pinned one, plus a `curl` that hands it out."""
    top = "ffmpeg-V1-linux64-gpl"
    (tmp_path / "src" / top / "bin").mkdir(parents=True)
    for name in ("ffmpeg", "ffprobe"):
        (tmp_path / "src" / top / "bin" / name).write_bytes(_binary(name))
    tarball = tmp_path / "release.tar.xz"
    with tarfile.open(tarball, "w:xz") as tar:
        tar.add(tmp_path / "src" / top, arcname=top)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "curl").write_text(f'#!/bin/sh\nfor out; do :; done\ncp "{tarball}" "$out"\n')
    (stubs / "curl").chmod(0o755)
    return {
        "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
        "CI_FFMPEG_TAG": "T1",
        "CI_FFMPEG_VERSION": "V1",
        "CI_FFMPEG_TAR_SHA256": _sha(tarball.read_bytes()),
    }


def test_download_installs_exactly_the_two_verified_binaries(tmp_path):
    result, _ = _run("Download", tmp_path, **_fake_release(tmp_path))

    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in (tmp_path / ".local").rglob("*")) == ["ffmpeg", "ffmpeg", "ffprobe"]


def test_download_with_a_wrong_binary_pin_leaves_nothing_to_cache(tmp_path):
    result, _ = _run("Download", tmp_path, **_fake_release(tmp_path), CI_FFPROBE_SHA256="0" * 64)

    assert result.returncode != 0
    assert list((tmp_path / ".local").iterdir()) == []


def test_cache_is_saved_right_after_a_successful_download():
    steps = _steps()
    order = [
        next(i for i, s in enumerate(steps) if marker in s)
        for marker in ("actions/cache/restore@", "Download pinned", "actions/cache/save@", "on PATH", "run: npm ci")
    ]

    assert order == sorted(order)
    assert "actions/cache@" not in _job()
    assert "if: steps.ffmpeg-download.outcome == 'success'" in _step("Save")


def test_each_pin_is_written_once():
    for name in PINS:
        (value,) = re.findall(rf"(?m)^      {name}: (\S+)$", _job())
        assert CI.count(value) == 1, f"{name}'s value is repeated in ci.yml"


def test_worst_case_ffmpeg_setup_leaves_time_for_the_tests():
    """Every ffmpeg step hanging to its limit must still leave the rest of the job its ~6 minutes."""
    job_limit = int(re.search(r"(?m)^    timeout-minutes: (\d+)$", _job()).group(1))
    ffmpeg_steps = [s for s in _steps() if "ffmpeg" in s.split("\n", 1)[0].lower() and "on PATH" not in s]
    limits = [int(re.search(r"(?m)^        timeout-minutes: (\d+)$", s).group(1)) for s in ffmpeg_steps]

    assert len(limits) == 4
    assert sum(limits) + 6 < job_limit
