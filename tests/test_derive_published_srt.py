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
        ([_dub(0, 1000, "Line 0"), _dub(2000, 3000, "Line 1")], "incomplete"),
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
    assert f"incomplete: {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


def test_a_spoken_cue_after_a_song_still_counts_as_cut_short(tmp_path, capsys):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[:10]]
    events.append(_dub(cues[10][0], cues[-2][1], "sung", style="ED1-English"))
    _publish(tmp_path, _ass(events), _srt(cues))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert "incomplete=1" in capsys.readouterr().out


def _refusal(count, total, first):
    return (
        f"incomplete: {SHOW}/{SEASON}/{TITLE}: {count} of {total} .srt cues are not covered by the .ass dialogue, "
        f"the first at {first:.1f}s"
    )


@pytest.mark.parametrize("dropped", [(10,), (10, 11)])
def test_cues_dropped_from_the_middle_keep_both_files_and_are_listed(tmp_path, capsys, dropped):
    cues = _cues(20)
    _publish(tmp_path, _ass([_dub(s, e, t) for i, (s, e, t) in enumerate(cues) if i not in dropped]), _srt(cues))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    assert _refusal(len(dropped), 20, 20) in capsys.readouterr().out


def test_sung_cues_the_ass_does_not_carry_keep_both_files_and_are_listed(tmp_path, capsys):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[3:]]
    events.append(_dub(cues[0][0], cues[2][1], "sung", style="ED1-English"))
    _publish(tmp_path, _ass(events), _srt(cues))
    before = _tree(tmp_path)

    assert derive.main(["--repo", str(tmp_path), "--apply"]) == 0

    assert _tree(tmp_path) == before
    assert _refusal(3, 20, 0) in capsys.readouterr().out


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
    assert "incomplete=1" in capsys.readouterr().out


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


def test_f1_a_tail_lying_under_a_song_is_not_dropped(tmp_path, capsys):
    cues = _cues(20)
    events = [_dub(s, e, t) for s, e, t in cues[:10]]
    events.append(_dub(cues[10][0], cues[-1][1], "sung", style="ED1-English"))
    _publish(tmp_path, _ass(events), _srt(cues))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert f": {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


def test_f2_a_last_cue_overlapping_the_only_line_is_not_dropped(tmp_path, capsys):
    _publish(tmp_path, _ass([_dub(0, 1000, "Line 0")]), _srt([(0, 1000, "Line 0"), (900, 2000, "Line 1")]))
    before = _tree(tmp_path)

    derive.main(["--repo", str(tmp_path), "--apply"])

    assert _tree(tmp_path) == before
    assert f": {SHOW}/{SEASON}/{TITLE}" in capsys.readouterr().out


# --drop-uncovered: the one-time, listed-episodes-only override.

KEY = f"{SHOW}/{SEASON}/{TITLE}"
OTHER = "Show - S01E02 - Second"
SUNG = _srt([(0, 1000, "la la\nsung words"), (2000, 3000, "Line 1"), (4000, 5000, "Line 2")])
OPENING = _dub(0, 1000, "la", style="ED1-English")
SPOKEN = _ass([OPENING, _dub(2000, 3000, "Line 1."), _dub(4000, 5000, "Line 2")])


def _list(tmp_path, *keys):
    path = tmp_path / "episodes.txt"
    path.write_text("".join(f"{k}\n" for k in keys), encoding="utf-8")
    return str(path)


def _override(repo, listing, *extra):
    return derive.main(["--repo", str(repo), "--drop-uncovered", listing, *extra])


def test_only_a_listed_episode_drops_its_uncovered_cues_and_each_is_printed(tmp_path, capsys):
    repo = tmp_path / "repo"
    listed = _publish(repo, SPOKEN, SUNG)
    unlisted = _publish(repo, SPOKEN, SUNG, title=OTHER)
    listing = _list(tmp_path, "# approved", "", KEY)

    assert _override(repo, listing, "--apply") == 0

    assert [c.plaintext for c in pysubs2.load(str(listed), format_="srt")] == ["Line 1.", "Line 2"]
    assert unlisted.read_text() == SUNG
    out = capsys.readouterr().out
    assert f"drop: {KEY}: 0.0-1.0s: la la sung words\n" in out
    assert out.count("drop: ") == 1
    assert f"incomplete: {SHOW}/{SEASON}/{OTHER}" in out


