"""The publisher respects what the submission job published and removed: a contributed file is replaced only by one with
more human-checked, corrected or removed lines, a blocklisted episode is not published, and the two share one lock."""

import json
import os
import shutil
import stat
import subprocess
import sys
import time

import pytest
from test_export_subtitles import (
    _delivered_sidecar,
    _entries,
    _paths,
    _record_ep,
    _run_export,
    _run_publish,
    _save_store,
    _seeded_checkout,
    _successful_export_app,
    _write_sidecar,
)

import common
import decisions
from tools import export_subtitles as es
from tools import submission_content as sc
from tools import submission_job

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOW, SEASON, TITLE = "One Pace", "Season 31", "One Pace - S31E01"
KEY = f"{SHOW}/{SEASON}/{TITLE}"
TEXTS = [f"The ferry leaves from pier {n}." for n in range(8)]
TIMES = [(1.0 + 8 * n, 3.0 + 8 * n) for n in range(8)]


def _events(texts):
    return [(start, end, text) for (start, end), text in zip(TIMES, texts, strict=True)]


def _with(texts, **changes):
    out = list(texts)
    for name, text in changes.items():
        out[int(name[1:])] = text
    return out


def _out(tmp_path):
    """The subtitle repository's root: subtitles/, manifest/ and blocklist.json."""
    return tmp_path / "out"


def _contribute(tmp_path, texts):
    """Publish `texts` the way the submission job does."""
    manifest = _paths(tmp_path)[2]
    base = json.loads(manifest.read_text(encoding="utf-8"))[0]["sha256"] if manifest.exists() else None
    _out(tmp_path).mkdir(exist_ok=True)
    lines = [{"start_ms": int(s * 1000), "end_ms": int(e * 1000), "text": t} for s, e, t in _events(texts)]
    payload = {"episode_key": KEY, "rights_confirmed": True, "duration_seconds": 60.0, "base_sha256": base, "lines": lines}
    sc.apply_lines(_out(tmp_path), payload)


def _contributed_with_two_corrections(tmp_path):
    _contribute(tmp_path, TEXTS)
    _contribute(tmp_path, _with(TEXTS, l1="Corrected one.", l2="Corrected two."))


def _own_delivery(tmp_path, texts, original=TEXTS):
    """The maintainer's own copy of the episode: conf.json holds `original`, the delivered file `texts`."""
    ep = _record_ep(tmp_path / "media", _events(original))
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", _events(texts)), mtime=time.time() + 5.0)
    return ep


def _unstamped_delivery(tmp_path, texts):
    """A finished delivery with no stamp: what only the backfill can publish."""
    ep = _own_delivery(tmp_path, texts)
    os.remove(ep + ".dubtitles.done")
    sidecar = ep + common.output_suffix() + ".ass"
    os.utime(sidecar, (time.time() - 10, time.time() - 10))
    common.write_stage(ep, "mux", "ok")
    return ep


def _verdicts(tmp_path, count):
    """The maintainer's own corrections of the last `count` lines, and the text that carries them."""
    wording = {n: f"My correction {n}." for n in range(8 - count, 8)}
    store = {"decisions": [{"orig": decisions.key(TEXTS[n]), "verdict": "correct", "text": w} for n, w in wording.items()]}
    _save_store(_paths(tmp_path)[3], store)
    return [wording.get(n, text) for n, text in enumerate(TEXTS)]


def _tree(tmp_path):
    root = _out(tmp_path)
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}


# --- contributed files ----------------------------------------------------------------------


def test_a_machine_export_with_many_different_lines_does_not_replace_a_contributed_file(tmp_path, capsys):
    """Different wording is not correction: only checked or corrected lines count."""
    _contributed_with_two_corrections(tmp_path)
    _own_delivery(tmp_path, [f"Machine heard line {n}." for n in range(8)])
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    out = capsys.readouterr()
    assert "export: " in out.err and "contributed" in out.err
    assert "skipped=1" in out.out


