"""No library walk enters a recycle, system or untagged hidden folder (#521)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_generate_only_re import generate  # stubs faster_whisper before the import
from test_merge_pass import _gated_run, _stub_app

import common
import glossary_acquire
import mine_glossary
import mux
import ordering
import repair

REPO = Path(common.__file__).parent

SKIPPED = [".recycle", ".Trash-1000", "#recycle", "#Recycle", "@eaDir", "$RECYCLE.BIN", "lost+found", ".hack (2002)"]
KEPT = [".hack (2002) {tvdb-79099}", "#Compass (2025) {tvdb-1}", "Season 01", "Recycle Shop", "@home {tvdb-2}"]


@pytest.mark.parametrize("name", [*SKIPPED, "Featurettes"])
def test_the_rule_skips(name):
    assert common.skipped_dir(name)


@pytest.mark.parametrize("name", KEPT)
def test_the_rule_keeps(name):
    assert not common.skipped_dir(name)


def _tree(root, suffix):
    """One file per folder, named after it."""
    for folder in [*SKIPPED, *KEPT]:
        d = root / folder
        d.mkdir(parents=True)
        (d / f"{folder}{suffix}").write_text(json.dumps([{"start": 0.0, "end": 1.0, "text": folder}]))
    return sorted(KEPT)


def test_mining_reads_no_video_in_a_skipped_folder(tmp_path, monkeypatch):
    show = tmp_path / "Some Show"
    kept = _tree(show, ".mkv")
    (tmp_path / "gloss").mkdir()
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(tmp_path / "gloss"))
    seen = []
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda path: seen.append(path) or "")
    monkeypatch.setattr(sys, "argv", ["mine_glossary.py", str(show)])
    mine_glossary.main()
    assert sorted(p.split("/")[-2] for p in seen) == kept


def test_acquire_reads_no_conf_in_a_skipped_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    kept = _tree(tmp_path / "Some Show", repair.CONF_SUFFIX)
    found = glossary_acquire._iter_episode_texts(str(tmp_path / "Some Show"))
    assert sorted(stem.split("/")[-2] for stem, _text in found) == kept


def test_a_hidden_show_named_explicitly_is_still_read(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    show = tmp_path / ".hidden show"
    (show / "Season 01").mkdir(parents=True)
    (show / "Season 01" / f"e{repair.CONF_SUFFIX}").write_text(json.dumps([{"start": 0.0, "end": 1.0, "text": "x"}]))
    assert len(list(glossary_acquire._iter_episode_texts(str(show)))) == 1


def test_the_mux_walk_takes_no_video_from_a_skipped_folder(tmp_path, monkeypatch):
    kept = _tree(tmp_path, ".mkv")
    seen = []
    monkeypatch.setattr(mux, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(mux, "process", lambda video, apply: seen.append(video) or "no-sub")
    assert mux.main([]) == 0
    assert sorted(p.split("/")[-2] for p in seen) == kept


def test_the_repair_walk_takes_no_conf_from_a_skipped_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    kept = _tree(tmp_path, repair.CONF_SUFFIX)
    seen = []
    monkeypatch.setattr(repair, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(repair, "process", lambda conf: seen.append(conf) or "skip")
    monkeypatch.setattr(sys, "argv", ["repair.py"])
    repair.main()
    assert sorted(p.split("/")[-2] for p in seen) == kept


def test_backups_are_pruned_wherever_they_are(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_DAYS", "0")
    backups = []
    for folder in ("Show", "#recycle"):
        (tmp_path / folder).mkdir()
        backups.append(tmp_path / folder / f".e.mkv{mux.BACKUP_SUFFIX}")
        backups[-1].write_text("x")
    later = backups[0].stat().st_ctime + 60
    assert mux.prune_backups([str(tmp_path)], now=later) == 2


def _library(tmp_path, *shows):
    root = tmp_path / "library"
    for show in shows:
        d = root / show
        d.mkdir(parents=True, exist_ok=True)
        (d / "ep01.mkv").write_text("")
        (d / "ep01.eng.dubtitles.srt").write_text("")
        common.write_pending(str(d / "ep01"), str(d / "ep01.mkv"))
    (tmp_path / "calls.log").write_text("")
    return root


def test_the_merge_pass_leaves_skipped_folders_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    skipped = [".recycle/Old", "#recycle/Old", "Show/@eaDir", "$RECYCLE.BIN", ".hack (2002)"]
    kept = [".hack (2002) {tvdb-79099}", "#Compass {tvdb-1}", "Show"]
    root = _library(tmp_path, *skipped, *kept)
    common.write_stage(str(root / "#recycle" / "Old" / "ep01"), "repair", "crashed", "rc=1")
    res, calls = _gated_run(tmp_path, root)

    for show in kept:
        assert (root / show / "ep01.eng.dubtitles.ass").exists(), show
    for show in skipped:
        assert not (root / show / "ep01.eng.dubtitles.ass").exists(), show
    assert len([c for c in calls if c.startswith("repair")]) == len(kept), calls
    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr


@pytest.mark.parametrize("sweep", ["false", "true"])
def test_a_requested_show_is_merged_whatever_its_name(tmp_path, monkeypatch, sweep):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root = _library(tmp_path, ".hack (2002)", "#recycle/Old", "Show")
    (tmp_path / "requests").mkdir()
    (tmp_path / "requests" / "r1.json").write_text(json.dumps({"id": "r1", "show": ".hack (2002)", "status": "pending"}))
    app = _stub_app(tmp_path)
    app.joinpath("review_requests.py").write_text(open(common.__file__.replace("common.py", "review_requests.py")).read())
    env = {"LIBRARY_SWEEP": sweep, "REQUESTS_DIR": str(tmp_path / "requests")}
    res, calls = _gated_run(tmp_path, root, extra_env=env)
    assert (root / ".hack (2002)" / "ep01.eng.dubtitles.ass").exists(), res.stdout + res.stderr
    assert not (root / "#recycle" / "Old" / "ep01.eng.dubtitles.ass").exists()
    assert (root / "Show" / "ep01.eng.dubtitles.ass").exists() == (sweep == "true")
    assert len([c for c in calls if c.startswith("repair")]) == (2 if sweep == "true" else 1), calls


def test_generate_takes_no_video_from_a_skipped_folder(tmp_path, monkeypatch):
    kept = _tree(tmp_path, ".mkv")
    seen = []
    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(tmp_path)])
    monkeypatch.setattr(ordering, "order_files", lambda files, start: seen.extend(files) or files)
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: {})
    monkeypatch.setattr(generate, "stamp_valid", lambda stamp, v: True)  # all done: no model is loaded
    generate.main()
    assert sorted(p.split("/")[-2] for p in seen) == kept


def _progress_count(anime, show):
    """gen_loop.sh's own count, run without starting the loop."""
    gen_loop = (REPO / "gen_loop.sh").read_text()
    functions = ""
    for name in ("count_files", "progress_count"):
        start = gen_loop.find(f"\n{name}() {{")
        if start >= 0:
            functions += gen_loop[start : gen_loop.index("\n}\n", start) + 3]
    env = dict(os.environ, ANIME=str(anime), APP_DIR=str(REPO), OUTPUT_ROOT="")
    script = f'set -e\n{functions}\nprogress_count "$1"'
    return int(subprocess.run(["/bin/sh", "-c", script, "sh", show], env=env, capture_output=True, text=True, check=True).stdout)


@pytest.mark.parametrize("show", ["Some Show", ".hack (2002)"])
def test_the_progress_count_counts_what_generate_walks(tmp_path, show):
    for folder in ("Season 01", ".hack (2002) {tvdb-1}", "#recycle", "Season 01/.recycle", "@eaDir", "$RECYCLE.BIN"):
        d = tmp_path / show / folder
        d.mkdir(parents=True)
        (d / "e.eng.dubtitles.srt").write_text("")
        (d / "f.dubtitles.fail").write_text("")
    assert _progress_count(tmp_path, show) == 4


def test_both_scripts_skip_the_same_folders():
    def prune(script):
        text = (REPO / script).read_text()
        start = text.index("-type d \\( -iname")
        return text[start : text.index("-prune", start)]

    assert prune("gen_loop.sh") == prune("merge_pass.sh")