def test_the_dry_run_with_a_list_prints_the_drops_and_writes_nothing(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, SPOKEN, SUNG)
    before = _tree(repo)

    assert _override(repo, _list(tmp_path, KEY)) == 0

    assert _tree(repo) == before
    out = capsys.readouterr().out
    assert f"drop: {KEY}: 0.0-1.0s: la la sung words" in out
    assert "would-rebuild=1" in out


def test_a_second_run_with_the_list_changes_nothing(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, SPOKEN, SUNG)
    listing = _list(tmp_path, KEY)
    _override(repo, listing, "--apply")
    after_first = _tree(repo)
    capsys.readouterr()

    assert _override(repo, listing, "--apply") == 0

    assert _tree(repo) == after_first
    assert "matches=1" in capsys.readouterr().out


@pytest.mark.parametrize(
    "ass, srt",
    [
        # the track stops early
        (_ass([_dub(s, e, t) for s, e, t in _cues(10)]), _srt(_cues(20))),
        # the lost tail lies under a song event
        (
            _ass([*[_dub(s, e, t) for s, e, t in _cues(10)], _dub(20000, 39000, "sung", style="ED1-English")]),
            _srt(_cues(20)),
        ),
        # the last cue overlaps the only line
        (_ass([_dub(0, 1000, "Line 0")]), _srt([(0, 1000, "Line 0"), (900, 2000, "Line 1")])),
        # the last cue abuts the line, hidden by centisecond rounding
        (_ass([_dub(0, 10005, "Line 0")]), _srt([(0, 10005, "Line 0"), (10005, 12000, "Line 1")])),
    ],
    ids=["stops-early", "tail-under-a-song", "last-cue-overlaps", "abutting-rounding"],
)
def test_a_listed_episode_whose_track_is_cut_short_stays_refused(tmp_path, capsys, ass, srt):
    repo = tmp_path / "repo"
    _publish(repo, ass, srt)
    before = _tree(repo)

    assert _override(repo, _list(tmp_path, KEY), "--apply") == 0

    assert _tree(repo) == before
    out = capsys.readouterr().out
    assert f"incomplete: {KEY}: " in out
    assert f"cannot drop: {KEY}: " in out
    assert "\ndrop: " not in f"\n{out}"


@pytest.mark.parametrize(
    "ass, srt, extra, outcome, status",
    [
        (_ass([_dub(0, 1000, "A sign", style="Signs")]), SUNG, {}, "empty", 0),
        (SPOKEN, "not a subtitle file", {}, "unparseable", 1),
        (SPOKEN, SUNG, {"status": "reviewed"}, "kept-reviewed", 0),
        (SPOKEN, SUNG, {"sha256": "0" * 64}, "mismatch", 1),
    ],
    ids=["no-dialogue", "unreadable-srt", "reviewed", "hash-mismatch"],
)
def test_a_listed_episode_refused_for_another_reason_stays_refused(tmp_path, capsys, ass, srt, extra, outcome, status):
    repo = tmp_path / "repo"
    _publish(repo, ass, srt, **extra)
    before = _tree(repo)

    assert _override(repo, _list(tmp_path, KEY), "--apply") == status

    assert _tree(repo) == before
    out = capsys.readouterr().out
    assert f"{outcome}: {KEY}" in out
    assert "drop: " not in out


@pytest.mark.parametrize("lines", [[], ["# nothing"], [SHOW], [f"{SHOW}/{SEASON}/*"], [KEY, f"{SHOW}/{SEASON}/{OTHER}"]])
def test_a_list_that_is_empty_or_names_no_published_episode_stops_the_run(tmp_path, capsys, lines):
    repo = tmp_path / "repo"
    _publish(repo, SPOKEN, SUNG)
    before = _tree(repo)

    assert _override(repo, _list(tmp_path, *lines), "--apply") == 1

    assert _tree(repo) == before
    assert "error: " in capsys.readouterr().err


