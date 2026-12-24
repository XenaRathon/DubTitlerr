"""Checks for tools/compress_subtitles.py -- the one-off conversion of an existing
XenaRathon/DubTitlerr-subtitles checkout to the compressed layout.

TDD entry point. The script does not exist yet; the first run must fail at import.
"""

import json
import lzma
import os
from pathlib import Path

import pytest


def _sha(data):
    import hashlib

    return hashlib.sha256(data).hexdigest()


def _repo(tmp_path):
    repo = tmp_path / "subs"
    season = repo / "subtitles" / "Show" / "Season 01"
    season.mkdir(parents=True)
    stem = season / "Show - S01E01 - Title"
    ass = b"[Script Info]\nTitle: Test\n"
    srt = b"1\n00:00:00,000 --> 00:00:01,000\nhi\n"
    (Path(str(stem) + ".ass")).write_bytes(ass)
    (Path(str(stem) + ".srt")).write_bytes(srt)
    manifest_dir = repo / "manifest"
    manifest_dir.mkdir()
    entry = {
        "show": "Show",
        "season": "Season 01",
        "episode_title": "Show - S01E01 - Title",
        "duration_seconds": 12.0,
        "status": "unreviewed",
        "sha256": "legacy-sha",
        "source": "1:2",
    }
    (manifest_dir / "Show.json").write_text(json.dumps([entry], indent=2) + "\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# DubTitlerr subtitles\n\n"
        "## Layout\n\n"
        "```\n"
        "subtitles/<Show>/<Season>/<Episode>.srt   — dialogue, SubRip format\n"
        "subtitles/<Show>/<Season>/<Episode>.ass   — the same dialogue, Advanced SubStation Alpha\n"
        "manifest/<Show>.json                      — one entry per episode: season, title, duration\n"
        "```\n\n"
        "## What this is not\n\n"
        "Not a translation.\n",
        encoding="utf-8",
    )
    return repo, stem, ass, srt


def test_conversion_replaces_ass_with_verified_xz_and_updates_manifest(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, ass, srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    srt_path = Path(str(stem) + ".srt")
    xz_path = Path(str(stem) + ".ass.xz")

    stats = cs.convert_repo(str(repo))

    assert stats["converted"] == 1
    assert stats["errors"] == []
    assert not ass_path.exists()
    assert xz_path.exists()
    assert lzma.decompress(xz_path.read_bytes()) == ass
    assert srt_path.read_bytes() == srt
    assert not Path(str(stem) + ".srt.xz").exists(), "the readable .srt must stay uncompressed"
    entries = json.loads((repo / "manifest" / "Show.json").read_text(encoding="utf-8"))
    entry = entries[0]
    assert entry["sha256"] == "legacy-sha"
    assert entry["source"] == "1:2"
    assert entry["files"] == {
        "ass": {
            "path": "subtitles/Show/Season 01/Show - S01E01 - Title.ass.xz",
            "sha256": _sha(xz_path.read_bytes()),
            "uncompressed_sha256": _sha(ass),
        },
        "srt": {
            "path": "subtitles/Show/Season 01/Show - S01E01 - Title.srt",
            "sha256": _sha(srt),
        },
    }


def test_conversion_updates_the_readme_with_how_to_get_a_readable_file(tmp_path):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)

    cs.convert_repo(str(repo))

    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert ".ass.xz" in readme
    assert "xz -dk" in readme and "xz -dc" in readme
    assert "subtitles/<Show>/<Season>/<Episode>.ass   —" not in readme
    assert "## What this is not" in readme, "existing README content must be preserved"


def test_conversion_creates_a_readme_with_reading_instructions_when_missing(tmp_path):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)
    (repo / "README.md").unlink()

    cs.convert_repo(str(repo))

    readme = (repo / "README.md").read_text(encoding="utf-8")
    assert ".ass.xz" in readme
    assert "xz -dk" in readme or "xz -dc" in readme


