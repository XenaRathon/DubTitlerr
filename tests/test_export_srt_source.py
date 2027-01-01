"""#475: the published .srt comes from the delivered track, and a cut-short track is refused."""

import json
import lzma
import os
import shutil
import subprocess

import pysubs2
import pytest
from ass_fixtures import ass

import common
import decisions
import publish_gate
import tools.export_subtitles as es

TITLE = "One Pace - S31E01"


def _episode(tmp_path, conf_cards):
    season = tmp_path / "One Pace" / "Season 31"
    season.mkdir(parents=True, exist_ok=True)
    stem = str(season / TITLE)
    with open(stem + ".mkv", "wb") as f:
        f.write(b"x")
    common.write_stamp(stem + common.STAMP_SUFFIX, stem + ".mkv")
    if conf_cards is not None:
        with open(stem + es.CONF_SUFFIX, "w", encoding="utf-8") as f:
            json.dump(conf_cards, f)
    return stem


def _cards(count, start=0.0):
    return [{"start": start + i * 3.0, "end": start + i * 3.0 + 2.0, "text": f"line {i}"} for i in range(count)]


def _lines(count, start=0.0):
    return [(start + i * 3.0, start + i * 3.0 + 2.0, "Dubtitles", f"line {i}") for i in range(count)]