def test_an_unreadable_list_stops_the_run(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, SPOKEN, SUNG)
    before = _tree(repo)

    assert _override(repo, str(tmp_path / "missing.txt"), "--apply") == 1

    assert _tree(repo) == before
    assert "error: " in capsys.readouterr().err


def _kept(*indexes, extra=()):
    """A .ass that keeps these cues of _cues(20), plus any extra events."""
    return _ass([*[_dub(s, e, t) for i, (s, e, t) in enumerate(_cues(20)) if i in indexes], *extra])


def _song(start, end):
    return _dub(start, end, "sung", style="ED1-English")


@pytest.mark.parametrize(
    "ass, blocker",
    [
        (_kept(0, 19), "2.0-3.0s: Line 1 (not during a song event)"),
        (_kept(*range(5), 19), "10.0-11.0s: Line 5 (not during a song event)"),
        # one spoken cue among sung ones
        (_kept(*range(3, 10), *range(11, 20), extra=[_song(0, 5000)]), "20.0-21.0s: Line 10 (not during a song event)"),
        # less than half of the cue is inside the song
        (_kept(*range(1, 20), extra=[_song(0, 400)]), "0.0-1.0s: Line 0 (not during a song event)"),
        # a sign over the cue is not a song
        (_kept(*range(1, 20), extra=[_dub(0, 1000, "A SIGN", style="Signs")]), "0.0-1.0s: Line 0 (not during a song event)"),
        (_kept(*range(19)), "38.0-39.0s: Line 19 (after the last dialogue line, not during a song event)"),
        (_kept(*range(19), extra=[_song(38000, 39000)]), "38.0-39.0s: Line 19 (after the last dialogue line)"),
    ],
    ids=["front-loss", "middle-loss", "one-spoken", "under-half", "sign-only", "tail", "sung-tail"],
)
def test_a_cue_that_may_not_be_dropped_refuses_the_episode_and_is_named(tmp_path, capsys, ass, blocker):
    repo = tmp_path / "repo"
    _publish(repo, ass, _srt(_cues(20)))
    before = _tree(repo)

    assert _override(repo, _list(tmp_path, KEY), "--apply") == 0

    assert _tree(repo) == before
    out = capsys.readouterr().out
    assert f"incomplete: {KEY}: " in out
    assert f"cannot drop: {KEY}: {blocker}\n" in out
    assert "\ndrop: " not in f"\n{out}"


def test_a_cue_half_inside_a_song_is_dropped(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(1, 20), extra=[_song(0, 500)]), _srt(_cues(20)))

    assert _override(repo, _list(tmp_path, KEY)) == 0

    assert f"drop: {KEY}: 0.0-1.0s: Line 0\n" in capsys.readouterr().out


# --approved-cues: single cues the override may drop although the rules block them.


def _approved(tmp_path, *entries):
    path = tmp_path / "cues.txt"
    path.write_text("".join(f"{e}\n" for e in entries), encoding="utf-8")
    return str(path)


def _cue(start, text, key=KEY):
    return f"{key}\t{start}\t{text}"


def _both(repo, tmp_path, *entries, keys=(KEY,), apply=True):
    extra = ("--approved-cues", _approved(tmp_path, *entries), *(["--apply"] if apply else []))
    return _override(repo, _list(tmp_path, *keys), *extra)


@pytest.mark.parametrize(
    "ass, cue",
    [(_kept(*range(1, 20)), _cue(0, "Line 0")), (_kept(*range(19)), _cue(38000, "Line 19"))],
    ids=["outside-a-song", "after-the-last-line"],
)
def test_an_approved_cue_is_dropped_and_printed_as_approved(tmp_path, capsys, ass, cue):
    repo = tmp_path / "repo"
    srt = _publish(repo, ass, _srt(_cues(20)))

    assert _both(repo, tmp_path, "# approved", "", cue) == 0

    assert len(pysubs2.load(str(srt), format_="srt")) == 19
    out = capsys.readouterr().out
    assert f"drop: {KEY}: " in out
    assert " (approved)\n" in out
    assert "cannot drop: " not in out


