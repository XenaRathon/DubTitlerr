"""Checks for tools/export_subtitles.py -- the relaxed sibling of export_reviewed.py.

export_reviewed.py gates on decision 11 (every queued line has a human verdict); measured
2026-08-31 against the real library, zero One Pace episodes qualify under that gate. This
tool gates on completion instead (a valid .dubtitles.done stamp matching the current video)
so a first "unreviewed, subject to improve" batch can ship while decision 11 stays intact
for a future reviewed release. See docs/superpowers/specs/2026-08-31-public-beta-design.md,
Workstream C.

TDD entry point. These tests are written against synthetic temp dirs before the tool
exists, so the first run must fail at import.
"""

import hashlib
import json
import lzma
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest
from ass_fixtures import dub

import common
import decisions
import unresolved

SIDECAR_ASS = dub(title="Sidecar").encode()
OLD_SIDECAR_ASS = dub(title="Old sidecar").encode()

EP_SUFFIX = ".dubtitles.conf.json"


def _stem(tmp_path, show, season, episode, ext="mkv", video_bytes=b"x"):
    """One episode laid out two levels below its show so show_for() resolves to `show`
    the way the live pipeline does."""
    dir = tmp_path / show / season
    dir.mkdir(parents=True, exist_ok=True)
    stem = str(dir / episode)
    with open(stem + "." + ext, "wb") as f:
        f.write(video_bytes)
    return stem


def _conf(stem, cards):
    with open(stem + EP_SUFFIX, "w") as f:
        json.dump(cards, f)
    # A video with a dialogue conf is a completed mux unless a test deliberately supplies
    # or removes its stamp; export_episode now requires a readable mux stamp to extract.
    if os.path.exists(stem + ".mkv") and not os.path.exists(stem + common.STAMP_SUFFIX):
        _stamp(stem, stem + ".mkv")


def _stamp(stem, video):
    """A real .dubtitles.done stamp, written by the pipeline's own write_stamp -- so this
    fixture can never drift from what a real stamp looks like."""
    common.write_stamp(stem + common.STAMP_SUFFIX, video)


def _edit_stamp(stem, **fields):
    path = stem + common.STAMP_SUFFIX
    with open(path, encoding="utf-8") as handle:
        doc = json.load(handle)
    doc.update(fields)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle)


def test_completed_episodes_finds_an_episode_with_a_valid_matching_stamp(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _stamp(ep, ep + ".mkv")

    assert es.completed_episodes("One Pace", str(tmp_path)) == [ep]


def test_completed_episodes_excludes_an_episode_with_no_stamp(tmp_path):
    import tools.export_subtitles as es

    _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


def test_completed_episodes_excludes_a_stamp_that_no_longer_matches_the_video(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _stamp(ep, ep + ".mkv")
    # The video was replaced after the stamp was written (different size) -- stamp_valid's
    # own job, this test only proves completed_episodes actually delegates to it.
    with open(ep + ".mkv", "wb") as f:
        f.write(b"a completely different and longer file")

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


@pytest.mark.parametrize(
    "field, current",
    [("text_version", common.TEXT_VERSION), ("transcribe_version", common.TRANSCRIBE_VERSION)],
)
def test_completed_episodes_excludes_a_stamp_behind_in_either_version_tier(tmp_path, field, current):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _stamp(ep, ep + ".mkv")
    _edit_stamp(ep, **{field: current - 1})

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


def test_completed_episodes_excludes_a_different_show(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "Trigun", "Season 01", "Trigun - S01E01")
    _stamp(ep, ep + ".mkv")

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


def test_completed_episodes_walks_the_media_root_exactly_once(tmp_path, monkeypatch):
    """review_server measures this walk at 297s for 989 episodes over a network mount --
    a stat costs what a read costs there, so a second walk doubles a five-minute operation
    to produce nothing new. Breaks if any code path walks the media root more than once."""
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _stamp(ep, ep + ".mkv")

    walks = []
    real_walk = os.walk

    def counting_walk(top, *a, **kw):
        walks.append(top)
        return real_walk(top, *a, **kw)

    monkeypatch.setattr(es.os, "walk", counting_walk)
    es.completed_episodes("One Pace", str(tmp_path))

    assert len(walks) == 1, f"media root walked {len(walks)} times; it must be walked once"


def test_probe_duration_seconds_returns_the_parsed_float(tmp_path):
    import tools.export_subtitles as es

    class Result:
        returncode = 0
        stdout = json.dumps({"format": {"duration": "1425.5"}})

    assert es.probe_duration_seconds("video.mkv", run=lambda *a, **k: Result()) == 1425.5


def test_export_ffmpeg_and_ffprobe_wrappers_keep_stdin_off_a_shell_read_loop():
    """#303: ffmpeg/ffprobe must not inherit the publisher loop's stdin and swallow the show list."""
    import tools.export_subtitles as es

    calls = []

    class Result:
        returncode = 0
        stderr = ""
        stdout = json.dumps(
            {
                "format": {"duration": "1425.5"},
                "streams": [{"index": 0, "tags": {"title": "Dubtitles"}}],
            }
        )

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return Result()

    assert es.probe_duration_seconds("video.mkv", run=fake_run) == 1425.5
    assert es.dubtitles_stream_index("video.mkv", run=fake_run) == 0
    assert es.extract_ass("video.mkv", 0, "out.ass", run=fake_run) is True

    assert [cmd[0] for cmd, _kwargs in calls] == ["ffprobe", "ffprobe", "ffmpeg"]
    assert all(kwargs.get("stdin") is subprocess.DEVNULL for _cmd, kwargs in calls), calls


def test_probe_duration_seconds_returns_none_on_nonzero_returncode(tmp_path):
    import tools.export_subtitles as es

    class Result:
        returncode = 1
        stdout = ""

    assert es.probe_duration_seconds("video.mkv", run=lambda *a, **k: Result()) is None


def test_dubtitles_stream_index_finds_the_matching_stream(tmp_path):
    import tools.export_subtitles as es

    payload = {
        "streams": [
            {"index": 2, "tags": {"title": "Signs"}},
            {"index": 3, "tags": {"title": "Dubtitles"}},
        ]
    }

    class Result:
        returncode = 0
        stdout = json.dumps(payload)

    assert es.dubtitles_stream_index("video.mkv", run=lambda *a, **k: Result()) == 3


def test_dubtitles_stream_index_returns_none_when_no_stream_matches(tmp_path):
    import tools.export_subtitles as es

    payload = {"streams": [{"index": 2, "tags": {"title": "Signs"}}]}

    class Result:
        returncode = 0
        stdout = json.dumps(payload)

    assert es.dubtitles_stream_index("video.mkv", run=lambda *a, **k: Result()) is None


# ------------------------------------------------------ published_title (release tags)


def test_published_title_strips_a_release_tag_block():
    import tools.export_subtitles as export_subtitles

    # The break this catches: the public repository publishing somebody's rip metadata as
    # the episode's name.
    assert (
        export_subtitles.published_title(
            "Solo Leveling (2024) - S02E04 - I Need to Stop Faking [HDTV-1080p][10bit][Opus 2.0][x265]"
        )
        == "Solo Leveling (2024) - S02E04 - I Need to Stop Faking"
    )


def test_published_title_strips_a_release_group_welded_to_the_tag_block():
    import tools.export_subtitles as export_subtitles

    assert (
        export_subtitles.published_title("One Pace - S31E24 - Usoland the Liar [WEBRip-1080p x265 10bit]-Trix")
        == "One Pace - S31E24 - Usoland the Liar"
    )


def test_published_title_leaves_an_already_clean_name_untouched():
    import tools.export_subtitles as export_subtitles

    # Idempotence is what keeps the 48 episodes already published from being renamed --
    # a changed title is a changed entry_key, which republishes the whole repository.
    clean = "One Pace - S31E01 - Arriving at Dressrosa! The Country of Passion, Love, and Toys!"
    assert export_subtitles.published_title(clean) == clean


def test_published_title_keeps_a_bracket_that_is_part_of_the_episode_title():
    import tools.export_subtitles as export_subtitles

    # Only a TRAILING tag block is release metadata. A bracket inside the title is the
    # show's own punctuation and must survive.
    assert (
        export_subtitles.published_title("Show - S01E01 - The [Redacted] Incident [WEBRip-1080p]")
        == "Show - S01E01 - The [Redacted] Incident"
    )


def test_published_title_strips_bare_unbracketed_release_tokens():
    import tools.export_subtitles as export_subtitles

    # Not every release brackets its tags. This library holds both shapes.
    assert export_subtitles.published_title("Cosmic Princess Kaguya! (2026) 1080p 6ch x265") == "Cosmic Princess Kaguya! (2026)"


def test_published_title_does_not_eat_ordinary_title_words():
    import tools.export_subtitles as export_subtitles

    # The break this catches: a vocabulary loose enough to swallow the end of a real title.
    for name in (
        "Show - S01E01 - The Great Escape",
        "Show - S01E02 - Magnum Opus",
        "Show - S01E03 - Proper Introductions",
    ):
        assert export_subtitles.published_title(name) == name


def test_published_title_of_a_name_that_is_only_a_tag_block_falls_back_to_the_original():
    import tools.export_subtitles as export_subtitles

    # Never publish an empty filename: if stripping would leave nothing, the raw basename
    # is the lesser evil and is visibly wrong rather than silently missing.
    assert export_subtitles.published_title("[WEBRip-1080p]") == "[WEBRip-1080p]"


def test_export_episode_writes_the_srt_and_returns_the_manifest_entry(tmp_path):
    import hashlib
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    ass_text = dub(title="Test")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(ass_text),
    )

    assert {k: entry[k] for k in ("show", "season", "episode_title", "duration_seconds", "status")} == {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "duration_seconds": 700.0,
        "status": "unreviewed",
    }
    assert entry["sha256"], "the entry carries the content hash change detection keys on"
    season_dir = out_root / "One Pace" / "Season 31"
    srt_path = season_dir / "One Pace - S31E01.srt"
    ass_path = season_dir / "One Pace - S31E01.ass.xz"
    assert srt_path.exists()
    assert srt_path.read_text() == "1\n00:00:00,000 --> 00:00:02,000\nhi\n"
    assert ass_path.exists()
    assert not (season_dir / "One Pace - S31E01.ass").exists(), "the uncompressed .ass must not be published"
    assert lzma.decompress(ass_path.read_bytes()) == ass_text.encode("utf-8")
    assert entry["files"] == {
        "ass": {
            "path": "subtitles/One Pace/Season 31/One Pace - S31E01.ass.xz",
            "sha256": hashlib.sha256(ass_path.read_bytes()).hexdigest(),
            "uncompressed_sha256": hashlib.sha256(ass_text.encode("utf-8")).hexdigest(),
        },
        "srt": {
            "path": "subtitles/One Pace/Season 31/One Pace - S31E01.srt",
            "sha256": hashlib.sha256(srt_path.read_bytes()).hexdigest(),
        },
    }


def test_export_episode_returns_none_when_no_dubtitles_stream_is_found(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: None,
        extractor=lambda video, index, out_path: True,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_export_episode_returns_none_when_ass_extraction_fails(tmp_path):
    """A failed extractor call must not ship a manifest entry promising an .ass file that
    was never written -- the README's per-episode contract is dialogue .srt AND merged
    .ass, not one of the two on a coin flip."""
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=lambda video, index, out_path: False,
    )

    assert entry is None
    assert not (out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass").exists()
    assert not (out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz").exists()
    assert not (out_root / "One Pace" / "Season 31" / "One Pace - S31E01.srt").exists()


def test_the_cli_writes_no_manifest_for_a_show_with_nothing_to_publish(tmp_path):
    """The break this catches: a manifest file created for every show in the library
    whether or not it publishes anything. The file's existence is the claim "this show is
    published"; on 2026-09-04 that would have committed 95 empty manifests."""
    prog = os.path.join(os.path.dirname(__file__), "..", "tools", "export_subtitles.py")
    proc = subprocess.run(
        [
            sys.executable,
            prog,
            "--show",
            "One Pace",
            "--media-root",
            str(tmp_path),
            "--out",
            str(tmp_path / "export"),
            "--manifest",
            str(tmp_path / "manifest.json"),
        ],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert not (tmp_path / "manifest.json").exists()


def test_an_existing_manifest_is_still_rewritten_when_the_show_drops_to_zero(tmp_path):
    """The other half of the rule above: skipping the write must not leave a stale manifest
    claiming episodes that are no longer published."""
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([{"show": "One Pace", "episode_title": "gone"}]))
    prog = os.path.join(os.path.dirname(__file__), "..", "tools", "export_subtitles.py")

    proc = subprocess.run(
        [
            sys.executable,
            prog,
            "--show",
            "One Pace",
            "--media-root",
            str(tmp_path),
            "--out",
            str(tmp_path / "export"),
            "--manifest",
            str(manifest),
        ],
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 0, proc.stderr
    assert json.loads(manifest.read_text()) == []


# --- incremental publish: what counts as "changed" ------------------------------------


def _ass_writer(text):
    def extractor(video, index, out_path):
        if isinstance(text, bytes):
            with open(out_path, "wb") as f:
                f.write(text)
        else:
            with open(out_path, "w", encoding="utf-8") as f:
                f.write(text)
        return True

    return extractor


def _plan(tmp_path, ep, published, ass_text, **kw):
    import tools.export_subtitles as es

    return es.plan_export(
        [ep],
        str(tmp_path / "out"),
        published,
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(ass_text),
        **kw,
    )


def test_an_unchanged_episode_is_skipped_without_touching_ffmpeg(tmp_path):
    """The cheap pre-filter. A periodic sweep runs constantly and almost nothing has been
    re-muxed since the last one, so an episode whose stamp fingerprint still matches must
    not pay for an ffprobe+ffmpeg extraction to prove it did not change."""
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    video = ep + ".mkv"
    with open(ep + ".dubtitles.done", "w") as f:
        json.dump({"size": os.path.getsize(video), "mtime": os.path.getmtime(video), "muxed": True}, f)
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "duration_seconds": 700.0,
        "status": "unreviewed",
        "sha256": "whatever",
        "source": es.source_fingerprint(ep),
    }
    published = {es.entry_key("One Pace", "Season 31", "One Pace - S31E01"): prior}

    def explode(*a, **k):
        raise AssertionError("an unchanged episode must not be extracted")

    entries, stats = es.plan_export([ep], str(tmp_path / "out"), published, stream_finder=explode)

    assert stats["unchanged"] == 1
    assert entries == [prior], "the published entry is carried forward verbatim"


def test_a_remux_that_produces_identical_bytes_is_not_republished(tmp_path):
    """The case a TEXT_VERSION bump creates for every show it does not actually affect.
    8->9 re-derives and re-muxes the WHOLE library while changing the output of only the 24
    shows carrying Japanese song lyrics. An mtime rule would republish everything to ship
    that; the content hash republishes what moved."""
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])

    first, _ = _plan(tmp_path, ep, {}, dub(title="same"))
    key = first[0]["show"] + "/" + first[0]["season"] + "/" + first[0]["episode_title"]
    # the video was re-muxed (fingerprint moves) but the exported bytes are identical
    stale = dict(first[0], source="0:0")
    entries, stats = _plan(tmp_path, ep, {key: stale}, dub(title="same"))

    assert stats["rederived"] == 1 and stats["updated"] == 0
    assert entries[0]["sha256"] == first[0]["sha256"]


def test_a_crlf_ass_hashes_like_the_lf_text_main_read(tmp_path):
    """main read the extracted .ass in text mode, which normalises CRLF to LF before
    content_hash. Published .ass files are CRLF, so hashing the raw decoded bytes would make
    every re-muxed episode look changed and rewrite its manifest sha256 for nothing."""
    import hashlib

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    crlf_ass = dub().replace("\n", "\r\n").encode()
    lf_text = crlf_ass.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    srt_text = "1\n00:00:00,000 --> 00:00:02,000\nhi\n"
    old_style_hash = es.content_hash(lf_text, srt_text)

    first, _ = _plan(tmp_path, ep, {}, crlf_ass)
    assert first[0]["sha256"] == old_style_hash
    assert first[0]["files"]["ass"]["uncompressed_sha256"] == hashlib.sha256(crlf_ass).hexdigest()

    key = first[0]["show"] + "/" + first[0]["season"] + "/" + first[0]["episode_title"]
    stale = dict(first[0], source="0:0", sha256=old_style_hash)
    entries, stats = _plan(tmp_path, ep, {key: stale}, crlf_ass)

    assert stats["rederived"] == 1 and stats["updated"] == 0
    assert entries[0]["sha256"] == old_style_hash


def test_changed_content_is_reported_as_needing_republish(tmp_path):
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])

    first, _ = _plan(tmp_path, ep, {}, dub(title="before"))
    key = first[0]["show"] + "/" + first[0]["season"] + "/" + first[0]["episode_title"]
    stale = dict(first[0], source="0:0")
    entries, stats = _plan(tmp_path, ep, {key: stale}, dub(title="after"))

    assert stats["updated"] == 1 and stats["rederived"] == 0
    assert entries[0]["sha256"] != first[0]["sha256"]


def test_two_encodes_of_one_episode_publish_once_and_are_counted(tmp_path):
    """The break this catches: two library files whose release tags differ collapse to one
    published name, so the second silently overwrites the first and the manifest keeps two
    entries under one key -- which republishes forever as the two encodes alternate.

    Measured 2026-09-04 on the real library: 19 titles, 38 files, all JUJUTSU KAISEN /
    MARRIAGETOXIN duplicates that differ only by a `[JA+EN]` tag."""
    import tools.export_subtitles as es

    a = _stem(tmp_path, "Show", "Season 01", "Show - S01E01 - Title [WEBDL-1080p][x264]-Grp")
    b = _stem(tmp_path, "Show", "Season 01", "Show - S01E01 - Title [WEBDL-1080p][x264][JA+EN]-Grp")
    for ep in (a, b):
        _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"

    entries, stats = es.plan_export(
        [b, a],  # reversed on purpose: the winner must not depend on walk order
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
    )

    assert [e["episode_title"] for e in entries] == ["Show - S01E01 - Title"]
    assert stats["duplicate"] == 1
    assert stats["new"] == 1


def test_an_unchanged_episode_is_matched_through_its_published_title(tmp_path):
    """The break this catches: plan_export keying on the RAW basename while the manifest
    holds the stripped one -- every episode would then look new on every single run."""
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "Show", "Season 01", "Show - S01E01 - Title [WEBDL-1080p][x264]-Grp")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _stamp(ep, ep + ".mkv")
    published = {
        es.entry_key("Show", "Season 01", "Show - S01E01 - Title"): {
            "show": "Show",
            "season": "Season 01",
            "episode_title": "Show - S01E01 - Title",
            "source": es.source_fingerprint(ep),
            "sha256": "whatever",
        }
    }

    entries, stats = es.plan_export(
        [ep],
        str(tmp_path / "out"),
        published,
        stream_finder=lambda video: (_ for _ in ()).throw(AssertionError("must not extract")),
    )

    assert stats["unchanged"] == 1 and len(entries) == 1


def test_an_episode_whose_files_are_still_published_is_kept_in_the_manifest(tmp_path):
    """The break this catches, and it reached the public repository on 2026-09-04: the
    manifest is rebuilt from what THIS run could export, so a library that went stale
    against a TEXT_VERSION bump emptied a manifest describing 48 episodes whose 96 files
    were sitting untouched beside it. "I could not export it now" is not "it is not
    published"."""
    import tools.export_subtitles as es

    out_root = tmp_path / "out"
    season = out_root / "One Pace" / "Season 31"
    season.mkdir(parents=True)
    (season / "One Pace - S31E01 - Title.srt").write_text("1\n")
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01 - Title",
        "sha256": "abc",
    }
    published = {es.entry_key("One Pace", "Season 31", "One Pace - S31E01 - Title"): prior}

    entries, stats = es.plan_export([], str(out_root), published)

    assert entries == [prior]
    assert stats["retained"] == 1


def test_an_episode_whose_files_are_gone_leaves_the_manifest(tmp_path):
    """The other half: a manifest must not keep advertising subtitles the repository no
    longer carries."""
    import tools.export_subtitles as es

    published = {
        es.entry_key("One Pace", "Season 31", "gone"): {
            "show": "One Pace",
            "season": "Season 31",
            "episode_title": "gone",
        }
    }

    entries, stats = es.plan_export([], str(tmp_path / "out"), published)

    assert entries == []
    assert stats["retained"] == 0


def test_a_missing_or_corrupt_manifest_publishes_everything(tmp_path):
    """Both mean "no reliable record of what is out there". Over-publishing is the safe
    direction; the alternative is silently withholding an episode that changed."""
    import tools.export_subtitles as es

    assert es.read_manifest(str(tmp_path / "nope.json")) == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert es.read_manifest(str(bad)) == {}


def test_republishing_an_unchanged_episode_leaves_every_published_byte_identical(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _stamp(ep, ep + ".mkv")
    out_root = tmp_path / "out"
    ass_text = dub(title="Test")
    first, stats = es.plan_export(
        [ep],
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(ass_text),
    )
    assert stats["new"] == 1
    published = {es.entry_key(first[0]["show"], first[0]["season"], first[0]["episode_title"]): first[0]}
    before = {str(p.relative_to(out_root)): p.read_bytes() for p in out_root.rglob("*") if p.is_file()}

    def explode(*a, **k):
        raise AssertionError("an unchanged episode must not be extracted or rewritten")

    second, stats2 = es.plan_export([ep], str(out_root), published, stream_finder=explode)

    after = {str(p.relative_to(out_root)): p.read_bytes() for p in out_root.rglob("*") if p.is_file()}
    assert stats2["unchanged"] == 1
    assert second == [first[0]]
    assert after == before, "republishing an unchanged episode must change no published bytes"


def test_a_remux_with_identical_content_rewrites_identical_compressed_bytes(tmp_path):
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    ass_text = dub(title="Test")
    first, _ = _plan(tmp_path, ep, {}, ass_text)
    out = tmp_path / "out" / "One Pace" / "Season 31"
    before_xz = (out / "One Pace - S31E01.ass.xz").read_bytes()
    before_srt = (out / "One Pace - S31E01.srt").read_bytes()
    key = first[0]["show"] + "/" + first[0]["season"] + "/" + first[0]["episode_title"]
    stale = dict(first[0], source="0:0")

    second, stats = _plan(tmp_path, ep, {key: stale}, ass_text)

    assert stats["rederived"] == 1
    assert second[0]["files"] == first[0]["files"]
    assert (out / "One Pace - S31E01.ass.xz").read_bytes() == before_xz
    assert (out / "One Pace - S31E01.srt").read_bytes() == before_srt


def test_export_episode_refuses_a_compressed_ass_over_the_github_size_limit(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    monkeypatch.setattr(es, "GITHUB_MAX_FILE_BYTES", 16)
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("not compressible enough " * 100)),
    )

    season_dir = out_root / "One Pace" / "Season 31"
    assert entry is None
    assert not (season_dir / "One Pace - S31E01.ass.xz").exists()
    assert not (season_dir / "One Pace - S31E01.ass").exists()
    assert not (season_dir / "One Pace - S31E01.srt").exists()
    assert "limit" in capsys.readouterr().err.lower()


