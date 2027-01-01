"""mux.sub_source must look where the subtitle writers put the file (XenaRathon/DubTitlerr#105).

generate.py (the .srt), repair.py (the rewritten .srt) and dub_signs_merge.py (the .ass) all write through ``common.out_for``,
which redirects a MEDIA_ROOT path onto OUTPUT_ROOT when that is set. mux used to test the raw ``stem + suffix`` beside the video,
so with OUTPUT_ROOT on another tree it never found the subtitle and every episode came back "no-sub".
"""

import json
import os
import re
import sys
import types

import pytest

if "faster_whisper" not in sys.modules:
    _fake = types.ModuleType("faster_whisper")
    _fake.WhisperModel = lambda *a, **k: object()
    sys.modules["faster_whisper"] = _fake

import common  # noqa: E402
import generate  # noqa: E402
import mux  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRT, ASS = mux.SRT_SUFFIX, mux.ASS_SUFFIX


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A media tree and a separate output tree (not a view of the same mergerfs), with OUTPUT_ROOT set."""
    media, out = tmp_path / "media", tmp_path / "out"
    (media / "Show" / "Season 1").mkdir(parents=True)
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    for k in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        monkeypatch.delenv(k, raising=False)
    video = media / "Show" / "Season 1" / "ep1.mkv"
    video.write_bytes(b"video")
    return types.SimpleNamespace(media=media, out=out, video=str(video), stem=str(video)[: -len(".mkv")])


def _write_like_a_writer(stem, suffix, text="1\n00:00:01,000 --> 00:00:02,000\nHello.\n"):
    """What generate/repair/dub_signs_merge do: write the file at out_for(stem + suffix)."""
    path = common.out_for(stem + suffix)
    with open(path, "w") as f:
        f.write(text)
    return path


def test_the_output_tree_really_differs_from_the_media_tree(tree):
    p = _write_like_a_writer(tree.stem, SRT)
    assert p.startswith(str(tree.out)) and not os.path.exists(tree.stem + SRT)


def test_sub_source_finds_the_srt_generate_wrote_under_output_root(tree):
    """The real writer: generate.text_stages renders the srt through out_for."""
    words = [
        {"text": w, "start": i * 0.4, "end": i * 0.4 + 0.35, "prob": 0.9, "seg": 0}
        for i, w in enumerate("We went to Alabasta.".split())
    ]
    segments = [{"start": 0.0, "end": 1.5, "no_speech_prob": 0.01}]
    import qc

    assert generate.text_stages(tree.stem, words, segments, 30.0, qc.Recorder(), tree.stem + ".dubtitles.fail") == "ok"
    written = common.out_path(tree.stem + SRT)
    assert os.path.exists(written) and not os.path.exists(tree.stem + SRT)
    assert mux.sub_source(tree.stem) == written


def test_sub_source_finds_the_ass_dub_signs_merge_wrote_under_output_root(tree):
    written = _write_like_a_writer(tree.stem, ASS)
    assert mux.sub_source(tree.stem) == written


def test_sub_source_finds_the_srt_repair_rewrote_under_output_root(tree):
    written = _write_like_a_writer(tree.stem, SRT)
    assert mux.sub_source(tree.stem) == written


def test_the_ass_is_still_preferred_over_the_srt(tree):
    _write_like_a_writer(tree.stem, SRT)
    ass = _write_like_a_writer(tree.stem, ASS)
    assert mux.sub_source(tree.stem) == ass


def test_sub_source_is_none_when_nothing_was_written(tree):
    assert mux.sub_source(tree.stem) is None


@pytest.mark.parametrize("module", ["generate.py", "repair.py", "dub_signs_merge.py"])
def test_each_writer_still_writes_its_subtitle_through_out_for(module):
    """The premise of the fix: if a writer stopped using out_for, sub_source's out_path lookup would be wrong for it."""
    src = open(os.path.join(REPO, module)).read()
    assert re.search(r"out_for\((stem \+ \S*dubtitles\.(ass|srt)\"|stem \+ SUFFIX|srt\))", src), module


