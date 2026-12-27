"""#48 follow-ups (PR #95, critic I1/I2): the three places that still used raw `stem + suffix` paths for sidecars written
through out_for().

With OUTPUT_ROOT set, an out_for() write lands under OUTPUT_ROOT, not next to the video. So:
- generate.park_stale_sidecars must park each such sidecar where its writer put it;
- tools/reclaim_orphans.py must re-key each one there when a video is renamed;
- common.clear_stage must not create a directory under OUTPUT_ROOT when there is nothing to clear.

The sidecars that are raw on both sides (the stamp, mux.log, .dubtitles.fail) keep their raw paths, and nothing changes
when OUTPUT_ROOT is empty.
"""

import json
import os
import sys
import types

import pytest

import common

# generate.py imports faster_whisper at module scope; the CUDA stack need not be in the dev venv.
if "faster_whisper" not in sys.modules:
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        sys.modules["faster_whisper"] = types.SimpleNamespace(WhisperModel=object)
import generate  # noqa: E402
from tools import reclaim_orphans as ro  # noqa: E402

OLD, STAMPED, NEW = 1_000_000.0, 2_000_000.0, 3_000_000.0
# every sidecar generate parks; all five are written through out_for() (generate.py, repair.py, dub_signs_merge.py)
PARKED = generate.SIDECAR_SUFFIXES


@pytest.fixture
def roots(tmp_path, monkeypatch):
    """MEDIA_ROOT and OUTPUT_ROOT as two separate temp dirs (no mergerfs view joining them)."""
    media, out = tmp_path / "media", tmp_path / "out"
    media.mkdir()
    out.mkdir()
    # read at import time, so patch the module, not the environment
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    return media, out


@pytest.fixture
def no_output_root(tmp_path, monkeypatch):
    media = tmp_path / "media"
    media.mkdir()
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    return media