def test_export_episode_refuses_an_srt_over_the_github_size_limit(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "x" * 1000}])
    monkeypatch.setattr(es, "GITHUB_MAX_FILE_BYTES", 600)
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("x" * 1000)),
    )

    season_dir = out_root / "One Pace" / "Season 31"
    assert entry is None
    assert not (season_dir / "One Pace - S31E01.ass.xz").exists()
    assert not (season_dir / "One Pace - S31E01.srt").exists()
    assert ".srt (" in capsys.readouterr().err


def test_a_retained_episode_with_only_compressed_ass_keeps_its_manifest_entry(tmp_path):
    import tools.export_subtitles as es

    out_root = tmp_path / "out"
    season = out_root / "One Pace" / "Season 31"
    season.mkdir(parents=True)
    (season / "One Pace - S31E01 - Title.ass.xz").write_bytes(b"compressed")
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01 - Title",
        "sha256": "abc",
    }
    published = {es.entry_key("One Pace", "Season 31", "One Pace - S31E01 - Title"): prior}

    entries, stats = es.plan_export([], str(out_root), published)

    assert entries == [prior]
    assert stats["retained"] == 1


def test_publish_refuses_an_environment_without_git(tmp_path):
    """The break this catches: publish_subtitles.sh treating a missing git as "nothing
    changed" and exiting 0. Observed 2026-09-04 -- the container image carried no git, so a
    full library sweep reported success and published nothing, twice a day, silently."""
    import shutil

    repo = tmp_path / "subs"
    (repo / ".git").mkdir(parents=True)
    (tmp_path / "media").mkdir()
    empty_path = tmp_path / "bin"
    empty_path.mkdir()
    for tool in ("sh", "find", "sort", "wc", "python3", "date"):
        found = shutil.which(tool)
        if found:
            os.symlink(found, empty_path / tool)

    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "publish_subtitles.sh")
    proc = subprocess.run(
        ["sh", script],
        env={
            "PATH": str(empty_path),
            "SUBS_REPO": str(repo),
            "MEDIA_ROOT": str(tmp_path / "media"),
            "APP_DIR": str(tmp_path),
        },
        capture_output=True,
        text=True,
    )

    assert proc.returncode == 3, proc.stdout + proc.stderr
    assert "git is not installed" in proc.stderr


def _seeded_checkout(tmp_path):
    """A real remote and a real clone with upstream tracking, so the publish script's
    commit-and-push path runs for real against a file:// remote."""
    bare = tmp_path / "remote.git"
    subs = tmp_path / "subs"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    subprocess.run(["git", "clone", "-q", str(bare), str(subs)], check=True)
    cfg = ["-c", "user.name=t", "-c", "user.email=t@t"]
    (subs / "README.md").write_text("seed\n")
    subprocess.run(["git", "-C", str(subs), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(subs), *cfg, "commit", "-qm", "seed"], check=True)
    subprocess.run(["git", "-C", str(subs), "push", "-q", "-u", "origin", "HEAD"], check=True)
    return bare, subs


def _worktree_paths(repo):
    out = subprocess.run(
        ["git", "-C", str(repo), "worktree", "list", "--porcelain"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return [line.split(" ", 1)[1] for line in out.splitlines() if line.startswith("worktree ")]


def _run_publish(subs, tmp_path, extra_args=(), **extra_env):
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "publish_subtitles.sh")
    media = tmp_path / "media"
    media.mkdir(exist_ok=True)
    cwd = extra_env.pop("cwd", None)
    env = {
        "PATH": os.environ["PATH"],
        "SUBS_REPO": str(subs),
        "MEDIA_ROOT": str(media),
        "APP_DIR": str(tmp_path),
        "HOME": str(tmp_path),
        **extra_env,
    }
    return subprocess.run(["sh", script, *extra_args], env=env, capture_output=True, text=True, cwd=cwd)


def _write_fake_publish_tool(tmp_path, name, paths=()):
    tools = tmp_path / "tools"
    tools.mkdir(exist_ok=True)
    lines = ["import os", "import sys"]
    for path in paths:
        lines.append(f"p = {str(path)!r}")
        lines.append("os.makedirs(os.path.dirname(p), exist_ok=True)")
        lines.append("with open(p, 'wb') as handle:")
        lines.append("    handle.write(b'partial temp')")
    lines.append("raise SystemExit(9)")
    (tools / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_publisher_processes_every_show_when_ffmpeg_reads_stdin(tmp_path):
    """#303 live bug: echo "$shows" | while read, with python/ffmpeg inheriting the pipe as stdin.
    Three shows plus a stand-in ffmpeg that drains stdin must still export all three."""
    bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    shows = ["Show A", "Show B", "Show C"]
    for show in shows:
        season = media / show / "Season 1"
        season.mkdir(parents=True)
        stem = str(season / f"{show} - S01E01")
        video = stem + ".mkv"
        with open(video, "wb") as handle:
            handle.write(b"video")
        common.write_stamp(stem + common.STAMP_SUFFIX, video, mode="mux")

    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    ffmpeg = bindir / "ffmpeg"
    ffmpeg.write_text(
        "#!/bin/sh\n"
        "cat >/dev/null 2>/dev/null || true\n"
        "out=''\n"
        'for arg in "$@"; do out="$arg"; done\n'
        "printf '%s\\n' '[Script Info]' '[Events]' "
        "'Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,Hello' > \"$out\"\n",
        encoding="utf-8",
    )
    ffmpeg.chmod(0o755)
    ffprobe = bindir / "ffprobe"
    ffprobe.write_text(
        "#!/bin/sh\n"
        'case "$*" in\n'
        '  *format=duration*) printf \'%s\\n\' \'{"format":{"duration":"24.0"}}\' ;;\n'
        '  *) printf \'%s\\n\' \'{"streams":[{"index":0,"tags":{"title":"Dubtitles"}}]}\' ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    ffprobe.chmod(0o755)

    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.pathsep.join([str(bindir), os.path.dirname(sys.executable), os.environ["PATH"]])
    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=repo_root, PATH=path)

    assert proc.returncode == 0, proc.stdout + proc.stderr
    for show in shows:
        assert f"{show}: " in proc.stdout, proc.stdout + proc.stderr
        manifest = subprocess.run(
            ["git", "-C", str(bare), "cat-file", "-e", f"HEAD:manifest/{show}.json"],
            capture_output=True,
        )
        assert manifest.returncode == 0, proc.stdout + proc.stderr
        files = subprocess.run(
            ["git", "-C", str(bare), "ls-tree", "-r", "--name-only", "HEAD", f"subtitles/{show}"],
            capture_output=True,
            text=True,
        ).stdout.splitlines()
        assert any(name.endswith(".ass.xz") for name in files), (files, proc.stdout + proc.stderr)


def test_publisher_loop_body_cannot_read_the_show_list(tmp_path):
    """Even outside export_subtitles, the loop must not hand its show list to the body's stdin."""
    _bare, subs = _seeded_checkout(tmp_path)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    log = tmp_path / "exports.log"
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "sys.stdin.read()\n"
        "with open(os.environ['FAKE_EXPORT_LOG'], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(sys.argv[sys.argv.index('--show') + 1] + '\\n')\n"
        "print('exported 0 of 0 completed episodes (0 unreviewed)')\n"
        "print('  republish needed: 0 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    shows = ["Show A", "Show B", "Show C"]

    proc = _run_publish(
        subs,
        tmp_path,
        APP_DIR=str(app),
        SHOWS="\n".join(shows),
        FAKE_EXPORT_LOG=str(log),
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert log.read_text(encoding="utf-8").splitlines() == shows, proc.stdout + proc.stderr


def test_publisher_backfill_list_loop_body_cannot_read_the_show_list(tmp_path):
    """#303 for the backfill dry-run read loop: its python child must not inherit the show-list pipe."""
    _bare, subs = _seeded_checkout(tmp_path)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    log = tmp_path / "backfill.log"
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "sys.stdin.read()\n"
        "with open(os.environ['FAKE_EXPORT_LOG'], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(sys.argv[sys.argv.index('--show') + 1] + '\\n')\n"
        "print('backfill candidate')\n",
        encoding="utf-8",
    )
    shows = ["Show A", "Show B", "Show C"]

    proc = _run_publish(
        subs,
        tmp_path,
        extra_args=("--backfill",),
        APP_DIR=str(app),
        SHOWS="\n".join(shows),
        FAKE_EXPORT_LOG=str(log),
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert log.read_text(encoding="utf-8").splitlines() == shows, proc.stdout + proc.stderr


def test_publish_sweeps_temp_files_left_by_a_killed_export_before_staging(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    (tmp_path / "media" / "Only Show").mkdir(parents=True)
    (tmp_path / "media" / "Good Show").mkdir(parents=True)
    season = subs / "subtitles" / "Only Show" / "Season 1"
    season.mkdir(parents=True)
    real = season / "Ep 1.srt"
    real.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n", encoding="utf-8")
    temps = [
        season / ".Ep 1.ass.xz.AbCd1234.tmp",
        subs / "manifest" / ".Only Show.json.AbCd1234.tmp",
        subs / "README.md.AbCd1234.tmp",
    ]
    for path in temps:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"user-owned partial temp")
    worktree_log = tmp_path / "worktrees.log"
    app = tmp_path
    (app / "tools").mkdir(exist_ok=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "repo = os.path.dirname(out)\n"
        "with open(os.environ['FAKE_WORKTREE_LOG'], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(repo + '\\n')\n"
        "if show == 'Only Show':\n"
        "    paths = [\n"
        "        os.path.join(out, 'Only Show', 'Season 1', '.Ep 1.ass.xz.AbCd1234.tmp'),\n"
        "        os.path.join(repo, 'manifest', '.Only Show.json.AbCd1234.tmp'),\n"
        "        os.path.join(repo, 'README.md.AbCd1234.tmp'),\n"
        "    ]\n"
        "    for path in paths:\n"
        "        os.makedirs(os.path.dirname(path), exist_ok=True)\n"
        "        with open(path, 'wb') as handle:\n"
        "            handle.write(b'partial temp')\n"
        "    raise SystemExit(9)\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "with open(os.path.join(season, 'Good.srt'), 'w', encoding='utf-8') as handle:\n"
        "    handle.write('good')\n"
        "with open(os.path.join(season, '.Good.srt.AbCd1234.tmp'), 'wb') as handle:\n"
        "    handle.write(b'partial temp')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", FAKE_WORKTREE_LOG=str(worktree_log))

    assert proc.returncode != 0, proc.stdout + proc.stderr
    committed = subprocess.run(
        ["git", "-C", str(bare), "log", "-1", "--name-only", "--format="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/Good Show/Season 1/Good.srt" in committed, proc.stdout + proc.stderr
    assert "subtitles/Only Show/Season 1/Ep 1.srt" not in committed, committed
    assert not any(name.endswith(".tmp") for name in committed), committed
    for path in temps:
        assert path.read_bytes() == b"user-owned partial temp", f"user temp {path} must be untouched"
        assert (
            not subprocess.run(
                ["git", "-C", str(subs), "ls-files", "--error-unmatch", str(path.relative_to(subs))],
                capture_output=True,
            ).returncode
            == 0
        ), f"user temp {path.name} must not be tracked"
    assert real.read_text(encoding="utf-8") == "1\n00:00:00,000 --> 00:00:01,000\nhello\n"
    worktrees = worktree_log.read_text(encoding="utf-8").splitlines()
    assert worktrees and all(not os.path.exists(path) for path in worktrees), worktrees
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)
    remote_files = subprocess.run(
        ["git", "-C", str(bare), "log", "-1", "--name-only", "--format="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/Good Show/Season 1/Good.srt" in remote_files, remote_files
    assert not any("Only Show" in name for name in remote_files), remote_files
    assert not any(name.endswith(".tmp") for name in remote_files), remote_files


def test_publish_sweeps_manifest_and_readme_temps_without_touching_unrelated_files(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    unrelated = {
        "keep.tmp": b"unrelated keep.tmp\n",
        ".keep.tmp": b"unrelated hidden keep.tmp\n",
        "docs/notes.txt": b"unrelated notes\n",
    }
    for rel, data in unrelated.items():
        path = subs / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    subprocess.run(["git", "-C", str(subs), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(subs), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "seed unrelated"],
        check=True,
    )
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)
    head_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    season = subs / "subtitles" / "Only Show" / "Season 1"
    season.mkdir(parents=True)
    temps = [
        season / ".Show - S01E01.ass.xz.AbCd1234.tmp",
        subs / "manifest" / ".Only Show.json.AbCd1234.tmp",
        subs / "README.md.AbCd1234.tmp",
        subs / ".README.md.AbCd1234.tmp",
        subs / "README.md.DeadBeef.tmp",
    ]
    for path in temps:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"user-owned temp")
    worktree_log = tmp_path / "worktrees.log"
    (tmp_path / "tools").mkdir(exist_ok=True)
    (tmp_path / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "repo = os.path.dirname(out)\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, 'Good.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('good')\n"
        "with open(os.path.join(season, '.Good.srt.AbCd1234.tmp'), 'wb') as fh:\n"
        "    fh.write(b'partial temp')\n"
        "with open(os.path.join(repo, 'manifest', '.Good Show.json.AbCd1234.tmp'), 'wb') as fh:\n"
        "    fh.write(b'partial temp')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n",
        encoding="utf-8",
    )
    (tmp_path / "tools" / "render_readme_table.py").write_text(
        "import os, sys\n"
        "readme = sys.argv[sys.argv.index('--readme') + 1]\n"
        "repo = os.path.dirname(readme)\n"
        "with open(os.environ['FAKE_WORKTREE_LOG'], 'a', encoding='utf-8') as fh:\n"
        "    fh.write(repo + '\\n')\n"
        "with open(os.path.join(repo, 'README.md.FakeTemp.tmp'), 'wb') as fh:\n"
        "    fh.write(b'partial temp')\n"
        "raise SystemExit(0)\n",
        encoding="utf-8",
    )

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", FAKE_WORKTREE_LOG=str(worktree_log), SHOWS="Good Show")

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "pushed" in proc.stdout, proc.stdout
    head_after = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert head_after == head_before
    for path in temps:
        assert path.read_bytes() == b"user-owned temp", f"user temp {path.name} must be untouched"
        assert (
            not subprocess.run(
                ["git", "-C", str(subs), "ls-files", "--error-unmatch", str(path.relative_to(subs))],
                capture_output=True,
            ).returncode
            == 0
        ), f"user temp {path.name} must not be tracked"
    worktrees = worktree_log.read_text(encoding="utf-8").splitlines()
    assert worktrees and all(not os.path.exists(path) for path in worktrees), worktrees
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)
    remote_head = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert remote_head != head_before
    remote_files = subprocess.run(
        ["git", "-C", str(bare), "log", "-1", "--name-only", "--format="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/Good Show/Season 1/Good.srt" in remote_files, remote_files
    assert "README.md.FakeTemp.tmp" not in remote_files, remote_files
    assert ".Show - S01E01.ass.xz.AbCd1234.tmp" not in remote_files, remote_files
    assert ".Good.srt.AbCd1234.tmp" not in remote_files, remote_files
    for rel, data in unrelated.items():
        path = subs / rel
        assert path.exists(), f"unrelated file {rel} must not be deleted"
        assert path.read_bytes() == data, f"unrelated file {rel} must be untouched"


@pytest.mark.parametrize(
    "name",
    [
        ".dubtitlerr-extract-abc123.ass",
        ".Ep 1.ass.xz.AbCd1234.tmp",
        ".Ep 1.srt.AbCd1234.tmp",
        ".Only Show.json.AbCd1234.tmp",
        ".README.md.AbCd1234.tmp",
        "README.md.AbCd1234.tmp",
        "Ep 1.ass.xz.tmp",
    ],
)
def test_is_stale_temp_name_matches_our_temp_files(name):
    import tools.export_subtitles as es

    assert es.is_stale_temp_name(name)


@pytest.mark.parametrize(
    "name",
    [
        "Ep 1.ass.xz",
        "Ep 1.srt",
        "Only Show.json",
        "README.md",
        "notes.tmp",
        ".keep.tmp",
        ".hidden.tmp",
        "keep.ass.xz.tmp.keep",
        "keep.json.backup",
    ],
)
def test_is_stale_temp_name_leaves_unrelated_files_alone(name):
    import tools.export_subtitles as es

    assert not es.is_stale_temp_name(name)


def _successful_export_app(tmp_path, show="One Pace"):
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, show + ' - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write(show + ' subtitle')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    return app


def test_publish_commits_and_pushes_with_a_token_supplied(tmp_path):
    """The break this catches: the credential-helper branch failing to push at all. The
    token is read from the environment by the helper -- never written into the checkout's
    remote and never passed as an argument, so it cannot leak through .git/config or ps."""
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)

    proc = _run_publish(
        subs,
        tmp_path,
        PUBLISH_APPLY="1",
        GITHUB_USER="u",
        GITHUB_PAT="not-a-real-token",
        APP_DIR=str(app),
        SHOWS="One Pace",
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "pushed" in proc.stdout
    landed = subprocess.run(
        ["git", "-C", str(bare), "log", "--oneline", "-1", "--name-only"],
        capture_output=True,
        text=True,
    ).stdout
    assert "subtitles/One Pace/Season 1/One Pace - S01E01.srt" in landed
    assert (
        "not-a-real-token"
        not in subprocess.run(["git", "-C", str(subs), "config", "--local", "--list"], capture_output=True, text=True).stdout
    )


def test_publish_pushes_without_a_token_when_none_is_supplied(tmp_path):
    """The other branch: a deployment whose credentials come from ssh or a helper must not
    need GITHUB_PAT set to publish."""
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="One Pace")

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "pushed" in proc.stdout


def test_publish_unit_keeps_the_github_token_off_the_command_line():
    """`-e GITHUB_PAT=${GITHUB_PAT}` expands into docker's argv, which `ps`, the journal and
    `systemctl status` all show. `-e GITHUB_PAT` (no value) makes docker read it from its own
    environment, which systemd fills from Environment=/EnvironmentFile=."""
    import os
    import re

    unit = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "deploy", "dubtitlerr-publish.service")
    text = open(unit).read()
    exec_start = re.search(r"^ExecStart=((?:.*\\\n)*.*)$", text, re.M).group(1).replace("\\\n", " ")
    assert "${GITHUB_PAT}" not in exec_start and "${GITHUB_USER}" not in exec_start
    assert not re.search(r"GITHUB_(PAT|USER)=", exec_start)
    assert re.search(r"-e GITHUB_PAT(\s|$)", exec_start)
    assert re.search(r"-e GITHUB_USER(\s|$)", exec_start)


def _existing_published_outputs(out_root, ep_name="One Pace - S31E01"):
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True, exist_ok=True)
    xz_path = season_dir / (ep_name + ".ass.xz")
    srt_path = season_dir / (ep_name + ".srt")
    good_xz = lzma.compress(dub("old").encode())
    good_srt = b"1\n00:00:00,000 --> 00:00:02,000\nold\n"
    xz_path.write_bytes(good_xz)
    srt_path.write_bytes(good_srt)
    return season_dir, xz_path, srt_path, good_xz, good_srt


def test_export_episode_read_failure_does_not_overwrite_or_record_empty_ass(tmp_path, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir, xz_path, srt_path, good_xz, good_srt = _existing_published_outputs(out_root)

    # The extractor claims success but leaves no readable file behind: this used to be
    # caught as OSError and compressed b"" over the good published .ass.xz.
    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=lambda video, index, out_path: True,
    )

    assert entry is None
    assert xz_path.read_bytes() == good_xz
    assert srt_path.read_bytes() == good_srt
    assert set(p.name for p in season_dir.iterdir()) == {xz_path.name, srt_path.name}
    assert "read" in capsys.readouterr().err.lower()


def test_export_episode_oversize_compressed_ass_keeps_existing_published_files(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir, xz_path, srt_path, good_xz, good_srt = _existing_published_outputs(out_root)
    monkeypatch.setattr(es, "GITHUB_MAX_FILE_BYTES", 16)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("not compressible enough " * 100)),
    )

    assert entry is None
    assert xz_path.read_bytes() == good_xz
    assert srt_path.read_bytes() == good_srt
    assert set(p.name for p in season_dir.iterdir()) == {xz_path.name, srt_path.name}
    assert "limit" in capsys.readouterr().err.lower()


def test_export_episode_oversize_srt_keeps_existing_published_files(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "x" * 1000}])
    out_root = tmp_path / "out"
    season_dir, xz_path, srt_path, good_xz, good_srt = _existing_published_outputs(out_root)
    monkeypatch.setattr(es, "GITHUB_MAX_FILE_BYTES", 600)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("x" * 1000)),
    )

    assert entry is None
    assert xz_path.read_bytes() == good_xz
    assert srt_path.read_bytes() == good_srt
    assert set(p.name for p in season_dir.iterdir()) == {xz_path.name, srt_path.name}
    assert ".srt (" in capsys.readouterr().err