def test_with_output_root_empty_nothing_changes(tree, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    assert mux.sub_source(tree.stem) is None
    srt = _write_like_a_writer(tree.stem, SRT)
    assert srt == tree.stem + SRT and mux.sub_source(tree.stem) == tree.stem + SRT
    ass = _write_like_a_writer(tree.stem, ASS)
    assert mux.sub_source(tree.stem) == ass == tree.stem + ASS


def test_a_path_outside_media_root_is_not_redirected(tree, tmp_path):
    other = str(tmp_path / "elsewhere" / "ep")
    os.makedirs(os.path.dirname(other))
    open(other + SRT, "w").write("x")
    assert mux.sub_source(other) == other + SRT


def test_sidecar_delivery_moves_the_subtitle_from_output_root_to_beside_the_video(tree, monkeypatch):
    src = _write_like_a_writer(tree.stem, SRT)
    common.write_pending(tree.stem, tree.video)  # generate proves fresh work with the pending marker (#279)
    monkeypatch.setattr(mux.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no subprocess")))
    assert mux.process(tree.video, apply=True) == "sidecar"
    assert os.path.exists(tree.stem + SRT), "delivered beside the video"
    assert not os.path.exists(src), "the output-root copy is gone"
    assert common.stamp_valid(common.read_stamp(tree.stem + common.STAMP_SUFFIX), tree.video)


def test_sidecar_delivery_survives_a_cross_device_move(tree, monkeypatch):
    """OUTPUT_ROOT on another filesystem: os.replace raises EXDEV, so the move must fall back to copy + replace."""
    src = _write_like_a_writer(tree.stem, SRT)
    common.write_pending(tree.stem, tree.video)
    real = os.replace

    def replace(a, b):
        if a == src:
            raise OSError(18, "Invalid cross-device link")
        return real(a, b)

    monkeypatch.setattr(mux.os, "replace", replace)
    assert mux.process(tree.video, apply=True) == "sidecar"
    assert open(tree.stem + SRT).read().startswith("1\n00:00:01,000")
    assert not os.path.exists(src)
    assert not [f for f in os.listdir(os.path.dirname(tree.video)) if f.endswith(".tmp")]


def test_mux_mode_cleanup_removes_the_output_root_subtitles_too(tree):
    for suf in (ASS, SRT, ASS + ".part"):
        _write_like_a_writer(tree.stem, suf)
    mux.drop_built_subtitles(tree.stem)
    assert not [f for _d, _s, fs in os.walk(tree.out) for f in fs]


def test_mux_process_reports_no_sub_only_when_there_is_none(tree, monkeypatch):
    assert mux.process(tree.video, apply=True) == "no-sub"
    _write_like_a_writer(tree.stem, SRT)
    common.write_pending(tree.stem, tree.video)
    assert mux.process(tree.video, apply=True) == "sidecar"


# --- the other readers of what the writers put under OUTPUT_ROOT ---------------------------------------------------------


def _conf(stem, cards=None):
    path = common.out_for(stem + ".dubtitles.conf.json")
    with open(path, "w") as f:
        json.dump(cards or [{"start": 1.0, "end": 2.0, "text": "Hello there."}], f)
    return path


def test_review_server_discovers_episodes_whose_conf_json_is_under_output_root(tree, monkeypatch):
    import review_server

    monkeypatch.setattr(review_server, "ROOTS", [str(tree.media)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    _conf(tree.stem)
    assert review_server.known_stems() == [tree.stem]  # the MEDIA path, the key every route and unresolved.py use


def test_review_server_lists_a_stem_once_when_conf_json_is_in_both_trees(tree, monkeypatch):
    import review_server

    monkeypatch.setattr(review_server, "ROOTS", [str(tree.media)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    _conf(tree.stem)
    open(tree.stem + ".dubtitles.conf.json", "w").write("[]")
    assert review_server.known_stems() == [tree.stem]


def test_review_server_unchanged_with_output_root_empty(tree, monkeypatch):
    import review_server

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setattr(review_server, "ROOTS", [str(tree.media)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    _conf(tree.stem)
    assert review_server.known_stems() == [tree.stem]
    assert os.path.exists(tree.stem + ".dubtitles.conf.json")


def test_publish_export_reads_the_conf_json_from_output_root(tree):
    from tools import export_subtitles

    _conf(tree.stem)
    assert "Hello there." in [card["text"] for card in export_subtitles._episode_cards(tree.stem)]


def test_publish_export_unchanged_with_output_root_empty(tree, monkeypatch):
    from tools import export_subtitles

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    _conf(tree.stem)
    assert "Hello there." in [card["text"] for card in export_subtitles._episode_cards(tree.stem)]