def _kwargs(ass_text):
    def extractor(video, index, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(ass_text)
        return True

    return {"probe": lambda video: 700.0, "stream_finder": lambda video: 3, "extractor": extractor}


def _export(tmp_path, stem, ass_text):
    return es.export_episode(stem, str(tmp_path / "out"), **_kwargs(ass_text))


def _published(tmp_path, suffix=".srt"):
    return tmp_path / "out" / "One Pace" / "Season 31" / (TITLE + suffix)


def _tree(tmp_path):
    out = tmp_path / "out"
    return {str(p.relative_to(out)): p.read_bytes() for p in out.rglob("*") if p.is_file()}


def test_the_srt_is_the_track_dialogue_not_the_conf_text(tmp_path):
    stem = _episode(tmp_path, [{"start": 1.0, "end": 3.0, "text": "Gorgeous love My life is"}])
    track = ass(
        (0.5, 1.5, "Signs", r"{\pos(10,10)}SHOP"),
        (1.0, 3.0, "Dubtitles", r"{\i1}Gorgeous love.{\i0}\NMy life is"),
    )

    entry = _export(tmp_path, stem, track)

    assert entry is not None
    assert _published(tmp_path).read_text() == "1\n00:00:01,000 --> 00:00:03,000\nGorgeous love.\nMy life is\n"


def test_a_track_whose_every_style_is_default_contributes_every_event(tmp_path):
    stem = _episode(tmp_path, None)

    _export(tmp_path, stem, ass((0.0, 1.0, "Default", "one"), (2.0, 3.0, "Default", "two")))

    assert _published(tmp_path).read_text() == (
        "1\n00:00:00,000 --> 00:00:01,000\none\n\n2\n00:00:02,000 --> 00:00:03,000\ntwo\n"
    )


@pytest.mark.parametrize(
    "track",
    [ass(), ass((0.0, 1.0, "Signs", "SHOP"), (2.0, 3.0, "Default", "two"))],
    ids=["no events", "styled, no Dubtitles"],
)
def test_a_track_with_no_dialogue_publishes_nothing(tmp_path, capsys, track):
    stem = _episode(tmp_path, _cards(2))

    assert _export(tmp_path, stem, track) is None

    assert _tree(tmp_path) == {}
    assert "no dialogue" in capsys.readouterr().err


def test_a_track_ending_far_before_conf_leaves_the_published_files_untouched(tmp_path, capsys):
    stem = _episode(tmp_path, _cards(20))
    entries, _ = es.plan_export([stem], str(tmp_path / "out"), {}, **_kwargs(ass(*_lines(20))))
    published = {es.entry_key("One Pace", "Season 31", TITLE): dict(entries[0], source="0:0")}
    before = _tree(tmp_path)
    capsys.readouterr()

    after, stats = es.plan_export([stem], str(tmp_path / "out"), published, **_kwargs(ass(*_lines(4))))

    assert _tree(tmp_path) == before
    assert after == list(published.values()), "the old fingerprint stays, so the next run retries"
    assert stats["skipped"] == 1
    assert "16 conf.json cards after the track's last dialogue" in capsys.readouterr().err


def test_a_late_sign_does_not_hide_cut_short_dialogue(tmp_path):
    stem = _episode(tmp_path, _cards(20))

    assert _export(tmp_path, stem, ass(*_lines(4), (100.0, 101.0, "Signs", "THE END"))) is None

    assert _tree(tmp_path) == {}


@pytest.mark.parametrize("missing, exported", [(0, True), (1, False)])
def test_a_single_uncovered_conf_cue_after_the_last_line_refuses(tmp_path, capsys, missing, exported):
    stem = _episode(tmp_path, _cards(10 + missing))

    assert (_export(tmp_path, stem, ass(*_lines(10))) is not None) is exported
    assert ("1 conf.json cards after the track's last dialogue" in capsys.readouterr().err) is not exported


def test_cards_over_a_trailing_ending_song_do_not_count(tmp_path):
    stem = _episode(tmp_path, _cards(4) + _cards(20, start=100.0))

    entry = _export(tmp_path, stem, ass(*_lines(4), (100.0, 170.0, "ED1-English", "la la")))

    assert entry is not None
    assert lzma.decompress(_published(tmp_path, ".ass.xz").read_bytes())


def test_a_delivered_ass_sidecar_is_checked_and_yields_the_srt(tmp_path):
    stem = _episode(tmp_path, _cards(20))
    sidecar = stem + ".eng.dubtitles.ass"

    def deliver(text):
        with open(sidecar, "w", encoding="utf-8") as f:
            f.write(text)
        common.write_stamp(stem + common.STAMP_SUFFIX, stem + ".mkv", mode="sidecar", sidecar=os.path.basename(sidecar))
        return es.export_episode(stem, str(tmp_path / "out"), probe=lambda video: 700.0)

    assert deliver(ass(*_lines(4))) is None
    assert deliver(ass(*_lines(20))) is not None
    assert _published(tmp_path).read_text().endswith("line 19\n")


def test_an_episode_with_no_conf_reports_that_completeness_was_not_checked(tmp_path, capsys):
    stem = _episode(tmp_path, None)

    assert _export(tmp_path, stem, ass(*_lines(2))) is not None

    assert "completeness not checked" in capsys.readouterr().err


@pytest.mark.parametrize("returncode", [0, 1])
@pytest.mark.parametrize(
    "stderr",
    [
        "[in#0/matroska,webm @ 0x55] File ended prematurely\n",
        "[matroska,webm @ 0x55] Unknown-sized element at 0xe31 inside parent with finite size\n",
        "[matroska,webm @ 0x55] 0x00 at pos 2431 (0x97f) invalid as first byte of an EBML number\n",
        "a message no list of phrases would hold\n",
    ],
)
def test_any_error_output_from_ffmpeg_fails_the_extraction(capsys, stderr, returncode):
    class Result:
        pass

    Result.returncode, Result.stderr = returncode, stderr

    assert es.extract_ass("video.mkv", 0, "out.ass", run=lambda *a, **k: Result()) is False
    assert stderr.strip() in capsys.readouterr().err


def _junk_tail(data):
    return data[: len(data) // 2] + b"\xff" * 4096


def _zero_hole(data):
    at = len(data) // 3
    return data[:at] + bytes(1024) + data[at + 1024 :]


def _overwritten_middle(data):
    at = len(data) // 3
    return data[:at] + b"\xff" * 512 + data[at + 512 :]


@pytest.mark.parametrize(
    "damage, healthy",
    [(None, True), (_junk_tail, False), (_zero_hole, False), (_overwritten_middle, False)],
    ids=["undamaged", "junk tail", "zero hole", "overwritten middle"],
)
def test_extracting_from_a_damaged_real_mkv_fails(tmp_path, damage, healthy):
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed")
    source, video = tmp_path / "in.ass", tmp_path / "video.mkv"
    source.write_text(ass(*_lines(40)), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-c", "copy", str(video)], check=True)
    if damage:
        video.write_bytes(damage(video.read_bytes()))

    assert es.extract_ass(str(video), 0, str(tmp_path / "out.ass")) is healthy


def _publish_then_damage_conf(tmp_path, conf_text):
    """A complete 20-line export, then conf.json replaced by `conf_text` (removed when None)."""
    stem = _episode(tmp_path, _cards(20))
    assert _export(tmp_path, stem, ass(*_lines(20))) is not None
    if conf_text is None:
        os.remove(stem + es.CONF_SUFFIX)
    else:
        with open(stem + es.CONF_SUFFIX, "w", encoding="utf-8") as f:
            f.write(conf_text)
    return stem


UNVERIFIABLE_CONF = {
    "absent": None,
    "truncated json": '{"cards": [{"start": 0',
    "not a list": '{"cards": []}',
    "empty list": "[]",
    "blank text": json.dumps([dict(c, text="") for c in _cards(20)]),
    "missing text": json.dumps([{"start": c["start"], "end": c["end"]} for c in _cards(20)]),
    "end before start": json.dumps([dict(c, end=c["start"]) for c in _cards(20)]),
}


@pytest.mark.parametrize("conf_text", UNVERIFIABLE_CONF.values(), ids=UNVERIFIABLE_CONF)
def test_a_shorter_track_never_replaces_a_complete_copy_when_conf_cannot_vouch(tmp_path, capsys, conf_text):
    stem = _publish_then_damage_conf(tmp_path, conf_text)
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(4))) is None

    assert _tree(tmp_path) == before
    assert "keeping existing published files" in capsys.readouterr().err


@pytest.mark.parametrize("conf_text", ['{"cards": [{"start": 0', '{"cards": []}'], ids=["truncated json", "not a list"])
def test_an_unreadable_conf_publishes_nothing(tmp_path, conf_text):
    stem = _episode(tmp_path, None)
    with open(stem + es.CONF_SUFFIX, "w", encoding="utf-8") as f:
        f.write(conf_text)

    assert _export(tmp_path, stem, ass(*_lines(20))) is None
    assert _tree(tmp_path) == {}


def test_a_track_that_ends_early_with_as_many_lines_is_also_shorter(tmp_path):
    stem = _publish_then_damage_conf(tmp_path, None)
    before = _tree(tmp_path)
    squeezed = [(i * 1.0, i * 1.0 + 0.5, "Dubtitles", f"line {i}") for i in range(20)]

    assert _export(tmp_path, stem, ass(*squeezed)) is None
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("count", [20, 22], ids=["as long", "longer"])
def test_a_track_no_shorter_than_the_published_copy_still_replaces_it(tmp_path, count):
    stem = _publish_then_damage_conf(tmp_path, None)
    reworded = [(s, e, style, f"new {text}") for s, e, style, text in _lines(count)]

    assert _export(tmp_path, stem, ass(*reworded)) is not None
    assert f"new line {count - 1}" in _published(tmp_path).read_text()


def test_a_published_copy_that_cannot_be_read_is_not_replaced_unverified(tmp_path):
    stem = _publish_then_damage_conf(tmp_path, None)
    _published(tmp_path, ".ass.xz").write_bytes(b"not xz")
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(20))) is None
    assert _tree(tmp_path) == before