def test_export_episode_write_failure_keeps_existing_published_files(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir, xz_path, srt_path, good_xz, good_srt = _existing_published_outputs(out_root)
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
            self._handle.write(data[:3] if isinstance(data, bytes) else data[:3].encode())
            self._handle.close()
            raise OSError("disk full")

    def flaky_open(file, mode="r", *args, **kwargs):
        name = os.path.basename(str(file))
        writing_published = "w" in mode and ("ass.xz" in name or name.endswith(".srt") or ".srt." in name)
        if writing_published and os.path.dirname(os.path.abspath(str(file))) == str(season_dir):
            return PartialWriter(real_open(file, mode, *args, **kwargs))
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", flaky_open)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
    )

    assert entry is None
    assert xz_path.read_bytes() == good_xz
    assert srt_path.read_bytes() == good_srt
    assert set(p.name for p in season_dir.iterdir()) == {xz_path.name, srt_path.name}


def test_export_episode_extracts_to_a_private_path_when_a_legacy_ass_is_published(tmp_path):
    """Before conversion the published file is a legacy .ass. A failed extraction must not
    truncate or delete it: the extractor writes to a private temp path, not the published
    name, and the temp is cleaned up."""
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    legacy_ass = season_dir / "One Pace - S31E01.ass"
    legacy_ass.write_bytes(b"published legacy .ass\r\n")

    def failing_extractor(video, index, out_path):
        with open(out_path, "wb") as f:
            f.write(b"partial extraction")
        return False

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=failing_extractor,
    )

    assert entry is None
    assert legacy_ass.read_bytes() == b"published legacy .ass\r\n"
    assert not (season_dir / "One Pace - S31E01.ass.xz").exists()
    assert not (season_dir / "One Pace - S31E01.srt").exists()
    assert not list(season_dir.glob(".dubtitlerr-extract-*"))


def test_export_episode_removes_a_legacy_ass_after_a_successful_export(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    legacy_ass = season_dir / "One Pace - S31E01.ass"
    legacy_ass.write_bytes(dub("old").replace("\n", "\r\n").encode())

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="New")),
    )

    assert entry is not None
    assert not legacy_ass.exists(), "a successful export must not leave both .ass and .ass.xz"
    assert (season_dir / "One Pace - S31E01.ass.xz").exists()
    assert (season_dir / "One Pace - S31E01.srt").exists()


def test_main_sweeps_stale_temp_files_from_the_subtitles_tree(tmp_path):
    """A hard kill mid-export leaves hidden temp files that publish_subtitles.sh would
    commit with git add -A. The next exporter run cleans them and leaves published files."""
    import tools.export_subtitles as es

    media_root = tmp_path / "media"
    media_root.mkdir()
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    real_xz = season_dir / "One Pace - S31E01.ass.xz"
    real_srt = season_dir / "One Pace - S31E01.srt"
    real_xz.write_bytes(b"published xz")
    real_srt.write_bytes(b"published srt")
    stale = [
        season_dir / ".dubtitlerr-extract-abc123.ass",
        season_dir / ".One Pace - S31E01.ass.xz.abc123.tmp",
        season_dir / ".One Pace - S31E01.srt.abc123.tmp",
        season_dir / "One Pace - S31E01.ass.xz.tmp",
    ]
    for path in stale:
        path.write_bytes(b"partial")

    code = es.main(
        [
            "--show",
            "One Pace",
            "--media-root",
            str(media_root),
            "--out",
            str(out_root),
            "--manifest",
            str(tmp_path / "manifest.json"),
            "--decisions-dir",
            str(tmp_path / "decisions"),
        ]
    )

    assert code == 0
    for path in stale:
        assert not path.exists(), f"stale temp {path.name} should have been swept"
    assert real_xz.read_bytes() == b"published xz"
    assert real_srt.read_bytes() == b"published srt"


def test_a_hard_kill_mid_extraction_leaves_the_output_tree_unchanged(tmp_path):
    """Reviewer F1 on #242: extracting inside out_dir still leaves a hidden temp in the
    published git checkout, and publish_subtitles.sh runs git add -A right after a failed
    show -- so a kill during the last show can still commit the partial file. Reproduce
    with a child process that writes partial bytes and calls os._exit(9), then assert the
    extraction path was outside the output tree and no new file appears there."""
    import shutil

    import tools.export_subtitles as es

    def tree_snapshot(root):
        snapshot = {}
        for path in sorted(root.rglob("*")):
            rel = str(path.relative_to(root))
            snapshot[rel] = path.read_bytes() if path.is_file() else None
        return snapshot

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    published_xz = season_dir / "One Pace - S31E01.ass.xz"
    published_srt = season_dir / "One Pace - S31E01.srt"
    published_xz.write_bytes(b"published xz")
    published_srt.write_bytes(b"published srt")
    before = tree_snapshot(out_root)
    extract_tmp = tmp_path / "extract-tmp"
    extract_tmp.mkdir()
    marker = tmp_path / "extract-path.txt"
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = f"""
import os, sys
sys.path.insert(0, {repo_root!r})
import tools.export_subtitles as es

def killed_extractor(video, index, out_path):
    with open({str(marker)!r}, "w", encoding="utf-8") as marker_handle:
        marker_handle.write(out_path)
    with open(out_path, "wb") as handle:
        handle.write(b"[Script Info]\\npartial extraction")
        handle.flush()
        os.fsync(handle.fileno())
    os._exit(9)

es.export_episode(
    {ep!r},
    {str(out_root)!r},
    probe=lambda video: 700.0,
    stream_finder=lambda video: 3,
    extractor=killed_extractor,
)
"""
    proc = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env={**os.environ, "TMPDIR": str(extract_tmp)},
    )
    assert proc.returncode == 9, proc.stderr

    after = tree_snapshot(out_root)
    assert after == before, (
        f"a killed export must leave the output tree with no new file at all; new entries: {sorted(set(after) - set(before))}"
    )
    seen_path = os.path.realpath(marker.read_text(encoding="utf-8"))
    out_root_real = os.path.realpath(str(out_root))
    assert os.path.commonpath([out_root_real, seen_path]) != out_root_real, (
        f"extraction temp {seen_path} must be outside the output tree {out_root_real}"
    )
    assert not (season_dir / "One Pace - S31E01.ass").exists()
    assert published_xz.read_bytes() == b"published xz"
    assert published_srt.read_bytes() == b"published srt"

    media_root = tmp_path / "media"
    media_root.mkdir()
    code = es.main(
        [
            "--show",
            "One Pace",
            "--media-root",
            str(media_root),
            "--out",
            str(out_root),
            "--manifest",
            str(tmp_path / "manifest.json"),
            "--decisions-dir",
            str(tmp_path / "decisions"),
        ]
    )

    assert code == 0
    assert tree_snapshot(out_root) == before
    shutil.rmtree(extract_tmp, ignore_errors=True)


def test_export_episode_refuses_a_show_name_that_escapes_out_root(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    monkeypatch.setattr(es, "show_for", lambda stem: "../escaped")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
    )

    assert entry is None
    assert not (tmp_path / "escaped").exists()
    assert not out_root.exists()


def test_export_episode_refuses_a_symlinked_published_target(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    outside = tmp_path / "outside.ass.xz"
    outside.write_bytes(b"outside-good-file")
    xz_path = season_dir / "One Pace - S31E01.ass.xz"
    xz_path.symlink_to(outside)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
    )

    assert entry is None
    assert outside.read_bytes() == b"outside-good-file"
    assert xz_path.is_symlink()
    assert not (season_dir / "One Pace - S31E01.srt").exists()


def test_export_episode_refuses_a_symlinked_season_directory(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    (out_root / "One Pace").mkdir(parents=True)
    outside = tmp_path / "outside-season"
    outside.mkdir()
    (out_root / "One Pace" / "Season 31").symlink_to(outside)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
    )

    assert entry is None
    assert list(outside.iterdir()) == []


def test_write_manifest_failure_keeps_the_previous_manifest(tmp_path, monkeypatch):
    import pytest

    import tools.export_subtitles as es

    manifest = tmp_path / "manifest.json"
    manifest.write_text('["previously-published"]\n', encoding="utf-8")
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
        es.write_manifest(str(manifest), [{"new": 1}])

    assert manifest.read_text(encoding="utf-8") == '["previously-published"]\n'
    assert [p.name for p in tmp_path.iterdir()] == ["manifest.json"]


# --- sidecar deliveries and review status (#258) ---------------------------------------


def _write_sidecar(ep, suffix=".ass", content=SIDECAR_ASS, *, mtime=None):
    """A delivered sidecar plus the mode=sidecar stamp that owns it (size+mtime recorded)."""
    path = ep + common.output_suffix() + suffix
    with open(path, "wb") as f:
        f.write(content)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".mkv", mode="sidecar", sidecar=os.path.basename(path))
    return path


def _mark_stamp_shared(ep, origin="shared"):
    """An origin-stamped subtitle: valid for the builder, but not this install's own work."""
    _edit_stamp(ep, origin=origin)


def test_completed_episodes_accepts_a_sidecar_stamp_independently_of_the_publisher_mode(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Sidecar delivered").encode())

    assert es.completed_episodes("One Pace", str(tmp_path)) == [ep]


def test_export_episode_publishes_a_sidecar_episode_from_its_delivered_sidecar(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar_text = dub(title="From sidecar")
    _write_sidecar(ep, ".ass", sidecar_text.encode("utf-8"))
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a delivered sidecar must be published, not the embedded track")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is not None
    out_ass = out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz"
    assert lzma.decompress(out_ass.read_bytes()) == sidecar_text.encode("utf-8")
    assert (out_root / "One Pace" / "Season 31" / "One Pace - S31E01.srt").exists()
    assert entry["files"]["ass"]["path"].endswith(".ass.xz")


def test_a_stale_embedded_track_is_never_published_over_a_newer_sidecar(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    newer = dub(title="NEWER SIDECAR")
    _write_sidecar(ep, ".ass", newer.encode("utf-8"))
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="STALE EMBEDDED TRACK")),
    )

    assert entry is not None
    out_ass = out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz"
    assert lzma.decompress(out_ass.read_bytes()).decode("utf-8") == newer


@pytest.mark.parametrize("damage", ["deleted", "rewritten"])
def test_a_sidecar_stamp_whose_sidecar_is_not_ours_never_falls_back_to_the_embedded_track(tmp_path, damage):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar = _write_sidecar(ep, ".ass", dub(title="Ours").encode())
    if damage == "deleted":
        os.remove(sidecar)
    else:
        with open(sidecar, "wb") as f:
            f.write(dub(title="Rewritten by someone else").encode())
        os.utime(sidecar, (os.path.getmtime(sidecar) + 10, os.path.getmtime(sidecar) + 10))
    out_root = tmp_path / "out"

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="STALE EMBEDDED TRACK")),
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_export_episode_publishes_a_delivered_srt_sidecar_without_inventing_an_ass(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "conf text that differs"}])
    srt_text = "1\n00:00:00,000 --> 00:00:02,000\nfrom the delivered sidecar\n"
    _write_sidecar(ep, ".srt", srt_text.encode("utf-8"))
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a delivered .srt sidecar must not call the embedded-track path")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is not None
    season_dir = out_root / "One Pace" / "Season 31"
    assert (season_dir / "One Pace - S31E01.srt").read_text(encoding="utf-8") == srt_text
    assert not (season_dir / "One Pace - S31E01.ass.xz").exists()
    assert entry["files"]["ass"] is None
    assert entry["files"]["srt"]["path"].endswith(".srt")


def test_export_episode_rechecks_the_video_match_after_the_completed_walk(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Old sidecar timed for old video").encode())
    assert es.completed_episodes("One Pace", str(tmp_path)) == [ep]
    with open(ep + ".mkv", "wb") as f:
        f.write(b"new release replaced between walk and export, different size")
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a stamp no longer matching the video must never publish")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


@pytest.mark.parametrize(
    "field, current",
    [("text_version", common.TEXT_VERSION), ("transcribe_version", common.TRANSCRIBE_VERSION)],
)
def test_export_episode_rechecks_either_version_tier(tmp_path, field, current):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Stale tier").encode())
    _edit_stamp(ep, **{field: current - 1})
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a stale-tier stamp must never publish")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_publishing_a_delivered_srt_removes_a_stale_published_ass_xz(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    srt_text = "1\n00:00:01,000 --> 00:00:03,000\nDialogue only\n"
    _write_sidecar(ep, ".srt", srt_text.encode("utf-8"))
    out_root = tmp_path / "out"
    season_dir = out_root / "One Pace" / "Season 31"
    season_dir.mkdir(parents=True)
    stale_xz = season_dir / "One Pace - S31E01.ass.xz"
    stale_xz.write_bytes(b"mux-era compressed ass")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=lambda video, index, out_path: True,
    )

    assert entry is not None
    assert entry["files"]["ass"] is None
    assert not stale_xz.exists()
    assert (season_dir / "One Pace - S31E01.srt").read_text(encoding="utf-8") == srt_text


def test_a_delivered_sidecar_with_an_unknown_extension_is_refused(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".vtt", b"WEBVTT\n\n00:00.000 --> 00:02.000\nNot ass or srt\n")
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a sidecar with an unknown extension must never be published")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_a_sidecar_correction_republishes_the_episode(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar = _write_sidecar(ep, ".ass", dub(title="Before correction").encode())
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a sidecar episode must come from its delivered sidecar")

    first, _ = es.plan_export(
        [ep],
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )
    key = es.entry_key(first[0]["show"], first[0]["season"], first[0]["episode_title"])
    published = {key: first[0]}

    corrected = dub(title="After correction, longer than before").encode()
    with open(sidecar, "wb") as f:
        f.write(corrected)
    mtime = os.path.getmtime(sidecar) + 30
    os.utime(sidecar, (mtime, mtime))
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar))

    entries, stats = es.plan_export(
        [ep],
        str(out_root),
        published,
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert stats["updated"] == 1 and stats["unchanged"] == 0
    assert entries[0]["sha256"] != first[0]["sha256"]
    out_ass = out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz"
    assert lzma.decompress(out_ass.read_bytes()) == corrected


def test_an_unchanged_episode_recomputes_review_status_without_re_extracting(tmp_path):
    import decisions
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _stamp(ep, ep + ".mkv")
    out_root = tmp_path / "out"
    first, _ = es.plan_export(
        [ep],
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(_delivered_sidecar(".ass", [(0.0, 2.0, "hi")]).decode()),
        store={},
    )
    assert first[0]["status"] == "unreviewed"
    key = es.entry_key(first[0]["show"], first[0]["season"], first[0]["episode_title"])
    published = {key: first[0]}

    store = decisions.record({}, "hi", "high", "reject")

    def explode(*a, **k):
        raise AssertionError("the subtitle is unchanged; it must not be re-extracted")

    entries, stats = es.plan_export([ep], str(out_root), published, store=store, stream_finder=explode)

    assert entries[0]["status"] == "partially_reviewed"
    assert stats["updated"] == 1 and stats["unchanged"] == 0


def test_episode_verdict_count_counts_show_wide_pairs_and_episode_removals(tmp_path):
    import decisions
    import tools.export_subtitles as es
    import unresolved

    first = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    second = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    other = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E03")
    for stem in (first, second):
        unresolved.record(stem, "repair", "rejected_guard", original_text="old line", proposed_text="new line")
    unresolved.record(first, "repair", "rejected_guard", original_text="second line", proposed_text="second fix")
    unresolved.record(other, "repair", "rejected_guard", original_text="other line", proposed_text="other fix")

    store = {}
    assert es.episode_verdict_count(first, store) == 0
    assert es.episode_verdict_count(other, store) == 0

    decisions.record(store, "old line", "new line", "reject")
    assert es.episode_verdict_count(first, store) == 1
    assert es.episode_verdict_count(second, store) == 1, "one show-wide verdict marks every episode holding the line"
    assert es.episode_verdict_count(other, store) == 0

    decisions.record(store, "second line", "second fix", "remove", episode=first)
    assert es.episode_verdict_count(first, store) == 2
    assert es.episode_verdict_count(second, store) == 1, "a removal is scoped to its own episode"

    decisions.record(store, "other line", "different proposal", "reject")
    assert es.episode_verdict_count(other, store) == 1, "judging the line counts even against a different proposal"


def test_an_episode_with_a_judged_card_counts_without_a_queue_entry_or_being_opened(tmp_path):
    import decisions
    import tools.export_subtitles as es
    import unresolved

    generated_after = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    never_opened = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    for stem in (generated_after, never_opened):
        _conf(stem, [{"start": 0.0, "end": 2.0, "text": "I  SAW spondum"}])
    unresolved.record(
        generated_after,
        "repair",
        "rejected_guard",
        original_text="unrelated pending line",
        proposed_text="unrelated fix",
    )
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text="I saw Spandam")

    assert es.episode_verdict_count(generated_after, store) == 1, "settled before queueing still counts"
    assert es.episode_verdict_count(never_opened, store) == 1, "one show-wide verdict marks an unopened episode"
    assert es.episode_verdict_count(_stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E03"), store) == 0

    entries, _ = es.plan_export(
        [generated_after, never_opened],
        str(tmp_path / "out"),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("I saw Spandam")),
        store=store,
    )
    assert [e["status"] for e in entries] == ["partially_reviewed", "partially_reviewed"]


def test_episode_verdict_count_folds_case_and_whitespace_on_queued_lines(tmp_path):
    import decisions
    import tools.export_subtitles as es
    import unresolved

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    unresolved.record(
        ep,
        "repair",
        "rejected_guard",
        original_text="I  SAW spondum",
        proposed_text="i saw SPANDAM",
    )
    store = decisions.record({}, "I saw spondum", "i saw Spandam", "reject")

    assert es.episode_verdict_count(ep, store) == 1


def test_a_removal_for_another_episode_does_not_mark_this_episode(tmp_path):
    import decisions
    import tools.export_subtitles as es
    import unresolved

    first = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    second = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    for stem in (first, second):
        unresolved.record(stem, "repair", "rejected_guard", original_text="same line", proposed_text="same fix")
    store = decisions.record({}, "same line", "same fix", "remove", episode=second)

    assert es.episode_verdict_count(second, store) == 1
    assert es.episode_verdict_count(first, store) == 0, "removals stay scoped to the episode they name"


def test_an_episode_with_every_queued_line_decided_is_still_partially_reviewed(tmp_path):
    import decisions
    import tools.export_subtitles as es
    import unresolved

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "line one"}])
    _stamp(ep, ep + ".mkv")
    unresolved.record(ep, "repair", "rejected_guard", original_text="line one", proposed_text="fix one")
    unresolved.record(ep, "repair", "rejected_guard", original_text="line two", proposed_text="fix two")
    store = decisions.record({}, "line one", "fix one", "reject")
    with decisions.locked("One Pace", str(tmp_path / "decisions")):
        decisions.record(store, "line two", "fix two", "accept")
    out_root = tmp_path / "out"

    entries, _ = es.plan_export(
        [ep],
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub("line one")),
        store=store,
    )

    assert entries[0]["status"] == "partially_reviewed"
    assert entries[0]["status"] != "reviewed"


def test_a_prior_reviewed_status_is_never_downgraded_on_recompute(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _stamp(ep, ep + ".mkv")
    out_root = tmp_path / "out"
    first, _ = es.plan_export(
        [ep],
        str(out_root),
        {},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="Test")),
        store={},
    )
    key = es.entry_key(first[0]["show"], first[0]["season"], first[0]["episode_title"])
    published = {key: dict(first[0], status="reviewed")}

    def explode(*a, **k):
        raise AssertionError("the subtitle is unchanged; it must not be re-extracted")

    entries, stats = es.plan_export([ep], str(out_root), published, store={}, stream_finder=explode)

    assert entries[0]["status"] == "reviewed"
    assert stats["updated"] == 0 and stats["unchanged"] == 1

    entries_missing_store, _ = es.plan_export([ep], str(out_root), published, store=None, stream_finder=explode)
    assert entries_missing_store[0]["status"] == "reviewed"


def test_main_warns_when_the_decision_store_is_unreadable(tmp_path, capsys):
    import tools.export_subtitles as es

    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text("{not json", encoding="utf-8")
    code = es.main(
        [
            "--show",
            "One Pace",
            "--media-root",
            str(tmp_path / "media"),
            "--out",
            str(tmp_path / "out"),
            "--manifest",
            str(tmp_path / "manifest.json"),
            "--decisions-dir",
            str(decisions_dir),
        ]
    )

    reader = capsys.readouterr()
    assert code == 0
    assert "decision store" in reader.err.lower()
    assert "unreadable" in reader.err.lower()


def test_completed_episodes_accepts_a_mux_stamp_when_the_publisher_env_defaults_to_sidecar(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    monkeypatch.setenv("OUTPUT_MODE", "mux")
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _stamp(ep, ep + ".mkv")
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")

    assert es.completed_episodes("One Pace", str(tmp_path)) == [ep]


@pytest.mark.parametrize("damage", ["missing", "unreadable"])
def test_export_episode_fails_closed_when_the_stamp_is_missing_or_unreadable(tmp_path, damage):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Sidecar delivered").encode())
    stamp_path = ep + common.STAMP_SUFFIX
    if damage == "missing":
        os.unlink(stamp_path)
    else:
        with open(stamp_path, "w", encoding="utf-8") as handle:
            handle.write("{not valid json")
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a missing or unreadable stamp must fail closed, never extract the embedded track")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_a_symlinked_delivered_sidecar_is_never_published(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    outside = tmp_path / "outside.ass"
    outside.write_bytes(dub(title="Outside symlink target").encode())
    sidecar_path = ep + common.output_suffix() + ".ass"
    os.symlink(outside, sidecar_path)
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar_path))
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("sidecar reading must never follow a symlink")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


