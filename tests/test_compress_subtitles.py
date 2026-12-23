"""Checks for tools/compress_subtitles.py -- the one-off conversion of an existing
XenaRathon/DubTitlerr-subtitles checkout to the compressed layout.

TDD entry point. The script does not exist yet; the first run must fail at import.
"""

import json
import lzma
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
    snapshot = {
        str(p.relative_to(repo)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in repo.rglob("*")
        if p.is_file()
    }

    stats = cs.convert_repo(str(repo))

    assert stats["converted"] == 0
    assert stats["errors"] == []
    after = {
        str(p.relative_to(repo)): (p.read_bytes(), p.stat().st_mtime_ns)
        for p in repo.rglob("*")
        if p.is_file()
    }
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