def test_the_checked_lines_record_holds_the_same_lines_as_the_srt(tmp_path):
    stem = _episode(tmp_path, None)
    track = ass((0.0, 1.0, "Default", "one"), (2.0, 3.0, "Default", "two"))

    _export(tmp_path, stem, track)

    record = json.loads(_published(tmp_path, es.REVIEW_SUFFIX).read_text())
    assert len(record["lines"]) == 2
    assert [c["text"] for c in es._published_cards(track, None)] == ["one", "two"]


@pytest.mark.parametrize(
    "published_ass",
    [ass(*_lines(4)), ass(*[(s, e, "Signs", t) for s, e, _style, t in _lines(20)])],
    ids=["short .ass", ".ass with no recognised dialogue"],
)
def test_a_complete_srt_is_kept_even_when_the_ass_beside_it_is_not(tmp_path, published_ass):
    stem = _publish_then_damage_conf(tmp_path, None)
    _published(tmp_path, ".ass.xz").write_bytes(es.compress_ass(published_ass.encode()))
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(4))) is None

    assert _tree(tmp_path) == before


# --- the shared completeness rule ------------------------------------------------------------


def _subs(*events):
    return pysubs2.SSAFile.from_string(ass(*events), format_="ass")


def test_uncovered_cues_are_those_anywhere_that_no_dialogue_covers():
    subs = _subs(
        (0.0, 2.0, "Dubtitles", "a"),
        (10.0, 20.0, "ED1-English", "la"),
        (30.0, 31.0, "Signs", "END"),
        (40.0, 41.0, "Dubtitles", "b"),
    )
    cues = [(0, 2000), (1500, 2500), (2000, 3000), (12000, 13000), (30000, 31000), (40000, 41000)]

    assert es.uncovered_cues(subs, cues) == [(2000, 3000), (12000, 13000), (30000, 31000)]