@pytest.mark.parametrize("change", ["size", "mtime"])
def test_a_sidecar_replaced_between_the_ownership_stat_and_open_is_rejected(tmp_path, monkeypatch, change):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar_path = _write_sidecar(ep, ".ass", dub(title="Ours").encode())
    recorded = os.stat(sidecar_path)
    real_delivered = common.delivered_sidecar_paths

    def raced_delivered(stem, stamp):
        # Simulate a foreign writer replacing the owned sidecar after the ownership stat
        # returned it and before export_episode opens it.
        paths = real_delivered(stem, stamp)
        for path in paths:
            if os.path.samefile(path, sidecar_path):
                if change == "size":
                    with open(path, "wb") as handle:
                        handle.write(b"FOREIGN REPLACEMENT WITH A DIFFERENT SIZE")
                else:
                    with open(path, "wb") as handle:
                        handle.write(b"x" * recorded.st_size)
                    os.utime(path, ns=(recorded.st_atime_ns, recorded.st_mtime_ns + 5_000_000_000))
        return paths

    monkeypatch.setattr(es, "delivered_sidecar_paths", raced_delivered)
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a foreign sidecar must never be published, even if swapped after the ownership stat")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_completed_episodes_skips_a_stamp_whose_origin_is_shared(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Downloaded from public repo").encode())
    _mark_stamp_shared(ep)

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


@pytest.mark.parametrize("origin", ["Shared", "shared ", ["shared"], "local", "", 0, None])
def test_completed_episodes_skips_any_stamp_with_an_origin_key(tmp_path, origin):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Foreign origin").encode())
    _mark_stamp_shared(ep, origin)

    assert es.completed_episodes("One Pace", str(tmp_path)) == []


@pytest.mark.parametrize("origin", ["Shared", "shared ", ["shared"], "local", "", 0, None])
def test_export_episode_refuses_any_stamp_with_an_origin_key(tmp_path, origin):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Foreign origin").encode())
    _mark_stamp_shared(ep, origin)
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("any origin field marks a subtitle that is not this install's own work")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


@pytest.mark.parametrize("mode", ["mux", "sidecar"])
def test_export_episode_refuses_a_shared_origin_stamp(tmp_path, mode):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    if mode == "sidecar":
        _write_sidecar(ep, ".ass", dub(title="Downloaded from public repo").encode())
    _mark_stamp_shared(ep)
    out_root = tmp_path / "out"

    def explode(*a, **k):
        raise AssertionError("a shared-origin stamp must never be exported as this install's own work")

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is None
    assert not (out_root / "One Pace").exists()


def test_a_shared_stamp_never_matches_a_prior_manifest_as_unchanged(tmp_path):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    _write_sidecar(ep, ".ass", dub(title="Downloaded from public repo").encode())
    own_source = es.source_fingerprint(ep)
    assert own_source is not None
    _mark_stamp_shared(ep)
    out_root = tmp_path / "out"
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "status": "reviewed",
        "sha256": "prior-own-work",
        "source": own_source,
    }

    def explode(*a, **k):
        raise AssertionError("a shared-origin stamp must not be exported or matched as unchanged own work")

    entries, stats = es.plan_export(
        [ep],
        str(out_root),
        {es.entry_key("One Pace", "Season 31", "One Pace - S31E01"): prior},
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entries == []
    assert stats["skipped"] == 1
    assert stats["unchanged"] == 0


# --- round 6: older text versions with human review, and opt-in backfill (#276) ---


def _both_lines(first):
    """A delivered track holding both of _old_text_episode's default cards."""
    return _delivered_sidecar(".ass", [(0.0, 2.0, first), (3.0, 5.0, "Second line")])


def _old_text_episode(tmp_path, cards=None, sidecar=OLD_SIDECAR_ASS):
    """An episode stamped under an older TEXT_VERSION, delivered by sidecar, with the
    current transcription tier. Default cards are the lines a human verdict can name."""
    cards = cards or [
        {"start": 0.0, "end": 2.0, "text": "Hello world"},
        {"start": 3.0, "end": 5.0, "text": "Second line"},
    ]
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, cards)
    _write_sidecar(ep, ".ass", sidecar)
    _edit_stamp(ep, text_version=common.TEXT_VERSION - 1, version=common.TEXT_VERSION - 1)
    return ep


def _redeliver_old_sidecar(ep, content=OLD_SIDECAR_ASS):
    """Write the old-version sidecar and stamp AFTER the decision so the delivered file
    carries the review's change; keeps the older TEXT_VERSION the eligibility test needs.

    Advance the sidecar mtime one second past wall-clock now: a verdict is recorded at
    `time.time()` immediately before this helper in tests, and filesystem mtime granularity
    (coarse ticks on CI runners) must not make "recorded before delivery" race the clock."""
    _write_sidecar(ep, ".ass", content, mtime=time.time() + 1.0)
    _edit_stamp(ep, text_version=common.TEXT_VERSION - 1, version=common.TEXT_VERSION - 1)


def _delivered_sidecar(ext, events):
    """A delivered sidecar carrying `(start_s, end_s, text)` cards in ASS or SRT."""
    if ext == ".srt":
        blocks = []
        for i, (start, end, text) in enumerate(events, 1):
            blocks.append(f"{i}\n{common.ts_srt(start)} --> {common.ts_srt(end)}\n{text}\n")
        return "\n".join(blocks).encode()

    def ts(seconds):
        total_ms = round(seconds * 1000)
        h, rem = divmod(total_ms, 3600000)
        m, rem = divmod(rem, 60000)
        s, ms = divmod(rem, 1000)
        return f"{h}:{m:02d}:{s:02d}.{ms // 10:02d}"

    header = (
        "[Script Info]\nScriptType: v4.00+\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Dubtitles,Arial,20,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,10,10,10,1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    lines = "".join(f"Dialogue: 0,{ts(start)},{ts(end)},Dubtitles,,0,0,0,,{text}\n" for start, end, text in events)
    return (header + lines).encode()


def test_episode_text_changed_by_review_only_counts_verdicts_that_change_a_line(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)

    assert es.episode_text_changed_by_review(ep, {}) is False
    reject = decisions.record({}, "Hello world", "proposal", "reject")
    _redeliver_old_sidecar(ep)
    assert es.episode_text_changed_by_review(ep, reject) is False, "a rejection keeps the ASR text"

    correct = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")]))
    assert es.episode_text_changed_by_review(ep, correct) is True

    accept = decisions.record({}, "Hello world", "Hello repaired", "accept")
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Hello repaired"), (3.0, 5.0, "Second line")]))
    assert es.episode_text_changed_by_review(ep, accept) is True

    force = decisions.record({}, "Hello world", "old proposal", "force", text="Human wording")
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")]))
    assert es.episode_text_changed_by_review(ep, force) is True

    same_force = decisions.record({}, "Hello world", "old proposal", "force", text="hello world")
    _redeliver_old_sidecar(ep)
    assert es.episode_text_changed_by_review(ep, same_force) is False

    unknown = {
        "decisions": [{"orig": decisions.key("Hello world"), "proposed": "x", "verdict": "correct", "text": " Changed wording "}]
    }
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Changed wording"), (3.0, 5.0, "Second line")]))
    assert es.episode_text_changed_by_review(ep, unknown) is True
    assert (
        es.episode_text_changed_by_review(
            ep, {"decisions": [{"orig": "different line", "proposed": "x", "verdict": "force", "text": "New"}]}
        )
        is False
    )


def test_episode_text_changed_by_review_counts_a_removal_only_for_the_matching_episode_line(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Second line", "", "remove", episode=ep, line_start=3.0)
    _redeliver_old_sidecar(ep)
    assert es.episode_text_changed_by_review(ep, store) is True

    unmatched = decisions.record({}, "Second line", "", "remove", episode=ep, line_start=9.9)
    assert es.episode_text_changed_by_review(ep, unmatched) is False
    other_episode = decisions.record({}, "Second line", "", "remove", episode=ep.replace("S31E01", "S31E02"), line_start=3.0)
    assert es.episode_text_changed_by_review(ep, other_episode) is False


@pytest.mark.parametrize(
    "verdict,text,proposed",
    [
        ("correct", "Human wording", "old proposal"),
        ("force", "Human wording", "old proposal"),
        ("accept", "Hello repaired", "Hello repaired"),
    ],
)
def test_an_older_text_version_episode_is_published_when_a_human_review_changed_its_text(tmp_path, verdict, text, proposed):
    import lzma

    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", proposed, verdict, text=text)
    _redeliver_old_sidecar(ep, _both_lines(text))
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]
    out_root = tmp_path / "out"
    entry = es.export_episode(
        ep,
        str(out_root),
        store=store,
        probe=lambda video: 700.0,
        stream_finder=lambda video: (_ for _ in ()).throw(AssertionError("must use the delivered sidecar")),
        extractor=lambda *a, **k: (_ for _ in ()).throw(AssertionError("must use the delivered sidecar")),
    )
    assert entry is not None
    assert entry["status"] == "partially_reviewed"
    assert entry["sha256"]
    season_dir = out_root / "One Pace" / "Season 31"
    assert text in lzma.decompress((season_dir / "One Pace - S31E01.ass.xz").read_bytes()).decode()
    assert (season_dir / "One Pace - S31E01.srt").exists()


def test_an_older_text_version_episode_is_not_published_without_a_text_changing_review(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    assert es.completed_episodes("One Pace", str(tmp_path)) == []
    reject = decisions.record({}, "Hello world", "old proposal", "reject")
    assert es.completed_episodes("One Pace", str(tmp_path), store=reject) == []
    out_root = tmp_path / "out"
    assert es.export_episode(ep, str(out_root), store=reject) is None
    assert not (out_root / "One Pace").exists()


def test_a_verdict_for_another_episode_line_does_not_publish_an_older_text_version_episode(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "A line not in this episode", "proposal", "correct", text="Human wording")
    assert es.episode_text_changed_by_review(ep, store) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []


def test_an_older_transcribe_version_is_not_published_even_with_a_text_review(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    _redeliver_old_sidecar(ep, dub(title="Human wording").encode())
    _edit_stamp(
        ep,
        text_version=common.TEXT_VERSION - 1,
        version=common.TEXT_VERSION - 1,
        transcribe_version=common.TRANSCRIBE_VERSION - 1,
    )
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []
    assert es.export_episode(ep, str(tmp_path / "out"), store=store) is None


def test_plan_export_publishes_an_older_text_version_episode_reviewed_by_a_human(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    _redeliver_old_sidecar(ep, _both_lines("Human wording"))
    entries, stats = es.plan_export(
        [ep],
        str(tmp_path / "out"),
        {},
        store=store,
        probe=lambda video: 700.0,
        stream_finder=lambda video: (_ for _ in ()).throw(AssertionError("must use the delivered sidecar")),
        extractor=lambda *a, **k: (_ for _ in ()).throw(AssertionError("must use the delivered sidecar")),
    )
    assert stats["new"] == 1
    assert entries[0]["season"] == "Season 31" and entries[0]["status"] == "partially_reviewed"


def test_a_legacy_text_version_stamp_with_a_review_is_not_mistaken_for_stale_transcribe(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", "Hello repaired", "accept")
    _redeliver_old_sidecar(ep, dub(title="Hello repaired").encode())
    _edit_stamp(ep, text_version=common.TEXT_VERSION - 2, version=common.TEXT_VERSION - 2)
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]


def _mark_finished_sidecar(ep, sidecar_ext=".srt"):
    """A sidecar plus the stage record proving mux finished delivering it."""
    path = ep + common.output_suffix() + sidecar_ext
    if os.path.exists(path):
        os.utime(path, (1_700_000_000, 1_700_000_000))
    common.write_stage(ep, "repair", "ok")
    common.write_stage(ep, "signs", "no-reference")
    common.write_stage(ep, "mux", "ok", "sidecar")


def _no_stamp_episode(tmp_path, episode="One Pace - S31E01", sidecar_ext=".srt", sidecar_text=None, *, finished=True):
    ep = _stem(tmp_path, "One Pace", "Season 31", episode)
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "Hello world"}])
    os.remove(ep + common.STAMP_SUFFIX)
    if sidecar_ext:
        path = ep + common.output_suffix() + sidecar_ext
        if sidecar_text is None:
            sidecar_text = (
                "1\n00:00:00,000 --> 00:00:02,000\nDialogue from our sidecar\n"
                if sidecar_ext == ".srt"
                else dub(title="Our sidecar")
            )
        Path(path).write_text(sidecar_text, encoding="utf-8")
        if finished:
            _mark_finished_sidecar(ep, sidecar_ext)
    return ep


def _tree_snapshot(root):
    root = Path(root)
    if not root.exists():
        return None
    snap = {}
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts:
            continue
        rel = str(path.relative_to(root))
        snap[rel] = path.read_bytes() if path.is_file() else None
    return snap


def test_backfill_candidates_lists_an_own_sidecar_without_a_stamp_and_a_skipped_foreign_track(tmp_path):
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path)
    foreign = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    _conf(foreign, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(foreign + common.STAMP_SUFFIX)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")

    rows = es.backfill_candidates(
        "One Pace",
        str(tmp_path),
        store,
        stream_probe=lambda video: [{"index": 2, "tags": {"title": "English"}}] if video.startswith(foreign) else [],
    )
    by_ep = {row["episode"]: row for row in rows}
    assert set(by_ep) == {"One Pace - S31E01", "One Pace - S31E02"}
    assert by_ep["One Pace - S31E01"]["status"] == "partially_reviewed"
    assert "sidecar" in by_ep["One Pace - S31E01"]["why"]
    assert "Dubtiterr" not in by_ep["One Pace - S31E02"]["why"]
    assert by_ep["One Pace - S31E02"]["status"] == "skipped"
    assert "English" in by_ep["One Pace - S31E02"]["why"]
    assert "not" in by_ep["One Pace - S31E02"]["why"].lower() or "cannot" in by_ep["One Pace - S31E02"]["why"].lower()
    assert "DubTitlerr's own" in by_ep["One Pace - S31E02"]["why"]
    assert "Dubtiterr's own" not in by_ep["One Pace - S31E02"]["why"]


def test_backfill_candidates_keeps_downloaded_stamps_and_random_subtitles_skipped(tmp_path):
    import tools.export_subtitles as es

    shared = _no_stamp_episode(tmp_path, "One Pace - S31E01")
    _write_sidecar(shared, ".ass", dub(title="Downloaded").encode())
    _mark_stamp_shared(shared, "shared")
    random = _no_stamp_episode(tmp_path, "One Pace - S31E02", sidecar_ext=None)
    Path(random + ".srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nBazarr\n", encoding="utf-8")

    assert es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: []) == []


