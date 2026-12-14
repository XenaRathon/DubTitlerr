"""Issue #48: every stage-sidecar, repair-summary and qc reader finds what its writer wrote when OUTPUT_ROOT is set.

Writers redirect through common.out_for(); a reader that opens the bare `stem + suffix` path misses the file whenever
OUTPUT_ROOT is configured. Each test writes through the writer's own path, proves the file landed under OUTPUT_ROOT and
not beside the video (otherwise the test could pass with both sides on the raw path), then asks the reader.
"""

import json
import os

import pytest

import common
import mux
import repair
import review_status

SUMMARY = ".dubtitles.repair-summary.json"


@pytest.fixture
def stem(tmp_path, monkeypatch):
    media, out = tmp_path / "media", tmp_path / "out"
    # read at import time (common.py:207-208), so patch the module, not the environment
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    season = media / "Show" / "Season 1"
    season.mkdir(parents=True)
    return str(season / "Show - S01E01")


def _redirected(stem, suffix):
    path = common.out_for(stem + suffix)
    assert path != stem + suffix and path.startswith(common.OUTPUT_ROOT)
    return path


def _status(stem):
    status, payload = review_status.handle(
        "GET", "/api/status", {}, stems_cache=(100.0, [stem], 50.0), open_entries=lambda s: [], now=60.0
    )
    assert status == 200
    return payload["episodes"][0]


def _write_summary(stem, doc):
    # the writer's expression, repair.py's summary write: out_for(stem + ".dubtitles.repair-summary.json")
    path = _redirected(stem, SUMMARY)
    with open(path, "w") as f:
        json.dump(doc, f)
    assert not os.path.exists(stem + SUMMARY)


def test_status_reads_the_stage_sidecar_where_write_stage_put_it(stem):
    common.write_stage(stem, "repair", "backend-unreachable")
    assert os.path.exists(_redirected(stem, common.STAGES_SUFFIX))
    assert not os.path.exists(stem + common.STAGES_SUFFIX)
    ep = _status(stem)
    assert (ep["stage"], ep["last_outcome"]) == ("failed", "backend-unreachable")


def test_status_reads_the_repair_summary_where_repair_wrote_it(stem):
    _write_summary(stem, {"model": "m-1", "repaired": 3})
    ep = _status(stem)
    assert (ep["stage"], ep["repair_model"]) == ("repaired", "m-1")


def test_repair_prior_repairs_reads_its_own_summary(stem):
    _write_summary(stem, {"model": "m-1", "repaired": 3})
    assert repair.prior_repairs(stem) == 3


def test_mux_stages_ran_sees_the_repair_summary_and_the_qc_sidecar(stem):
    _write_summary(stem, {"model": "m-1", "repaired": 0})
    # generate.py's qc write: out_for(stem + QC_SUFFIX)
    with open(_redirected(stem, ".dubtitles.qc.json"), "w") as f:
        json.dump({"counters": {"restore_runs_sent": 2}}, f)
    assert mux._stages_ran(stem, stem + mux.ASS_SUFFIX) == {"repair": True, "signs_merge": True, "punctuation": True}


def test_repair_summary_path_is_the_writers_path_and_the_read_side_creates_no_directory(stem, tmp_path):
    out_dir = os.path.dirname(common.OUTPUT_ROOT + stem[len(common.MEDIA_ROOT) :])
    read = common.repair_summary_path(stem)
    assert read == common.OUTPUT_ROOT + stem[len(common.MEDIA_ROOT) :] + SUMMARY
    assert not os.path.isdir(out_dir)  # a status page must not create directories on OUTPUT_ROOT
    assert common.repair_summary_path(stem, create=True) == read
    assert os.path.isdir(out_dir)


def test_without_output_root_every_reader_keeps_the_path_beside_the_video(stem, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    assert common.repair_summary_path(stem) == stem + SUMMARY
    assert common.out_path(stem + SUMMARY) == stem + SUMMARY


def test_the_text_build_marker_is_read_where_write_text_build_put_it(stem):
    common.write_text_build(stem)
    assert os.path.exists(_redirected(stem, common.TEXT_BUILD_SUFFIX))
    assert not os.path.exists(stem + common.TEXT_BUILD_SUFFIX)
    assert common.read_text_build_version(stem) == common.TEXT_VERSION


def _raw_stages(stem, doc):
    with open(_redirected(stem, common.STAGES_SUFFIX), "w") as f:
        json.dump(doc, f)


@pytest.mark.parametrize("doc", [{"repair": "ok"}, {"repair": None, "signs": [1]}, ["repair"], "ok", None])
def test_failed_stage_reads_a_malformed_record_as_no_failure_recorded(stem, doc):
    _raw_stages(stem, doc)
    assert common.failed_stage(stem) is None


def test_failed_stage_still_finds_a_real_failure_beside_a_malformed_record(stem):
    _raw_stages(stem, {"repair": "ok", "mux": {"outcome": "crashed"}})
    assert common.failed_stage(stem) == "mux"


def test_a_status_listing_with_output_root_set_creates_no_directory(stem):
    out_root = common.OUTPUT_ROOT
    _status(stem)
    assert common.read_stages(stem) == {}
    assert common.failed_stage(stem) is None
    assert not os.path.exists(out_root)