def test_a_few_milliseconds_of_a_neighbour_do_not_cover_a_cue():
    subs = _subs((0.0, 2.0, "Dubtitles", "a"), (4.0, 6.0, "Dubtitles", "c"))

    assert es.uncovered_cues(subs, [(1995, 4005)]) == [(1995, 4005)]


def test_a_track_covers_its_own_cues_however_short():
    events = [(0.0, 0.0, "Dubtitles", "a"), (1.0, 1.01, "Dubtitles", "b"), (2.0, 4.0, "Dubtitles", "c")]

    assert es.uncovered_cues(_subs(*events), [(0, 0), (1000, 1010), (2000, 4000)]) == []


def test_every_cue_is_uncovered_when_the_track_has_no_dialogue():
    subs = pysubs2.SSAFile.from_string(ass(), format_="ass")

    assert es.uncovered_cues(subs, [(0, 1000)]) == [(0, 1000)]


@pytest.mark.parametrize("conf", [_cards(4), None], ids=["conf agrees with the short track", "no conf"])
def test_one_published_srt_cue_after_the_last_line_keeps_the_files(tmp_path, capsys, conf):
    stem = _publish_then_damage_conf(tmp_path, None if conf is None else json.dumps(conf))
    before = _tree(tmp_path)
    capsys.readouterr()

    assert _export(tmp_path, stem, ass(*_lines(19 if conf is None else 4))) is None

    assert _tree(tmp_path) == before
    assert "published .srt" in capsys.readouterr().err


def test_published_srt_cues_that_only_a_song_of_the_new_track_covers_keep_the_files(tmp_path):
    stem = _episode(tmp_path, _cards(4))
    lyrics = [(100.0, 102.0, "Dubtitles", "la"), (103.0, 105.0, "Dubtitles", "la la")]
    assert _export(tmp_path, stem, ass(*_lines(4), *lyrics)) is not None
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(4), (100.0, 110.0, "ED1-English", "la la"))) is None

    assert _tree(tmp_path) == before


def test_a_published_srt_that_cannot_be_read_is_kept_even_when_conf_agrees(tmp_path):
    stem = _episode(tmp_path, _cards(4))
    assert _export(tmp_path, stem, ass(*_lines(4))) is not None
    _published(tmp_path).write_text("not a subtitle")
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(4))) is None

    assert _tree(tmp_path) == before


# --- every export is compared with every published file ----------------------------------------


def _only(tmp_path, suffix):
    """Leave one published subtitle file beside the record."""
    for other in (".srt", ".ass.xz"):
        if other != suffix:
            _published(tmp_path, other).unlink()