def test_backfill_candidates_finds_our_own_embedded_track_and_skips_a_track_that_cannot_be_shown_own(tmp_path):
    import tools.export_subtitles as es

    own = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(own, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(own + common.STAMP_SUFFIX)
    foreign = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    _conf(foreign, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(foreign + common.STAMP_SUFFIX)

    def probe(video):
        if video == own + ".mkv":
            return [{"index": 2, "tags": {"title": "Dubtitles"}}]
        if video == foreign + ".mkv":
            return [{"index": 3, "tags": {"title": "English"}}]
        return []

    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=probe)
    by_ep = {row["episode"]: row for row in rows}
    assert by_ep["One Pace - S31E01"]["status"] == "unreviewed"
    assert "Dubtitles" in by_ep["One Pace - S31E01"]["why"]
    assert by_ep["One Pace - S31E02"]["status"] == "skipped"


def test_backfill_list_main_prints_the_list_and_writes_nothing(tmp_path, capsys):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    out_root = tmp_path / "out"
    manifest = tmp_path / "manifest.json"
    before = _tree_snapshot(tmp_path)
    code = es.main(
        [
            "--show",
            "One Pace",
            "--media-root",
            str(tmp_path),
            "--out",
            str(out_root),
            "--manifest",
            str(manifest),
            "--decisions-dir",
            str(tmp_path / "decisions"),
            "--backfill-list",
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "show" in captured.out and "episode" in captured.out and "why" in captured.out and "status" in captured.out
    assert "One Pace" in captured.out and "One Pace - S31E01" in captured.out and "unreviewed" in captured.out
    assert _tree_snapshot(tmp_path) == before
    assert not out_root.exists() and not manifest.exists()
    assert ep


def test_plan_backfill_publishes_only_own_subtitles_and_never_reviewed(tmp_path):
    import lzma

    import tools.export_subtitles as es

    sidecar = _no_stamp_episode(tmp_path, "One Pace - S31E01", ".srt")
    own_sidecar = _no_stamp_episode(tmp_path, "One Pace - S31E02", ".ass", dub(title="Our ASS"))
    reviewed = _no_stamp_episode(tmp_path, "One Pace - S31E03", ".srt")
    # A foreign embedded track is listed as skipped, never exported.
    foreign = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E04")
    _conf(foreign, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(foreign + common.STAMP_SUFFIX)

    def probe(video):
        if video == foreign + ".mkv":
            return [{"index": 2, "tags": {"title": "English"}}]
        return []

    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    rows = es.backfill_candidates("One Pace", str(tmp_path), store, stream_probe=probe)
    out_root = tmp_path / "out"
    kept = out_root / "One Pace" / "Season 31" / "One Pace - S31E01.srt"
    kept.parent.mkdir(parents=True)
    kept.write_text("reviewed text")
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "status": "reviewed",
        "sha256": "old",
        "source": None,
        "files": {"ass": None, "srt": {"path": "subtitles/One Pace/Season 31/One Pace - S31E01.srt", "sha256": "old"}},
    }
    entries, stats = es.plan_backfill(
        rows,
        str(out_root),
        {es.entry_key("One Pace", "Season 31", "One Pace - S31E01"): prior},
        store=store,
        probe=lambda video: 700.0,
    )
    by_ep = {e["episode_title"]: e for e in entries}
    assert set(by_ep) == {"One Pace - S31E01", "One Pace - S31E02", "One Pace - S31E03"}
    assert by_ep["One Pace - S31E01"] == prior, "a reviewed entry is never replaced or downgraded"
    assert kept.read_text() == "reviewed text"
    assert all(e["status"] != "reviewed" for title, e in by_ep.items() if title != "One Pace - S31E01")
    assert stats["new"] == 2 and stats["updated"] == 0 and stats["skipped"] == 2 and stats["retained"] == 1
    assert not (out_root / "One Pace" / "Season 31" / "One Pace - S31E04.srt").exists()
    assert not (out_root / "One Pace" / "Season 31" / "One Pace - S31E04.ass.xz").exists()
    assert (out_root / "One Pace" / "Season 31" / "One Pace - S31E02.ass.xz").exists()
    assert lzma.decompress((out_root / "One Pace" / "Season 31" / "One Pace - S31E02.ass.xz").read_bytes()).decode() == dub(
        title="Our ASS"
    )
    assert sidecar and own_sidecar and reviewed


def _write_stats_ass(out_path):
    Path(out_path).write_bytes(dub(title="Own track").encode())
    return True


def test_plan_backfill_exports_an_own_embedded_track_without_a_stamp_and_respects_status(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(ep + common.STAMP_SUFFIX)
    rows = es.backfill_candidates(
        "One Pace", str(tmp_path), {}, stream_probe=lambda video: [{"index": 3, "tags": {"title": "Dubtitles"}}]
    )
    out_root = tmp_path / "out"

    entries, stats = es.plan_backfill(
        rows,
        str(out_root),
        {},
        store={},
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=lambda video, index, out_path: _write_stats_ass(out_path),
    )
    assert stats["new"] == 1
    assert entries[0]["status"] == "unreviewed"
    assert lzma.decompress((out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz").read_bytes()).decode() == dub(
        title="Own track"
    )


def test_main_backfill_list_does_not_probe_or_touch_shared_downloads(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    shared = _no_stamp_episode(tmp_path, "One Pace - S31E01")
    _write_sidecar(shared, ".ass", dub(title="Downloaded").encode())
    _mark_stamp_shared(shared, "shared")
    called = []
    monkeypatch.setattr(es, "backfill_candidates", lambda *a, **k: called.append((a, k)) or [])
    code = es.main(
        [
            "--show",
            "One Pace",
            "--media-root",
            str(tmp_path),
            "--out",
            str(tmp_path / "out"),
            "--manifest",
            str(tmp_path / "manifest.json"),
            "--decisions-dir",
            str(tmp_path / "decisions"),
            "--backfill-list",
        ]
    )
    assert code == 0 and called
    assert "no candidates" in capsys.readouterr().out.lower()


def test_publish_backfill_dry_run_lists_without_changing_the_checkout_or_git(tmp_path):
    script_repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    ep = media / "One Pace" / "Season 31" / "One Pace - S31E01"
    Path(ep).parent.mkdir(parents=True)
    Path(str(ep) + ".mkv").write_bytes(b"x")
    Path(str(ep) + ".dubtitles.conf.json").write_text(json.dumps([{"start": 0.0, "end": 2.0, "text": "Hello"}]), encoding="utf-8")
    Path(str(ep) + common.output_suffix() + ".srt").write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nOur sidecar\n", encoding="utf-8"
    )
    _mark_finished_sidecar(str(ep))
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    before_repo = _tree_snapshot(subs)
    before_media = _tree_snapshot(media)
    before_head = subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    proc = _run_publish(
        subs,
        tmp_path,
        extra_args=("--backfill",),
        APP_DIR=script_repo,
        DECISIONS_DIR=str(decisions_dir),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "One Pace - S31E01" in proc.stdout
    assert "show" in proc.stdout and "status" in proc.stdout
    assert "unreviewed" in proc.stdout
    assert _tree_snapshot(subs) == before_repo
    assert _tree_snapshot(media) == before_media
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
        == before_head
    )
    assert subprocess.run(["git", "-C", str(subs), "status", "--porcelain"], capture_output=True, text=True).stdout == ""
    assert bare.exists()


def test_publish_backfill_apply_publishes_own_candidates_never_reviewed_and_scheduled_does_not(tmp_path):
    script_repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    ep = media / "One Pace" / "Season 31" / "One Pace - S31E01"
    Path(ep).parent.mkdir(parents=True)
    Path(str(ep) + ".mkv").write_bytes(b"x")
    Path(str(ep) + ".dubtitles.conf.json").write_text(json.dumps([{"start": 0.0, "end": 2.0, "text": "Hello"}]), encoding="utf-8")
    Path(str(ep) + common.output_suffix() + ".srt").write_text(
        "1\n00:00:00,000 --> 00:00:02,000\nOur sidecar\n", encoding="utf-8"
    )
    _mark_finished_sidecar(str(ep))
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()

    scheduled = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=script_repo, DECISIONS_DIR=str(decisions_dir))
    assert scheduled.returncode == 0, scheduled.stdout + scheduled.stderr
    assert "pushed" not in scheduled.stdout
    assert "One Pace - S31E01" not in scheduled.stdout and "show | episode" not in scheduled.stdout
    after_scheduled = subprocess.run(["git", "-C", str(bare), "log", "--oneline"], capture_output=True, text=True).stdout
    assert after_scheduled.count("\n") == 1, "the scheduled publisher must not run the backfill"

    real = _run_publish(
        subs,
        tmp_path,
        extra_args=("--backfill",),
        PUBLISH_APPLY="1",
        SHOWS="One Pace",
        APP_DIR=script_repo,
        DECISIONS_DIR=str(decisions_dir),
    )
    assert real.returncode == 0, real.stdout + real.stderr
    assert "pushed" in real.stdout
    manifest = subprocess.run(
        ["git", "-C", str(bare), "show", "HEAD:manifest/One Pace.json"], capture_output=True, text=True
    ).stdout
    entries = json.loads(manifest)
    assert len(entries) == 1
    assert entries[0]["episode_title"] == "One Pace - S31E01"
    assert entries[0]["status"] in ("partially_reviewed", "unreviewed")
    assert entries[0]["status"] != "reviewed"
    files = subprocess.run(
        ["git", "-C", str(bare), "log", "-1", "--name-only", "--format="], capture_output=True, text=True
    ).stdout
    assert "subtitles/One Pace/Season 31/One Pace - S31E01.srt" in files
    assert "manifest/One Pace.json" in files
    assert bare.exists()


# --- round 2: applied-review proof and finished-delivery proof for backfill ---


def test_an_older_text_version_is_not_published_when_the_verdict_postdates_the_delivered_file(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    stamp = es.read_stamp(ep + common.STAMP_SUFFIX)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    store["decisions"][0]["at"] = float(stamp["sidecar_mtime"]) + 100.0
    assert es.episode_text_changed_by_review(ep, store, stamp=stamp) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []
    out_root = tmp_path / "out"
    assert es.export_episode(ep, str(out_root), store=store) is None
    assert not (out_root / "One Pace").exists()


def test_an_older_text_version_is_published_when_the_delivered_sidecar_carries_the_human_wording(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _old_text_episode(
        tmp_path,
        sidecar=_delivered_sidecar(".ass", [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")]),
    )
    stamp = es.read_stamp(ep + common.STAMP_SUFFIX)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    store["decisions"][0]["at"] = float(stamp["sidecar_mtime"]) + 100.0
    assert es.episode_text_changed_by_review(ep, store, stamp=stamp) is True
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]
    out_root = tmp_path / "out"
    entry = es.export_episode(ep, str(out_root), store=store, probe=lambda video: 700.0)
    assert entry is not None and entry["status"] == "partially_reviewed"
    published = lzma.decompress((out_root / "One Pace" / "Season 31" / "One Pace - S31E01.ass.xz").read_bytes()).decode()
    assert "Human wording" in published


@pytest.mark.parametrize("ext", [".ass", ".srt"])
@pytest.mark.parametrize("dated", [True, False])
def test_wording_on_another_line_does_not_certify_review_for_an_older_text_version(tmp_path, ext, dated):
    import tools.export_subtitles as es

    ep = _old_text_episode(
        tmp_path,
        sidecar=_delivered_sidecar(ext, [(0.0, 2.0, "Hello world"), (3.0, 5.0, "Human wording")]),
    )
    stamp = es.read_stamp(ep + common.STAMP_SUFFIX)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    if dated:
        store["decisions"][0]["at"] = float(stamp["sidecar_mtime"]) + 100.0
    else:
        store["decisions"][0].pop("at", None)
    assert es.episode_text_changed_by_review(ep, store, stamp=stamp) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []
    out_root = tmp_path / "out"
    assert es.export_episode(ep, str(out_root), store=store) is None
    assert not (out_root / "One Pace").exists()


@pytest.mark.parametrize("ext", [".ass", ".srt"])
def test_postdated_verdict_wording_on_the_matching_line_certifies_an_older_text_version(tmp_path, ext):
    import tools.export_subtitles as es

    ep = _old_text_episode(
        tmp_path,
        sidecar=_delivered_sidecar(ext, [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")]),
    )
    stamp = es.read_stamp(ep + common.STAMP_SUFFIX)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    store["decisions"][0]["at"] = float(stamp["sidecar_mtime"]) + 100.0
    assert es.episode_text_changed_by_review(ep, store, stamp=stamp) is True
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]


def test_a_removal_verdict_after_delivery_does_not_publish_an_older_text_version(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    stamp = es.read_stamp(ep + common.STAMP_SUFFIX)
    store = decisions.record({}, "Second line", "", "remove", episode=ep, line_start=3.0)
    store["removals"][0]["at"] = float(stamp["sidecar_mtime"]) + 100.0
    assert es.episode_text_changed_by_review(ep, store, stamp=stamp) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []


def test_a_scoped_verdict_for_another_episode_does_not_mark_this_episode(tmp_path):
    import decisions
    import tools.export_subtitles as es

    first = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    second = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    for stem in (first, second):
        _conf(stem, [{"start": 0.0, "end": 2.0, "text": "same line"}])
    store = decisions.record({}, "same line", "same fix", "correct", text="Human wording", episode=second)
    assert es.episode_verdict_count(second, store) == 1
    assert es.episode_verdict_count(first, store) == 0


def test_a_scoped_verdict_on_another_episode_does_not_publish_an_older_text_version(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    other = ep.replace("S31E01", "S31E02")
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording", episode=other)
    _redeliver_old_sidecar(ep)
    assert es.episode_text_changed_by_review(ep, store) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []


def test_a_scoped_verdict_for_this_episode_still_publishes_an_older_text_version(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording", episode=ep)
    _redeliver_old_sidecar(ep)
    assert es.episode_text_changed_by_review(ep, store) is True
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]


def test_an_older_text_version_episode_with_a_fail_marker_is_never_published(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    _redeliver_old_sidecar(ep, dub(title="Human wording").encode())
    Path(ep + ".dubtitles.fail").write_text("crashed\n", encoding="utf-8")
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []
    assert es.export_episode(ep, str(tmp_path / "out"), store=store) is None


def test_backfill_sidecar_requires_finished_delivery_proof_and_lists_unfinished(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path, finished=False)
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    assert rows[0]["stem"] == ep
    why = rows[0]["why"].lower()
    assert "finished" in why or "stage" in why or "delivery" in why or "proof" in why
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 1
    assert not (tmp_path / "out").exists()


def test_backfill_sidecar_with_a_finished_mux_stage_is_published(tmp_path):
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path)
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "unreviewed"
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={}, probe=lambda video: 700.0)
    assert entries and entries[0]["status"] == "unreviewed" and stats["new"] == 1


def test_backfill_skips_a_sidecar_with_a_pending_delivery_marker_for_the_current_video(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    assert common.write_pending(ep, ep + ".mkv")
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    assert "pending" in rows[0]["why"].lower()
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 1
    assert not (tmp_path / "out").exists()


def test_backfill_sidecar_rewritten_after_delivery_for_rebuild_is_skipped_and_listed(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    sidecar = ep + common.output_suffix() + ".srt"
    Path(sidecar).write_text("1\n00:00:00,000 --> 00:00:02,000\nRaw ASR rewrite waiting for repair\n", encoding="utf-8")
    os.utime(sidecar, (2_000_000_000, 2_000_000_000))
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    why = rows[0]["why"].lower()
    assert "newer" in why or "rewritten" in why or "rebuild" in why or "unfinished" in why
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 1


def test_backfill_skips_a_newer_rebuild_sidecar_even_when_an_older_ass_sidecar_exists(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path, sidecar_ext=".ass")
    srt = ep + common.output_suffix() + ".srt"
    Path(srt).write_text("1\n00:00:00,000 --> 00:00:02,000\nRaw ASR rewrite waiting for repair\n", encoding="utf-8")
    os.utime(srt, (2_000_000_000, 2_000_000_000))
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    why = rows[0]["why"].lower()
    assert "newer" in why or "rebuild" in why


@pytest.mark.parametrize(
    "stage,outcome",
    [("repair", "backend-unreachable"), ("signs", "build-error"), ("mux", "refused")],
)
def test_backfill_sidecar_with_a_failed_or_refused_stage_is_skipped_and_listed(tmp_path, stage, outcome):
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path)
    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    common.write_stage(ep, stage, outcome, "debug detail")
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    assert stage in rows[0]["why"] and outcome in rows[0]["why"]
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 1
    assert not (tmp_path / "out").exists()


def test_backfill_never_publishes_a_fail_marker_episode_with_own_sidecar_or_track(tmp_path):
    import tools.export_subtitles as es

    side = _no_stamp_episode(tmp_path, "One Pace - S31E01")
    Path(side + ".dubtitles.fail").write_text("crashed\n", encoding="utf-8")
    track = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    _conf(track, [{"start": 0.0, "end": 2.0, "text": "Hi"}])
    os.remove(track + common.STAMP_SUFFIX)
    Path(track + ".dubtitles.fail").write_text("crashed\n", encoding="utf-8")
    rows = es.backfill_candidates(
        "One Pace",
        str(tmp_path),
        {},
        stream_probe=lambda video: [{"index": 2, "tags": {"title": "Dubtitles"}}] if video.startswith(track) else [],
    )
    assert {r["episode"] for r in rows} == {"One Pace - S31E01", "One Pace - S31E02"}
    for row in rows:
        assert row["status"] == "skipped"
        assert ".dubtitles.fail" in row["why"] or "fail" in row["why"].lower()
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 2
    assert not (tmp_path / "out").exists()


def test_backfill_skips_and_lists_an_unresolved_queue_sidecar(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    assert unresolved.record(ep, "repair", "rejected_guard", original_text="Hello world", proposed_text="Hello repaired")
    rows = es.backfill_candidates("One Pace", str(tmp_path), {}, stream_probe=lambda video: [])
    assert len(rows) == 1 and rows[0]["status"] == "skipped"
    why = rows[0]["why"].lower()
    assert "unresolved" in why or "queue" in why
    entries, stats = es.plan_backfill(rows, str(tmp_path / "out"), {}, store={})
    assert entries == [] and stats["skipped"] == 1


def test_completed_episodes_and_export_episode_handle_an_upper_case_extension(tmp_path):
    import lzma

    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01", ext="MKV")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar = ep + common.output_suffix() + ".ass"
    sidecar_text = dub(title="Upper case video").encode()
    with open(sidecar, "wb") as handle:
        handle.write(sidecar_text)
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".MKV", mode="sidecar", sidecar=os.path.basename(sidecar))
    out_root = tmp_path / "out"

    def explode(*args, **kwargs):
        raise AssertionError("a delivered sidecar must be published without extracting the video")

    assert es.find_video(ep) == ep + ".MKV"
    assert es.completed_episodes("One Pace", str(tmp_path)) == [ep]
    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=explode,
        extractor=explode,
    )

    assert entry is not None
    season_dir = out_root / "One Pace" / "Season 31"
    assert lzma.decompress((season_dir / "One Pace - S31E01.ass.xz").read_bytes()) == sidecar_text
    assert (season_dir / "One Pace - S31E01.srt").exists()


@pytest.mark.parametrize("ext", [".MKV", ".Mp4"])
def test_backfill_candidates_lists_an_unstamped_episode_with_an_upper_case_video_extension(tmp_path, ext):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    os.rename(ep + ".mkv", ep + ext)

    rows = es.backfill_candidates("One Pace", str(tmp_path), {})

    assert len(rows) == 1, rows
    assert rows[0]["status"] == "unreviewed"
    assert "finished own sidecar" in rows[0]["why"], rows


# --- publisher data safety: failed episodes, manifest consistency, decision store ---------


def _completed_sidecar_ep(root, episode_name, content=SIDECAR_ASS):
    ep = _stem(root, "One Pace", "Season 31", episode_name)
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    sidecar = ep + common.output_suffix() + ".ass"
    with open(sidecar, "wb") as handle:
        handle.write(content)
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar))
    return ep, sidecar


def _publish_args(media_root, out_root, manifest, decisions_dir):
    return [
        "--show",
        "One Pace",
        "--media-root",
        str(media_root),
        "--out",
        str(out_root),
        "--manifest",
        str(manifest),
        "--decisions-dir",
        str(decisions_dir),
    ]


def _published_bytes(out_root):
    return {str(path.relative_to(out_root)): path.read_bytes() for path in sorted(out_root.rglob("*")) if path.is_file()}


def test_main_a_missing_decision_store_keeps_published_status_and_warns(tmp_path, capsys):
    import tools.export_subtitles as es

    media_root = tmp_path / "media"
    ep, _sidecar = _completed_sidecar_ep(media_root, "One Pace - S31E01")
    manifest = tmp_path / "manifest.json"
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "duration_seconds": 700.0,
        "status": "partially_reviewed",
        "sha256": "old",
        "source": es.source_fingerprint(ep),
        "files": {"ass": None, "srt": None},
    }
    manifest.write_text(json.dumps([prior]), encoding="utf-8")

    code = es.main(_publish_args(media_root, tmp_path / "out", manifest, decisions_dir))

    reader = capsys.readouterr()
    assert code == 0
    assert "decision store" in reader.err.lower()
    assert "missing" in reader.err.lower()
    after = json.loads(manifest.read_text(encoding="utf-8"))
    assert after[0]["status"] == "partially_reviewed"


def test_main_a_corrupt_decision_store_keeps_published_status_and_warns(tmp_path, capsys):
    import tools.export_subtitles as es

    media_root = tmp_path / "media"
    ep, _sidecar = _completed_sidecar_ep(media_root, "One Pace - S31E01")
    manifest = tmp_path / "manifest.json"
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text("{not json", encoding="utf-8")
    prior = {
        "show": "One Pace",
        "season": "Season 31",
        "episode_title": "One Pace - S31E01",
        "duration_seconds": 700.0,
        "status": "partially_reviewed",
        "sha256": "old",
        "source": es.source_fingerprint(ep),
        "files": {"ass": None, "srt": None},
    }
    manifest.write_text(json.dumps([prior]), encoding="utf-8")

    code = es.main(_publish_args(media_root, tmp_path / "out", manifest, decisions_dir))

    reader = capsys.readouterr()
    assert code == 0
    assert "decision store" in reader.err.lower()
    assert "unreadable" in reader.err.lower()
    after = json.loads(manifest.read_text(encoding="utf-8"))
    assert after[0]["status"] == "partially_reviewed"


def test_load_decision_store_treats_an_unreadable_file_as_not_loaded(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    path = decisions_dir / "One Pace.json"
    path.write_text("{}", encoding="utf-8")
    real_open = open

    def deny(file, mode="r", *args, **kwargs):
        if os.path.abspath(str(file)) == os.path.abspath(str(path)):
            raise PermissionError("permission denied")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny)

    assert es._load_decision_store("One Pace", str(decisions_dir)) is None
    assert "unreadable" in capsys.readouterr().err.lower()


def test_publish_log_surfaces_warnings_on_a_successful_show(tmp_path):
    _bare, subs = _seeded_checkout(tmp_path)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import sys\n"
        "print('warning: decision store /config/One Pace.json is missing', file=sys.stderr)\n"
        "print('exported 0 of 0 completed episodes (0 unreviewed)')\n"
        "print('  republish needed: 0 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    proc = _run_publish(subs, tmp_path, APP_DIR=str(app), SHOWS="One Pace")

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "warning: decision store" in out


def test_main_a_failing_episode_is_skipped_and_published_files_stay_consistent(tmp_path, capsys, monkeypatch):
    import hashlib

    import tools.export_subtitles as es

    media_root = tmp_path / "media"
    ep1, sidecar1 = _completed_sidecar_ep(media_root, "One Pace - S31E01", dub(title="v1").encode())
    ep2, sidecar2 = _completed_sidecar_ep(media_root, "One Pace - S31E02", dub(title="other").encode())
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text("{}", encoding="utf-8")
    out_root = tmp_path / "out"
    manifest = tmp_path / "manifest.json"
    args = _publish_args(media_root, out_root, manifest, decisions_dir)
    assert es.main(args) == 0
    first_manifest = json.loads(manifest.read_text(encoding="utf-8"))
    ep1_prior = next(e for e in first_manifest if e["episode_title"] == "One Pace - S31E01")
    ep2_prior = next(e for e in first_manifest if e["episode_title"] == "One Pace - S31E02")

    with open(sidecar1, "wb") as handle:
        handle.write(dub(title="v2 changed").encode())
    common.write_stamp(ep1 + common.STAMP_SUFFIX, ep1 + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar1))
    with open(sidecar2, "wb") as handle:
        handle.write(dub(title="other changed").encode())
    common.write_stamp(ep2 + common.STAMP_SUFFIX, ep2 + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar2))
    real_next_record = es._next_record

    def fail_ep2(stem, *args, **kwargs):
        if stem == ep2:
            raise UnicodeDecodeError("utf-8", b"\xc3", 0, 1, "unexpected end of data")
        return real_next_record(stem, *args, **kwargs)

    # #354 made a torn multi-byte queue line tolerated, so simulate a per-episode read failure.
    monkeypatch.setattr(es, "_next_record", fail_ep2)
    capsys.readouterr()

    code = es.main(args)

    reader = capsys.readouterr()
    assert code == 0, reader.err
    assert "S31E02" in reader.err
    after = json.loads(manifest.read_text(encoding="utf-8"))
    ep1_after = next(e for e in after if e["episode_title"] == "One Pace - S31E01")
    ep2_after = next(e for e in after if e["episode_title"] == "One Pace - S31E02")
    assert ep2_after == ep2_prior
    assert ep1_after["sha256"] != ep1_prior["sha256"]
    ass_path = out_root / ep1_after["files"]["ass"]["path"].removeprefix("subtitles/")
    assert hashlib.sha256(ass_path.read_bytes()).hexdigest() == ep1_after["files"]["ass"]["sha256"]
    srt_path = out_root / ep1_after["files"]["srt"]["path"].removeprefix("subtitles/")
    assert hashlib.sha256(srt_path.read_bytes()).hexdigest() == ep1_after["files"]["srt"]["sha256"]
    ep2_ass = out_root / ep2_prior["files"]["ass"]["path"].removeprefix("subtitles/")
    assert hashlib.sha256(ep2_ass.read_bytes()).hexdigest() == ep2_prior["files"]["ass"]["sha256"]


def test_main_a_manifest_write_failure_restores_published_files_and_manifest(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    media_root = tmp_path / "media"
    ep, sidecar = _completed_sidecar_ep(media_root, "One Pace - S31E01", dub(title="v1").encode())
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text("{}", encoding="utf-8")
    out_root = tmp_path / "out"
    manifest = tmp_path / "manifest.json"
    args = _publish_args(media_root, out_root, manifest, decisions_dir)
    assert es.main(args) == 0
    manifest_before = manifest.read_bytes()
    files_before = _published_bytes(out_root)

    with open(sidecar, "wb") as handle:
        handle.write(dub(title="v2 changed").encode())
    common.write_stamp(ep + common.STAMP_SUFFIX, ep + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar))

    def fail_write(path, entries):
        raise OSError("disk full")

    monkeypatch.setattr(es, "write_manifest", fail_write)
    capsys.readouterr()

    code = es.main(args)

    reader = capsys.readouterr()
    assert code == 1, reader.err
    assert "disk full" in reader.err
    assert manifest.read_bytes() == manifest_before
    assert _published_bytes(out_root) == files_before


def test_export_episode_restores_the_first_file_when_the_second_replace_fails(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    season_dir, xz_path, srt_path, good_xz, good_srt = _existing_published_outputs(out_root)
    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("second replace failed")
        return real_replace(src, dst)

    monkeypatch.setattr(es.os, "replace", flaky_replace)

    entry = es.export_episode(
        ep,
        str(out_root),
        probe=lambda video: 700.0,
        stream_finder=lambda video: 3,
        extractor=_ass_writer(dub(title="New")),
    )

    assert entry is None
    assert xz_path.read_bytes() == good_xz
    assert srt_path.read_bytes() == good_srt
    assert set(p.name for p in season_dir.iterdir()) == {xz_path.name, srt_path.name}


def test_publish_does_not_stage_a_failed_show(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "if show == 'Bad Show':\n"
        "    with open(os.path.join(season, 'Bad Show - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "        fh.write('bad')\n"
        "    with open(manifest, 'w', encoding='utf-8') as fh:\n"
        '        fh.write(\'[{"show": "Bad Show"}]\')\n'
        "    print('export: torn queue file for Bad Show', file=sys.stderr)\n"
        "    raise SystemExit(9)\n"
        "with open(os.path.join(season, 'Good Show - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('good')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    proc = _run_publish(
        subs,
        tmp_path,
        PUBLISH_APPLY="1",
        APP_DIR=str(app),
        SHOWS="Bad Show\nGood Show",
    )

    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    committed = subprocess.run(
        ["git", "-C", str(bare), "log", "-1", "--name-only", "--format="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/Good Show/Season 1/Good Show - S01E01.srt" in committed, out
    assert not any("Bad Show" in name for name in committed), committed
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


# --- fix round: git rollback for failed shows, leftover cleanup, nits --------------------


def _commit_all(repo, message="seed"):
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", message],
        check=True,
    )


def _head_names(repo):
    return subprocess.run(
        ["git", "-C", str(repo), "log", "-1", "--name-only", "--format="],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()


def test_publish_restores_a_failed_show_before_rendering_readme(tmp_path):
    _bare, subs = _seeded_checkout(tmp_path)
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Bad Show.json").write_text(
        json.dumps([{"show": "Bad Show", "season": "Season 1", "episode_title": "Bad Show - S01E01"}]),
        encoding="utf-8",
    )
    _commit_all(subs, "seed Bad Show")
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)

    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import json, os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, show + ' - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write(show + ' subtitle')\n"
        "entries = [{'show': show, 'season': 'Season 1', 'episode_title': f'{show} - S01E0{i}'} for i in (1, 2)]\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    json.dump(entries, fh)\n"
        "if show == 'Bad Show':\n"
        "    print('export: skipping Bad Show: torn queue', file=sys.stderr)\n"
        "    raise SystemExit(9)\n"
        "print('exported 2 of 2 completed episodes (2 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text(
        "import json, os, sys\n"
        "manifest_dir = sys.argv[sys.argv.index('--manifest-dir') + 1]\n"
        "readme = sys.argv[sys.argv.index('--readme') + 1]\n"
        "lines = []\n"
        "for name in sorted(os.listdir(manifest_dir)):\n"
        "    if not name.endswith('.json'):\n"
        "        continue\n"
        "    with open(os.path.join(manifest_dir, name), encoding='utf-8') as fh:\n"
        "        count = len(json.load(fh))\n"
        "    lines.append(f'{name}: {count}')\n"
        "with open(readme, 'a', encoding='utf-8') as fh:\n"
        "    fh.write('\\n'.join(lines) + '\\n')\n",
        encoding="utf-8",
    )

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="Bad Show\nGood Show")

    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    remote_readme = subprocess.run(
        ["git", "-C", str(tmp_path / "remote.git"), "show", "HEAD:README.md"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "Bad Show.json: 1" in remote_readme, remote_readme
    assert "Bad Show.json: 2" not in remote_readme, remote_readme
    assert "Good Show.json: 2" in remote_readme, remote_readme
    remote_names = _head_names(tmp_path / "remote.git")
    assert not any("Bad Show" in name for name in remote_names), remote_names
    assert any("Good Show" in name for name in remote_names), remote_names
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


def test_publish_leaves_leftover_dirty_show_paths_untouched_and_unpublished(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    season = subs / "subtitles" / "Bad Show" / "Season 1"
    season.mkdir(parents=True)
    (season / "Bad Show - S01E01.srt").write_text("head version\n", encoding="utf-8")
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Bad Show.json").write_text(
        json.dumps([{"show": "Bad Show", "season": "Season 1", "episode_title": "Bad Show - S01E01"}]),
        encoding="utf-8",
    )
    _commit_all(subs, "seed Bad Show")
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)

    # Leftovers from an earlier failed run or local WIP must stay in the user's checkout,
    # and must never be published by a later run.
    (season / "Bad Show - S01E01.srt").write_text("partial failed content\n", encoding="utf-8")
    (season / "Bad Show - S01E02.srt").write_text("untracked failed episode\n", encoding="utf-8")
    dirty_manifest = json.dumps([{"show": "Bad Show", "season": "Season 1", "episode_title": "Bad Show - S01E01"}] * 2)
    (subs / "manifest" / "Bad Show.json").write_text(dirty_manifest, encoding="utf-8")

    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, 'Good Show - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('good')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="Good Show")

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    names = _head_names(bare)
    assert "subtitles/Good Show/Season 1/Good Show - S01E01.srt" in names, names
    assert not any("Bad Show" in name for name in names), names
    assert (season / "Bad Show - S01E01.srt").read_text(encoding="utf-8") == "partial failed content\n"
    assert (season / "Bad Show - S01E02.srt").read_text(encoding="utf-8") == "untracked failed episode\n"
    assert (subs / "manifest" / "Bad Show.json").read_text(encoding="utf-8") == dirty_manifest
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


def test_publish_restore_failure_exits_nonzero_and_commits_nothing(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    season = subs / "subtitles" / "Bad Show" / "Season 1"
    season.mkdir(parents=True)
    (season / "Bad Show - S01E01.srt").write_text("head\n", encoding="utf-8")
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Bad Show.json").write_text("[]\n", encoding="utf-8")
    _commit_all(subs, "seed bad show file")
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)
    # The worktree index lock is made only after the worktree exists, so creation works
    # and the failed show's rollback inside the worktree cannot run.
    (season / "Bad Show - S01E01.srt").write_text("dirty user file\n", encoding="utf-8")

    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "repo = os.path.dirname(out)\n"
        "gitdir = open(os.path.join(repo, '.git'), encoding='utf-8').read().strip().split(':', 1)[1].strip()\n"
        "if not os.path.isabs(gitdir):\n"
        "    gitdir = os.path.join(repo, gitdir)\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "if show == 'Bad Show':\n"
        "    with open(os.path.join(season, 'Bad Show - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "        fh.write('partial')\n"
        "    with open(os.path.join(gitdir, 'index.lock'), 'w', encoding='utf-8') as fh:\n"
        "        fh.write('busy')\n"
        "    raise SystemExit(9)\n"
        "with open(os.path.join(season, show + ' - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('good')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    remote_before = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="Bad Show\nGood Show")

    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "restore" in out.lower(), out
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert (
        subprocess.run(["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == remote_before
    )
    assert (season / "Bad Show - S01E01.srt").read_text(encoding="utf-8") == "dirty user file\n"
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


def test_export_episode_raises_when_the_rollback_itself_fails(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    _season, _xz_path, _srt_path, _good_xz, _good_srt = _existing_published_outputs(out_root)
    real_replace = os.replace
    calls = {"n": 0}

    def flaky_replace(src, dst):
        calls["n"] += 1
        if calls["n"] == 1:
            return real_replace(src, dst)
        raise OSError("file system gone")

    monkeypatch.setattr(es.os, "replace", flaky_replace)

    with pytest.raises(es.PublishedFilesRestoreError, match="cannot restore"):
        es.export_episode(
            ep,
            str(out_root),
            probe=lambda video: 700.0,
            stream_finder=lambda video: 3,
            extractor=_ass_writer(dub(title="New")),
        )


def test_plan_export_propagates_a_published_restore_failure(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"

    def boom(*args, **kwargs):
        raise es.PublishedFilesRestoreError("cannot restore published file")

    monkeypatch.setattr(es, "export_episode", boom)

    with pytest.raises(es.PublishedFilesRestoreError):
        es.plan_export([ep], str(out_root), {}, stream_finder=lambda v: 3, extractor=lambda *a: False)


def test_plan_export_does_not_touch_published_files_when_export_returns_none(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    ep = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "hi"}])
    out_root = tmp_path / "out"
    _season, xz_path, _srt_path, _good_xz, _good_srt = _existing_published_outputs(out_root)
    before = xz_path.stat().st_ino, xz_path.stat().st_mtime_ns

    monkeypatch.setattr(es, "export_episode", lambda *a, **k: None)
    _entries, stats = es.plan_export([ep], str(out_root), {}, stream_finder=lambda v: 3, extractor=lambda *a: False)

    assert stats["skipped"] == 1
    assert (xz_path.stat().st_ino, xz_path.stat().st_mtime_ns) == before


@pytest.mark.parametrize("doc", [{"decisions": None}, {"decisions": "oops"}])
def test_load_decision_store_rejects_non_list_decisions_with_a_warning(tmp_path, capsys, doc):
    import tools.export_subtitles as es

    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text(json.dumps(doc), encoding="utf-8")

    assert es._load_decision_store("One Pace", str(decisions_dir)) is None
    err = capsys.readouterr().err.lower()
    assert "decision store" in err and "unreadable" in err


def test_publish_log_forwards_export_error_lines_on_a_successful_show(tmp_path):
    _bare, subs = _seeded_checkout(tmp_path)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import sys\n"
        "print('warning: decision store missing', file=sys.stderr)\n"
        "print('export: skipping One Pace - S31E01: torn queue', file=sys.stderr)\n"
        "print('exported 0 of 1 completed episodes (0 unreviewed)')\n"
        "print('  republish needed: 0 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")

    proc = _run_publish(subs, tmp_path, APP_DIR=str(app), SHOWS="One Pace")

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    assert "warning: decision store missing" in out
    assert "export: skipping One Pace - S31E01" in out


def test_publish_script_uses_mktemp_for_its_temp_files():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "publish_subtitles.sh")
    text = open(script, encoding="utf-8").read()
    assert "/tmp/dubtitlerr-publish-failed.$$" not in text
    assert "mktemp /tmp/dubtitlerr-publish-failed.XXXXXX" in text
    assert "mktemp -d /tmp/dubtitlerr-publish-worktree.XXXXXX" in text


def test_publish_failure_during_failed_show_rollback_exits_nonzero_and_commits_nothing(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    season = subs / "subtitles" / "Bad Show" / "Season 1"
    season.mkdir(parents=True)
    tracked = season / "Bad Show - S01E01.srt"
    tracked.write_text("head\n", encoding="utf-8")
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Bad Show.json").write_text("[]\n", encoding="utf-8")
    _commit_all(subs, "seed Bad Show")
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "repo = os.path.dirname(out)\n"
        "gitdir = open(os.path.join(repo, '.git'), encoding='utf-8').read().strip().split(':', 1)[1].strip()\n"
        "if not os.path.isabs(gitdir):\n"
        "    gitdir = os.path.join(repo, gitdir)\n"
        "season = os.path.join(out, 'Bad Show', 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, 'Bad Show - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('partial')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "with open(os.path.join(gitdir, 'index.lock'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write('locked')\n"
        "raise SystemExit(9)\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    remote_before = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="Bad Show")

    out = proc.stdout + proc.stderr
    assert proc.returncode != 0, out
    assert "cannot restore" in out.lower(), out
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert (
        subprocess.run(["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == remote_before
    )
    assert tracked.read_text(encoding="utf-8") == "head\n"
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


@pytest.mark.parametrize(
    "doc",
    [
        {"decisions": ["not-a-dict"]},
        {"decisions": [None]},
        {"decisions": [], "removals": "oops"},
        {"decisions": [], "removals": ["not-a-dict"]},
        {"removals": [42]},
    ],
)
def test_load_decision_store_rejects_non_object_entries_with_a_warning(tmp_path, capsys, doc):
    import tools.export_subtitles as es

    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    (decisions_dir / "One Pace.json").write_text(json.dumps(doc), encoding="utf-8")

    assert es._load_decision_store("One Pace", str(decisions_dir)) is None
    err = capsys.readouterr().err.lower()
    assert "decision store" in err and "unreadable" in err


def test_load_decision_store_accepts_object_entries_and_removals(tmp_path):
    import tools.export_subtitles as es

    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir()
    doc = {
        "decisions": [{"orig": "a", "verdict": "accept"}],
        "removals": [{"orig": "b", "verdict": "remove"}],
    }
    (decisions_dir / "One Pace.json").write_text(json.dumps(doc), encoding="utf-8")

    assert es._load_decision_store("One Pace", str(decisions_dir)) == doc


def test_publish_script_documents_shows_as_newline_separated():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "publish_subtitles.sh")
    text = open(script, encoding="utf-8").read()
    assert "SHOWS          newline-separated show directory names" in text
    assert "newline- or space-separated" not in text


@pytest.mark.parametrize("show", [".", "..", "/", "\\", "Bad/Show"])
def test_publish_rejects_an_unsafe_show_name_before_touching_the_checkout(tmp_path, show):
    bare, subs = _seeded_checkout(tmp_path)
    untracked = subs / "untracked-wip.txt"
    untracked.write_text("keep me\n", encoding="utf-8")
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    remote_before = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", SHOWS=show)

    out = proc.stdout + proc.stderr
    assert proc.returncode == 2, out
    assert "invalid show name" in out, out
    assert untracked.read_text(encoding="utf-8") == "keep me\n"
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert (
        subprocess.run(["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == remote_before
    )
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


def _snapshot_user_checkout(repo):
    files = {}
    for path in sorted(repo.rglob("*")):
        rel = path.relative_to(repo)
        if rel.parts and rel.parts[0] == ".git":
            continue
        if path.is_file():
            files[str(rel)] = path.read_bytes()
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout
    staged = subprocess.run(
        ["git", "-C", str(repo), "diff", "--cached", "--name-status"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return files, status, staged


def _seed_user_checkout_with_local_wip(subs):
    (subs / ".gitignore").write_text("ignored/\n*.ignored\n", encoding="utf-8")
    (subs / "notes.txt").write_text("tracked notes\n", encoding="utf-8")
    other = subs / "subtitles" / "Other Show" / "Season 1"
    other.mkdir(parents=True)
    (other / "Other Show - S01E01.srt").write_text("published other head\n", encoding="utf-8")
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Other Show.json").write_text("[]\n", encoding="utf-8")
    _commit_all(subs, "seed user tracked state")
    subprocess.run(["git", "-C", str(subs), "push", "-q"], check=True)

    # Uncommitted edits to tracked files, including README and a publisher-shaped path.
    (subs / "README.md").write_text("seed\nuser local uncommitted README edit\n", encoding="utf-8")
    (subs / "notes.txt").write_text("uncommitted tracked edit\n", encoding="utf-8")
    (other / "Other Show - S01E01.srt").write_text("uncommitted other subtitle edit\n", encoding="utf-8")

    # Staged WIP, including a subtitle path that a bare `git commit` used to take along.
    (subs / "staged-wip.txt").write_text("staged wip\n", encoding="utf-8")
    staged_season = subs / "subtitles" / "Staged Show" / "Season 1"
    staged_season.mkdir(parents=True)
    (staged_season / "Staged Show - S01E01.srt").write_text("staged subtitle\n", encoding="utf-8")
    subprocess.run(
        [
            "git",
            "-C",
            str(subs),
            "add",
            "staged-wip.txt",
            "subtitles/Staged Show/Season 1/Staged Show - S01E01.srt",
        ],
        check=True,
    )

    # Untracked and gitignored files, including under publisher-looking roots.
    (subs / "untracked-draft.srt").write_text("untracked draft\n", encoding="utf-8")
    ignored = subs / "ignored"
    ignored.mkdir()
    (ignored / "todo.txt").write_text("ignored todo\n", encoding="utf-8")
    (other / "notes.ignored").write_text("ignored per-show note\n", encoding="utf-8")
    good_season = subs / "subtitles" / "Good Show" / "Season 1"
    good_season.mkdir(parents=True)
    (good_season / "user-draft.srt").write_text("untracked good show draft\n", encoding="utf-8")


def _failed_export_app(tmp_path):
    app = tmp_path / "app"
    (app / "tools").mkdir(parents=True)
    (app / "tools" / "export_subtitles.py").write_text(
        "import os, sys\n"
        "show = sys.argv[sys.argv.index('--show') + 1]\n"
        "out = sys.argv[sys.argv.index('--out') + 1]\n"
        "manifest = sys.argv[sys.argv.index('--manifest') + 1]\n"
        "season = os.path.join(out, show, 'Season 1')\n"
        "os.makedirs(season, exist_ok=True)\n"
        "os.makedirs(os.path.dirname(manifest), exist_ok=True)\n"
        "with open(os.path.join(season, show + ' - S01E01.srt'), 'w', encoding='utf-8') as fh:\n"
        "    fh.write(show + ' subtitle')\n"
        "with open(manifest, 'w', encoding='utf-8') as fh:\n"
        "    fh.write('[]')\n"
        "if show == 'Bad Show':\n"
        "    print('export: skipping Bad Show: torn queue', file=sys.stderr)\n"
        "    raise SystemExit(9)\n"
        "print('exported 1 of 1 completed episodes (1 unreviewed)')\n"
        "print('  republish needed: 1 episode(s)')\n",
        encoding="utf-8",
    )
    (app / "tools" / "render_readme_table.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    return app


@pytest.mark.parametrize("scenario", ["dry_run", "failed_show", "success"])
def test_publish_leaves_user_working_tree_and_index_untouched(tmp_path, scenario):
    bare, subs = _seeded_checkout(tmp_path)
    _seed_user_checkout_with_local_wip(subs)
    before = _snapshot_user_checkout(subs)
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    remote_before = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()

    if scenario == "failed_show":
        app = _failed_export_app(tmp_path)
        env = {"PUBLISH_APPLY": "1", "SHOWS": "Bad Show\nGood Show"}
    else:
        app = _successful_export_app(tmp_path)
        env = {"SHOWS": "Good Show"}
        if scenario == "success":
            env["PUBLISH_APPLY"] = "1"

    proc = _run_publish(subs, tmp_path, APP_DIR=str(app), **env)

    out = proc.stdout + proc.stderr
    after = _snapshot_user_checkout(subs)
    assert after == before, out
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)
    remote_files = _head_names(bare)
    if scenario == "dry_run":
        assert proc.returncode == 0, out
        assert "DRY RUN" in out, out
        assert (
            subprocess.run(
                ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
            ).stdout.strip()
            == remote_before
        )
    elif scenario == "failed_show":
        assert proc.returncode != 0, out
        assert "subtitles/Good Show/Season 1/Good Show - S01E01.srt" in remote_files, remote_files
        assert not any("Bad Show" in name for name in remote_files), remote_files
        assert not any(
            marker in name
            for name in remote_files
            for marker in ("staged-wip.txt", "Staged Show", "Other Show", ".ignored", "untracked-draft")
        ), remote_files
    else:
        assert proc.returncode == 0, out
        assert "pushed" in out, out
        assert "subtitles/Good Show/Season 1/Good Show - S01E01.srt" in remote_files, remote_files
        assert not any(
            marker in name
            for name in remote_files
            for marker in ("staged-wip.txt", "Staged Show", "Other Show", ".ignored", "untracked-draft")
        ), remote_files


def test_successful_publish_leaves_the_user_branch_usable_and_catches_up_with_pull(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)
    branch = subprocess.run(
        ["git", "-C", str(subs), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()

    proc = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="One Pace")

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    remote_head = subprocess.run(
        ["git", "-C", str(bare), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    assert remote_head != local_before

    # The user's branch is left exactly where it was, clean and usable.
    assert (
        subprocess.run(
            ["git", "-C", str(subs), "symbolic-ref", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
        == branch
    )
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert (
        subprocess.run(["git", "-C", str(subs), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout == ""
    )
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)

    # A normal fast-forward pull catches the checkout up to what was pushed.
    subprocess.run(["git", "-C", str(subs), "pull", "-q", "--ff-only"], check=True)
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == remote_head
    )
    assert (subs / "subtitles" / "One Pace" / "Season 1" / "One Pace - S01E01.srt").is_file()
    assert (
        subprocess.run(["git", "-C", str(subs), "status", "--porcelain"], capture_output=True, text=True, check=True).stdout == ""
    )


def test_a_second_publish_builds_on_the_remote_tip_when_the_local_branch_is_behind(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)
    local_before = subprocess.run(
        ["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.strip()
    commits_before = int(
        subprocess.run(
            ["git", "-C", str(bare), "rev-list", "--count", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    )

    first = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="One Pace")
    assert first.returncode == 0, first.stdout + first.stderr
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    second = _run_publish(subs, tmp_path, PUBLISH_APPLY="1", APP_DIR=str(app), SHOWS="Second Show")

    out = second.stdout + second.stderr
    assert second.returncode == 0, out
    assert "pushed" in out, out
    commits_after = int(
        subprocess.run(
            ["git", "-C", str(bare), "rev-list", "--count", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    )
    assert commits_after == commits_before + 2
    tree = subprocess.run(
        ["git", "-C", str(bare), "ls-tree", "-r", "--name-only", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/One Pace/Season 1/One Pace - S01E01.srt" in tree, tree
    assert "subtitles/Second Show/Season 1/Second Show - S01E01.srt" in tree, tree
    assert (
        subprocess.run(["git", "-C", str(subs), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        == local_before
    )
    assert len(_worktree_paths(subs)) == 1, _worktree_paths(subs)


def test_publish_does_not_prune_unrelated_linked_worktrees(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    other = tmp_path / "other-worktree"
    subprocess.run(["git", "-C", str(subs), "worktree", "add", "-q", "--detach", str(other), "HEAD"], check=True)
    # Simulate an unmounted drive: the linked worktree's directory is absent while its
    # administrative entry is still registered on the checkout.
    shutil.rmtree(other)
    app = _successful_export_app(tmp_path)

    proc = _run_publish(subs, tmp_path, APP_DIR=str(app), SHOWS="One Pace")

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    paths = _worktree_paths(subs)
    assert str(other) in paths, paths
    assert len(paths) == 2, paths
    assert (subs / ".git" / "worktrees" / "other-worktree").is_dir()


def test_publish_fetch_uses_the_github_pat_credential_helper(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)
    real_git = shutil.which("git")
    assert real_git
    fakebin = tmp_path / "fakebin"
    fakebin.mkdir()
    wrapper = fakebin / "git"
    wrapper.write_text(
        "#!/bin/sh\n"
        f"REAL_GIT={real_git!r}\n"
        'for arg in "$@"; do\n'
        '  if [ "$arg" = fetch ]; then\n'
        '    for a in "$@"; do\n'
        '      case "$a" in\n'
        '      credential.helper=*) exec "$REAL_GIT" "$@" ;;\n'
        "      esac\n"
        "    done\n"
        "    echo 'fatal: authentication required' >&2\n"
        "    exit 128\n"
        "  fi\n"
        "done\n"
        'exec "$REAL_GIT" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    env_path = f"{fakebin}{os.pathsep}{os.environ['PATH']}"

    first = _run_publish(
        subs,
        tmp_path,
        PUBLISH_APPLY="1",
        APP_DIR=str(app),
        SHOWS="One Pace",
        PATH=env_path,
        GITHUB_USER="u",
        GITHUB_PAT="not-a-real-token",
    )
    out = first.stdout + first.stderr
    assert first.returncode == 0, out
    second = _run_publish(
        subs,
        tmp_path,
        PUBLISH_APPLY="1",
        APP_DIR=str(app),
        SHOWS="Second Show",
        PATH=env_path,
        GITHUB_USER="u",
        GITHUB_PAT="not-a-real-token",
    )
    out = second.stdout + second.stderr
    assert second.returncode == 0, out
    tree = subprocess.run(
        ["git", "-C", str(bare), "ls-tree", "-r", "--name-only", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert "subtitles/One Pace/Season 1/One Pace - S01E01.srt" in tree, tree
    assert "subtitles/Second Show/Season 1/Second Show - S01E01.srt" in tree, tree


def test_publish_with_a_relative_subs_repo_cleans_up_its_worktree(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)

    proc = _run_publish(
        subs,
        tmp_path,
        PUBLISH_APPLY="1",
        APP_DIR=str(app),
        SHOWS="One Pace",
        SUBS_REPO="subs",
        cwd=str(tmp_path),
    )

    out = proc.stdout + proc.stderr
    assert proc.returncode == 0, out
    paths = _worktree_paths(subs)
    assert paths == [str(subs)], paths
    admin = subs / ".git" / "worktrees"
    assert not admin.exists() or not list(admin.iterdir()), list(admin.iterdir()) if admin.exists() else None


def _walked_dirs(es, monkeypatch, show, root):
    """(stems, every directory completed_episodes visited) for one show."""
    visited = []
    real_walk = os.walk

    def recording_walk(top, *a, **kw):
        for entry in real_walk(top, *a, **kw):
            visited.append(entry[0])
            yield entry

    with monkeypatch.context() as m:
        m.setattr(es.os, "walk", recording_walk)
        stems = es.completed_episodes(show, str(root))
    return stems, visited


def test_completed_episodes_visits_only_the_shows_own_folder(tmp_path, monkeypatch):
    """#390: the publisher runs this once per show, so walking the whole library costs shows x library."""
    import tools.export_subtitles as es

    eps = {}
    for show in ("Alpha", "Beta", "Gamma"):
        eps[show] = _stem(tmp_path, show, "Season 1", f"{show} - S01E01")
        _stamp(eps[show], eps[show] + ".mkv")

    for show, ep in eps.items():
        stems, visited = _walked_dirs(es, monkeypatch, show, tmp_path)
        assert stems == [ep]
        assert visited == [str(tmp_path / show), str(tmp_path / show / "Season 1")]


def test_completed_episodes_still_skips_a_flat_episode(tmp_path):
    """An episode directly in the show folder belongs, by show_for, to the library folder, as before."""
    import tools.export_subtitles as es

    flat = str(tmp_path / "Film" / "Film")
    os.makedirs(tmp_path / "Film")
    with open(flat + ".mkv", "wb") as f:
        f.write(b"x")
    _stamp(flat, flat + ".mkv")

    assert es.completed_episodes("Film", str(tmp_path)) == []


@pytest.mark.parametrize("show", ["Linked", "..", "", "Missing"])
def test_completed_episodes_does_not_leave_the_library(tmp_path, show):
    """A symlinked show folder was never descended into; walking it directly must not start to."""
    import tools.export_subtitles as es

    root = tmp_path / "library"
    root.mkdir()
    outside = _stem(tmp_path, "Linked", "Season 1", "Linked - S01E01")
    _stamp(outside, outside + ".mkv")
    (root / "Linked").symlink_to(tmp_path / "Linked", target_is_directory=True)

    assert es.completed_episodes(show, str(root)) == []


# --- checked-lines records: a reviewed or checked entry is never replaced or downgraded ------


def _record_ep(media, events=((0.0, 2.0, "Hello world"), (3.0, 5.0, "Second line")), name="One Pace - S31E01"):
    """A current sidecar delivery whose conf.json carries the original lines."""
    ep = _stem(media, "One Pace", "Season 31", name)
    _conf(ep, [{"start": s, "end": e, "text": t} for s, e, t in events])
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", list(events)))
    return ep


def _redeliver(ep, events):
    """The pipeline rebuilt the episode: new sidecar bytes and a new stamp."""
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", list(events)), mtime=time.time() + 5.0)


def _paths(tmp_path):
    return tmp_path / "media", tmp_path / "out" / "subtitles", tmp_path / "out" / "manifest" / "One Pace.json", tmp_path / "dec"


def _save_store(decisions_dir, store):
    decisions_dir.mkdir(exist_ok=True)
    (decisions_dir / "One Pace.json").write_text(json.dumps(store), encoding="utf-8")


def _run_export(tmp_path, *extra):
    """The exporter's CLI. The backfill leaves a show with anything published alone, so its runs here switch that
    check off to exercise the per-entry protections underneath it."""
    import tools.export_subtitles as es

    media, out, manifest, dec = _paths(tmp_path)
    if not dec.exists():
        _save_store(dec, {})
    with pytest.MonkeyPatch.context() as patch:
        if any(flag.startswith("--backfill") for flag in extra):
            patch.setattr(es, "show_has_published", lambda *a: False)
        return es.main([*_publish_args(media, out, manifest, dec), *extra])


def _entries(tmp_path):
    return json.loads(_paths(tmp_path)[2].read_text(encoding="utf-8"))


def _record(tmp_path, title="One Pace - S31E01"):
    import review_record

    path = _paths(tmp_path)[1] / "One Pace" / "Season 31" / (title + ".review.json")
    return review_record.load_record(path.read_bytes())


def _set_record(tmp_path, record, title="One Pace - S31E01"):
    """Publish `record` the way a contribution would: the file plus the manifest pointer."""
    import review_record

    path = _paths(tmp_path)[1] / "One Pace" / "Season 31" / (title + ".review.json")
    data = review_record.dumps_record(record).encode()
    path.write_bytes(data)
    entries = _entries(tmp_path)
    for entry in entries:
        if entry["episode_title"] == title:
            entry["review"]["sha256"] = hashlib.sha256(data).hexdigest()
            entry["status"] = review_record.manifest_status(record)
    _write_entries(tmp_path, entries)


def _write_entries(tmp_path, entries):
    import tools.export_subtitles as es

    es.write_manifest(str(_paths(tmp_path)[2]), entries)


def _verdict(orig, wording):
    return decisions.record({}, orig, "a proposal", "correct", text=wording)


def test_a_new_export_writes_an_unchecked_record_that_the_manifest_points_to(tmp_path, capsys):
    _record_ep(_paths(tmp_path)[0])

    assert _run_export(tmp_path) == 0
    (entry,) = _entries(tmp_path)
    record = _record(tmp_path)
    data = (_paths(tmp_path)[1] / "One Pace" / "Season 31" / "One Pace - S31E01.review.json").read_bytes()

    assert entry["status"] == "unreviewed"
    assert entry["review"] == {
        "path": "subtitles/One Pace/Season 31/One Pace - S31E01.review.json",
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    assert [(line["start_ms"], line["end_ms"], line["checked"]) for line in record["lines"]] == [
        (0, 2000, False),
        (3000, 5000, False),
    ]
    assert record["subtitle"]["ass_uncompressed_sha256"] == entry["files"]["ass"]["uncompressed_sha256"]
    before = _tree_snapshot(tmp_path / "out")
    capsys.readouterr()

    assert _run_export(tmp_path) == 0
    assert "unchanged=1" in capsys.readouterr().out
    assert _tree_snapshot(tmp_path / "out") == before


def test_a_verdict_whose_wording_is_published_checks_that_line_only(tmp_path):
    ep = _record_ep(_paths(tmp_path)[0], events=((0.0, 2.0, "Helo world"), (3.0, 5.0, "Second line")))
    _redeliver(ep, [(0.0, 2.0, "Hello, Luffy"), (3.0, 5.0, "Second line")])
    _save_store(_paths(tmp_path)[3], _verdict("Helo world", "Hello, Luffy"))

    assert _run_export(tmp_path) == 0

    assert _entries(tmp_path)[0]["status"] == "partially_reviewed"
    assert [line["checked"] for line in _record(tmp_path)["lines"]] == [True, False]


def test_a_verdict_not_yet_in_the_delivered_text_checks_nothing(tmp_path):
    _record_ep(_paths(tmp_path)[0])
    _save_store(_paths(tmp_path)[3], _verdict("Hello world", "Hello, Luffy"))

    assert _run_export(tmp_path) == 0

    assert _entries(tmp_path)[0]["status"] == "unreviewed"
    assert not any(line["checked"] for line in _record(tmp_path)["lines"])


def test_a_later_verdict_on_an_unchanged_delivery_checks_the_published_line(tmp_path):
    _record_ep(_paths(tmp_path)[0])
    assert _run_export(tmp_path) == 0
    ids = [line["id"] for line in _record(tmp_path)["lines"]]
    _save_store(_paths(tmp_path)[3], decisions.record({}, "Second line", "Seccond line", "reject"))

    assert _run_export(tmp_path) == 0

    record = _record(tmp_path)
    assert [line["id"] for line in record["lines"]] == ids
    assert [line["checked"] for line in record["lines"]] == [False, True]
    assert _entries(tmp_path)[0]["status"] == "partially_reviewed"


def test_a_changed_export_never_replaces_a_checked_line(tmp_path, capsys):
    import review_record

    ep = _record_ep(_paths(tmp_path)[0])
    assert _run_export(tmp_path) == 0
    record = _record(tmp_path)
    _set_record(tmp_path, review_record.set_checked(record, record["lines"][0]["id"]))
    before = _tree_snapshot(tmp_path / "out")
    _redeliver(ep, [(0.0, 2.0, "Hello there"), (3.0, 5.0, "Second line")])
    capsys.readouterr()

    assert _run_export(tmp_path) == 0

    assert _tree_snapshot(tmp_path / "out") == before
    assert "checked line" in capsys.readouterr().err


def test_a_changed_export_keeps_checked_lines_it_does_not_touch(tmp_path):
    import review_record

    ep = _record_ep(_paths(tmp_path)[0])
    assert _run_export(tmp_path) == 0
    record = _record(tmp_path)
    checked_id = record["lines"][0]["id"]
    _set_record(tmp_path, review_record.set_checked(record, checked_id))
    _redeliver(ep, [(0.0, 2.0, "Hello world"), (3.0, 5.0, "Second line, fixed")])

    assert _run_export(tmp_path) == 0

    new = _record(tmp_path)
    assert (new["lines"][0]["id"], new["lines"][0]["checked"]) == (checked_id, True)
    assert new["lines"][1]["id"] != record["lines"][1]["id"]
    assert _entries(tmp_path)[0]["status"] == "partially_reviewed"


def test_a_declared_record_is_never_replaced_by_different_subtitle_bytes(tmp_path):
    import review_record

    ep = _record_ep(_paths(tmp_path)[0])
    assert _run_export(tmp_path) == 0
    _set_record(tmp_path, review_record.declare_reviewed(_record(tmp_path), "p" * 26, "2026-12-28T00:00:00Z"))
    assert _entries(tmp_path)[0]["status"] == "reviewed"
    before = _tree_snapshot(tmp_path / "out")
    _redeliver(ep, [(0.0, 2.0, "Hello there"), (3.0, 5.0, "Second line")])

    assert _run_export(tmp_path) == 0

    assert _tree_snapshot(tmp_path / "out") == before


@pytest.mark.parametrize("status", ["reviewed", "partially_reviewed"])
def test_a_legacy_human_reviewed_entry_without_a_record_keeps_its_files(tmp_path, status):
    ep = _record_ep(_paths(tmp_path)[0])
    _legacy_entry(tmp_path, status)
    before = _tree_snapshot(tmp_path / "out")
    _redeliver(ep, [(0.0, 2.0, "Hello there"), (3.0, 5.0, "Second line")])

    assert _run_export(tmp_path) == 0

    assert _tree_snapshot(tmp_path / "out") == before


def _legacy_entry(tmp_path, status):
    """An entry published before records existed: the files and manifest, no pointer."""
    assert _run_export(tmp_path) == 0
    (_paths(tmp_path)[1] / "One Pace" / "Season 31" / "One Pace - S31E01.review.json").unlink()
    entries = _entries(tmp_path)
    entries[0].pop("review")
    entries[0]["status"] = status
    _write_entries(tmp_path, entries)


@pytest.mark.parametrize("damage", ["missing", "altered"])
def test_an_entry_whose_record_cannot_be_verified_is_not_replaced(tmp_path, damage, capsys):
    ep = _record_ep(_paths(tmp_path)[0])
    assert _run_export(tmp_path) == 0
    path = _paths(tmp_path)[1] / "One Pace" / "Season 31" / "One Pace - S31E01.review.json"
    if damage == "missing":
        path.unlink()
    else:
        path.write_bytes(path.read_bytes() + b" ")
    before = _tree_snapshot(tmp_path / "out")
    _redeliver(ep, [(0.0, 2.0, "Hello there"), (3.0, 5.0, "Second line")])
    capsys.readouterr()

    assert _run_export(tmp_path) == 0

    assert _tree_snapshot(tmp_path / "out") == before
    assert "record" in capsys.readouterr().err


def _backfill_over(tmp_path, prior_status="unreviewed", *, keep_record=False, check_line=False):
    """A published entry whose episode is now an unstamped backfill candidate with other text."""
    import review_record

    media = _paths(tmp_path)[0]
    ep = _record_ep(media)
    if keep_record:
        assert _run_export(tmp_path) == 0
        if check_line:
            record = _record(tmp_path)
            _set_record(tmp_path, review_record.set_checked(record, record["lines"][0]["id"]))
    else:
        _legacy_entry(tmp_path, prior_status)
    os.remove(ep + common.STAMP_SUFFIX)
    path = ep + common.output_suffix() + ".ass"
    Path(path).write_bytes(_delivered_sidecar(".ass", [(0.0, 2.0, "Backfill text"), (3.0, 5.0, "Second line")]))
    _mark_finished_sidecar(ep, ".ass")
    return ep


@pytest.mark.parametrize("kind", ["reviewed", "partially_reviewed", "checked record"])
def test_backfill_never_replaces_a_reviewed_or_checked_entry(tmp_path, capsys, kind):
    if kind == "checked record":
        _backfill_over(tmp_path, keep_record=True, check_line=True)
    else:
        _backfill_over(tmp_path, kind)
    before = _tree_snapshot(tmp_path / "out")
    capsys.readouterr()

    assert _run_export(tmp_path, "--backfill-list") == 0
    listed = capsys.readouterr().out
    assert listed.splitlines()[-1].split(" | ")[-2:] == ["skipped", ""], listed
    assert _tree_snapshot(tmp_path / "out") == before

    assert _run_export(tmp_path, "--backfill") == 0
    assert _tree_snapshot(tmp_path / "out") == before


def test_backfill_replaces_an_unchecked_entry_with_an_unchecked_record(tmp_path):
    _backfill_over(tmp_path, keep_record=True)

    assert _run_export(tmp_path, "--backfill") == 0

    assert _entries(tmp_path)[0]["status"] == "unreviewed"
    record = _record(tmp_path)
    assert len(record["lines"]) == 2 and not any(line["checked"] for line in record["lines"])


def test_backfill_of_an_episode_with_verdicts_starts_with_no_checks(tmp_path):
    ep = _no_stamp_episode(_paths(tmp_path)[0])
    _save_store(_paths(tmp_path)[3], decisions.record({}, "Hello world", "Helo world", "reject"))

    assert _run_export(tmp_path, "--backfill") == 0

    assert os.path.exists(ep + ".mkv")
    assert _entries(tmp_path)[0]["status"] == "partially_reviewed"
    record = _record(tmp_path)
    assert record["declared_reviewed"] is None and not any(line["checked"] for line in record["lines"])


@pytest.mark.parametrize("mode", [(), ("--backfill",), ("--backfill-list",)])
def test_an_unreadable_manifest_stops_the_show_instead_of_erasing_its_protection(tmp_path, mode):
    _backfill_over(tmp_path, "reviewed") if mode else _record_ep(_paths(tmp_path)[0])
    manifest = _paths(tmp_path)[2]
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("{broken", encoding="utf-8")
    before = _tree_snapshot(tmp_path / "out")

    assert _run_export(tmp_path, *mode) == 1

    assert _tree_snapshot(tmp_path / "out") == before


@pytest.mark.parametrize("mode", ["scheduled", "backfill"])
def test_a_failed_manifest_write_takes_the_record_back_too(tmp_path, monkeypatch, mode):
    import tools.export_subtitles as es

    if mode == "backfill":
        _no_stamp_episode(_paths(tmp_path)[0])
    else:
        _record_ep(_paths(tmp_path)[0])

    def fail(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(es, "write_manifest", fail)

    assert _run_export(tmp_path, *(["--backfill"] if mode == "backfill" else [])) == 1

    assert [p for p in _paths(tmp_path)[1].rglob("*") if p.is_file()] == []


def test_an_episode_the_record_format_cannot_name_is_still_published(tmp_path, capsys):
    _record_ep(_paths(tmp_path)[0], name="One Pace - S31E01 - Love \u2764\ufe0f")

    assert _run_export(tmp_path) == 0

    (entry,) = _entries(tmp_path)
    assert "review" not in entry
    assert entry["files"]["srt"] is not None
    assert "no checked-lines record" in capsys.readouterr().err


def test_backfill_walks_only_the_show_it_was_asked_for(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path)
    _stem(tmp_path, "Other Show", "Season 1", "Other - S01E01")
    walked, real_walk = [], os.walk

    def recording_walk(top, *args, **kwargs):
        for step in real_walk(top, *args, **kwargs):
            walked.append(step[0])
            yield step

    monkeypatch.setattr(es.os, "walk", recording_walk)

    es.backfill_candidates("One Pace", str(tmp_path), {})

    assert walked and not any("Other Show" in path for path in walked), walked


def test_one_failing_backfill_episode_does_not_stop_the_others(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    media = _paths(tmp_path)[0]
    _no_stamp_episode(media, "One Pace - S31E01")
    _no_stamp_episode(media, "One Pace - S31E02")
    real = es.export_episode

    def flaky(stem, *args, **kwargs):
        if stem.endswith("E01"):
            raise OSError("bad episode")
        return real(stem, *args, **kwargs)

    monkeypatch.setattr(es, "export_episode", flaky)

    assert _run_export(tmp_path, "--backfill") == 0

    assert [e["episode_title"] for e in _entries(tmp_path)] == ["One Pace - S31E02"]
    assert "bad episode" in capsys.readouterr().err


def test_an_older_text_episode_is_published_when_a_card_ruling_changed_its_text(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    store = decisions.record(
        {},
        "Hello world",
        "Helo, Luffy",
        "correct",
        text="Hello, Luffy",
        episode=ep,
        line_start=0.0,
        line_end=2.0,
        card_scoped=True,
    )
    assert store.get("card_rulings"), store
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Hello, Luffy"), (3.0, 5.0, "Second line")]))

    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]


def _break_queue_of(monkeypatch, marker):
    real = unresolved.items

    def items(stem):
        if marker in stem:
            raise OSError("queue unreadable")
        return real(stem)

    monkeypatch.setattr(unresolved, "items", items)


def test_one_unreadable_queue_does_not_hide_the_other_older_text_episodes(tmp_path, monkeypatch, capsys):
    import tools.export_subtitles as es

    good = _old_text_episode(tmp_path)
    bad = _stem(tmp_path, "One Pace", "Season 31", "One Pace - S31E02")
    _conf(bad, [{"start": 0.0, "end": 2.0, "text": "Hello world"}])
    _write_sidecar(bad)
    _edit_stamp(bad, text_version=common.TEXT_VERSION - 1, version=common.TEXT_VERSION - 1)
    store = decisions.record({}, "Hello world", "old proposal", "correct", text="Human wording")
    for ep in (good, bad):
        _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Human wording")]))
    _break_queue_of(monkeypatch, "S31E02")

    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [good]
    assert "queue unreadable" in capsys.readouterr().err


def test_one_unreadable_queue_skips_only_its_own_backfill_row(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path, "One Pace - S31E01")
    _no_stamp_episode(tmp_path, "One Pace - S31E02")
    _break_queue_of(monkeypatch, "S31E02")

    rows = es.backfill_candidates("One Pace", str(tmp_path), {})

    assert [(row["episode"], row["status"]) for row in rows] == [
        ("One Pace - S31E01", "unreviewed"),
        ("One Pace - S31E02", "skipped"),
    ]
    assert "queue unreadable" in rows[1]["why"]


def test_a_failed_backfill_snapshot_leaves_the_episode_already_published_alone(tmp_path, monkeypatch):
    import tools.export_subtitles as es

    media = _paths(tmp_path)[0]
    _no_stamp_episode(media, "One Pace - S31E01")
    _no_stamp_episode(media, "One Pace - S31E02")
    real = es._snapshot_published_targets

    def flaky(out_root, show, season, title):
        if title.endswith("E02"):
            raise OSError("cannot back up")
        return real(out_root, show, season, title)

    monkeypatch.setattr(es, "_snapshot_published_targets", flaky)

    assert _run_export(tmp_path, "--backfill") == 0

    (entry,) = _entries(tmp_path)
    assert entry["episode_title"] == "One Pace - S31E01"
    assert (_paths(tmp_path)[1] / "One Pace" / "Season 31" / "One Pace - S31E01.srt").is_file()
    assert _record(tmp_path)


@pytest.mark.parametrize("card_scoped", [False, True])
def test_a_superseded_rejection_does_not_check_the_wording_it_once_kept(tmp_path, card_scoped):
    ep = _record_ep(_paths(tmp_path)[0])
    store = decisions.record({}, "Hello world", "proposal A", "reject")
    scope = {"episode": ep, "line_start": 0.0, "line_end": 2.0, "card_scoped": True} if card_scoped else {}
    decisions.record(store, "Hello world", "proposal B", "correct", text="Hello, Luffy", **scope)
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0

    assert not any(line["checked"] for line in _record(tmp_path)["lines"])


def test_a_verdict_on_another_occurrence_of_the_same_text_checks_only_that_one(tmp_path):
    ep = _record_ep(_paths(tmp_path)[0], events=((0.0, 2.0, "Right"), (3.0, 5.0, "Right")))
    store = decisions.record({}, "Right", "Write", "reject", episode=ep, line_start=3.0, line_end=5.0)
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0

    assert [line["checked"] for line in _record(tmp_path)["lines"]] == [False, True]


def test_backfill_skips_an_embedded_track_whose_rebuild_awaits_delivery(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path, sidecar_ext=None)
    assert common.write_pending(ep, ep + ".mkv")

    rows = es.backfill_candidates(
        "One Pace", str(tmp_path), {}, stream_probe=lambda video: [{"index": 2, "tags": {"title": common.TRACK_NAME}}]
    )

    assert [row["status"] for row in rows] == ["skipped"] and "pending-delivery" in rows[0]["why"], rows


def test_export_episode_rechecks_a_pending_delivery_before_backfilling(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    assert common.write_pending(ep, ep + ".mkv")

    assert es.export_episode(ep, str(tmp_path / "out"), backfill=True, probe=lambda video: 700.0) is None
    assert not (tmp_path / "out").exists() or not [p for p in (tmp_path / "out").rglob("*") if p.is_file()]


# --- critic-df0a8ad: the ruling in force, recordless reviewed entries and read-only listing ---


def _ruled(store, verdict, at, *, proposed, text="", **scope):
    """Record one verdict on "Hello world" and pin its time."""
    decisions.record(store, "Hello world", proposed, verdict, text=text, **scope)
    key = "card_rulings" if scope.get("card_scoped") else "decisions"
    store[key][-1]["at"] = float(at)
    return store


@pytest.mark.parametrize(
    "scope",
    [{"line_start": 0.0, "line_end": 2.0, "card_scoped": True}, {}],
    ids=["card ruling", "episode ruling"],
)
def test_a_newer_show_wide_verdict_does_not_override_this_episodes_ruling(tmp_path, scope):
    ep = _record_ep(_paths(tmp_path)[0])
    store = _ruled({}, "correct", 100, proposed="proposal A", text="Hello, Luffy", episode=ep, **scope)
    _ruled(store, "reject", 200, proposed="proposal B")
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0

    assert not any(line["checked"] for line in _record(tmp_path)["lines"])


@pytest.mark.parametrize("wordings", [("Hello world", "Alpha"), ("Alpha", "Hello world")])
def test_a_tie_at_the_newest_verdict_checks_nothing_in_either_file_order(tmp_path, wordings):
    _record_ep(_paths(tmp_path)[0])
    store = {}
    for proposed, wording in zip(("proposal A", "proposal B"), wordings, strict=True):
        _ruled(store, "force", 100, proposed=proposed, text=wording)
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0

    assert not any(line["checked"] for line in _record(tmp_path)["lines"])


def test_an_old_accept_without_stored_wording_still_checks_its_line(tmp_path):
    _record_ep(_paths(tmp_path)[0])
    store = _ruled({}, "accept", 100, proposed="hello world")
    store["decisions"][0].pop("text")
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0

    assert [line["checked"] for line in _record(tmp_path)["lines"]] == [True, False]


def test_a_superseded_correction_does_not_publish_an_older_text_version(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    now = time.time()
    store = _ruled({}, "correct", now - 40, proposed="proposal A", text="Human wording")
    _ruled(store, "reject", now - 20, proposed="proposal B")
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Hello world")]))

    assert es.episode_text_changed_by_review(ep, store) is False
    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == []


def test_a_queued_copy_of_a_card_does_not_bypass_that_cards_ruling(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path)
    Path(ep + unresolved.SUFFIX).write_text(json.dumps({"original_text": "Hello world"}) + "\n", encoding="utf-8")
    now = time.time()
    store = _ruled({}, "correct", now - 40, proposed="proposal A", text="Human wording")
    _ruled(store, "reject", now - 20, proposed="proposal B", episode=ep, line_start=0.0, line_end=2.0, card_scoped=True)
    _redeliver_old_sidecar(ep, _delivered_sidecar(".ass", [(0.0, 2.0, "Hello world")]))

    assert es.episode_text_changed_by_review(ep, store) is False


def _assert_reviewed_and_recordless(tmp_path):
    (entry,) = _entries(tmp_path)
    assert entry["status"] == "reviewed" and "review" not in entry
    assert not list((tmp_path / "out").rglob("*.review.json"))


def test_a_later_verdict_gives_a_recordless_reviewed_entry_no_record(tmp_path):
    ep = _record_ep(_paths(tmp_path)[0])
    _legacy_entry(tmp_path, "reviewed")
    _save_store(_paths(tmp_path)[3], _ruled({}, "reject", 100, proposed="proposal A", episode=ep))
    before = _tree_snapshot(tmp_path / "out")

    assert _run_export(tmp_path) == 0

    _assert_reviewed_and_recordless(tmp_path)
    assert _tree_snapshot(tmp_path / "out") == before


def test_an_identical_redelivery_gives_a_recordless_reviewed_entry_no_record(tmp_path, capsys):
    ep = _record_ep(_paths(tmp_path)[0])
    _legacy_entry(tmp_path, "reviewed")
    _redeliver(ep, [(0.0, 2.0, "Hello world"), (3.0, 5.0, "Second line")])

    assert _run_export(tmp_path) == 0

    _assert_reviewed_and_recordless(tmp_path)
    before = _tree_snapshot(tmp_path / "out")
    capsys.readouterr()
    assert _run_export(tmp_path) == 0
    assert "unchanged=1" in capsys.readouterr().out
    assert _tree_snapshot(tmp_path / "out") == before


def test_backfill_list_without_an_out_dir_still_protects_a_reviewed_entry(tmp_path):
    import tools.export_subtitles as es

    _backfill_over(tmp_path, "reviewed")
    published = es.read_manifest(str(_paths(tmp_path)[2]))

    (row,) = es.backfill_candidates("One Pace", str(_paths(tmp_path)[0]), {}, published=published)

    assert row["status"] == "skipped" and "reviewed" in row["why"], row


def test_a_refused_export_creates_no_output_directory(tmp_path):
    import tools.export_subtitles as es

    ep = _no_stamp_episode(tmp_path)
    prior = {"show": "One Pace", "season": "Season 31", "episode_title": "One Pace - S31E01", "status": "reviewed"}
    out_root = tmp_path / "out"

    assert es.export_episode(ep, str(out_root), backfill=True, prior=prior, probe=lambda video: 700.0) is None

    assert not out_root.exists()


def test_export_episode_itself_refuses_to_backfill_over_a_checked_record(tmp_path):
    """Rows handed straight to the export, past the candidate filter; nothing else would refuse."""
    import review_record
    import tools.export_subtitles as es

    ep = _no_stamp_episode(_paths(tmp_path)[0])
    assert _run_export(tmp_path, "--backfill") == 0
    record = _record(tmp_path)
    _set_record(tmp_path, review_record.set_checked(record, record["lines"][0]["id"]))
    (entry,) = _entries(tmp_path)
    before = _tree_snapshot(tmp_path / "out")

    out_root = str(_paths(tmp_path)[1])
    assert es.export_episode(ep, out_root, backfill=True, prior=entry, probe=lambda video: 700.0) is None

    assert _tree_snapshot(tmp_path / "out") == before


def test_export_episode_never_lowers_the_published_status(tmp_path):
    import tools.export_subtitles as es

    ep = _record_ep(_paths(tmp_path)[0])
    _legacy_entry(tmp_path, "partially_reviewed")
    (prior,) = _entries(tmp_path)

    entry = es.export_episode(ep, str(_paths(tmp_path)[1]), prior=prior, probe=lambda video: 700.0)

    assert entry is not None and entry["status"] == "partially_reviewed"


@pytest.mark.parametrize("sidecar_ext", [".srt", None], ids=["sidecar", "embedded track"])
def test_the_backfill_list_creates_nothing_under_the_output_root(tmp_path, monkeypatch, sidecar_ext):
    import tools.export_subtitles as es

    media, mirror = tmp_path / "media", tmp_path / "mirror"
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(mirror))
    _no_stamp_episode(media, sidecar_ext=sidecar_ext)
    before = _tree_snapshot(mirror)

    rows = es.backfill_candidates(
        "One Pace", str(media), {}, stream_probe=lambda video: [{"index": 2, "tags": {"title": common.TRACK_NAME}}]
    )

    assert [row["status"] for row in rows] == ["unreviewed"], rows
    assert _tree_snapshot(mirror) == before


def test_publish_backfill_dry_run_fails_when_one_show_cannot_be_listed(tmp_path):
    script_repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    _bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    for show in ("Broken Show", "One Pace"):
        ep = str(media / show / "Season 1" / f"{show} - S01E01")
        Path(ep).parent.mkdir(parents=True)
        Path(ep + ".mkv").write_bytes(b"x")
        Path(ep + common.output_suffix() + ".srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nOurs\n", encoding="utf-8")
        _mark_finished_sidecar(ep)
    (subs / "manifest").mkdir()
    (subs / "manifest" / "Broken Show.json").write_text("{broken", encoding="utf-8")
    cfg = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "-C", str(subs), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(subs), *cfg, "commit", "-qm", "broken manifest"], check=True)
    before = _tree_snapshot(subs), _tree_snapshot(media)

    proc = _run_publish(
        subs, tmp_path, extra_args=("--backfill",), APP_DIR=script_repo, DECISIONS_DIR=str(tmp_path / "decisions")
    )

    assert proc.returncode != 0, proc.stdout + proc.stderr
    assert "One Pace - S01E01" in proc.stdout and "FAILED to list backfill for Broken Show" in proc.stderr
    assert (_tree_snapshot(subs), _tree_snapshot(media)) == before


def _undated_corrections(*wordings):
    store = {}
    for proposed, wording in zip(("proposal A", "proposal B"), wordings, strict=True):
        decisions.record(store, "Hello world", proposed, "correct", text=wording)
        del store["decisions"][-1]["at"]
    return store


def test_agreeing_undated_corrections_check_the_published_line(tmp_path):
    ep = _record_ep(_paths(tmp_path)[0])
    _redeliver(ep, [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")])
    _save_store(_paths(tmp_path)[3], _undated_corrections("Human wording", "human wording"))

    assert _run_export(tmp_path) == 0

    assert [line["checked"] for line in _record(tmp_path)["lines"]] == [True, False]


def test_agreeing_undated_corrections_publish_an_older_text_version(tmp_path):
    import tools.export_subtitles as es

    ep = _old_text_episode(tmp_path, sidecar=_delivered_sidecar(".ass", [(0.0, 2.0, "Human wording")]))
    store = _undated_corrections("Human wording", "human wording")

    assert es.completed_episodes("One Pace", str(tmp_path), store=store) == [ep]


@pytest.mark.parametrize("wordings", [("Other wording", "Human wording"), ("Human wording", "Other wording")])
def test_disagreeing_undated_corrections_decide_nothing(tmp_path, wordings):
    import tools.export_subtitles as es

    media = _paths(tmp_path)[0]
    ep = _record_ep(media)
    _redeliver(ep, [(0.0, 2.0, "Human wording"), (3.0, 5.0, "Second line")])
    store = _undated_corrections(*wordings)
    _save_store(_paths(tmp_path)[3], store)

    assert _run_export(tmp_path) == 0
    assert not any(line["checked"] for line in _record(tmp_path)["lines"])

    old = _old_text_episode(tmp_path / "old", sidecar=_delivered_sidecar(".ass", [(0.0, 2.0, "Human wording")]))
    assert es.episode_text_changed_by_review(old, store) is False


@pytest.mark.parametrize("header", ["[V4+ Styles]", "V4+ Styles", "V4 Styles"])
def test_a_published_srt_quoting_a_style_header_parses_as_srt(header):
    import tools.export_subtitles as es

    srt = f"1\n00:00:01,000 --> 00:00:02,500\n{header}\n"

    assert es._published_cards(None, srt) == [{"start_ms": 1000, "end_ms": 2500, "text": header}]


def test_a_published_ass_that_also_looks_like_another_format_parses_as_ass():
    import tools.export_subtitles as es

    line = "see http://www.w3.org/ns/ttml"
    ass = (
        "[Script Info]\nScriptType: v4.00+\n\n"
        "[V4+ Styles]\nFormat: Name, Fontname\nStyle: Dubtitles,Arial\nStyle: Sign,Arial\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        f"Dialogue: 0,0:00:01.00,0:00:02.50,Dubtitles,,0,0,0,,{line}\n"
        "Dialogue: 0,0:00:03.00,0:00:04.00,Sign,,0,0,0,,EXIT\n"
    )

    assert es._published_cards(ass, None) == [{"start_ms": 1000, "end_ms": 2500, "text": line}]


@pytest.mark.parametrize("ass_text, srt_text", [(None, ""), (None, "garbage"), ("garbage", None)])
def test_published_text_holding_no_subtitles_is_refused_not_read_as_empty(ass_text, srt_text):
    import tools.export_subtitles as es

    with pytest.raises(ValueError):
        es._published_cards(ass_text, srt_text)


# --- the one-time backfill: one named show that has nothing published (#276) ---

_SCRIPT_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _backfill_main(tmp_path, mode, show="One Pace"):
    import tools.export_subtitles as es

    argv = ["--show", show, "--media-root", str(tmp_path / "media"), "--decisions-dir", str(tmp_path / "decisions")]
    argv += ["--out", str(tmp_path / "repo" / "subtitles"), "--manifest", str(tmp_path / "repo" / "manifest" / f"{show}.json")]
    return es.main([*argv, mode])


@pytest.mark.parametrize(
    "published",
    [
        "manifest/One Pace.json",
        "manifest/one pace.json",
        "subtitles/One Pace/Season 01/One Pace - S01E01.srt",
        "subtitles/ONE PACE/Season 01/One Pace - S01E01.ass.xz",
    ],
)
@pytest.mark.parametrize("mode", ["--backfill", "--backfill-list"])
def test_backfill_leaves_a_show_with_anything_published(tmp_path, capsys, mode, published):
    _no_stamp_episode(tmp_path / "media")
    path = tmp_path / "repo" / published
    path.parent.mkdir(parents=True)
    entry = {"show": "One Pace", "season": "Season 01", "episode_title": "One Pace - S01E01", "status": "unreviewed"}
    path.write_text(json.dumps([entry]) if published.startswith("manifest/") else "published", encoding="utf-8")
    before = _tree_snapshot(tmp_path / "repo")

    assert _backfill_main(tmp_path, mode) == 0
    out = capsys.readouterr().out
    assert "already has published" in out and "S31E01" not in out
    assert _tree_snapshot(tmp_path / "repo") == before


@pytest.mark.parametrize("mode", ["--backfill", "--backfill-list"])
def test_backfill_refuses_a_show_that_is_not_in_the_library(tmp_path, capsys, mode):
    _no_stamp_episode(tmp_path / "media")
    assert _backfill_main(tmp_path, mode, show="One Peace") == 1
    assert "no show folder" in capsys.readouterr().err
    assert not (tmp_path / "repo").exists()


def test_backfill_list_names_the_files_a_real_run_would_push_and_what_it_would_refuse(tmp_path, capsys):
    media = tmp_path / "media"
    _no_stamp_episode(media, "One Pace - S31E01 [A]")
    _no_stamp_episode(media, "One Pace - S31E01 [B]")
    empty = "[Script Info]\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    _no_stamp_episode(media, "One Pace - S31E02", ".ass", empty)
    before = _tree_snapshot(tmp_path)

    assert _backfill_main(tmp_path, "--backfill-list") == 0
    out = capsys.readouterr().out
    rows = [line.split(" | ") for line in out.splitlines() if line.startswith("One Pace | ")]
    assert len(rows) == 3
    pushed = [row for row in rows if "subtitles/One Pace/Season 31/One Pace - S31E01.srt" in row[-1]]
    assert len(pushed) == 1 and pushed[0][-2] == "unreviewed" and "One Pace - S31E01.review.json" in pushed[0][-1]
    refused = {row[1]: row for row in rows if row[-2] == "skipped"}
    assert set(refused) == {"One Pace - S31E01", "One Pace - S31E02"}
    assert "same published name" in refused["One Pace - S31E01"][2]
    assert "no dialogue" in refused["One Pace - S31E02"][2]
    assert _tree_snapshot(tmp_path) == before


def _backfill_library(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    _no_stamp_episode(media)
    (tmp_path / "decisions").mkdir()
    return bare, subs


def _run_backfill(subs, tmp_path, **env):
    env = {"APP_DIR": _SCRIPT_REPO, "DECISIONS_DIR": str(tmp_path / "decisions"), **env}
    return _run_publish(subs, tmp_path, extra_args=("--backfill",), **env)


def _publish_elsewhere(bare, tmp_path, show="One Pace"):
    other = tmp_path / "other"
    subprocess.run(["git", "clone", "-q", str(bare), str(other)], check=True)
    (other / "manifest").mkdir()
    entry = {"show": show, "season": "Season 01", "episode_title": f"{show} - S01E01", "status": "unreviewed"}
    (other / "manifest" / f"{show}.json").write_text(json.dumps([entry]), encoding="utf-8")
    # A shows table that lags behind the manifests, which a render would rewrite.
    (other / "README.md").write_text("<!-- shows-table:start -->\nstale\n<!-- shows-table:end -->\n", encoding="utf-8")
    cfg = ["-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "-C", str(other), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(other), *cfg, "commit", "-qm", "published"], check=True)
    subprocess.run(["git", "-C", str(other), "push", "-q"], check=True)


def _bare_log(bare):
    return subprocess.run(["git", "-C", str(bare), "log", "--oneline"], capture_output=True, text=True, check=True).stdout


def test_publish_backfill_apply_needs_the_shows_named(tmp_path):
    bare, subs = _backfill_library(tmp_path)
    proc = _run_backfill(subs, tmp_path, PUBLISH_APPLY="1")
    assert proc.returncode == 2 and "SHOWS" in proc.stderr
    assert _bare_log(bare).count("\n") == 1


def test_publish_backfill_apply_makes_no_commit_for_a_published_show(tmp_path):
    bare, subs = _backfill_library(tmp_path)
    _publish_elsewhere(bare, tmp_path)
    proc = _run_backfill(subs, tmp_path, PUBLISH_APPLY="1", SHOWS="One Pace")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "already has published" in proc.stdout and "pushed" not in proc.stdout
    assert _bare_log(bare).count("\n") == 2


def test_publish_backfill_apply_refuses_when_it_cannot_fetch(tmp_path):
    bare, subs = _backfill_library(tmp_path)
    bare.rename(tmp_path / "gone.git")
    proc = _run_backfill(subs, tmp_path, PUBLISH_APPLY="1", SHOWS="One Pace")
    assert proc.returncode != 0 and "cannot fetch" in proc.stderr
    assert "pushed" not in proc.stdout


def test_publish_backfill_dry_run_judges_published_by_what_git_holds_not_the_checked_out_files(tmp_path):
    bare, subs = _backfill_library(tmp_path)
    _publish_elsewhere(bare, tmp_path)
    subprocess.run(["git", "-C", str(subs), "fetch", "-q"], check=True)
    assert not (subs / "manifest").exists()
    bare.rename(tmp_path / "gone.git")  # the dry run needs no remote

    proc = _run_backfill(subs, tmp_path, SHOWS="One Pace")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "already has published" in proc.stdout and "S31E01" not in proc.stdout
    assert not (subs / "manifest").exists()


def test_publish_backfill_dry_run_reads_a_checkout_another_user_owns(tmp_path):
    """The container runs as root on the host user's checkout, so git needs safe.directory from a config file: older
    versions ignore it on the command line."""
    _bare, subs = _backfill_library(tmp_path)
    shim = tmp_path / "bin"
    shim.mkdir()
    real = shutil.which("git")
    # Stands in for an older git: a safe.directory given with -c does not count.
    (shim / "git").write_text(
        f'#!/bin/sh\ncase "$1 $2" in "-c safe.directory="*) shift 2 ;; esac\nexec {real} "$@"\n', encoding="utf-8"
    )
    (shim / "git").chmod(0o755)

    proc = _run_backfill(
        subs, tmp_path, SHOWS="One Pace", GIT_TEST_ASSUME_DIFFERENT_OWNER="1", PATH=f"{shim}:{os.environ['PATH']}"
    )

    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "One Pace - S31E01.srt" in proc.stdout
    assert not (tmp_path / ".gitconfig").exists(), "the dry run must not write the user's git config"


@pytest.mark.parametrize("given", [(), ("--out",), ("--manifest",)], ids=["neither", "out only", "manifest only"])
def test_backfill_list_refuses_to_list_what_it_cannot_check(tmp_path, capsys, given):
    """Without both it cannot tell what is published or what the export would refuse, so it lists nothing."""
    import tools.export_subtitles as es

    _no_stamp_episode(tmp_path / "media")
    argv = ["--show", "One Pace", "--media-root", str(tmp_path / "media"), "--decisions-dir", str(tmp_path / "decisions")]
    for flag in given:
        argv += [flag, str(tmp_path / "repo" / flag.strip("-"))]
    before = _tree_snapshot(tmp_path)

    with pytest.raises(SystemExit) as stopped:
        es.main([*argv, "--backfill-list"])

    said = capsys.readouterr()
    assert stopped.value.code == 2 and "--out and --manifest are required" in said.err
    assert "S31E01" not in said.out
    assert _tree_snapshot(tmp_path) == before


@pytest.mark.parametrize("candidates", [0, 1])
def test_backfill_list_has_the_files_column_when_nothing_would_be_pushed(tmp_path, capsys, candidates):
    (tmp_path / "media" / "One Pace").mkdir(parents=True)
    if candidates:
        empty = "[Script Info]\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        _no_stamp_episode(tmp_path / "media", "One Pace - S31E02", ".ass", empty)

    assert _backfill_main(tmp_path, "--backfill-list") == 0

    assert capsys.readouterr().out.splitlines()[0] == "show | episode | why | status | files"


@pytest.mark.parametrize("show", ["Room #9", "Who Goes There?", "100% Sure #?"])
def test_a_show_with_a_hash_or_question_mark_keeps_its_checked_lines_record(tmp_path, capsys, show):
    import review_record
    import tools.export_subtitles as es

    media, out = tmp_path / "media", tmp_path / "out" / "subtitles"
    manifest = tmp_path / "out" / "manifest" / f"{show}.json"
    ep = _stem(media, show, "Season 01", f"{show} - S01E01")
    _conf(ep, [{"start": 0.0, "end": 2.0, "text": "Hello world"}])
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", [(0.0, 2.0, "Hello world")]))
    argv = ["--show", show, "--media-root", str(media), "--out", str(out), "--manifest", str(manifest)]

    assert es.main([*argv, "--decisions-dir", str(tmp_path / "dec")]) == 0

    (entry,) = json.loads(manifest.read_text(encoding="utf-8"))
    assert entry["review"]["path"] == f"subtitles/{show}/Season 01/{show} - S01E01.review.json"
    data = (out.parent / entry["review"]["path"]).read_bytes()
    assert review_record.load_record(data)["episode_key"] == f"{show}/Season 01/{show} - S01E01"
    assert "no checked-lines record" not in capsys.readouterr().err
