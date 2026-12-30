"""#475: the published .srt comes from the delivered track, and a cut-short track is refused."""

import json
import lzma
import os

import pysubs2
import pytest
from ass_fixtures import ass

import common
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


@pytest.mark.parametrize(
    "stderr",
    [
        "[in#0/matroska,webm @ 0x55] File ended prematurely\n",
        "[in#0/matroska,webm @ 0x55] Element at 0x18f5e3 ending at 0x191876 exceeds containing master element\n",
        "[in#0/matroska,webm @ 0x55] Error during demuxing: Input/output error\n",
        "[matroska,webm @ 0x55] Read error\n",
    ],
)
def test_an_extraction_that_reports_a_cut_or_unreadable_input_has_failed(capsys, stderr):
    class Result:
        returncode = 0

    Result.stderr = stderr

    assert es.extract_ass("video.mkv", 0, "out.ass", run=lambda *a, **k: Result()) is False
    assert stderr.strip() in capsys.readouterr().err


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


def test_uncovered_cues_are_those_after_the_last_dialogue_that_no_song_covers():
    subs = pysubs2.SSAFile.from_string(
        ass((0.0, 2.0, "Dubtitles", "a"), (10.0, 20.0, "ED1-English", "la"), (30.0, 31.0, "Signs", "END")), format_="ass"
    )
    cues = [(0, 2000), (1500, 2500), (2000, 3000), (12000, 13000), (30000, 31000)]

    assert es.uncovered_cues(subs, cues) == [(2000, 3000), (30000, 31000)]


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


def test_published_srt_cues_under_a_song_do_not_keep_the_files(tmp_path):
    stem = _episode(tmp_path, _cards(4))
    lyrics = [(100.0, 102.0, "Dubtitles", "la"), (103.0, 105.0, "Dubtitles", "la la")]
    assert _export(tmp_path, stem, ass(*_lines(4), *lyrics)) is not None

    assert _export(tmp_path, stem, ass(*_lines(4), (100.0, 110.0, "ED1-English", "la la"))) is not None

    assert "la la" not in _published(tmp_path).read_text()


def test_a_published_srt_that_cannot_be_read_is_kept_even_when_conf_agrees(tmp_path):
    stem = _episode(tmp_path, _cards(4))
    assert _export(tmp_path, stem, ass(*_lines(4))) is not None
    _published(tmp_path).write_text("not a subtitle")
    before = _tree(tmp_path)

    assert _export(tmp_path, stem, ass(*_lines(4))) is None

    assert _tree(tmp_path) == before