@pytest.mark.parametrize(
    "entry",
    [_cue(1, "Line 0"), _cue(0, "line 0"), _cue(0, "Line 0", key=f"{SHOW}/{SEASON}/{OTHER}")],
    ids=["start-off-by-1ms", "other-text", "other-episode"],
)
def test_an_approval_that_does_not_name_the_cue_exactly_leaves_it_blocked(tmp_path, capsys, entry):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(1, 20)), _srt(_cues(20)))
    _publish(repo, _kept(*range(20)), _srt(_cues(20)), title=OTHER)
    before = _tree(repo)

    assert _both(repo, tmp_path, entry, keys=(KEY, f"{SHOW}/{SEASON}/{OTHER}")) == 0

    assert _tree(repo) == before
    assert f"cannot drop: {KEY}: 0.0-1.0s: Line 0 " in capsys.readouterr().out


def test_an_unapproved_cue_beside_an_approved_one_still_refuses_the_episode(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(2, 20)), _srt(_cues(20)))
    before = _tree(repo)

    assert _both(repo, tmp_path, _cue(0, "Line 0")) == 0

    assert _tree(repo) == before
    out = capsys.readouterr().out
    assert out.count("cannot drop: ") == 1
    assert f"cannot drop: {KEY}: 2.0-3.0s: Line 1 " in out
    assert "\ndrop: " not in f"\n{out}"


@pytest.mark.parametrize(
    "ass, extra, outcome, status",
    [
        (_ass([_dub(0, 1000, "A sign", style="Signs")]), {}, "empty", 0),
        (_kept(*range(1, 20)), {"status": "reviewed"}, "kept-reviewed", 0),
        (_kept(*range(1, 20)), {"sha256": "0" * 64}, "mismatch", 1),
    ],
    ids=["no-dialogue", "reviewed", "hash-mismatch"],
)
def test_an_approved_cue_does_not_lift_another_refusal(tmp_path, capsys, ass, extra, outcome, status):
    repo = tmp_path / "repo"
    _publish(repo, ass, _srt(_cues(20)), **extra)
    before = _tree(repo)

    assert _both(repo, tmp_path, _cue(0, "Line 0")) == status

    assert _tree(repo) == before
    assert f"{outcome}: {KEY}" in capsys.readouterr().out


def test_a_second_run_with_approved_cues_changes_nothing(tmp_path, capsys):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(1, 20)), _srt(_cues(20)))
    _both(repo, tmp_path, _cue(0, "Line 0"))
    after_first = _tree(repo)
    capsys.readouterr()

    assert _both(repo, tmp_path, _cue(0, "Line 0")) == 0

    assert _tree(repo) == after_first
    assert "matches=1" in capsys.readouterr().out


@pytest.mark.parametrize(
    "entries",
    [
        [],
        ["# nothing"],
        [f"{KEY}\t0"],
        [f"{KEY}\t0.0\tLine 0"],
        [f"{KEY}\t0\t"],
        [_cue(0, "Line 0"), _cue(0, "Line 0", key=f"{SHOW}/{SEASON}/{OTHER}")],
        [_cue(0, "Line 0", key=SHOW)],
    ],
    ids=["empty", "comment-only", "two-fields", "seconds", "no-text", "unlisted-episode", "show-wide"],
)
def test_a_bad_approved_cue_file_stops_the_run(tmp_path, capsys, entries):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(1, 20)), _srt(_cues(20)))
    before = _tree(repo)

    assert _both(repo, tmp_path, *entries) == 1

    assert _tree(repo) == before
    assert "error: " in capsys.readouterr().err


@pytest.mark.parametrize("path, listed", [("missing.txt", True), ("cues.txt", False)], ids=["unreadable", "no-list"])
def test_approved_cues_need_a_readable_file_and_an_episode_list(tmp_path, capsys, path, listed):
    repo = tmp_path / "repo"
    _publish(repo, _kept(*range(1, 20)), _srt(_cues(20)))
    _approved(tmp_path, _cue(0, "Line 0"))
    before = _tree(repo)
    args = ["--repo", str(repo), "--approved-cues", str(tmp_path / path), "--apply"]
    if listed:
        args += ["--drop-uncovered", _list(tmp_path, KEY)]

    assert derive.main(args) == 1

    assert _tree(repo) == before
    assert "error: " in capsys.readouterr().err