@pytest.mark.parametrize("mine", [1, 2], ids=["fewer", "tie"])
def test_a_contributed_file_with_as_many_or_more_corrected_lines_is_not_replaced(tmp_path, capsys, mine):
    _contributed_with_two_corrections(tmp_path)
    _own_delivery(tmp_path, _verdicts(tmp_path, mine))
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    assert f"the contributed file has 2 checked, corrected or removed line(s) and this export {mine}" in capsys.readouterr().err


def test_lines_i_approved_that_the_contributed_file_also_holds_count_for_both(tmp_path, capsys):
    """A verdict that reads the same in both files cannot lift this export above the contributed one."""
    _contributed_with_two_corrections(tmp_path)
    _own_delivery(tmp_path, TEXTS)
    _save_store(_paths(tmp_path)[3], {"decisions": [{"orig": decisions.key(TEXTS[n]), "verdict": "reject"} for n in (5, 6, 7)]})
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    assert "the contributed file has 5 checked, corrected or removed line(s) and this export 3" in capsys.readouterr().err


def test_a_contributed_file_with_fewer_corrected_lines_is_replaced(tmp_path):
    _contributed_with_two_corrections(tmp_path)
    _own_delivery(tmp_path, _verdicts(tmp_path, 3))

    assert _run_export(tmp_path) == 0

    entry = _entries(tmp_path)[0]
    assert "origin" not in entry and "corrections" not in entry
    assert entry["status"] == "partially_reviewed"
    assert "My correction 7." in (_out(tmp_path) / "subtitles" / f"{KEY}.srt").read_text(encoding="utf-8")


def test_a_new_contributed_episode_is_kept_on_a_tie_of_none(tmp_path):
    _contribute(tmp_path, TEXTS)
    _own_delivery(tmp_path, _with(TEXTS, l1="Machine heard."))
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before


def _contributed_with_a_removed_line(tmp_path):
    _contribute(tmp_path, TEXTS)
    lines = [{"start_ms": int(s * 1000), "end_ms": int(e * 1000), "text": t} for s, e, t in _events(TEXTS)]
    del lines[2]
    base = json.loads(_paths(tmp_path)[2].read_text(encoding="utf-8"))[0]["sha256"]
    payload = {"episode_key": KEY, "rights_confirmed": True, "duration_seconds": 60.0, "base_sha256": base, "lines": lines}
    sc.apply_lines(_out(tmp_path), payload)


def test_an_export_that_still_has_a_removed_line_does_not_replace_the_file(tmp_path, capsys):
    """One checked line of mine only ties the one removal."""
    _contributed_with_a_removed_line(tmp_path)
    _own_delivery(tmp_path, _verdicts(tmp_path, 1))
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    assert "the contributed file has 1 checked, corrected or removed line(s) and this export 1" in capsys.readouterr().err


def test_a_line_i_removed_myself_counts_for_my_export(tmp_path):
    _contribute(tmp_path, TEXTS)
    ep = _record_ep(tmp_path / "media", _events(TEXTS))
    store = decisions.record({}, TEXTS[2], "", "remove", episode=ep, line_start=TIMES[2][0])
    _save_store(_paths(tmp_path)[3], store)
    kept = [event for n, event in enumerate(_events(TEXTS)) if n != 2]
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", kept), mtime=time.time() + 5.0)

    assert _run_export(tmp_path) == 0

    assert "origin" not in _entries(tmp_path)[0]
    assert "pier 2." not in (_out(tmp_path) / "subtitles" / f"{KEY}.srt").read_text(encoding="utf-8")


def test_the_published_cues_rule_still_keeps_a_file_the_export_would_shorten(tmp_path, capsys):
    """More corrected lines does not allow a track that lost published cues."""
    _contribute(tmp_path, TEXTS)
    texts = _verdicts(tmp_path, 3)
    ep = _record_ep(tmp_path / "media", _events(TEXTS))
    _write_sidecar(ep, ".ass", _delivered_sidecar(".ass", _events(texts)[2:]), mtime=time.time() + 5.0)
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    assert "cues of the published" in capsys.readouterr().err