def _as_legacy_ass(tmp_path):
    xz = _published(tmp_path, ".ass.xz")
    _published(tmp_path, ".ass").write_bytes(es.decompress_ass(xz.read_bytes()))
    xz.unlink()
    _published(tmp_path).unlink()


@pytest.mark.parametrize(
    "keep",
    [lambda t: None, lambda t: _only(t, ".ass.xz"), lambda t: _only(t, ".srt"), _as_legacy_ass],
    ids=["both", ".ass.xz only", ".srt only", "legacy .ass only"],
)
@pytest.mark.parametrize(
    "track, conf",
    [
        (_lines(3) + [_lines(40)[-1]], _cards(40)),
        (_lines(4), _cards(4)),
        ([line for i, line in enumerate(_lines(40)) if i != 20], _cards(40)),
    ],
    ids=["middle dropped", "short conf agrees", "one middle line"],
)
def test_a_track_missing_published_lines_replaces_nothing_even_when_conf_agrees(tmp_path, keep, track, conf):
    stem = _episode(tmp_path, _cards(40))
    assert _export(tmp_path, stem, ass(*_lines(40))) is not None
    keep(tmp_path)
    with open(stem + es.CONF_SUFFIX, "w", encoding="utf-8") as f:
        json.dump(conf, f)
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*track)) is None

    assert _tree(tmp_path) == before


@pytest.mark.parametrize("gone", [2, 9], ids=["middle", "last"])
def test_a_line_a_human_removed_does_not_keep_the_old_files(tmp_path, gone):
    stem = _episode(tmp_path, _cards(10))
    assert _export(tmp_path, stem, ass(*_lines(10))) is not None
    card = _cards(10)[gone]
    store = {}
    decisions.record_removal(store, card["text"], card["text"], stem, line_start=card["start"], line_end=card["end"])
    track = ass(*[line for i, line in enumerate(_lines(10)) if i != gone])

    assert es.export_episode(stem, str(tmp_path / "out"), store=store, **_kwargs(track)) is not None

    assert card["text"] + "\n" not in _published(tmp_path).read_text()


def test_a_removal_does_not_excuse_other_missing_lines(tmp_path):
    stem = _episode(tmp_path, _cards(10))
    assert _export(tmp_path, stem, ass(*_lines(10))) is not None
    store = {}
    decisions.record_removal(store, "line 2", "line 2", stem, line_start=6.0, line_end=8.0)
    before = _tree(tmp_path)
    track = ass(*[line for i, line in enumerate(_lines(10)) if i not in (2, 5)])

    assert es.export_episode(stem, str(tmp_path / "out"), store=store, **_kwargs(track)) is None

    assert _tree(tmp_path) == before


# --- the .srt is well formed -------------------------------------------------------------------


def test_the_srt_has_no_blank_line_in_a_cue_and_is_in_time_order(tmp_path):
    stem = _episode(tmp_path, None)
    track = ass(
        (5.0, 8.0, "Dubtitles", "Third line"),
        (1.0, 4.0, "Dubtitles", r"First line\N \N\NSecond line"),
        (9.0, 8.5, "Dubtitles", "Backwards"),
    )

    assert _export(tmp_path, stem, track) is not None

    assert publish_gate.parse_srt(_published(tmp_path).read_text()) == [
        (1.0, 4.0, "First line\nSecond line"),
        (5.0, 8.0, "Third line"),
        (9.0, 9.0, "Backwards"),
    ]


# --- the one predicate: every published cue is still there in time -----------------------------

_SONG = (10.0, 1400.0, "ED1-English", "la")


def _publish_complete(tmp_path, lines=40):
    stem = _episode(tmp_path, _cards(lines))
    assert _export(tmp_path, stem, ass(*_lines(lines))) is not None
    return stem


