"""Tests for tools/derive_published_srt.py, the one-off rebuild of published .srt files (#475)."""

import hashlib
import json

import pysubs2
import pytest

from tools import derive_published_srt as derive
from tools import export_subtitles as ex

SHOW, SEASON, TITLE = "Show", "Season 01", "Show - S01E01 - Pilot"


def _dub(start, end, text, style="Dubtitles"):
    return pysubs2.SSAEvent(start=start, end=end, style=style, text=text)


def _ass(events, project=None):
    subs = pysubs2.SSAFile()
    for name in ("Dubtitles", "Signs", "ED1-English"):
        subs.styles[name] = pysubs2.SSAStyle()
    subs.events = events
    subs.aegisub_project = project or {}
    return subs.to_string("ass")


def _srt(cues):
    return "\n".join(
        f"{i}\n00:{s // 60000:02d}:{s % 60000 // 1000:02d},{s % 1000:03d} --> "
        f"00:{e // 60000:02d}:{e % 60000 // 1000:02d},{e % 1000:03d}\n{text}\n"
        for i, (s, e, text) in enumerate(cues, 1)
    )


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _cues(count):
    return [(i * 2000, i * 2000 + 1000, f"Line {i}") for i in range(count)]


def _publish(repo, ass_text, srt_text, title=TITLE, **extra):
    """One published episode, laid out and hashed the way the exporter writes it."""
    directory = repo / "subtitles" / SHOW / SEASON
    directory.mkdir(parents=True, exist_ok=True)
    ass_bytes, srt_bytes = ass_text.encode(), srt_text.encode()
    packed = ex.compress_ass(ass_bytes)
    (directory / f"{title}.ass.xz").write_bytes(packed)
    (directory / f"{title}.srt").write_bytes(srt_bytes)
    rel = f"subtitles/{SHOW}/{SEASON}/{title}"
    entry = {
        "show": SHOW,
        "season": SEASON,
        "episode_title": title,
        "duration_seconds": 1400.0,
        "status": "unreviewed",
        "sha256": ex.content_hash(ass_text.replace("\r\n", "\n"), srt_text),
        "source": "1:2.0",
        "files": {
            "ass": {"path": rel + ".ass.xz", "sha256": _sha(packed), "uncompressed_sha256": _sha(ass_bytes)},
            "srt": {"path": rel + ".srt", "sha256": _sha(srt_bytes)},
        },
        **extra,
    }
    manifest = repo / "manifest" / f"{SHOW}.json"
    manifest.parent.mkdir(exist_ok=True)
    entries = json.loads(manifest.read_text()) if manifest.exists() else []
    ex.write_manifest(str(manifest), [*entries, entry])
    return directory / f"{title}.srt"


def _tree(repo):
    return {str(p.relative_to(repo)): p.read_bytes() for p in sorted(repo.rglob("*")) if p.is_file()}


def _entry(repo):
    return json.loads((repo / "manifest" / f"{SHOW}.json").read_text())[0]


REPAIRED = [_dub(0, 1000, "Gorgeous love."), _dub(2000, 3000, "My life is")]
PRE_REPAIR = _srt([(0, 1000, "Gorgeous love"), (2000, 3000, "My life is")])


def test_rebuilds_the_srt_from_the_ass_dialogue_with_correct_hashes(tmp_path):
    ass = _ass([*REPAIRED, _dub(0, 1000, r"{\pos(1,2)}A SIGN", style="Signs")])
    srt = _publish(tmp_path, ass, PRE_REPAIR)
    before = _entry(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    rebuilt = pysubs2.load(str(srt), format_="srt")
    assert [(e.start, e.end, e.plaintext) for e in rebuilt] == [(0, 1000, "Gorgeous love."), (2000, 3000, "My life is")]
    after = _entry(tmp_path)
    assert after["files"]["srt"]["sha256"] == _sha(srt.read_bytes())
    assert after["sha256"] == ex.content_hash(ass, srt.read_text())
    assert (after["status"], after["source"], after["files"]["ass"]) == (
        before["status"],
        before["source"],
        before["files"]["ass"],
    )


def test_crlf_ass_is_hashed_the_way_the_exporter_hashes_it(tmp_path):
    ass = _ass(REPAIRED).replace("\n", "\r\n")
    srt = _publish(tmp_path, ass, PRE_REPAIR)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _entry(tmp_path)["sha256"] == ex.content_hash(ass.replace("\r\n", "\n"), srt.read_text())


def test_dry_run_is_the_default_and_writes_nothing(tmp_path, capsys):
    _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR)
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path)]) == 0

    assert _tree(tmp_path) == before
    assert "would-rebuild=1" in capsys.readouterr().out


