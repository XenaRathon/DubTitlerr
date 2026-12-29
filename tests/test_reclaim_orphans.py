"""Checks for tools/reclaim_orphans.py.

Sidecar LOOKUP is by filename stem while sidecar VALIDATION is by content (size+mtime),
so an external transcoder renaming a video orphans a stamp that still describes it
perfectly. Measured on the live library 2026-08-24: 67 orphaned stamps, 46 matching a
video by size, 31 by size and mtime.

This tool renames finished output, so every test below pins a refusal rather than a
capability: what it must NOT move, when it must not run at all, and what it must leave
alone when the evidence is ambiguous.
"""

import json
import os

import pytest

import common
from tools import reclaim_orphans as ro


@pytest.fixture(autouse=True)
def _idle_pipeline(monkeypatch):
    monkeypatch.setattr(ro, "pipeline_is_live", lambda: False)


def _video(path, payload):
    with open(path, "wb") as f:
        f.write(payload)
    return path


def _orphan(tmp_path, stem_name, payload, *, mtime=None, extra=(".dubtitles.conf.json",)):
    """A stamp (plus sidecars) describing a video that no longer exists under that stem."""
    stem = str(tmp_path / stem_name)
    doc = {"size": len(payload), "mtime": mtime if mtime is not None else 1000.0, "muxed": True, "version": 4}
    with open(stem + common.STAMP_SUFFIX, "w") as f:
        json.dump(doc, f)
    for suff in extra:
        with open(stem + suff, "w") as f:
            f.write("[]")
    return stem


def test_a_renamed_identical_video_is_reclaimed(tmp_path):
    """The 31 orphans matching on size AND mtime: a plain rename, nothing rewritten."""
    payload = b"A" * 500
    new = _video(str(tmp_path / "renamed.mkv"), payload)
    os.utime(new, (1000.0, 1000.0))
    stem = _orphan(tmp_path, "old-name", payload, mtime=1000.0)

    matches = ro.find_matches(str(tmp_path))
    assert len(matches) == 1
    assert matches[0].verdict == "reclaimable"
    assert matches[0].video == new
    assert matches[0].stem == stem


def test_a_size_only_match_is_probable_not_reclaimable(tmp_path):
    """The 15 matching on size but NOT mtime -- consistent with a cp that lost its
    timestamp, and equally consistent with coincidence. A stamp records no digest of the
    original, so there is nothing to confirm identity against; re-keying these on a guess
    would point a stamp at the wrong episode. They are reported and left alone."""
    payload = b"B" * 500
    new = _video(str(tmp_path / "copied.mkv"), payload)
    os.utime(new, (9999.0, 9999.0))
    stem = _orphan(tmp_path, "old-copy", payload, mtime=1000.0)

    m = ro.find_matches(str(tmp_path))[0]
    assert m.mtime_agrees is False
    assert m.verdict == "probable"

    ro.reclaim(str(tmp_path), apply=True)
    assert os.path.exists(stem + common.STAMP_SUFFIX), "a probable match must not move by default"


def test_include_probable_opts_into_the_size_only_matches(tmp_path):
    """The operator can take the risk deliberately -- but has to say so."""
    payload = b"B" * 500
    new = _video(str(tmp_path / "copied.mkv"), payload)
    os.utime(new, (9999.0, 9999.0))
    stem = _orphan(tmp_path, "old-copy", payload, mtime=1000.0)

    ro.reclaim(str(tmp_path), apply=True, include_probable=True)

    assert not os.path.exists(stem + common.STAMP_SUFFIX)
    assert os.path.exists(str(tmp_path / "copied") + common.STAMP_SUFFIX)


def test_a_video_of_a_different_size_is_unrecoverable(tmp_path):
    """A re-encode changes the byte count, so no candidate exists at all. This is the
    honest limit of the tool: with no digest recorded at stamp time, a re-encode that
    happened to land on the SAME size would be indistinguishable from a rename, which is
    exactly why a size-only match is graded `probable` rather than acted on."""
    _video(str(tmp_path / "reencoded.mkv"), b"C" * 400)
    _orphan(tmp_path, "old-reencode", b"D" * 500, mtime=1000.0)

    m = ro.find_matches(str(tmp_path))[0]
    assert m.video is None
    assert m.verdict == "unrecoverable"