def test_second_run_changes_nothing_and_reports_zero_converted(tmp_path):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)
    cs.convert_repo(str(repo))
    snapshot = {str(p.relative_to(repo)): (p.read_bytes(), p.stat().st_mtime_ns) for p in repo.rglob("*") if p.is_file()}

    stats = cs.convert_repo(str(repo))

    assert stats["converted"] == 0
    assert stats["errors"] == []
    after = {str(p.relative_to(repo)): (p.read_bytes(), p.stat().st_mtime_ns) for p in repo.rglob("*") if p.is_file()}
    assert after == snapshot


def test_failed_round_trip_leaves_the_original_in_place(tmp_path, monkeypatch):
    import tools.compress_subtitles as cs

    repo, stem, _ass, _srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    xz_path = Path(str(stem) + ".ass.xz")
    monkeypatch.setattr(cs, "compress_ass", lambda data: b"not an xz stream")

    stats = cs.convert_repo(str(repo))

    assert stats["errors"], "a failed decompression verification must be reported"
    assert stats["converted"] == 0
    assert ass_path.exists(), "the original must not be removed before verification passes"
    assert not xz_path.exists()
    assert not list(Path(str(stem)).parent.glob("*.tmp")), "no temp file left behind"


def test_a_valid_xz_of_wrong_bytes_is_not_accepted_as_verified(tmp_path, monkeypatch):
    """The compare against the original bytes is the data-loss guard. A compressor that
    produces valid xz of the wrong bytes must be refused and leave the original in place."""
    import tools.compress_subtitles as cs

    repo, stem, _ass, _srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    xz_path = Path(str(stem) + ".ass.xz")
    monkeypatch.setattr(cs, "compress_ass", lambda data: lzma.compress(b"wrong subtitle bytes", format=lzma.FORMAT_XZ))

    stats = cs.convert_repo(str(repo))

    assert stats["errors"], "a round-trip mismatch must be reported"
    assert stats["converted"] == 0
    assert ass_path.exists(), "the original must not be removed when verification fails"
    assert not xz_path.exists()
    assert not list(Path(str(stem)).parent.glob("*.tmp"))