@pytest.mark.parametrize(
    "events, outcome",
    [
        ([_dub(0, 1000, "Line 0"), _dub(2000, 3000, "Line 1")], "truncated"),
        ([_dub(0, 1000, "A sign", style="Signs")], "empty"),
        ([], "empty"),
    ],
)
def test_an_incomplete_ass_leaves_both_files_untouched_and_is_reported(tmp_path, capsys, events, outcome):
    _publish(tmp_path, _ass(events), _srt(_cues(20)))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    out = capsys.readouterr().out
    assert f"{outcome}: {SHOW}/{SEASON}/{TITLE}" in out


@pytest.mark.parametrize("missing", [1, 2, 3, 4, 5, 6])
def test_an_ass_that_stops_even_one_cue_early_never_shortens_the_srt(tmp_path, capsys, missing):
    cues = _cues(20)
    _publish(tmp_path, _ass([_dub(s, e, t) for s, e, t in cues[:-missing]]), _srt(cues))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    assert f"truncated: {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


def test_a_spoken_cue_after_a_song_still_counts_as_cut_short(tmp_path, capsys):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[:10]]
    events.append(_dub(cues[10][0], cues[-2][1], "sung", style="ED1-English"))
    _publish(tmp_path, _ass(events), _srt(cues))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert "truncated=1" in capsys.readouterr().out


def test_a_single_dropped_cue_before_the_last_dialogue_line_is_not_truncation(tmp_path, capsys):
    cues = _cues(20)
    _publish(tmp_path, _ass([_dub(s, e, t) for i, (s, e, t) in enumerate(cues) if i != 10]), _srt(cues))

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert "rebuilt=1" in capsys.readouterr().out


def test_cues_inside_a_song_span_do_not_count_as_truncation(tmp_path):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[:10]]
    events.append(_dub(cues[10][0], cues[-1][1], "sung", style="ED1-English"))
    srt = _publish(tmp_path, _ass(events), _srt(cues))

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert len(pysubs2.load(str(srt), format_="srt")) == 10


def test_a_matching_srt_is_left_alone_despite_wrapping_and_centisecond_times(tmp_path, capsys):
    _publish(tmp_path, _ass([_dub(16310, 17000, r"Come on,\Nlet's go!")]), _srt([(16313, 17000, "Come on, let's go!")]))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    assert "matches=1" in capsys.readouterr().out


def test_a_second_run_changes_nothing(tmp_path, capsys):
    _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR)
    derive.main(["--repo", str(tmp_path), "--apply"])
    after_first = _tree(tmp_path)
    capsys.readouterr()

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == after_first
    assert "matches=1" in capsys.readouterr().out


def test_finishes_a_run_killed_between_the_srt_and_the_manifest(tmp_path):
    srt = _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR)
    stale = (tmp_path / "manifest" / f"{SHOW}.json").read_bytes()
    derive.main(["--repo", str(tmp_path), "--apply"])
    finished = _tree(tmp_path)
    (tmp_path / "manifest" / f"{SHOW}.json").write_bytes(stale)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == finished
    assert srt.exists()


@pytest.mark.parametrize("name", [f"{TITLE}.srt", f"{TITLE}.ass.xz"])
def test_a_file_that_does_not_match_its_recorded_hash_is_not_touched(tmp_path, capsys, name):
    srt = _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR)
    if name.endswith(".srt"):
        srt.write_text(_srt([(0, 1000, "edited by hand")]))
    else:
        (srt.parent / name).write_bytes(ex.compress_ass(_ass(REPAIRED[:1]).encode()))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 1

    assert _tree(tmp_path) == before
    assert "mismatch=1" in capsys.readouterr().out