def test_two_orphans_matching_one_video_reclaim_neither(tmp_path):
    payload = b"E" * 500
    _video(str(tmp_path / "one.mkv"), payload)
    _orphan(tmp_path, "orphan-a", payload)
    _orphan(tmp_path, "orphan-b", payload)

    assert [m.verdict for m in ro.find_matches(str(tmp_path))] == ["ambiguous", "ambiguous"]


def test_one_orphan_matching_two_videos_reclaims_neither(tmp_path):
    """The mirror of the case above, which the spec's edge list originally missed."""
    payload = b"F" * 500
    _video(str(tmp_path / "twin-1.mkv"), payload)
    _video(str(tmp_path / "twin-2.mkv"), payload)
    _orphan(tmp_path, "orphan-twin", payload)

    assert ro.find_matches(str(tmp_path))[0].verdict == "ambiguous"


def test_dry_run_changes_nothing(tmp_path):
    payload = b"G" * 500
    v = _video(str(tmp_path / "renamed.mkv"), payload)
    os.utime(v, (1000.0, 1000.0))
    stem = _orphan(tmp_path, "old-name", payload)
    before = sorted(os.listdir(tmp_path))

    ro.reclaim(str(tmp_path), apply=False)

    assert sorted(os.listdir(tmp_path)) == before
    assert os.path.exists(stem + common.STAMP_SUFFIX)


def test_apply_rekeys_the_whole_sidecar_set(tmp_path):
    payload = b"H" * 500
    v = _video(str(tmp_path / "renamed.mkv"), payload)
    os.utime(v, (1000.0, 1000.0))
    stem = _orphan(
        tmp_path,
        "old-name",
        payload,
        extra=(".dubtitles.conf.json", ".dubtitles.qc.json", common.WORDS_SUFFIX),
    )

    ro.reclaim(str(tmp_path), apply=True)

    new_stem = str(tmp_path / "renamed")
    for suff in (common.STAMP_SUFFIX, ".dubtitles.conf.json", ".dubtitles.qc.json", common.WORDS_SUFFIX):
        assert os.path.exists(new_stem + suff), f"{suff} not re-keyed"
        assert not os.path.exists(stem + suff), f"{suff} left behind at the old stem"


def test_apply_never_moves_the_markers(tmp_path):
    """.fail is a poison marker for THAT stem, .stale is parked output, .muxtmp.mkv is an
    in-flight mux. Moving any of them onto a live stem would corrupt state rather than
    recover it."""
    payload = b"I" * 500
    v = _video(str(tmp_path / "renamed.mkv"), payload)
    os.utime(v, (1000.0, 1000.0))
    stem = _orphan(tmp_path, "old-name", payload, extra=(".dubtitles.fail", ".eng.dubtitles.srt.stale"))

    ro.reclaim(str(tmp_path), apply=True)

    assert os.path.exists(stem + ".dubtitles.fail"), ".fail must not follow the rename"
    assert os.path.exists(stem + ".eng.dubtitles.srt.stale"), ".stale must not follow the rename"


def test_apply_never_deletes_anything(tmp_path):
    """Unrecoverable orphans are REPORTED, never cleaned up: the stamp is the only record
    that the episode was ever processed."""
    _video(str(tmp_path / "reencoded.mkv"), b"J" * 500)
    stem = _orphan(tmp_path, "old-name", b"K" * 500)

    ro.reclaim(str(tmp_path), apply=True)

    assert os.path.exists(stem + common.STAMP_SUFFIX)


def test_apply_refuses_while_the_pipeline_is_live(tmp_path, monkeypatch, capsys):
    """generate and mux write and delete exactly the files this renames. A re-key racing
    a live mux re-creates the silent-corruption class this whole epic is about."""
    payload = b"L" * 500
    v = _video(str(tmp_path / "renamed.mkv"), payload)
    os.utime(v, (1000.0, 1000.0))
    stem = _orphan(tmp_path, "old-name", payload)
    monkeypatch.setattr(ro, "pipeline_is_live", lambda: True)

    ro.reclaim(str(tmp_path), apply=True)

    assert "REFUSING: a pipeline process is running" in capsys.readouterr().out
    assert os.path.exists(stem + common.STAMP_SUFFIX), "re-keyed despite a live pipeline"