@pytest.mark.parametrize("damage", ["no pointer", "bad corrections", "no corrections"])
def test_a_contributed_file_whose_lines_cannot_be_counted_is_kept(tmp_path, capsys, damage):
    _contributed_with_two_corrections(tmp_path)
    entry = _entries(tmp_path)[0]
    if damage == "no pointer":
        del entry["review"]
    elif damage == "no corrections":
        del entry["corrections"]
    else:
        entry["corrections"] = ["not", "a", "mapping"]
    es.write_manifest(str(_paths(tmp_path)[2]), [entry])
    _own_delivery(tmp_path, _verdicts(tmp_path, 3))
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    assert "contributed" in capsys.readouterr().err


def test_the_backfill_does_not_replace_a_contributed_file(tmp_path, capsys):
    _contribute(tmp_path, TEXTS)
    _unstamped_delivery(tmp_path, _with(TEXTS, l1="Machine heard."))
    before = _tree(tmp_path)

    assert _run_export(tmp_path, "--backfill-list") == 0
    assert "published entry is contributed" in capsys.readouterr().out
    assert _run_export(tmp_path, "--backfill") == 0

    assert _tree(tmp_path) == before


def test_the_exporter_run_as_a_script_keeps_a_contributed_file(tmp_path):
    """submission_content imports the exporter, so the exporter must import it late."""
    _contributed_with_two_corrections(tmp_path)
    _own_delivery(tmp_path, _with(TEXTS, l1="Machine heard."))
    media, out, manifest, dec = _paths(tmp_path)
    _save_store(dec, {})
    before = _tree(tmp_path)
    command = [sys.executable, os.path.join(ROOT, "tools", "export_subtitles.py"), "--show", SHOW]
    command += ["--media-root", str(media), "--out", str(out), "--manifest", str(manifest), "--decisions-dir", str(dec)]

    result = subprocess.run(command, capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "contributed" in result.stderr
    assert _tree(tmp_path) == before


# --- the blocklist ----------------------------------------------------------------------------


def _block(tmp_path, *keys):
    _out(tmp_path).mkdir(exist_ok=True)
    (_out(tmp_path) / "blocklist.json").write_text(json.dumps(list(keys)), encoding="utf-8")


@pytest.mark.parametrize("key", [KEY, KEY.upper()], ids=["exact", "other case"])
def test_a_blocklisted_episode_is_not_published(tmp_path, capsys, key):
    _block(tmp_path, key)
    _own_delivery(tmp_path, TEXTS)
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before
    out = capsys.readouterr()
    assert f"export: {KEY}: not published" in out.err and "blocklist.json" in out.err
    assert "skipped=1" in out.out


def test_a_blocklisted_episode_gets_no_new_check_on_its_unchanged_files(tmp_path):
    _own_delivery(tmp_path, TEXTS)
    assert _run_export(tmp_path) == 0
    _block(tmp_path, KEY)
    _save_store(_paths(tmp_path)[3], {"decisions": [{"orig": decisions.key(TEXTS[0]), "verdict": "reject"}]})
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 0

    assert _tree(tmp_path) == before


def test_a_blocklisted_episode_is_not_backfilled_and_the_list_says_why(tmp_path, capsys):
    _block(tmp_path, KEY)
    _unstamped_delivery(tmp_path, TEXTS)
    before = _tree(tmp_path)

    assert _run_export(tmp_path, "--backfill-list") == 0
    assert "blocklist.json" in capsys.readouterr().out
    assert _run_export(tmp_path, "--backfill") == 0

    assert _tree(tmp_path) == before


@pytest.mark.parametrize("content", ["{", '{"a": 1}', "[1]"])
def test_a_damaged_blocklist_publishes_nothing_and_fails(tmp_path, capsys, content):
    _out(tmp_path).mkdir()
    (_out(tmp_path) / "blocklist.json").write_text(content, encoding="utf-8")
    _own_delivery(tmp_path, TEXTS)
    before = _tree(tmp_path)

    assert _run_export(tmp_path) == 1
    assert _run_export(tmp_path, "--backfill-list") == 1

    assert _tree(tmp_path) == before
    assert "blocklist.json" in capsys.readouterr().err


# --- the lock ---------------------------------------------------------------------------------


def _remote_log(bare):
    return subprocess.run(["git", "-C", str(bare), "log", "--all", "--format=%s"], capture_output=True, text=True).stdout


@pytest.mark.skipif(shutil.which("flock") is None, reason="needs flock")
def test_the_publish_script_waits_for_the_jobs_lock(tmp_path):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)
    state = tmp_path / "state"
    state.mkdir()
    env = dict(os.environ, SUBS_REPO=str(subs), MEDIA_ROOT=str(tmp_path / "media"), APP_DIR=str(app), HOME=str(tmp_path))
    env.update(PUBLISH_APPLY="1", SHOWS="One Pace")
    command = ["sh", os.path.join(ROOT, "tools", "publish_subtitles.sh"), "--state-dir", str(state)]

    with submission_job.lock(state / "job.lock"):
        running = subprocess.Popen(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        with pytest.raises(subprocess.TimeoutExpired):
            running.wait(timeout=2)
        assert _remote_log(bare).splitlines() == ["seed"]
    out, err = running.communicate(timeout=60)

    assert running.returncode == 0, out + err
    assert len(_remote_log(bare).splitlines()) == 2


@pytest.mark.skipif(shutil.which("flock") is None, reason="needs flock")
def test_the_publish_script_holds_the_jobs_lock_while_it_exports(tmp_path):
    _bare, subs = _seeded_checkout(tmp_path)
    state = tmp_path / "state"
    state.mkdir()
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "export_subtitles.py").write_text(
        "import fcntl\n"
        f"with open({str(state / 'job.lock')!r}, 'a') as handle:\n"
        "    try:\n"
        "        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "        print('export: lock is free')\n"
        "    except BlockingIOError:\n"
        "        print('export: lock is held')\n",
        encoding="utf-8",
    )
    (tools / "render_readme_table.py").write_text("", encoding="utf-8")

    result = _run_publish(subs, tmp_path, ["--state-dir", str(state)], SHOWS="One Pace")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "export: lock is held" in result.stdout
    # The job's account must be able to open a lock file that a root container made.
    assert stat.S_IMODE(os.stat(state / "job.lock").st_mode) == 0o666


@pytest.mark.parametrize("case", ["lock never free", "no state dir"])
def test_the_publish_script_refuses_without_the_lock_it_was_given(tmp_path, case):
    bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)
    state = tmp_path / "state"
    path = os.environ["PATH"]
    if case == "lock never free":
        state.mkdir()
        fake = tmp_path / "bin"
        fake.mkdir()
        (fake / "flock").write_text("#!/bin/sh\nexit 1\n")
        (fake / "flock").chmod(0o755)
        path = f"{fake}{os.pathsep}{path}"

    result = _run_publish(
        subs, tmp_path, ["--state-dir", str(state)], PUBLISH_APPLY="1", SHOWS="One Pace", PATH=path, APP_DIR=str(app)
    )

    assert result.returncode != 0
    assert "lock" in result.stderr
    assert _remote_log(bare).splitlines() == ["seed"]


def test_the_publish_script_says_when_it_takes_no_lock(tmp_path):
    _bare, subs = _seeded_checkout(tmp_path)
    app = _successful_export_app(tmp_path)

    result = _run_publish(subs, tmp_path, SHOWS="One Pace", APP_DIR=str(app))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "not locking against the submission job" in result.stderr
