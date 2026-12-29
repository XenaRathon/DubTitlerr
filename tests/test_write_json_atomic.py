"""common.write_json_atomic (XenaRathon/DubTitlerr#47): the helper, and each converted writer still writing the bytes it did."""

import json
import os
import stat
import sys
import types

import pytest

import common

if "faster_whisper" not in sys.modules:  # generate.py imports it; these tests never load a model
    _fake = types.ModuleType("faster_whisper")
    _fake.WhisperModel = lambda *a, **k: object()
    sys.modules["faster_whisper"] = _fake
import generate  # noqa: E402
import glossary_verify  # noqa: E402
import mine_glossary  # noqa: E402

DOC = {"b": [1, 2.5, None], "a": {"é": "ü", "n": True}, "z": "plain"}


def _leftovers(directory):
    return sorted(n for n in os.listdir(directory) if n.endswith(".tmp"))


# --- the helper -------------------------------------------------------------------------------------------------------


def test_it_writes_a_new_file_and_leaves_no_temp(tmp_path):
    p = tmp_path / "x.json"
    common.write_json_atomic(str(p), DOC)
    assert json.loads(p.read_text()) == DOC
    assert _leftovers(tmp_path) == []


def test_it_replaces_an_existing_file(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"old": true}')
    common.write_json_atomic(str(p), DOC)
    assert json.loads(p.read_text()) == DOC
    assert _leftovers(tmp_path) == []


@pytest.mark.parametrize(
    "kwargs",
    [{}, {"indent": 2}, {"indent": 1, "sort_keys": True, "ensure_ascii": False}, {"indent": 2, "ensure_ascii": False}],
)
def test_the_bytes_are_what_json_dump_wrote(tmp_path, kwargs):
    # the old callers did json.dump(obj, f, **kwargs) into a text file; the helper must write the same bytes
    p = tmp_path / "x.json"
    common.write_json_atomic(str(p), DOC, **kwargs)
    assert p.read_bytes() == json.dumps(DOC, **kwargs).encode("utf-8")


def test_trailing_newline_is_one_extra_byte(tmp_path):
    p = tmp_path / "g.json"
    common.write_json_atomic(str(p), DOC, trailing_newline=True, indent=2, ensure_ascii=False)
    assert p.read_bytes() == json.dumps(DOC, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"


def test_a_serialisation_error_leaves_the_old_file_intact_and_no_temp(tmp_path):
    p = tmp_path / "x.json"
    p.write_text('{"old": true}')
    with pytest.raises(TypeError):
        common.write_json_atomic(str(p), {"fine": 1, "bad": object()})  # fails after part of the output is written
    assert p.read_text() == '{"old": true}'
    assert _leftovers(tmp_path) == []


def test_a_serialisation_error_creates_no_file_when_there_was_none(tmp_path):
    p = tmp_path / "x.json"
    with pytest.raises(TypeError):
        common.write_json_atomic(str(p), {"bad": object()})
    assert not p.exists() and _leftovers(tmp_path) == []


def test_a_failed_replace_removes_the_temp_and_keeps_the_old_file(tmp_path, monkeypatch):
    p = tmp_path / "x.json"
    p.write_text('{"old": true}')

    def boom(src, dst):
        raise OSError("disk says no")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        common.write_json_atomic(str(p), DOC)
    assert p.read_text() == '{"old": true}' and _leftovers(tmp_path) == []


def test_it_flushes_to_disk_before_the_replace(tmp_path, monkeypatch):
    order = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, "fsync", lambda fd: (order.append("fsync"), real_fsync(fd))[1])
    monkeypatch.setattr(os, "replace", lambda a, b: (order.append("replace"), real_replace(a, b))[1])
    common.write_json_atomic(str(tmp_path / "x.json"), DOC)
    assert order == ["fsync", "replace"]


def test_the_permission_is_kept_for_an_existing_file_and_defaults_to_0644(tmp_path):
    p = tmp_path / "x.json"
    common.write_json_atomic(str(p), DOC)
    assert stat.S_IMODE(p.stat().st_mode) == 0o644  # mkstemp's 0600 would hide it from the review container
    os.chmod(p, 0o660)
    common.write_json_atomic(str(p), {"again": 1})
    assert stat.S_IMODE(p.stat().st_mode) == 0o660
    common.write_json_atomic(str(p), {"again": 2}, mode=common.SIDECAR_MODE)
    assert stat.S_IMODE(p.stat().st_mode) == common.SIDECAR_MODE


def test_two_writes_to_one_path_never_share_a_temp_name(tmp_path, monkeypatch):
    # the nested write happens while the outer one's temp file exists, as two processes' writes would interleave
    p = str(tmp_path / "x.json")
    names, real_replace, nested = [], os.replace, []

    def spy(src, dst):
        names.append(os.path.basename(src))
        if not nested:
            nested.append(1)
            assert os.path.exists(src)  # the outer temp is still there ...
            common.write_json_atomic(p, {"inner": True})  # ... while the inner write runs to completion
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    common.write_json_atomic(p, {"outer": True})
    assert len(names) == 2 and names[0] != names[1]
    assert os.path.basename(p) + ".tmp" not in names  # no fixed name
    assert _leftovers(tmp_path) == []


# --- the stage sidecar ------------------------------------------------------------------------------------------------