def test_a_stamp_whose_video_still_exists_is_not_an_orphan(tmp_path):
    payload = b"M" * 500
    v = _video(str(tmp_path / "present.mkv"), payload)
    os.utime(v, (1000.0, 1000.0))
    _orphan(tmp_path, "present", payload, mtime=1000.0)

    assert ro.find_matches(str(tmp_path)) == []


def test_a_stamp_whose_upper_case_video_still_exists_is_not_an_orphan(tmp_path):
    payload = b"N" * 500
    video = _video(str(tmp_path / "present.MKV"), payload)
    os.utime(video, (1000.0, 1000.0))
    _orphan(tmp_path, "present", payload, mtime=1000.0)

    assert ro.find_matches(str(tmp_path)) == []


def test_a_renamed_upper_case_video_is_reclaimed(tmp_path):
    payload = b"O" * 500
    new = _video(str(tmp_path / "renamed.MKV"), payload)
    os.utime(new, (1000.0, 1000.0))
    _orphan(tmp_path, "old-name", payload, mtime=1000.0)

    matches = ro.find_matches(str(tmp_path))

    assert len(matches) == 1
    assert matches[0].verdict == "reclaimable"
    assert matches[0].video == new


# --- #389: the delivered subtitle follows the rename; a refusal is not a success ---------------------------------------


@pytest.mark.parametrize("suffix", [".eng.dubtitles", ".en"])
def test_the_delivered_subtitle_follows_the_rename_and_stays_owned(tmp_path, monkeypatch, suffix):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setenv("OUTPUT_SUFFIX", suffix)
    old = str(tmp_path / "old-name")
    video = _video(str(tmp_path / "old-name.mkv"), b"P" * 500)
    with open(old + suffix + ".srt", "w") as f:
        f.write("delivered")
    with open(old + common.DELIVERED_COPY_SUFFIX, "w") as f:
        f.write("delivered")
    common.write_stamp(old + common.STAMP_SUFFIX, video, mode="sidecar", sidecar="old-name" + suffix + ".srt")
    os.rename(video, str(tmp_path / "new-name.mkv"))
    new = str(tmp_path / "new-name")

    ro.reclaim(str(tmp_path), apply=True)

    stamp = common.read_stamp(new + common.STAMP_SUFFIX)
    assert common.delivered_sidecar_paths(new, stamp) == [new + suffix + ".srt"]
    assert os.path.exists(new + common.DELIVERED_COPY_SUFFIX)
    assert not [n for n in os.listdir(tmp_path) if n.startswith("old-name")]


def test_a_taken_sidecar_name_is_not_overwritten_and_the_stamp_is_not_repointed(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    old = str(tmp_path / "old-name")
    video = _video(str(tmp_path / "old-name.mkv"), b"Q" * 500)
    with open(old + ".en.srt", "w") as f:
        f.write("delivered")
    common.write_stamp(old + common.STAMP_SUFFIX, video, mode="sidecar", sidecar="old-name.en.srt")
    os.rename(video, str(tmp_path / "new-name.mkv"))
    new = str(tmp_path / "new-name")
    with open(new + ".en.srt", "w") as f:
        f.write("somebody else's")

    ro.reclaim(str(tmp_path), apply=True)

    with open(new + ".en.srt") as f:
        assert f.read() == "somebody else's"
    assert os.path.exists(old + ".en.srt")
    assert common.read_stamp(new + common.STAMP_SUFFIX)["sidecar"] == "old-name.en.srt"
    assert "old-name.en.srt" in capsys.readouterr().out


def test_a_refused_run_exits_non_zero_and_claims_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(ro, "pipeline_is_live", lambda: True)
    monkeypatch.setattr("sys.argv", ["reclaim_orphans.py", "--apply", str(tmp_path)])

    assert ro.main() != 0

    out = capsys.readouterr().out
    assert "REFUSING" in out and "APPLIED" not in out
