"""#276: a dot folder with no TVDB tag (a recycle bin) is not a show, and nothing in it is published."""

import json
import os
import subprocess
from pathlib import Path

import pytest

import common
from tests.test_export_subtitles import _mark_finished_sidecar, _run_publish, _seeded_checkout

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HIDDEN = ".recycle"


def _episode(media, *parts, stamped=False):
    """A publishable episode: a finished sidecar for the backfill, or a stamp for the scheduled run."""
    ep = media.joinpath(*parts)
    ep.parent.mkdir(parents=True, exist_ok=True)
    stem = str(ep)
    Path(stem + ".mkv").write_bytes(b"x")
    Path(stem + common.output_suffix() + ".srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nOur sidecar\n", encoding="utf-8")
    if stamped:
        common.write_stamp(
            stem + common.STAMP_SUFFIX, stem + ".mkv", mode="sidecar", sidecar=ep.name + common.output_suffix() + ".srt"
        )
    else:
        _mark_finished_sidecar(stem)
    return stem


def _publish(tmp_path, subs, *args, **env):
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    proc = _run_publish(subs, tmp_path, extra_args=args, APP_DIR=REPO, DECISIONS_DIR=str(decisions_dir), **env)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc


def _remote_files(bare):
    return subprocess.run(
        ["git", "-C", str(bare), "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True, check=True
    ).stdout.splitlines()


def test_backfill_list_leaves_out_a_hidden_folder_and_keeps_a_hash_folder(tmp_path):
    _, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    _episode(media, HIDDEN, "Season 01", "Binned - S01E01")
    _episode(media, "#Invented Show", "Season 01", "Invented - S01E01")

    proc = _publish(tmp_path, subs, "--backfill")

    assert "Invented - S01E01" in proc.stdout
    assert "Binned" not in proc.stdout
    assert HIDDEN not in proc.stdout + proc.stderr


def test_a_real_backfill_named_a_hidden_folder_publishes_nothing_and_says_so(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    _episode(tmp_path / "media", HIDDEN, "Season 01", "Binned - S01E01")

    proc = _publish(tmp_path, subs, "--backfill", PUBLISH_APPLY="1", SHOWS=HIDDEN)

    assert _remote_files(bare) == ["README.md"]
    assert "hidden folder" in proc.stdout + proc.stderr


def test_the_scheduled_publisher_does_not_walk_a_hidden_folder(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    media = tmp_path / "media"
    _episode(media, HIDDEN, "Season 01", "Binned - S01E01", stamped=True)
    _episode(media, "#Invented Show", "Season 01", "Invented - S01E01", stamped=True)

    proc = _publish(tmp_path, subs, PUBLISH_APPLY="1")

    files = _remote_files(bare)
    assert "subtitles/#Invented Show/Season 01/Invented - S01E01.srt" in files
    assert not [name for name in files if HIDDEN in name]
    assert "Binned" not in proc.stdout
    assert HIDDEN not in proc.stdout + proc.stderr


def test_a_hidden_folder_inside_a_show_is_not_walked_for_completed_episodes(tmp_path):
    import tools.export_subtitles as es

    kept = _episode(tmp_path, "Invented Show", "Season 01", "Invented - S01E01", stamped=True)
    _episode(tmp_path, "Invented Show", HIDDEN, "Invented - S01E02", stamped=True)

    assert es.completed_episodes("Invented Show", str(tmp_path)) == [kept]


def test_a_hidden_folder_inside_a_show_is_not_walked_for_the_backfill(tmp_path):
    import tools.export_subtitles as es

    _episode(tmp_path, "Invented Show", "Season 01", "Invented - S01E01")
    _episode(tmp_path, "Invented Show", HIDDEN, "Invented - S01E02")

    rows = es.backfill_candidates("Invented Show", str(tmp_path), stream_probe=lambda video: [])

    assert [row["episode"] for row in rows] == ["Invented - S01E01"]


def test_a_library_that_sits_under_a_dot_folder_is_still_walked(tmp_path):
    import tools.export_subtitles as es

    media = tmp_path / ".mounts" / "media"
    kept = _episode(media, "Invented Show", "Season 01", "Invented - S01E01", stamped=True)

    assert es.completed_episodes("Invented Show", str(media)) == [kept]


# A dot folder with a TVDB tag is a real show, such as the .hack series (#276).
TAGGED = ".invented Sign (2002) {tvdb-1}"
# Such a library names its episodes after the series, so the files start with a dot too.
TAGGED_EP = ".invented Sign (2002) - S01E01"


def test_backfill_list_and_a_real_backfill_keep_a_tagged_dot_show(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    _episode(tmp_path / "media", TAGGED, "Season 01", TAGGED_EP)

    listed = _publish(tmp_path, subs, "--backfill")
    assert TAGGED_EP in listed.stdout

    _publish(tmp_path, subs, "--backfill", PUBLISH_APPLY="1", SHOWS=TAGGED)
    assert f"subtitles/{TAGGED}/Season 01/{TAGGED_EP}.srt" in _remote_files(bare)


def test_the_scheduled_publisher_publishes_a_tagged_dot_show(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    _episode(tmp_path / "media", TAGGED, "Season 01", TAGGED_EP, stamped=True)

    _publish(tmp_path, subs, PUBLISH_APPLY="1")

    files = _remote_files(bare)
    assert f"subtitles/{TAGGED}/Season 01/{TAGGED_EP}.srt" in files
    assert f"manifest/{TAGGED}.json" in files
    manifest = subprocess.run(
        ["git", "-C", str(bare), "show", f"HEAD:manifest/{TAGGED}.json"], capture_output=True, text=True, check=True
    ).stdout
    assert [entry["episode_title"] for entry in json.loads(manifest)] == [TAGGED_EP]


def test_a_tagged_dot_folder_inside_a_show_is_walked(tmp_path):
    import tools.export_subtitles as es

    kept = _episode(tmp_path, "Invented Show", ".specials {tvdb-2}", "Invented - S00E01", stamped=True)

    assert es.completed_episodes("Invented Show", str(tmp_path)) == [kept]


@pytest.mark.parametrize("folder", [".recycle {tvdb-}", ".recycle {tvdb-1x}", ".recycle tvdb-1"])
def test_a_dot_folder_without_a_whole_tag_stays_hidden(tmp_path, folder):
    _, subs = _seeded_checkout(tmp_path)
    _episode(tmp_path / "media", folder, "Season 01", "Binned - S01E01")

    listed = _publish(tmp_path, subs, "--backfill")
    assert "Binned" not in listed.stdout
    assert folder not in listed.stdout + listed.stderr

    named = _publish(tmp_path, subs, "--backfill", SHOWS=folder)
    assert "Binned" not in named.stdout
    assert "hidden folder, skipped" in named.stdout
