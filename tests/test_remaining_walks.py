"""The review page, review apply, arc discovery and the signs merge skip what every library walk skips (#525)."""

import sys

import pytest
from test_skip_recycle_folders import KEPT, SKIPPED

import common
import dub_signs_merge
import glossary
import glossary_verify
import review_apply
import review_server

FOLDERS = [*SKIPPED, *KEPT]


@pytest.fixture(autouse=True)
def _plain_library(monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setattr(common, "_reported_skips", set())


def _tree(root, filename):
    """One ``filename`` per folder; ``{}`` in it is the folder's number."""
    for n, folder in enumerate(FOLDERS, 1):
        d = root / folder
        d.mkdir(parents=True)
        (d / filename.format(n)).write_text("[]")


def _folders(paths):
    return sorted(str(p).split("/")[-2] for p in paths)


def _assert_reported(out, root):
    """A skipped folder is named, so review work in it does not vanish silently; Synology's thumbnail folders are not."""
    for folder in SKIPPED:
        assert (f"{root / folder}:" in out) is (folder != "@eaDir"), folder
    for folder in KEPT:
        assert f"{root / folder}:" not in out


def test_the_review_page_lists_no_episode_in_a_skipped_folder(tmp_path, monkeypatch, capsys):
    _tree(tmp_path, "ep" + review_server.CONF_SUFFIX)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])

    stems, _missing = review_server._walk_library()

    assert _folders(stems) == sorted(KEPT)
    _assert_reported(capsys.readouterr().out, tmp_path)

    review_server._walk_library()  # the warm thread walks again and again: each folder is named once
    assert capsys.readouterr().out == ""


def test_the_apply_sweep_takes_no_episode_from_a_skipped_folder(tmp_path, capsys):
    _tree(tmp_path, "ep" + review_apply.CONF_SUFFIX)

    assert _folders(review_apply._walk(str(tmp_path))) == sorted(KEPT)
    _assert_reported(capsys.readouterr().out, tmp_path)


def test_the_waiting_pickup_takes_no_episode_from_a_skipped_folder(tmp_path, monkeypatch, capsys):
    _tree(tmp_path, "ep" + review_apply.SRT_SUFFIX)
    seen = []
    monkeypatch.setattr(review_apply, "waiting_state", lambda stem, root: seen.append(stem) or "done")

    review_apply.queue_waiting(str(tmp_path))

    assert _folders(seen) == sorted(KEPT)
    _assert_reported(capsys.readouterr().out, tmp_path)


def test_the_signs_merge_takes_no_srt_from_a_skipped_folder(tmp_path, monkeypatch, capsys):
    _tree(tmp_path, "ep" + dub_signs_merge.SUFFIX)
    seen = []
    monkeypatch.setattr(dub_signs_merge, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(dub_signs_merge, "process_one", lambda srt: seen.append(srt) or "merged")
    monkeypatch.setattr(sys, "argv", ["dub_signs_merge.py"])

    dub_signs_merge.main()

    assert _folders(seen) == sorted(KEPT)
    _assert_reported(capsys.readouterr().out, tmp_path)


def test_a_file_or_folder_named_explicitly_is_still_processed(tmp_path, monkeypatch):
    hidden = tmp_path / ".hidden show"
    hidden.mkdir()
    (hidden / ("ep" + review_apply.CONF_SUFFIX)).write_text("[]")
    assert review_apply._walk(str(hidden)) == [str(hidden / "ep")]

    seen = []
    monkeypatch.setattr(dub_signs_merge, "process_one", lambda srt: seen.append(srt) or "merged")
    monkeypatch.setattr(sys, "argv", ["dub_signs_merge.py", str(tmp_path / "#recycle" / "ep.eng.dubtitles.srt")])
    dub_signs_merge.main()
    assert seen == [str(tmp_path / "#recycle" / "ep.eng.dubtitles.srt")]


def test_arc_names_come_from_no_skipped_folder(tmp_path, monkeypatch):
    _tree(tmp_path, "season.nfo")
    monkeypatch.setattr(glossary, "arc_for", lambda video: video.split("/")[-2])

    assert glossary_verify.arcs_in_show(str(tmp_path)) == sorted(KEPT)


def test_wiki_scopes_come_from_no_skipped_folder(tmp_path):
    _tree(tmp_path, "Show S{:02d}E01.mkv")

    scopes = glossary_verify.scopes_in_show({"rung": "season_page"}, str(tmp_path))

    assert [s["season"] for s in scopes] == [n for n, folder in enumerate(FOLDERS, 1) if folder in KEPT]