def test_a_partially_reviewed_entry_is_rebuilt_keeps_its_status_and_is_named(tmp_path, capsys):
    _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR, status="partially_reviewed")

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _entry(tmp_path)["status"] == "partially_reviewed"
    assert f"note: {SHOW}/{SEASON}/{TITLE} is partially_reviewed" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra", [{"status": "reviewed"}, {"status": "partially_reviewed", "review": {"path": "x", "sha256": "0" * 64}}]
)
def test_a_reviewed_or_recorded_entry_is_kept_and_reported(tmp_path, capsys, extra):
    _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR, **extra)
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    assert f"kept-reviewed: {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


def test_a_failed_manifest_write_puts_the_old_srt_back(tmp_path, monkeypatch, capsys):
    _publish(tmp_path, _ass(REPAIRED), PRE_REPAIR)
    before = _tree(tmp_path)

    def fail(*_args):
        raise OSError("disk full")

    monkeypatch.setattr(derive, "write_manifest", fail)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 1

    assert _tree(tmp_path) == before
    assert "error=1" in capsys.readouterr().out


def test_reads_an_ass_whose_long_header_defeats_format_detection(tmp_path):
    ass = _ass(REPAIRED, project={f"Key {i}": "x" * 100 for i in range(200)})
    with pytest.raises(pysubs2.exceptions.FormatAutodetectionError):
        pysubs2.SSAFile.from_string(ass)
    srt = _publish(tmp_path, ass, PRE_REPAIR)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert "Gorgeous love." in srt.read_text()


def test_a_directory_without_manifests_is_an_error(tmp_path):
    assert derive.main(["--repo", str(tmp_path)]) == 1


@pytest.mark.parametrize("boundary", [10003, 10005, 10006, 10009])
def test_a_last_cue_abutting_the_previous_line_is_not_hidden_by_centisecond_rounding(tmp_path, capsys, boundary):
    cues = [(0, boundary, "Line 0"), (boundary, 12000, "Line 1")]
    _publish(tmp_path, _ass([_dub(0, boundary, "Line 0")]), _srt(cues))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert "truncated=1" in capsys.readouterr().out


def test_cues_dropped_from_the_middle_are_named(tmp_path, capsys):
    cues = _cues(20)
    _publish(tmp_path, _ass([_dub(s, e, t) for i, (s, e, t) in enumerate(cues) if i not in (10, 11)]), _srt(cues))

    derive.main(["--repo", str(tmp_path), "--apply"])

    note = f"note: {SHOW}/{SEASON}/{TITLE}: 2 .srt cues have no dialogue or song in the .ass"
    assert note in capsys.readouterr().out


@pytest.mark.parametrize("srt_text", ["", "not a subtitle file"])
def test_an_srt_with_no_readable_cues_cannot_vouch_for_the_ass(tmp_path, capsys, srt_text):
    _publish(tmp_path, _ass(REPAIRED), srt_text)
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 1

    assert _tree(tmp_path) == before
    assert "unparseable=1" in capsys.readouterr().out


def test_the_rebuilt_srt_is_the_one_the_exporter_would_publish(tmp_path):
    ass = _ass(REPAIRED)
    srt = _publish(tmp_path, ass, PRE_REPAIR)

    derive.main(["--repo", str(tmp_path), "--apply"])

    subs = pysubs2.SSAFile.from_string(ass, format_="ass")
    assert srt.read_text() == ex._srt_from_events(ex._dialogue_events(subs))


# The reviewer's F1 and F2 on 9a9d8b0f. The fix belongs in the exporter's shared keep-check, not in this tool.
AWAITING_SHARED_RULE = "--apply drops published cues and reports success until the exporter's replacement keep-check lands"


@pytest.mark.xfail(strict=True, reason=AWAITING_SHARED_RULE)
def test_f1_a_tail_lying_under_a_song_is_not_dropped(tmp_path, capsys):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[:10]]
    events.append(_dub(cues[10][0], cues[-1][1], "sung", style="ED1-English"))
    _publish(tmp_path, _ass(events), _srt(cues))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert f": {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


@pytest.mark.xfail(strict=True, reason=AWAITING_SHARED_RULE)
def test_f2_a_last_cue_overlapping_the_only_line_is_not_dropped(tmp_path, capsys):
    _publish(tmp_path, _ass([_dub(0, 1000, "Line 0")]), _srt([(0, 1000, "Line 0"), (900, 2000, "Line 1")]))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert f": {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out