def _refused(tmp_path, stem, track):
    before = _tree(tmp_path)
    assert _export(tmp_path, stem, ass(*track)) is None
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("conf", [True, False], ids=["conf", "no conf"])
def test_an_over_long_song_in_the_new_track_does_not_mask_missing_lines(tmp_path, conf):
    stem = _publish_complete(tmp_path)
    if not conf:
        os.remove(stem + es.CONF_SUFFIX)

    _refused(tmp_path, stem, [*_lines(4), _SONG])


def test_an_over_long_song_already_published_does_not_mask_the_next_cut_track(tmp_path):
    stem = _publish_complete(tmp_path)
    assert _export(tmp_path, stem, ass(*_lines(40), _SONG)) is not None

    _refused(tmp_path, stem, [*_lines(4), _SONG])


def test_a_lost_line_is_noticed_when_the_line_count_and_end_are_preserved(tmp_path):
    stem = _publish_complete(tmp_path)
    track = _lines(40)
    track[10:12] = [(31.9, 34.0, "Dubtitles", "line 11")]
    track[5:6] = [(15.0, 16.0, "Dubtitles", "line"), (16.0, 17.0, "Dubtitles", "5")]
    assert len(track) == 40

    _refused(tmp_path, stem, track)


@pytest.mark.parametrize(
    "events, covered",
    [
        ([(0.0, 1.0)], True),
        ([(0.0, 0.99)], False),
        ([(0.0, 0.5), (1.5, 2.0)], True),
        ([(0.0, 0.5), (1.6, 2.0)], False),
        ([(0.0, 0.6), (0.0, 0.6)], False),
    ],
    ids=["half", "just under half", "two halves", "two short parts", "overlapping events count once"],
)
def test_a_cue_needs_half_its_duration_under_the_union_of_the_dialogue(events, covered):
    subs = _subs(*[(s, e, "Dubtitles", "x") for s, e in events])

    assert (es.uncovered_cues(subs, [(0, 2000)]) == []) is covered


@pytest.mark.parametrize("text", ["line", "corrected line"], ids=["unchanged", "text corrected"])
def test_a_re_export_of_the_same_timing_is_accepted(tmp_path, text):
    stem = _publish_complete(tmp_path)

    assert _export(tmp_path, stem, ass(*[(s, e, st, t.replace("line", text)) for s, e, st, t in _lines(40)])) is not None

    assert f"\n{text} 39\n" in _published(tmp_path).read_text()


def test_a_published_ass_with_no_recognised_dialogue_is_not_replaced(tmp_path):
    stem = _publish_complete(tmp_path, 4)
    _only(tmp_path, ".ass.xz")
    signs = ass(*[(s, e, "Signs", t) for s, e, _style, t in _lines(20)])
    _published(tmp_path, ".ass.xz").write_bytes(es.compress_ass(signs.encode()))

    _refused(tmp_path, stem, _lines(4))


@pytest.mark.parametrize("published_song", [True, False], ids=["song published", "first publish"])
def test_conf_cards_sung_over_a_song_do_not_refuse(tmp_path, published_song):
    stem = _episode(tmp_path, _cards(4) + _cards(20, start=100.0))
    track = ass(*_lines(4), (100.0, 170.0, "ED1-English", "la la"))
    if published_song:
        assert _export(tmp_path, stem, track) is not None

    assert _export(tmp_path, stem, track) is not None


def test_conf_cards_under_a_song_only_the_new_track_has_refuse_a_replacement(tmp_path):
    stem = _publish_complete(tmp_path, 4)
    with open(stem + es.CONF_SUFFIX, "w", encoding="utf-8") as f:
        json.dump(_cards(4) + _cards(20, start=100.0), f)

    _refused(tmp_path, stem, [*_lines(4), (100.0, 170.0, "ED1-English", "la la")])


def test_a_track_with_a_backwards_line_covers_its_own_published_cue(tmp_path):
    stem = _episode(tmp_path, None)
    track = ass(*_lines(3), (9.0, 8.5, "Dubtitles", "Backwards"))
    assert _export(tmp_path, stem, track) is not None

    assert _export(tmp_path, stem, track) is not None