def _write(path, text="x", mtime=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def _stamp(stem, mtime=STAMPED, **doc):
    return _write(stem + common.STAMP_SUFFIX, json.dumps({"muxed": True, **doc}), mtime)


# 1. park_stale_sidecars ------------------------------------------------------------------------------------------------
def test_park_moves_each_sidecar_where_its_writer_put_it_under_output_root(roots):
    media, out = roots
    stem = str(media / "Show" / "Season 1" / "ep01")
    _stamp(stem)
    for s in PARKED:
        _write(common.out_for(stem + s), mtime=OLD)
    assert os.path.exists(common.out_path(stem + generate.QC_SUFFIX))
    assert not os.path.exists(stem + generate.QC_SUFFIX)  # the writer's path is not the raw one

    generate.park_stale_sidecars(stem)

    for s in PARKED:
        at = common.out_path(stem + s)
        assert at.startswith(str(out))
        assert os.path.exists(at + generate.STALE_SUFFIX), f"{s} not parked"
        assert not os.path.exists(at), f"{s} left where mux reads it"
    assert os.path.exists(stem + common.STAMP_SUFFIX)  # the stamp is raw on both sides and never parked


def test_park_leaves_this_runs_newer_sidecars_under_output_root(roots):
    media, _ = roots
    stem = str(media / "Show" / "ep02")
    _stamp(stem)
    video = _write(stem + ".mkv", "video")
    common.write_pending(stem, video)
    qc = _write(common.out_for(stem + generate.QC_SUFFIX), mtime=NEW)
    generate.park_stale_sidecars(stem)
    assert os.path.exists(qc) and not os.path.exists(qc + generate.STALE_SUFFIX)


def test_park_still_parks_a_leftover_at_the_raw_path_under_output_root(roots):
    """A copy at the raw path (written before OUTPUT_ROOT was set) is as stale as the redirected one."""
    media, _ = roots
    stem = str(media / "Show" / "ep03")
    _stamp(stem)
    raw = _write(stem + generate.QC_SUFFIX, mtime=OLD)
    redirected = _write(common.out_for(stem + generate.QC_SUFFIX), mtime=OLD)
    generate.park_stale_sidecars(stem)
    for p in (raw, redirected):
        assert os.path.exists(p + generate.STALE_SUFFIX) and not os.path.exists(p)


def test_park_without_output_root_is_unchanged(no_output_root):
    stem = str(no_output_root / "Show" / "ep04")
    _stamp(stem)
    for s in PARKED:
        _write(stem + s, mtime=OLD)
    newer = _write(stem + ".dubtitles.fail", mtime=OLD)  # not a parked suffix: stays
    generate.park_stale_sidecars(stem)
    for s in PARKED:
        assert os.path.exists(stem + s + generate.STALE_SUFFIX) and not os.path.exists(stem + s)
    assert os.path.exists(newer)
    assert sorted(os.listdir(no_output_root / "Show")) == sorted(
        ["ep04" + common.STAMP_SUFFIX, "ep04.dubtitles.fail"] + ["ep04" + s + generate.STALE_SUFFIX for s in PARKED]
    )


# 2. reclaim_orphans re-key ---------------------------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def _idle_pipeline(monkeypatch):
    monkeypatch.setattr(ro, "pipeline_is_live", lambda: False)


OUT_FOR_WRITTEN = (
    common.WORDS_SUFFIX,
    ".dubtitles.conf.json",
    ".dubtitles.qc.json",
    common.REPAIR_SUMMARY_SUFFIX,
    ".dubtitles.unresolved.jsonl",
    ".eng.dubtitles.srt",
    ".eng.dubtitles.ass",
)
RAW_BOTH_SIDES = (common.STAMP_SUFFIX, ".dubtitles.mux.log")


def _renamed(media, payload=b"V" * 500):
    """A stamp at old-name describing a video that now lives as renamed.mkv, in another season folder."""
    video = _write(str(media / "Show" / "Season 2" / "renamed.mkv"))
    with open(video, "wb") as f:
        f.write(payload)
    os.utime(video, (1000.0, 1000.0))
    old = str(media / "Show" / "Season 1" / "old-name")
    _write(old + common.STAMP_SUFFIX, json.dumps({"size": len(payload), "mtime": 1000.0, "muxed": True, "version": 4}))
    return old, os.path.splitext(video)[0]


def test_rekey_moves_out_for_sidecars_at_their_writers_paths_under_output_root(roots):
    media, out = roots
    old, new = _renamed(media)
    for s in OUT_FOR_WRITTEN:
        _write(common.out_for(old + s))
    _write(old + ".dubtitles.mux.log")

    ro.reclaim(str(media), apply=True)

    for s in OUT_FOR_WRITTEN:
        assert os.path.exists(common.out_path(new + s)), f"{s} not re-keyed under OUTPUT_ROOT"
        assert not os.path.exists(common.out_path(old + s)), f"{s} left at the old stem"
        assert common.out_path(new + s).startswith(str(out))
    for s in RAW_BOTH_SIDES:
        assert os.path.exists(new + s) and not os.path.exists(old + s), f"{s} (raw) not re-keyed"


def test_rekey_under_output_root_never_overwrites_and_never_moves_markers(roots):
    media, _ = roots
    old, new = _renamed(media)
    _write(common.out_for(old + ".dubtitles.qc.json"), "old")
    live = _write(common.out_for(new + ".dubtitles.qc.json"), "live")
    fail = _write(old + ".dubtitles.fail")
    ro.reclaim(str(media), apply=True)
    with open(live) as f:
        assert f.read() == "live"
    assert os.path.exists(common.out_path(old + ".dubtitles.qc.json"))
    assert os.path.exists(fail) and not os.path.exists(new + ".dubtitles.fail")


def test_rekey_without_output_root_is_unchanged(no_output_root):
    old, new = _renamed(no_output_root)
    for s in OUT_FOR_WRITTEN + (".dubtitles.mux.log",):
        _write(old + s)
    ro.reclaim(str(no_output_root), apply=True)
    for s in OUT_FOR_WRITTEN + RAW_BOTH_SIDES:
        assert os.path.exists(new + s) and not os.path.exists(old + s), s


def test_a_dry_run_under_output_root_creates_nothing(roots):
    media, out = roots
    old, _ = _renamed(media)
    _write(common.out_for(old + ".dubtitles.qc.json"))
    before = sorted(str(p) for p in out.rglob("*"))
    ro.reclaim(str(media), apply=False)
    assert sorted(str(p) for p in out.rglob("*")) == before


# 3. clear_stage --------------------------------------------------------------------------------------------------------
def test_clear_stage_creates_no_directory_when_there_is_nothing_to_clear(roots):
    media, out = roots
    stem = str(media / "Show" / "Season 9" / "ep01")
    common.clear_stage(stem, "mux")
    assert not os.path.exists(os.path.dirname(common.out_path(stem + common.STAGES_SUFFIX)))
    assert list(out.iterdir()) == []


def test_clear_stage_clears_the_record_where_write_stage_put_it(roots):
    media, _ = roots
    stem = str(media / "Show" / "ep02")
    common.write_stage(stem, "repair", "ok")
    common.write_stage(stem, "mux", "unwritable")
    common.clear_stage(stem, "mux")
    assert common.read_stages(stem).keys() == {"repair"}
    assert not os.path.exists(stem + common.STAGES_SUFFIX)  # nothing raw was created either


def test_clear_stage_without_output_root_is_unchanged(no_output_root):
    stem = str(no_output_root / "Show" / "ep03")
    os.makedirs(os.path.dirname(stem))
    common.clear_stage(stem, "mux")  # no sidecar: a no-op that creates nothing
    assert os.listdir(no_output_root / "Show") == []
    common.write_stage(stem, "repair", "ok")
    common.write_stage(stem, "mux", "unwritable")
    common.clear_stage(stem, "mux")
    with open(stem + common.STAGES_SUFFIX) as f:
        assert json.load(f).keys() == {"repair"}


# round 2: parked_sidecars / drop_parked_sidecars find and drop what park_stale_sidecars parked ---------------------------
@pytest.mark.parametrize("suffix", PARKED)
def test_park_find_and_drop_agree_under_output_root(roots, suffix):
    media, _ = roots
    stem = str(media / "Show" / "Season 1" / "ep10")
    _stamp(stem)
    at_writer = _write(common.out_for(stem + suffix), mtime=OLD)
    generate.park_stale_sidecars(stem)
    assert os.path.exists(at_writer + generate.STALE_SUFFIX)

    assert generate.parked_sidecars(stem) == [os.path.basename(stem + suffix + generate.STALE_SUFFIX)]
    generate.drop_parked_sidecars(stem)
    assert not os.path.exists(at_writer + generate.STALE_SUFFIX), f"{suffix} parked copy never dropped"
    assert generate.parked_sidecars(stem) == []


def test_find_and_drop_cover_a_raw_leftover_and_list_each_name_once_under_output_root(roots):
    media, _ = roots
    stem = str(media / "Show" / "ep11")
    _stamp(stem)
    raw = _write(stem + generate.QC_SUFFIX, mtime=OLD)
    redirected = _write(common.out_for(stem + generate.QC_SUFFIX), mtime=OLD)
    srt = _write(common.out_for(stem + ".eng.dubtitles.srt"), mtime=OLD)
    generate.park_stale_sidecars(stem)
    assert generate.parked_sidecars(stem) == sorted(
        ["ep11.dubtitles.qc.json" + generate.STALE_SUFFIX, "ep11.eng.dubtitles.srt" + generate.STALE_SUFFIX]
    )
    generate.drop_parked_sidecars(stem)
    for p in (raw, redirected, srt):
        assert not os.path.exists(p + generate.STALE_SUFFIX)


def test_drop_leaves_this_runs_own_output_under_output_root(roots):
    media, _ = roots
    stem = str(media / "Show" / "ep12")
    _stamp(stem)
    old = _write(common.out_for(stem + ".eng.dubtitles.srt"), "old", mtime=OLD)
    generate.park_stale_sidecars(stem)
    new = _write(common.out_for(stem + ".eng.dubtitles.srt"), "new", mtime=NEW)
    generate.drop_parked_sidecars(stem)
    assert not os.path.exists(old + generate.STALE_SUFFIX)
    with open(new) as f:
        assert f.read() == "new"


@pytest.mark.parametrize("suffix", PARKED)
def test_park_find_and_drop_without_output_root_is_unchanged(no_output_root, suffix):
    stem = str(no_output_root / "Show" / "ep13")
    _stamp(stem)
    _write(stem + suffix, mtime=OLD)
    generate.park_stale_sidecars(stem)
    assert generate.parked_sidecars(stem) == [os.path.basename(stem + suffix + generate.STALE_SUFFIX)]
    generate.drop_parked_sidecars(stem)
    assert generate.parked_sidecars(stem) == []
    assert sorted(os.listdir(no_output_root / "Show")) == ["ep13" + common.STAMP_SUFFIX]
