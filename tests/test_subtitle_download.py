"""Tests for downloading a ready-made subtitle from the public subtitles repository.

All network traffic goes to a local fake HTTP server; there is no real network access here.
"""

from __future__ import annotations

import hashlib
import http.server
import json
import lzma
import os
import stat
import threading
import time
import unicodedata
import urllib.parse
from pathlib import Path

import pytest

import common
import decisions
import review_server as rs
import subtitle_download as sd
import tools.export_subtitles as export_subtitles

SHOW = "One Pace"
SEASON = "Season 19"
TITLE = "One Pace - S19E02 - The Big Showdown on the Judiciary Island!!"
DURATION = 700.0
ASS_TEXT = b"[Script Info]\nTitle: Test\n[Events]\nDialogue: 0,0:00:01.00,0:00:03.00,Default,,0,0,0,,Hello, world!\n"
SRT_TEXT = b"1\n00:00:01,000 --> 00:00:03,000\nHello, world!\n"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _compress(data: bytes) -> bytes:
    return lzma.compress(data, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=6)


def _manifest_entry(
    *,
    show=SHOW,
    season=SEASON,
    title=TITLE,
    duration=DURATION,
    ass=ASS_TEXT,
    srt=SRT_TEXT,
    status="unreviewed",
    ass_path=None,
    srt_path=None,
    ass_sha=None,
    ass_uncompressed_sha=None,
    srt_sha=None,
):
    compressed = _compress(ass) if ass is not None else None
    rel_ass = ass_path or f"subtitles/{show}/{season}/{title}.ass.xz"
    rel_srt = srt_path or f"subtitles/{show}/{season}/{title}.srt"
    files = {
        "ass": (
            {
                "path": rel_ass,
                "sha256": ass_sha or _sha(compressed),
                "uncompressed_sha256": ass_uncompressed_sha or _sha(ass),
            }
            if ass is not None
            else None
        ),
        "srt": {"path": rel_srt, "sha256": srt_sha or _sha(srt)} if srt is not None else None,
    }
    entry = {
        "show": show,
        "season": season,
        "episode_title": title,
        "duration_seconds": duration,
        "status": status,
        "sha256": "0" * 64,
        "source": "1234:5678.0",
        "files": files,
    }
    return entry, compressed, srt