def test_write_stage_and_clear_stage_write_the_same_bytes_and_use_unique_temps(tmp_path, monkeypatch):
    monkeypatch.setattr(common.time, "time", lambda: 1700000000.5)
    stem = str(tmp_path / "ep")
    common.write_stage(stem, "repair", "ok", "5 lines")
    common.write_stage(stem, "mux", "ok")
    path = common._stages_path(stem)
    want = {"repair": {"outcome": "ok", "at": 1700000000.5, "detail": "5 lines"}, "mux": {"outcome": "ok", "at": 1700000000.5}}
    assert open(path, "rb").read() == json.dumps(want).encode()
    assert stat.S_IMODE(os.stat(path).st_mode) == common.SIDECAR_MODE
    common.clear_stage(stem, "mux")
    assert open(path, "rb").read() == json.dumps({"repair": want["repair"]}).encode()
    assert _leftovers(tmp_path) == []


def test_two_stage_writers_do_not_share_a_temp_name(tmp_path, monkeypatch):
    stem = str(tmp_path / "ep")
    names, real_replace, nested = [], os.replace, []

    def spy(src, dst):
        names.append(os.path.basename(src))
        if not nested:
            nested.append(1)
            common.write_stage(stem, "mux", "ok")  # another writer, mid-write
        real_replace(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    common.write_stage(stem, "repair", "ok")
    assert len(names) == 2 and names[0] != names[1]
    assert not any(n == os.path.basename(common._stages_path(stem)) + ".tmp" for n in names)
    assert json.loads(open(common._stages_path(stem)).read())  # whole and parseable


# --- the converted writers --------------------------------------------------------------------------------------------


def test_generate_writes_the_lastrun_with_indent_2_and_default_ascii(monkeypatch, tmp_path):
    lastrun = {"show": "Test Show", "n": [1, 2], "name": "Zoë", "t": 1.5}
    (tmp_path / "Show - S01E01.mkv").write_text("x")
    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(tmp_path)])
    monkeypatch.setenv("SHOW_NAME", "Test Show")
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    monkeypatch.setattr(generate, "process", lambda v: (_ for _ in ()).throw(ValueError("not a GPU error")))
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: lastrun)
    monkeypatch.setattr(generate, "partition_todo", lambda todo: (todo, []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": 0, "text_stale": 0})
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: object(), raising=False)
    generate.main()
    target = tmp_path / "gloss" / "Test Show.lastrun.json"
    assert target.read_bytes() == json.dumps(lastrun, indent=2).encode()
    assert _leftovers(tmp_path / "gloss") == []


def test_mine_glossary_writes_its_glossary_with_a_trailing_newline_and_unicode(monkeypatch, tmp_path):
    show_dir = tmp_path / "Show"
    show_dir.mkdir()
    (show_dir / "Show - S01E01.mkv").write_text("x")
    gdir = tmp_path / "gloss"
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(gdir))
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 1)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: "Then Zoro met Sanji. Zoro nodded. Sanji laughed. " * 3)
    gpath = str(gdir / "Show.json")
    mine_glossary._mine(str(show_dir), "Show", gpath)
    raw = open(gpath, "rb").read()
    cfg = json.loads(raw)
    assert cfg["show"] == "Show" and cfg["names"]
    assert raw == json.dumps(cfg, indent=2, ensure_ascii=False).encode("utf-8") + b"\n"
    assert _leftovers(gdir) == []


def test_glossary_verify_cache_writers_keep_their_bytes(monkeypatch, tmp_path):
    monkeypatch.setattr(glossary_verify, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(glossary_verify.time, "time", lambda: 1700000000.0)
    monkeypatch.setattr(glossary_verify, "_http_json", lambda url: {"query": {}})
    monkeypatch.setattr(glossary_verify, "parse_allpages", lambda resp: (["Alpha", "Bé"], None))
    assert glossary_verify.fetch_titles("https://w.example/api.php", "Show Key") == ["Alpha", "Bé"]
    got = (tmp_path / "Show_Key.json").read_bytes()
    assert (
        got
        == json.dumps(
            {"api": "https://w.example/api.php", "fetched_at": 1700000000.0, "titles": ["Alpha", "Bé"], "aliases": {}}
        ).encode()
    )
    monkeypatch.setattr(glossary_verify, "_http_json", lambda url: {"parse": {"wikitext": {"*": "x"}}})
    monkeypatch.setattr(glossary_verify, "plot_section_links", lambda wt: ["Zed"])
    monkeypatch.setattr(glossary_verify, "resolve_redirects", lambda api, links: set(links))
    assert glossary_verify.fetch_episode_titles("https://w.example/api.php", "Show Key", "Ep 1") == ["Zed"]
    pages = {"Ep 1": {"fetched_at": 1700000000.0, "titles": ["Zed"]}}
    assert (tmp_path / "Show_Key_episodes.json").read_bytes() == json.dumps(
        {"api": "https://w.example/api.php", "pages": pages}
    ).encode()
    assert _leftovers(tmp_path) == []


def test_no_converted_site_keeps_a_fixed_temp_name_or_an_in_place_json_write():
    # the 'grep' acceptance check: none of the Owns files writes JSON through open(..., "w") or a fixed .tmp any more
    import re

    for name in ("common.py", "generate.py", "glossary_verify.py", "mine_glossary.py"):
        src = open(os.path.join(os.path.dirname(common.__file__), name), encoding="utf-8").read()
        for m in re.finditer(r"json\.dump\([^\n]*open\([^\n]*\"w\"", src):
            pytest.fail(f"{name}: in-place JSON write {m.group(0)!r}")
        assert not re.search(r'tmp = path \+ "\.tmp"', src), f"{name}: a fixed temp name"