def test_conversion_sweeps_stale_temp_files(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, ass, _srt = _repo(tmp_path)
    season_dir = Path(str(stem)).parent
    stale = [
        season_dir / "Show - S01E01 - Title.ass.xz.tmp",
        season_dir / ".Show - S01E01 - Title.ass.xz.abc.tmp",
        repo / "manifest" / ".Show.json.abc.tmp",
        repo / ".README.md.abc.tmp",
    ]
    for path in stale:
        path.write_bytes(b"partial")

    stats = cs.convert_repo(str(repo))

    assert stats["errors"] == []
    for path in stale:
        assert not path.exists(), f"stale temp {path.name} should have been swept"
    xz_path = Path(str(stem) + ".ass.xz")
    assert xz_path.exists()
    assert lzma.decompress(xz_path.read_bytes()) == ass


def test_existing_matching_xz_is_verified_and_the_original_removed(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, ass, _srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    xz_path = Path(str(stem) + ".ass.xz")
    compressed = lzma.compress(ass, format=lzma.FORMAT_XZ)
    xz_path.write_bytes(compressed)

    stats = cs.convert_repo(str(repo))

    assert stats["errors"] == []
    assert not ass_path.exists()
    assert xz_path.read_bytes() == compressed


def test_existing_mismatched_xz_leaves_the_original_and_reports_an_error(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, _ass, _srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    xz_path = Path(str(stem) + ".ass.xz")
    xz_path.write_bytes(lzma.compress(b"a different subtitle", format=lzma.FORMAT_XZ))

    stats = cs.convert_repo(str(repo))

    assert stats["errors"]
    assert ass_path.exists()
    assert lzma.decompress(xz_path.read_bytes()) == b"a different subtitle"


def test_cli_requires_a_repo_directory_and_has_no_default(tmp_path):
    import tools.compress_subtitles as cs

    with pytest.raises(SystemExit):
        cs.main([])


def test_cli_reports_a_file_over_the_github_size_limit(tmp_path, monkeypatch, capsys):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)
    monkeypatch.setattr(cs, "GITHUB_MAX_FILE_BYTES", 16)

    code = cs.main(["--repo", str(repo)])

    captured = capsys.readouterr()
    output = (captured.out + captured.err).lower()
    assert code != 0
    assert "limit" in output
    assert "largest" in output or "over" in output


def _outside_xz(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(lzma.compress(data, format=lzma.FORMAT_XZ))


def test_manifest_entry_traversing_out_of_the_repo_is_refused(tmp_path):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)
    outside = tmp_path / "outside" / "Season 01" / "Evil.ass.xz"
    _outside_xz(outside, b"outside secret")
    before = outside.read_bytes()
    manifest_path = repo / "manifest" / "Show.json"
    evil = {
        "show": "../../outside",
        "season": "Season 01",
        "episode_title": "Evil",
        "duration_seconds": 1.0,
        "status": "unreviewed",
        "sha256": "legacy",
        "source": "1:2",
    }
    manifest_path.write_text(json.dumps([evil], indent=2) + "\n", encoding="utf-8")

    stats = cs.convert_repo(str(repo))

    assert stats["errors"]
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "files" not in entries[0]
    assert outside.read_bytes() == before


def test_symlinked_ass_file_is_refused_and_left_untouched(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, _ass, _srt = _repo(tmp_path)
    outside = tmp_path / "secret.ass"
    outside.write_bytes(b"secret dialogue")
    link = Path(str(stem)).with_name("Link.ass")
    link.symlink_to(outside)

    stats = cs.convert_repo(str(repo))

    assert stats["errors"]
    assert link.is_symlink()
    assert outside.read_bytes() == b"secret dialogue"
    assert not Path(str(link) + ".xz").exists()


def test_symlinked_existing_xz_is_refused_and_the_original_ass_stays(tmp_path):
    import tools.compress_subtitles as cs

    repo, stem, ass, _srt = _repo(tmp_path)
    ass_path = Path(str(stem) + ".ass")
    xz_path = Path(str(stem) + ".ass.xz")
    outside = tmp_path / "outside.xz"
    _outside_xz(outside, ass)
    before = outside.read_bytes()
    xz_path.symlink_to(outside)

    stats = cs.convert_repo(str(repo))

    assert stats["errors"]
    assert ass_path.read_bytes() == ass
    assert xz_path.is_symlink()
    assert outside.read_bytes() == before


def test_convert_file_refuses_a_path_outside_the_subtitles_root(tmp_path):
    import tools.compress_subtitles as cs

    outside = tmp_path / "outside.ass"
    outside.write_bytes(b"outside")
    root = tmp_path / "subtitles"
    root.mkdir()

    with pytest.raises(cs.ConversionError):
        cs.convert_file(str(outside), subtitles_root=str(root))

    assert outside.read_bytes() == b"outside"
    assert not Path(str(outside) + ".xz").exists()


def test_a_failed_write_leaves_the_existing_file_intact(tmp_path, monkeypatch):
    import tools.compress_subtitles as cs

    target = tmp_path / "existing.json"
    target.write_bytes(b"previously-good")
    real_open = open

    class PartialWriter:
        def __init__(self, handle):
            self._handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self._handle.close()
            return False

        def write(self, data):
            self._handle.write(data[:3] if isinstance(data, bytes) else data[:3])
            self._handle.close()
            raise OSError("disk full")

    def flaky_open(file, mode="r", *args, **kwargs):
        if "w" in mode and os.path.dirname(os.path.abspath(str(file))) == str(tmp_path):
            return PartialWriter(real_open(file, mode, *args, **kwargs))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", flaky_open)

    with pytest.raises(OSError):
        cs._write_if_changed(str(target), b"new content")

    assert target.read_bytes() == b"previously-good"
    assert [p.name for p in tmp_path.iterdir()] == ["existing.json"]


def test_size_check_skips_symlinks_to_large_files(tmp_path):
    import tools.compress_subtitles as cs

    repo, _stem, _ass, _srt = _repo(tmp_path)
    outside = tmp_path / "large-outside.bin"
    outside.write_bytes(b"x" * 1000)
    (repo / "subtitles" / "Show" / "large-link.bin").symlink_to(outside)

    report = cs.check_size_limit(str(repo), limit=500)

    assert report["violations"] == []
    assert report["largest_path"] != "subtitles/Show/large-link.bin"