class _Repo:
    """A local fake of raw.githubusercontent.com for one subtitles repository tree."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.status: dict[str, int] = {}
        self.redirects: dict[str, str] = {}
        self.delays: dict[str, float] = {}
        self.drips: dict[str, tuple[bytes, float]] = {}
        self.raw_responses: dict[str, tuple[bytes, float]] = {}
        self.requests: list[str] = []
        self.lock = threading.Lock()
        repo = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                path = urllib.parse.unquote(self.path.split("?", 1)[0])
                with repo.lock:
                    repo.requests.append(path)
                    delay = repo.delays.get(path, 0.0)
                    drip = repo.drips.get(path)
                    raw_response = repo.raw_responses.get(path)
                    redirect = repo.redirects.get(path)
                    code = repo.status.get(path)
                    data = repo.files.get(path)
                if delay:
                    time.sleep(delay)
                if raw_response is not None:
                    body, interval = raw_response
                    try:
                        if interval <= 0:
                            self.wfile.write(body)
                            self.wfile.flush()
                        else:
                            for byte in body:
                                time.sleep(interval)
                                self.wfile.write(bytes((byte,)))
                                self.wfile.flush()
                    except OSError:
                        pass
                    self.close_connection = True
                    return
                if drip is not None:
                    body, interval = drip
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    try:
                        for byte in body:
                            time.sleep(interval)
                            self.wfile.write(bytes((byte,)))
                            self.wfile.flush()
                    except OSError:
                        pass
                    return
                if redirect is not None:
                    self.send_response(302)
                    self.send_header("Location", redirect)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if code is not None:
                    body = b"upstream error\n"
                    self.send_response(code)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if data is None:
                    body = b"not found\n"
                    self.send_response(404)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                # Write in chunks so an oversized response still exercises the reader's cap.
                for i in range(0, len(data), 16384):
                    self.wfile.write(data[i : i + 16384])

            def log_message(self, format, *args):  # noqa: A002
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def put_manifest(self, entries, name=f"manifest/{SHOW}.json"):
        raw = json.dumps(entries, indent=2).encode("utf-8")
        self.files["/" + name] = raw
        return raw

    def put(self, path, data):
        self.files["/" + path] = data


@pytest.fixture
def repo():
    r = _Repo()
    yield r
    r.close()


@pytest.fixture(autouse=True)
def _library_root(tmp_path, monkeypatch):
    """Tests lay episodes under <tmp_path>/media, the configured MERGE_ROOTS library root."""
    monkeypatch.delenv("MERGE_ROOTS", raising=False)
    monkeypatch.setattr(rs, "ROOTS", [str(tmp_path / "media")])
    monkeypatch.setattr(common, "MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")


def _episode(tmp_path, *, show=SHOW, season=SEASON, name=TITLE, duration=DURATION, make_conf=False, parent=None):
    folder = (Path(parent) if parent is not None else tmp_path / "media") / show / season
    folder.mkdir(parents=True, exist_ok=True)
    stem = str(folder / name)
    video = stem + ".mkv"
    Path(video).write_bytes(b"not a real video")
    if make_conf:
        Path(stem + ".dubtitles.conf.json").write_text(
            json.dumps([{"start": 1.0, "end": 3.0, "text": "Hello, world!"}]), encoding="utf-8"
        )
    return stem, duration


def _serve(repo, entry=None, compressed=None, srt=None, *, manifest_extra=None):
    entry, compressed, srt = entry or _manifest_entry()
    entries = [entry] + (manifest_extra or [])
    raw = repo.put_manifest(entries)
    compressed = compressed or _compress(ASS_TEXT)
    repo.put(entry["files"]["ass"]["path"], compressed)
    if entry["files"].get("srt") and srt is not None:
        repo.put(entry["files"]["srt"]["path"], srt)
    return raw, entry, compressed, srt


# --- exact matching ---------------------------------------------------------------------------


def test_exact_show_episode_release_and_runtime_offers_both_formats(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(status="unreviewed")
    raw = repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is True
    match = result["match"]
    assert match["show"] == SHOW
    assert match["season"] == SEASON
    assert match["episode_title"] == TITLE
    assert match["status"] == "unreviewed"
    assert match["source"]["repo"] == "XenaRathon/DubTitlerr-subtitles"
    assert match["source"]["ref"] == "master"
    assert match["source"]["manifest"] == f"manifest/{SHOW}.json"
    assert match["source"]["manifest_sha256"] == _sha(raw)
    assert match["duration_seconds"] == DURATION
    assert match["duration_delta_seconds"] == 0.0
    assert [f["format"] for f in match["formats"]] == ["ass", "srt"]
    assert match["formats"][0]["compressed_sha256"] == _sha(compressed)
    assert match["formats"][0]["uncompressed_sha256"] == _sha(ASS_TEXT)
    assert match["formats"][1]["sha256"] == _sha(srt)
    assert result["downloadable"] is True
    assert result["blocked_reason"] == ""


@pytest.mark.parametrize(
    "change",
    [
        {"show": "Other Show"},
        {"season": "Season 20"},
        {"title": "One Pace - S19E03 - A Different Release Title"},
        {"duration": DURATION + 2.0},
    ],
)
def test_only_an_exact_match_is_offered(tmp_path, repo, change):
    kwargs = {k: v for k, v in change.items() if k != "title"}
    title = change.get("title", TITLE)
    entry, compressed, srt = _manifest_entry(title=title, **kwargs)
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    # The local episode keeps the ORIGINAL title, season and runtime; only the server differs.
    local_show = SHOW if "show" not in change else "Other Show"
    local_season = SEASON
    stem, duration = _episode(tmp_path, show=local_show, season=local_season)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is False
    assert result["reason"]


def test_a_running_time_difference_at_the_tolerance_boundary_is_exact_enough_but_over_is_not(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(duration=DURATION)
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, _ = _episode(tmp_path)

    assert sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION + 0.5)["found"] is True
    over = sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION + 0.51)
    assert over["found"] is False
    assert "running time" in over["reason"].lower()


def test_unknown_local_running_time_is_not_trusted(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, _ = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: None)

    assert result["found"] is False
    assert "running time" in result["reason"].lower()


def test_a_local_release_with_trailing_tags_matches_its_published_title(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path, name=TITLE + " [WEBRip-1080p x265]-Trix")

    assert sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)["found"] is True


def test_a_same_episode_code_with_a_different_release_title_is_not_offered(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(title="One Pace - S19E02 - Another Title")
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is False
    assert "release" in result["reason"].lower() or "title" in result["reason"].lower()


def test_a_reviewed_entry_is_shown_with_its_status_and_source(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(status="reviewed")
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    match = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)["match"]

    assert match["status"] == "reviewed"
    assert match["source"]["repo"] == "XenaRathon/DubTitlerr-subtitles"


def test_a_partially_reviewed_entry_is_accepted_and_shown_with_its_status(tmp_path, repo):
    assert "partially_reviewed" in sd.STATUSES
    entry, compressed, srt = _manifest_entry(status="partially_reviewed")
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is True
    assert result["match"]["status"] == "partially_reviewed"
    downloaded = sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert downloaded["status"] == "partially_reviewed"


def test_srt_only_entry_offers_only_srt(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(ass=None, srt=SRT_TEXT)
    assert entry["files"]["ass"] is None
    repo.put_manifest([entry])
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is True
    assert [f["format"] for f in result["match"]["formats"]] == ["srt"]
    assert result["match"]["formats"][0]["path"] == entry["files"]["srt"]["path"]


def test_a_null_ass_entry_downloads_only_srt_and_never_asks_for_an_ass_file(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(ass=None, srt=SRT_TEXT)
    assert entry["files"]["ass"] is None
    repo.put_manifest([entry])
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    got = sd.download(stem, base_url=repo.base, probe=lambda video: duration)

    assert got["format"] == "srt"
    assert got["filename"] == os.path.basename(stem) + common.output_suffix() + ".srt"
    assert Path(stem + common.output_suffix() + ".srt").read_bytes() == srt
    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert repo.requests == [
        f"/manifest/{SHOW}.json",
        "/" + entry["files"]["srt"]["path"],
    ]
    assert not any(request.endswith(".ass.xz") for request in repo.requests)
    stamp = common.read_stamp(stem + common.STAMP_SUFFIX)
    assert stamp["origin"] == "shared"
    assert stamp["shared"]["format"] == "srt"
    assert stamp["shared"]["path"] == entry["files"]["srt"]["path"]


def test_asking_for_ass_on_a_null_ass_entry_is_refused_without_writing(tmp_path, repo):
    entry, compressed, srt = _manifest_entry(ass=None, srt=SRT_TEXT)
    repo.put_manifest([entry])
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)
    before = sorted(path.name for path in Path(stem).parent.iterdir())

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, fmt="ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 404
    assert "no ass file" in str(exc.value)
    assert sorted(path.name for path in Path(stem).parent.iterdir()) == before
    assert not any(request.endswith(".ass.xz") for request in repo.requests)


def test_no_manifest_is_an_ordinary_no_match_not_a_download(tmp_path, repo):
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is False
    assert result.get("match") is None


# --- never overwrite; failure leaves files untouched -------------------------------------------


def test_an_existing_subtitle_is_never_overwritten(tmp_path, repo):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    existing = Path(stem + common.output_suffix() + ".srt")
    existing.write_text("my existing subtitle\n", encoding="utf-8")
    before = (existing.read_bytes(), existing.stat().st_mtime_ns)

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    assert lookup["downloadable"] is False
    assert "existing" in lookup["blocked_reason"].lower()

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 409
    assert (existing.read_bytes(), existing.stat().st_mtime_ns) == before
    assert not Path(stem + common.STAMP_SUFFIX).exists()
    assert not Path(stem + common.output_suffix() + ".ass").exists()


def test_an_existing_other_players_subtitle_or_stamp_is_never_overwritten(tmp_path, repo):
    _serve(repo)
    for suffix, content in (
        (".en.srt", "player subtitle\n"),
        (".dubtitles.done", '{"size": 1, "mtime": 1, "muxed": true, "version": 12}\n'),
    ):
        stem, duration = _episode(tmp_path, parent=tmp_path / "media" / suffix.strip("."))
        path = Path(stem + suffix)
        path.write_text(content, encoding="utf-8")
        before = path.read_bytes()
        with pytest.raises(sd.SubtitleDownloadError) as exc:
            sd.download(stem, "ass", base_url=repo.base, probe=lambda video, d=duration: d)
        assert exc.value.status == 409
        assert path.read_bytes() == before
        assert len(list(Path(stem).parent.glob(Path(stem).name + ".eng.dubtitles.*"))) == 0


def test_a_human_reviewed_episode_is_never_overwritten(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    queue = Path(stem + ".dubtitles.unresolved.jsonl")
    queue.write_text(
        json.dumps(
            {
                "stage": "repair_applied",
                "reason": "accepted",
                "original_text": "Hello",
                "proposed_text": "Hullo",
                "resolved": True,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    before_queue = queue.read_bytes()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409
    assert "review" in str(exc.value).lower()
    assert queue.read_bytes() == before_queue
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_recorded_line_removal_counts_as_human_review(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    ddir = tmp_path / "decisions"
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    decisions.record_removal({}, "Hello, world!", "Hello, world!", stem, line_start=1.0, reason="lyrics")
    store = decisions.load(SHOW, str(ddir))
    decisions.record_removal(store, "Hello, world!", "Hello, world!", stem, line_start=1.0, reason="lyrics")
    assert decisions.save(store, SHOW, str(ddir))
    before = (ddir / f"{SHOW}.json").read_bytes()

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409 and "review" in str(exc.value).lower()
    assert (ddir / f"{SHOW}.json").read_bytes() == before
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_recorded_decision_under_output_root_counts_as_human_review(tmp_path, repo, monkeypatch):
    """issue #48: generate.py writes conf.json through out_for, so review protection must
    read the OUTPUT_ROOT copy rather than the bare media path and silently miss verdicts."""
    _serve(repo)
    stem, duration = _episode(tmp_path)
    media = tmp_path / "media"
    out_root = tmp_path / "out"
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out_root))
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    conf_path = Path(common.out_for(stem + ".dubtitles.conf.json"))
    assert conf_path.is_relative_to(out_root)
    conf_path.write_text(json.dumps([{"start": 1.0, "end": 3.0, "text": "Hello, world!"}]), encoding="utf-8")
    assert not Path(stem + ".dubtitles.conf.json").exists()
    store = decisions.record({}, "Hello, world!", "Hello, worlds!", "reject")
    assert decisions.save(store, SHOW, str(ddir))

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409
    assert "review" in str(exc.value).lower()
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_failed_hash_verification_leaves_every_file_untouched(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], b"corrupt bytes")
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)
    video_before = Path(stem + ".mkv").read_bytes()

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 502
    assert "hash" in str(exc.value).lower() or "sha256" in str(exc.value).lower()
    assert Path(stem + ".mkv").read_bytes() == video_before
    assert not Path(stem + common.STAMP_SUFFIX).exists()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_corrupt_decompressed_ass_is_refused_even_when_the_compressed_hash_matches(tmp_path, repo):
    other = b"[Script Info]\nTitle: Wrong\n"
    entry, compressed, srt = _manifest_entry(ass_uncompressed_sha=_sha(ASS_TEXT))
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], _compress(other))
    # The compressed hash in the manifest matches the bytes we serve, but the unpacked hash does not.
    entry["files"]["ass"]["sha256"] = _sha(_compress(other))
    repo.put_manifest([entry])
    stem, duration = _episode(tmp_path)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 502
    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_stamp_write_failure_rolls_back_the_new_subtitle(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)

    def fail_stamp(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(sd, "_write_stamp_exclusive", fail_stamp)
    with pytest.raises(sd.SubtitleDownloadError):
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert not Path(stem + common.STAMP_SUFFIX).exists()
    leftovers = [p.name for p in Path(stem).parent.iterdir() if p.name != Path(stem).name + ".mkv"]
    assert leftovers == []


# --- pipeline treatment and provenance ---------------------------------------------------------


@pytest.mark.parametrize("mode", ["sidecar", "mux"])
def test_downloaded_subtitle_is_stamped_as_shared_and_not_retranscribed(tmp_path, repo, monkeypatch, mode):
    monkeypatch.setenv("OUTPUT_MODE", mode)
    raw_manifest, entry, compressed, srt = _serve(repo)
    stem, duration = _episode(tmp_path, make_conf=True)

    result = sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    dest = Path(stem + common.output_suffix() + ".ass")
    assert dest.read_bytes() == ASS_TEXT
    assert result["filename"] == dest.name
    assert result["origin"] == "shared"
    stamp_path = Path(stem + common.STAMP_SUFFIX)
    stamp = common.read_stamp(str(stamp_path))
    assert stamp["origin"] == "shared"
    assert stamp["shared"]["repo"] == "XenaRathon/DubTitlerr-subtitles"
    assert stamp["shared"]["ref"] == "master"
    assert stamp["shared"]["format"] == "ass"
    assert stamp["shared"]["sha256"] == _sha(_compress(ASS_TEXT))
    assert stamp["shared"]["uncompressed_sha256"] == _sha(ASS_TEXT)
    assert stamp["shared"]["manifest_sha256"] == _sha(raw_manifest)
    assert stamp["shared"]["offset_s"] == 0
    assert stamp["shared"]["verified_at"] > 0
    assert stamp["sidecar"] == dest.name
    assert stamp["mode"] == "sidecar"
    assert common.stamp_mode(stamp) == "sidecar"
    assert common.delivered_sidecar_paths(stem, stamp) == [str(dest)]
    assert common.stamp_valid(stamp, stem + ".mkv") is True
    assert common.delivery_state(stem) == "delivered"
    # The generated conf.json is not touched: the download is not a repair.
    assert json.loads(Path(stem + ".dubtitles.conf.json").read_text())[0]["text"] == "Hello, world!"


def test_downloaded_srt_sidecar_is_stamped_and_its_bytes_are_exact(tmp_path, repo, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    result = sd.download(stem, "srt", base_url=repo.base, probe=lambda video: duration)

    dest = Path(stem + common.output_suffix() + ".srt")
    assert dest.read_bytes() == SRT_TEXT
    assert result["format"] == "srt"
    assert result["sha256"] == _sha(SRT_TEXT)
    assert common.stamp_valid(common.read_stamp(stem + common.STAMP_SUFFIX), stem + ".mkv")


def test_a_downloaded_subtitle_is_never_republished_as_own_work(tmp_path, repo, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    _serve(repo)
    stem, duration = _episode(tmp_path)
    sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    out_root = tmp_path / "published"
    out_root.mkdir()

    # No video track exists (and a downloaded episode cannot be muxed through the shell loop), so
    # the publisher's exporter must add nothing for it.
    entries, stats = export_subtitles.plan_export([stem], str(out_root), {}, stream_finder=lambda video: None)
    assert entries == []
    assert stats["new"] == stats["updated"] == 0
    assert not (out_root / "subtitles").exists()


def test_download_refuses_a_video_that_already_carries_a_dubtitles_track(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    monkeypatch.setattr(sd, "_dubtitles_track_index", lambda video: 2)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409
    assert not Path(stem + common.STAMP_SUFFIX).exists()


# --- untrusted transport and manifest guards ---------------------------------------------------


@pytest.mark.parametrize(
    "bad_path",
    [
        "../secret.ass.xz",
        "subtitles/../../secret.ass.xz",
        "subtitles/./season/file.ass.xz",
        "subtitles/%2e%2e/secret.ass.xz",
        "subtitles/%2E%2E/secret.ass.xz",
        "subtitles/%252e%252e/secret.ass.xz",
        "subtitles/%2e./secret.ass.xz",
        "subtitles/..%2fsecret.ass.xz",
        "/subtitles/abs.ass.xz",
        "subtitles\\..\\secret.ass.xz",
        "subtitles/season/file.ass.xz\x00",
        "https://evil.example/file.ass.xz",
    ],
)
def test_unsafe_manifest_paths_are_refused_before_any_request(tmp_path, repo, bad_path):
    entry, compressed, srt = _manifest_entry(ass_path=bad_path)
    repo.put_manifest([entry])
    stem, duration = _episode(tmp_path)
    before = sorted(str(p) for p in tmp_path.rglob("*"))

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    # The manifest entry is unusable: look up may report no match or raise; either is fine as
    # long as no file was requested and nothing was written.
    if result.get("found"):
        with pytest.raises(sd.SubtitleDownloadError):
            sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert [r for r in repo.requests if "secret" in r or "file.ass.xz" in r] == []
    assert sorted(str(p) for p in tmp_path.rglob("*")) == before


@pytest.mark.parametrize(
    "bad",
    [
        "subtitles/../x.ass.xz",
        "subtitles/%2e%2e/x.ass.xz",
        "subtitles/%252e%252e/x.ass.xz",
        "subtitles/./x.srt",
        "/abs/x.srt",
        "x.ass.xz",
        "subtitles/x.ass",
        "subtitles/x.srt?raw=1",
    ],
)
def test_is_safe_relative_repo_path_rejects_dot_segments_and_non_manifest_files(bad):
    assert sd.is_safe_relative_repo_path(bad) is False


def test_safe_relative_repo_paths_are_accepted():
    for path in (
        "subtitles/One Pace/Season 19/One Pace - S19E02 - Title!!.ass.xz",
        "subtitles/One Pace/Season 19/One Pace - S19E02 - Title!!.srt",
    ):
        assert sd.is_safe_relative_repo_path(path) is True


def test_an_off_host_redirect_is_refused_and_writes_nothing(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    repo.redirects[f"/manifest/{SHOW}.json"] = f"http://localhost:{repo.server.server_address[1]}/manifest/{SHOW}.json"
    stem, duration = _episode(tmp_path)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert "redirect" in str(exc.value).lower() or "host" in str(exc.value).lower()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_redirect_on_the_same_host_is_followed(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    raw = repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    repo.files[f"/moved/{SHOW}.json"] = raw
    repo.redirects[f"/manifest/{SHOW}.json"] = f"/moved/{SHOW}.json"
    stem, duration = _episode(tmp_path)

    assert sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)["found"] is True


def _prefixed_manifest(repo):
    prefix = "XenaRathon/DubTitlerr-subtitles/master/"
    entry, _compressed, _srt = _manifest_entry()
    raw = json.dumps([entry]).encode("utf-8")
    manifest_path = f"/{prefix}manifest/{SHOW}.json"
    repo.files[manifest_path] = raw
    return repo.base + prefix, manifest_path, raw


def test_a_same_origin_redirect_to_another_repo_is_refused(tmp_path, repo):
    base_url, manifest_path, raw = _prefixed_manifest(repo)
    repo.files[f"/evil/repo/{SHOW}.json"] = raw
    repo.redirects[manifest_path] = f"/evil/repo/{urllib.parse.quote(SHOW)}.json"
    stem, duration = _episode(tmp_path)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=base_url, probe=lambda video: duration)

    assert exc.value.status == 502
    assert "redirect" in str(exc.value).lower()
    assert f"/evil/repo/{SHOW}.json" not in repo.requests
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_same_origin_redirect_with_dot_segments_is_refused(tmp_path, repo):
    prefix = "XenaRathon/DubTitlerr-subtitles/master/"
    base_url, manifest_path, raw = _prefixed_manifest(repo)
    repo.files[f"/{prefix}evil/{SHOW}.json"] = raw
    repo.redirects[manifest_path] = f"/{prefix}manifest/../evil/{urllib.parse.quote(SHOW)}.json"
    stem, duration = _episode(tmp_path)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=base_url, probe=lambda video: duration)

    assert exc.value.status == 502
    assert "redirect" in str(exc.value).lower()
    assert f"/{prefix}evil/{SHOW}.json" not in repo.requests
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_redirect_within_the_fixed_repository_is_followed(tmp_path, repo):
    prefix = "XenaRathon/DubTitlerr-subtitles/master/"
    base_url, manifest_path, raw = _prefixed_manifest(repo)
    repo.files[f"/{prefix}moved/{SHOW}.json"] = raw
    repo.redirects[manifest_path] = f"/{prefix}moved/{urllib.parse.quote(SHOW)}.json"
    stem, duration = _episode(tmp_path)

    result = sd.lookup(stem, base_url=base_url, probe=lambda video: duration)
    assert result["found"] is True


def test_manifest_and_subtitle_size_limits_are_enforced(tmp_path, repo, monkeypatch):
    monkeypatch.setattr(sd, "MAX_MANIFEST_BYTES", 128)
    repo.put_manifest([_manifest_entry()[0]])
    stem, duration = _episode(tmp_path)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    assert "large" in str(exc.value).lower() or "size" in str(exc.value).lower() or "limit" in str(exc.value).lower()

    monkeypatch.setattr(sd, "MAX_MANIFEST_BYTES", 1024 * 1024)
    monkeypatch.setattr(sd, "MAX_COMPRESSED_BYTES", 16)
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    with pytest.raises(sd.SubtitleDownloadError):
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_decompressed_subtitle_size_limit_is_enforced(tmp_path, repo, monkeypatch):
    big = b"x" * 4096
    entry, compressed, srt = _manifest_entry(ass=big)
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    stem, duration = _episode(tmp_path)
    monkeypatch.setattr(sd, "MAX_SUBTITLE_BYTES", 1024)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert "large" in str(exc.value).lower() or "limit" in str(exc.value).lower() or "size" in str(exc.value).lower()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_slow_upstream_times_out_without_writing_anything(tmp_path, repo, monkeypatch):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    repo.delays[f"/manifest/{SHOW}.json"] = 0.6
    monkeypatch.setattr(sd, "HTTP_TIMEOUT_S", 0.15)
    stem, duration = _episode(tmp_path)

    started = time.monotonic()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    elapsed = time.monotonic() - started

    assert elapsed < 0.55
    assert "time" in str(exc.value).lower() or "timed" in str(exc.value).lower() or "reach" in str(exc.value).lower()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_manifest_must_be_valid_utf8_json_with_expected_types(tmp_path, repo):
    stem, duration = _episode(tmp_path)
    for raw in (b"\xff\xfe", b"{not json", b'"string"', b'{"entries": []}'):
        repo.files[f"/manifest/{SHOW}.json"] = raw
        with pytest.raises(sd.SubtitleDownloadError):
            sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)


def test_a_manifest_entry_with_bad_hashes_or_duration_is_refused(tmp_path, repo):
    stem, duration = _episode(tmp_path)
    for kwargs in (
        {"ass_sha": "not-a-hash"},
        {"ass_uncompressed_sha": "abc"},
        {"duration": -1.0},
        {"duration": True},
    ):
        entry, compressed, srt = _manifest_entry(**kwargs)
        repo.put_manifest([entry])
        repo.put(entry["files"]["ass"]["path"], compressed)
        repo.put(entry["files"]["srt"]["path"], srt)
        result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
        assert result["found"] is False, kwargs


# --- round 3: release matching, race guards, fetch bound and existing subtitles -----------------


def test_two_local_encodes_with_different_release_tags_are_not_both_offered_without_a_manifest_release(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    first, _ = _episode(tmp_path, name=TITLE + " [JA+EN] [1080p]")
    second, _ = _episode(tmp_path, name=TITLE + " [WEB 720p]")

    one = sd.lookup(first, base_url=repo.base, probe=lambda video: DURATION)
    two = sd.lookup(second, base_url=repo.base, probe=lambda video: DURATION)

    assert one["found"] is False and two["found"] is False
    assert "release" in one["reason"].lower() and "release" in two["reason"].lower()


@pytest.mark.parametrize("field", ["release_name", "release"])
def test_a_manifest_release_name_selects_only_the_matching_local_encode(tmp_path, repo, field):
    entry, compressed, srt = _manifest_entry()
    entry[field] = "[WEB 720p]"
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    other, _ = _episode(tmp_path, name=TITLE + " [JA+EN] [1080p]")
    chosen, _ = _episode(tmp_path, name=TITLE + " [WEB 720p]")

    rejected = sd.lookup(other, base_url=repo.base, probe=lambda video: DURATION)
    accepted = sd.lookup(chosen, base_url=repo.base, probe=lambda video: DURATION)

    assert rejected["found"] is False and "release" in rejected["reason"].lower()
    assert accepted["found"] is True
    assert accepted["match"]["release_name"] == "[WEB 720p]"


def test_a_manifest_release_name_mismatch_refuses_a_single_local_encode(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    entry["release_name"] = "[BluRay 1080p]"
    repo.put_manifest([entry])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, _ = _episode(tmp_path, name=TITLE + " [WEB 720p]")

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION)

    assert result["found"] is False
    assert "release" in result["reason"].lower()


def test_multiple_exact_manifest_entries_are_refused_as_ambiguous(tmp_path, repo):
    entry, compressed, srt = _manifest_entry()
    repo.put_manifest([entry, dict(entry)])
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path)

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert lookup["found"] is False
    assert "ambiguous" in lookup["reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 404 and "ambiguous" in str(exc.value).lower()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def _after_subtitle_fetch(monkeypatch, action):
    real_fetch = sd._fetch

    def wrapped(url, **kwargs):
        data = real_fetch(url, **kwargs)
        if "/subtitles/" in url:
            action()
        return data

    monkeypatch.setattr(sd, "_fetch", wrapped)


def test_a_subtitle_that_appears_during_the_fetch_is_not_overwritten(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    dest = Path(stem + common.output_suffix() + ".ass")
    existing = b"[Script Info]\nTitle: written by a human\n"
    _after_subtitle_fetch(monkeypatch, lambda: dest.write_bytes(existing))

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409
    assert "existing subtitle" in str(exc.value).lower()
    assert dest.name in str(exc.value), "the refusal must come from the pre-write existing-subtitle check"
    assert dest.read_bytes() == existing
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_stamp_that_appears_during_the_fetch_is_not_overwritten(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    stamp_path = Path(stem + common.STAMP_SUFFIX)
    existing = b'{"origin": "previous download"}\n'
    _after_subtitle_fetch(monkeypatch, lambda: stamp_path.write_bytes(existing))

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 409
    assert "stamp is already recorded" in str(exc.value).lower()
    assert stamp_path.read_bytes() == existing
    assert not Path(stem + common.output_suffix() + ".ass").exists()


def test_write_no_overwrite_refuses_an_existing_destination_without_replacing_it(tmp_path):
    dest = tmp_path / "media" / "episode.ass"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(b"existing subtitle bytes")

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd._write_no_overwrite(str(dest), b"new subtitle bytes")

    assert exc.value.status == 409
    assert dest.read_bytes() == b"existing subtitle bytes"


@pytest.mark.parametrize("kind", ["sup", "subs"])
def test_sup_files_and_subs_folders_count_as_existing_subtitles(tmp_path, repo, kind):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    if kind == "sup":
        existing = Path(stem + ".sup")
        existing.write_bytes(b"PGSSUB")
    else:
        folder = Path(stem).parent / "Subs"
        folder.mkdir()
        existing = folder / (Path(stem).name + ".sup")
        existing.write_bytes(b"PGSSUB")

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert lookup["found"] is True
    assert lookup["downloadable"] is False
    assert "existing subtitle" in lookup["blocked_reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 409 and "existing subtitle" in str(exc.value).lower()
    assert existing.read_bytes() == b"PGSSUB"
    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_slow_drip_response_is_bounded_by_the_deadline(tmp_path, repo, monkeypatch):
    stem, duration = _episode(tmp_path)
    repo.drips[f"/manifest/{SHOW}.json"] = (b"x" * 20, 0.06)  # 1.2 s if drained
    monkeypatch.setattr(sd, "HTTP_TIMEOUT_S", 0.25)

    started = time.monotonic()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    elapsed = time.monotonic() - started

    assert "timed out" in str(exc.value).lower()
    assert elapsed < 0.8, f"a slow drip held the request for {elapsed:.2f} s"
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_shared_download_stays_delivered_across_version_bumps_and_mode_switches(tmp_path, repo, monkeypatch):
    import generate

    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    _serve(repo)
    stem, duration = _episode(tmp_path)
    video = stem + ".mkv"
    sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    stamp = common.read_stamp(stem + common.STAMP_SUFFIX)
    assert generate._preflight_video(video) == "already-muxed"

    monkeypatch.setattr(common, "TEXT_VERSION", common.TEXT_VERSION + 1)
    assert common.stale_tiers(stamp, video) == set()
    assert common.stamp_valid(stamp, video) is True
    assert common.delivery_state(stem) == "delivered"
    assert generate._preflight_video(video) == "already-muxed"

    monkeypatch.setattr(common, "TRANSCRIBE_VERSION", common.TRANSCRIBE_VERSION + 1)
    assert common.stale_tiers(stamp, video) == set()
    assert common.stamp_valid(stamp, video) is True
    assert generate._preflight_video(video) == "already-muxed"

    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert common.stale_tiers(stamp, video) == set()
    assert common.stamp_valid(stamp, video) is True
    assert common.delivery_state(stem) == "delivered"
    assert generate._preflight_video(video) == "already-muxed"


def test_a_shared_download_goes_stale_once_the_video_is_replaced(tmp_path, repo):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    video = stem + ".mkv"
    sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    stamp = common.read_stamp(stem + common.STAMP_SUFFIX)

    Path(video).write_bytes(b"a different, longer replacement video")

    assert common.stale_tiers(stamp, video) == {"transcribe", "text"}
    assert common.stamp_valid(stamp, video) is False
    assert common.superseded_stamp(stamp, video) is True


# --- local path containment (CodeQL py/path-injection) ---------------------------------------


def _outside_tree(root):
    """An episode with a matching video outside the allowed media root."""
    folder = root / "outside" / SHOW / SEASON
    folder.mkdir(parents=True, exist_ok=True)
    stem = str(folder / TITLE)
    Path(stem + ".mkv").write_bytes(b"not a real video")
    return stem


@pytest.mark.parametrize("kind", ["traversal-inside", "traversal-escape", "absolute"])
@pytest.mark.parametrize("action", ["lookup", "download"])
def test_local_episode_paths_outside_the_media_root_are_refused(tmp_path, repo, monkeypatch, kind, action):
    _serve(repo)
    media = tmp_path / "media"
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    outside_stem = _outside_tree(tmp_path)
    inside_folder = media / SHOW / SEASON
    inside_folder.mkdir(parents=True, exist_ok=True)
    inside_stem = str(inside_folder / TITLE)
    Path(inside_stem + ".mkv").write_bytes(b"not a real video")
    if kind == "traversal-inside":
        stem = str(inside_folder / ".." / SEASON / TITLE)
    elif kind == "traversal-escape":
        stem = str(inside_folder / ".." / ".." / ".." / "outside" / SHOW / SEASON / TITLE)
    else:
        stem = outside_stem

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        if action == "lookup":
            sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION)
        else:
            sd.download(stem, "ass", base_url=repo.base, probe=lambda video: DURATION)

    assert exc.value.status == 400
    assert "outside" in str(exc.value).lower() or "path" in str(exc.value).lower()
    assert list((tmp_path / "outside" / SHOW / SEASON).iterdir()) == [Path(outside_stem + ".mkv")]
    assert not Path(outside_stem + common.output_suffix() + ".ass").exists()
    assert not Path(outside_stem + common.STAMP_SUFFIX).exists()


def test_write_no_overwrite_refuses_targets_outside_the_media_root(tmp_path, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    outside = tmp_path / "outside.ass"

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd._write_no_overwrite(str(outside), b"new subtitle bytes")

    assert exc.value.status == 400
    assert not outside.exists()

    # Containment is lexical, so an in-root symlink passes containment; the existing
    # entry still refuses the write instead of following the link and overwriting outside.
    link = media / "linked.ass"
    link.symlink_to(outside)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd._write_no_overwrite(str(link), b"new subtitle bytes")

    assert exc.value.status == 409
    assert not outside.exists()


def test_output_root_conf_symlink_inside_the_output_root_is_read_for_review_evidence(tmp_path, repo, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    out_root = tmp_path / "out"
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out_root))
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    _serve(repo)
    folder = media / SHOW / SEASON
    folder.mkdir(parents=True)
    stem = str(folder / TITLE)
    Path(stem + ".mkv").write_bytes(b"not a real video")
    store = decisions.record({}, "Hello, world!", "Hello, worlds!", "reject")
    assert decisions.save(store, SHOW, str(ddir))
    outside_conf = tmp_path / "outside-conf.json"
    outside_conf.write_text(json.dumps([{"start": 1.0, "end": 3.0, "text": "Hello, world!"}]), encoding="utf-8")
    out_folder = out_root / SHOW / SEASON
    out_folder.mkdir(parents=True)
    (out_folder / (TITLE + ".dubtitles.conf.json")).symlink_to(outside_conf)

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION)

    assert result["found"] is True
    assert result["downloadable"] is False
    assert "human review" in result["blocked_reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: DURATION)
    assert exc.value.status == 409
    assert "human review" in str(exc.value).lower()


def test_contained_uses_lexical_paths_and_reports_the_right_root_label(tmp_path):
    root = tmp_path / "library"
    root.mkdir()
    outside = tmp_path / "outside.conf"
    outside.write_text("[]", encoding="utf-8")
    link = root / "linked.conf"
    link.symlink_to(outside)

    assert sd._contained(str(root), str(link)) == str(link)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd._contained(str(root), str(root / ".." / "outside.conf"))
    assert exc.value.status == 400
    assert "dot segments" in str(exc.value).lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd._contained(str(root), str(outside), label="output root")
    assert exc.value.status == 400
    assert "output root" in str(exc.value).lower()
    assert "library root" not in str(exc.value).lower()


@pytest.mark.parametrize("layout", ["season-folder", "video", "both"])
def test_symlinked_season_folder_and_video_are_served_for_lookup_and_download(tmp_path, repo, layout):
    _serve(repo)
    library = tmp_path / "media"
    show = library / SHOW
    show.mkdir(parents=True)
    storage = tmp_path / "storage"
    storage.mkdir()
    if layout in ("season-folder", "both"):
        physical_season = storage / SEASON
        physical_season.mkdir()
        (show / SEASON).symlink_to(physical_season, target_is_directory=True)
        season_dir = show / SEASON
    else:
        physical_season = show / SEASON
        physical_season.mkdir()
        season_dir = physical_season
    video_path = season_dir / (TITLE + ".mkv")
    if layout in ("video", "both"):
        real_video = storage / "real-video.mkv"
        real_video.write_bytes(b"not a real video")
        video_path.symlink_to(real_video)
    else:
        video_path.write_bytes(b"not a real video")
    stem = str(show / SEASON / TITLE)

    def probe(path):
        assert os.path.isfile(path), path
        return DURATION

    found = sd.lookup(stem, base_url=repo.base, probe=probe)

    assert found["found"] is True
    assert found["downloadable"] is True
    downloaded = sd.download(stem, "ass", base_url=repo.base, probe=probe)

    assert downloaded["ok"] is True
    sidecar = physical_season / (TITLE + common.output_suffix() + ".ass")
    stamp_path = physical_season / (TITLE + common.STAMP_SUFFIX)
    assert sidecar.is_file()
    assert stamp_path.is_file()
    assert common.stamp_valid(common.read_stamp(str(stamp_path)), str(video_path))


# --- configured library roots and output root containment -------------------------------------


def test_default_config_checks_the_configured_library_root_not_media_root(repo, monkeypatch):
    monkeypatch.delenv("MERGE_ROOTS", raising=False)
    monkeypatch.setattr(rs, "ROOTS", ["/data/Media/Anime Library"])
    monkeypatch.setattr(common, "MEDIA_ROOT", "/media")
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    stem = "/data/Media/Anime Library/One Pace/Season 19/" + TITLE

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: DURATION)

    assert result["found"] is False
    assert "video file" in result["reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup("/media/One Pace/Season 19/" + TITLE, base_url=repo.base, probe=lambda video: DURATION)
    assert exc.value.status == 400
    assert "library root" in str(exc.value).lower()
    assert "media root" not in str(exc.value).lower()


@pytest.mark.parametrize("action", ["lookup", "download"])
def test_merge_roots_outside_media_root_are_served(tmp_path, repo, monkeypatch, action):
    _serve(repo)
    library = tmp_path / "library"
    other = tmp_path / "another-library"
    other.mkdir()
    stem, duration = _episode(tmp_path, parent=library)
    monkeypatch.setattr(rs, "ROOTS", [str(other), str(library)])
    monkeypatch.setattr(common, "MEDIA_ROOT", str(tmp_path / "unrelated-media"))
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")

    if action == "lookup":
        result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
        assert result["found"] is True
        assert result["downloadable"] is True
    else:
        result = sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
        assert result["ok"] is True
        assert Path(stem + common.output_suffix() + ".ass").exists()


@pytest.mark.parametrize("review_source", ["conf_decision", "resolved_queue"])
def test_symlinked_library_root_with_output_root_reads_review_evidence(tmp_path, repo, monkeypatch, review_source):
    _serve(repo)
    real_media = tmp_path / "real_media"
    real_media.mkdir()
    link_media = tmp_path / "link_media"
    link_media.symlink_to(real_media, target_is_directory=True)
    library = link_media / "Anime Library"
    stem, duration = _episode(tmp_path, parent=library)
    out_root = tmp_path / "out"
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(rs, "ROOTS", [str(library)])
    monkeypatch.setattr(common, "MEDIA_ROOT", str(link_media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out_root))
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    if review_source == "conf_decision":
        conf_path = Path(common.out_path(stem + ".dubtitles.conf.json"))
        assert conf_path.is_relative_to(out_root)
        conf_path.parent.mkdir(parents=True, exist_ok=True)
        conf_path.write_text(json.dumps([{"start": 1.0, "end": 3.0, "text": "Hello, world!"}]), encoding="utf-8")
        store = decisions.record({}, "Hello, world!", "Hello, worlds!", "reject")
        assert decisions.save(store, SHOW, str(ddir))
    else:
        queue_path = Path(common.out_for(stem + ".dubtitles.unresolved.jsonl"))
        assert queue_path.is_relative_to(out_root)
        queue_path.parent.mkdir(parents=True, exist_ok=True)
        queue_path.write_text(json.dumps({"resolved": True, "original_text": "Hello"}) + "\n", encoding="utf-8")

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert result["found"] is True
    assert result["downloadable"] is False
    assert "human review" in result["blocked_reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 409
    assert "human review" in str(exc.value).lower()


def test_symlinked_library_root_with_output_root_lookup_and_download_work(tmp_path, repo, monkeypatch):
    _serve(repo)
    real_media = tmp_path / "real_media"
    real_media.mkdir()
    link_media = tmp_path / "link_media"
    link_media.symlink_to(real_media, target_is_directory=True)
    library = link_media / "Anime Library"
    stem, duration = _episode(tmp_path, parent=library)
    out_root = tmp_path / "out"
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(rs, "ROOTS", [str(library)])
    monkeypatch.setattr(common, "MEDIA_ROOT", str(link_media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out_root))
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))

    result = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    assert result["found"] is True
    assert result["downloadable"] is True
    downloaded = sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert downloaded["ok"] is True
    assert Path(stem + common.output_suffix() + ".ass").exists()


# --- round 6: mode/ownership, NFD review store, atomic publication and transport errors ---------


def test_downloaded_sidecar_and_stamp_use_sidecar_mode_and_video_ownership(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    video = Path(stem + ".mkv")
    real_chown = os.chown
    chowns = []

    def record_chown(path, uid, gid):
        try:
            ino = os.stat(path).st_ino
        except OSError:
            ino = None
        chowns.append((ino, uid, gid))
        return real_chown(path, uid, gid)

    monkeypatch.setattr(sd.os, "chown", record_chown)
    sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    dest = Path(stem + common.output_suffix() + ".ass")
    stamp = Path(stem + common.STAMP_SUFFIX)
    assert stat.S_IMODE(dest.stat().st_mode) == common.SIDECAR_MODE
    assert stat.S_IMODE(stamp.stat().st_mode) == common.SIDECAR_MODE
    vst = video.stat()
    dest_chown = (dest.stat().st_ino, vst.st_uid, vst.st_gid)
    stamp_chown = (stamp.stat().st_ino, vst.st_uid, vst.st_gid)
    assert dest_chown in chowns
    assert stamp_chown in chowns


@pytest.mark.parametrize("evidence", ["conf_decision", "removal"])
def test_human_review_is_found_under_an_nfd_show_folder(tmp_path, repo, monkeypatch, evidence):
    nfd_show = "Cafe\u0301 Show"
    nfc_show = unicodedata.normalize("NFC", nfd_show)
    assert nfd_show != nfc_show
    entry, compressed, srt = _manifest_entry(show=nfc_show)
    repo.put_manifest([entry], name=f"manifest/{nfc_show}.json")
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path, show=nfd_show, make_conf=(evidence == "conf_decision"))
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    if evidence == "conf_decision":
        store = decisions.record({}, "Hello, world!", "Hello, worlds!", "reject")
    else:
        store = decisions.record_removal({}, "Hello, world!", "Hello, world!", stem, line_start=1.0, reason="lyrics")
    assert decisions.save(store, nfd_show, str(ddir))

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert lookup["found"] is True
    assert lookup["downloadable"] is False
    assert "human review" in lookup["blocked_reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 409 and "human review" in str(exc.value).lower()
    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert not Path(stem + common.STAMP_SUFFIX).exists()


def test_a_sidecar_is_not_visible_under_its_final_name_until_the_stamp_exists(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    dest = Path(stem + common.output_suffix() + ".ass")
    stamp = Path(stem + common.STAMP_SUFFIX)
    real_stamp = sd._write_stamp_exclusive
    seen = {}

    def checking_stamp(*args, **kwargs):
        seen["dest_before"] = dest.exists()
        seen["stamp_before"] = stamp.exists()
        result = real_stamp(*args, **kwargs)
        seen["dest_after"] = dest.exists()
        seen["stamp_after"] = stamp.exists()
        return result

    monkeypatch.setattr(sd, "_write_stamp_exclusive", checking_stamp)
    sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert seen == {"dest_before": False, "stamp_before": False, "dest_after": False, "stamp_after": True}
    assert dest.exists() and stamp.exists()
    assert common.read_stamp(str(stamp))["origin"] == "shared"
    leftovers = sorted(p.name for p in Path(stem).parent.iterdir())
    assert leftovers == sorted([Path(stem + ".mkv").name, dest.name, stamp.name])


def test_a_sidecar_publish_failure_removes_the_stamp_it_just_wrote(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)
    dest = Path(stem + common.output_suffix() + ".ass")
    stamp = Path(stem + common.STAMP_SUFFIX)
    real_publish = sd._publish_staged_no_overwrite
    seen = []

    def fail_sidecar_publish(tmp, target, *args, **kwargs):
        if Path(target).name == stamp.name:
            return real_publish(tmp, target, *args, **kwargs)
        seen.append(Path(target).name)
        raise sd.SubtitleDownloadError("simulated sidecar publish failure", status=500)

    monkeypatch.setattr(sd, "_publish_staged_no_overwrite", fail_sidecar_publish)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 500
    assert seen == [dest.name], "the sidecar publish must be the one that failed, after the stamp was written"
    assert not stamp.exists()
    assert not dest.exists()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_slow_drip_header_response_is_bounded_by_the_deadline(tmp_path, repo, monkeypatch):
    stem, duration = _episode(tmp_path)
    raw = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nX-Slow: " + b"x" * 30 + b"\r\n\r\n{}"
    repo.raw_responses[f"/manifest/{SHOW}.json"] = (raw, 0.04)
    monkeypatch.setattr(sd, "HTTP_TIMEOUT_S", 0.25)

    started = time.monotonic()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)
    elapsed = time.monotonic() - started

    assert "timed out" in str(exc.value).lower()
    assert elapsed < 1.0, f"a slow header drip held the request for {elapsed:.2f} s"
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_malformed_http_status_line_is_a_download_error(tmp_path, repo):
    stem, duration = _episode(tmp_path)
    repo.raw_responses[f"/manifest/{SHOW}.json"] = (b"NOT-HTTP\r\n\r\n", 0.0)

    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 502
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_sidecar_write_oserror_is_a_download_error_and_leaves_no_files(tmp_path, repo, monkeypatch):
    _serve(repo)
    stem, duration = _episode(tmp_path)

    def fail_fsync(fd):
        raise OSError("disk full")

    monkeypatch.setattr(sd.os, "fsync", fail_fsync)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)

    assert exc.value.status == 500
    assert "write" in str(exc.value).lower() or "disk" in str(exc.value).lower()
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


def test_a_manifest_path_that_cannot_be_utf8_encoded_is_rejected(tmp_path, repo):
    bad_path = "subtitles/One Pace/Season 19/Bad\ud800.srt"
    assert sd.is_safe_relative_repo_path(bad_path) is False
    entry, compressed, srt = _manifest_entry(ass=None, srt_path=bad_path)
    repo.put_manifest([entry])
    stem, duration = _episode(tmp_path)

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert lookup["found"] is False
    assert lookup["downloadable"] is False
    assert not any("Bad" in request for request in repo.requests)
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "srt", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 404
    assert list(Path(stem).parent.iterdir()) == [Path(stem + ".mkv")]


@pytest.mark.parametrize("evidence", ["conf_decision", "removal"])
def test_human_review_is_found_when_the_store_uses_an_nfd_show_name(tmp_path, repo, monkeypatch, evidence):
    nfd_show = "Cafe\u0301 Show"
    nfc_show = unicodedata.normalize("NFC", nfd_show)
    assert nfd_show != nfc_show
    entry, compressed, srt = _manifest_entry(show=nfc_show)
    repo.put_manifest([entry], name=f"manifest/{nfc_show}.json")
    repo.put(entry["files"]["ass"]["path"], compressed)
    repo.put(entry["files"]["srt"]["path"], srt)
    stem, duration = _episode(tmp_path, show=nfc_show, make_conf=(evidence == "conf_decision"))
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    if evidence == "conf_decision":
        store = decisions.record({}, "Hello, world!", "Hello, worlds!", "reject")
    else:
        store = decisions.record_removal({}, "Hello, world!", "Hello, world!", stem, line_start=1.0, reason="lyrics")
    assert decisions.save(store, nfd_show, str(ddir))

    lookup = sd.lookup(stem, base_url=repo.base, probe=lambda video: duration)

    assert lookup["found"] is True
    assert lookup["downloadable"] is False
    assert "human review" in lookup["blocked_reason"].lower()
    with pytest.raises(sd.SubtitleDownloadError) as exc:
        sd.download(stem, "ass", base_url=repo.base, probe=lambda video: duration)
    assert exc.value.status == 409 and "human review" in str(exc.value).lower()
    assert not Path(stem + common.output_suffix() + ".ass").exists()
    assert not Path(stem + common.STAMP_SUFFIX).exists()
