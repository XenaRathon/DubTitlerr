"""Automatic contribution checks (contribution_checks.py, #224): format, safety, timing and the
guard that keeps human review. Invented shows and dialogue throughout."""

import hashlib
import random
import re
import socket
import time

import pysubs2
import pytest

import contribution_checks as cc
import review_record as rr
from tools import export_subtitles

SHOW, SEASON, TITLE = "Maple Harbor Chronicles", "Season 01", "Maple Harbor Chronicles - S01E01"
KEY = f"{SHOW}/{SEASON}/{TITLE}"
DURATION = 60.0
PEER = rr.derive_peer("aa" * 32, KEY)
AT = "2026-12-29T18:00:00Z"

# (start_ms, end_ms, text): eight cards in one minute, the last ending at 96% of it.
CARDS = [(1000 + 8000 * n, 3000 + 8000 * n, f"The ferry leaves from pier {n}.") for n in range(7)]
CARDS.append((56000, 58000, "Bring the lantern."))


def _stamp(ms, sep):
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    return f"{0:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def srt(cards=CARDS):
    return "".join(f"{i}\n{_stamp(a, ',')} --> {_stamp(b, ',')}\n{t}\n\n" for i, (a, b, t) in enumerate(cards, 1)).encode()


def ass(cards=CARDS, *, extra="", header="", style_size=48):
    def when(ms):
        return _stamp(ms, ".")[1:-1]

    events = "".join(f"Dialogue: 0,{when(a)},{when(b)},Dubtitles,,0,0,0,,{t}\n" for a, b, t in cards)
    return (
        "[Script Info]\nScriptType: v4.00+\nPlayResX: 1280\nPlayResY: 720\n" + header + "\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        f"Style: Dubtitles,Arial,{style_size},&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,2,"
        "10,10,10,1\n"
        "Style: Sign,Arial,30,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,0,8,10,10,10,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + events + extra
    ).encode()


def submission(files=None, **over):
    base = {
        "episode_key": KEY,
        "rights_confirmed": True,
        "duration_seconds": DURATION,
        "base_sha256": None,
        "files": {"ass": ass(), "srt": srt()} if files is None else files,
    }
    base.update(over)
    return base


def codes(verdict):
    return {reason.code for reason in verdict.reasons}


def published(verdict, *, record=None, status=None):
    """The published state a publisher would hold after writing an accepted verdict."""
    record_bytes = verdict.record if record is None else rr.dumps_record(record).encode()
    files = {}
    if verdict.files["ass"] is not None:
        files["ass"] = {"path": "a.ass.xz", "uncompressed_sha256": hashlib.sha256(verdict.files["ass"]).hexdigest()}
    if verdict.files["srt"] is not None:
        files["srt"] = {"path": "a.srt", "sha256": hashlib.sha256(verdict.files["srt"]).hexdigest()}
    entry = {
        "show": SHOW,
        "season": SEASON,
        "episode_title": TITLE,
        "duration_seconds": DURATION,
        "status": status or rr.manifest_status(rr.load_record(record_bytes)),
        "sha256": verdict.sha256,
        "files": {"ass": files.get("ass"), "srt": files.get("srt")},
        "review": {"path": rr.record_path(KEY), "sha256": hashlib.sha256(record_bytes).hexdigest()},
    }
    return {"entry": entry, "record": record_bytes, "files": dict(verdict.files)}


def first():
    verdict = cc.check_contribution(submission())
    assert verdict.accepted, verdict.reasons
    return verdict


def checked(*indexes, declare=False):
    """A published state whose record has the given lines checked (or a declared review)."""
    verdict = first()
    record = rr.load_record(verdict.record)
    if declare:
        record = rr.declare_reviewed(record, PEER, AT)
    else:
        record = rr.set_checked(record, [record["lines"][i]["id"] for i in indexes])
    return published(verdict, record=record)


def replacement(state, cards=CARDS, **over):
    files = over.pop("files", None) or {"ass": ass(cards), "srt": srt(cards)}
    return cc.check_contribution(submission(files, base_sha256=state["entry"]["sha256"], **over), state)


def reworded(index, text="The ferry was cancelled."):
    cards = list(CARDS)
    cards[index] = (cards[index][0], cards[index][1], text)
    return cards


# --- a passing contribution -------------------------------------------------------------


def test_a_passing_new_contribution_is_unreviewed_and_ready_to_publish():
    verdict = first()
    assert verdict.status == "unreviewed"
    assert verdict.reasons == ()
    assert verdict.replaces is None
    assert verdict.files == {"ass": ass(), "srt": srt()}
    record = rr.load_record(verdict.record)
    assert record["episode_key"] == KEY
    assert len(record["lines"]) == len(CARDS)
    assert not any(line["checked"] for line in record["lines"])
    assert verdict.record_pointer == {"path": rr.record_path(KEY), "sha256": hashlib.sha256(verdict.record).hexdigest()}
    assert verdict.sha256 == export_subtitles.content_hash(ass().decode(), srt().decode())


@pytest.mark.parametrize("files", [{"srt": srt()}, {"ass": ass()}])
def test_either_format_alone_is_accepted(files):
    assert cc.check_contribution(submission(files)).accepted


def test_no_network_is_used(monkeypatch):
    def refuse(*_a, **_k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    assert cc.check_contribution(submission()).accepted


def test_a_utf8_bom_and_crlf_are_accepted():
    data = b"\xef\xbb\xbf" + srt().replace(b"\n", b"\r\n")
    assert cc.check_contribution(submission({"srt": data})).accepted


def test_editor_state_is_removed_and_reported():
    header = "\n[Aegisub Project Garbage]\nVideo File: D:\\rips\\show\\episode.mkv\nAudio File: /home/someone/a.wav\n"
    verdict = cc.check_contribution(submission({"ass": ass(header=header)}))
    assert verdict.accepted, verdict.reasons
    assert b"Aegisub" not in verdict.files["ass"] and b"someone" not in verdict.files["ass"]
    assert b"[V4+ Styles]" in verdict.files["ass"]
    assert any("Aegisub" in note for note in verdict.notes)


def test_links_a_viewer_never_sees_are_accepted():
    header = "; Script generated by https://example.org/tool\nOriginal Script: www.example.org\n"
    extra = "Comment: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,subs by www.example.org\n"
    assert cc.check_contribution(submission({"ass": ass(header=header, extra=extra)})).accepted


@pytest.mark.parametrize("text", ["subs by www.example.org", "subs by www.{\\b1}example.org", "mail a@example.org"])
def test_a_link_in_any_visible_event_is_refused(text):
    extra = f"Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,{text}\n"
    assert codes(cc.check_contribution(submission({"ass": ass(extra=extra)}))) == {"link_or_email"}


def test_a_link_in_the_episode_key_is_refused():
    key = "Show www.example.org/Season 01/Show - S01E01"
    assert "bad_episode_key" in codes(cc.check_contribution(submission(episode_key=key)))


def _ass_with(old, new):
    data = ass()
    assert old in data
    return data.replace(old, new)


@pytest.mark.parametrize(
    "data",
    [
        _ass_with(b"Format: Layer, Start, End, Style,", b"Format: Layer, Start, End, Text,"),
        _ass_with(b"Format: Name, Fontname, Fontsize,", b"Format: Name, Fontsize, Fontname,"),
        _ass_with(b"[V4+ Styles]", b"[V4 Styles]"),
    ],
    ids=["event-fields", "style-fields", "old-styles"],
)
def test_an_ass_layout_a_player_would_read_differently_is_refused(data):
    assert "bad_format" in codes(cc.check_contribution(submission({"ass": data})))


@pytest.mark.parametrize("tag", ['<font size="1">', "<font color=#000000>", "<ruby>", "<i class=x>"])
def test_srt_markup_the_checks_cannot_see_is_refused(tag):
    verdict = cc.check_contribution(submission({"srt": srt(reworded(0, tag + "Hidden."))}))
    assert codes(verdict) == {"markup"}


def test_plain_srt_italics_and_a_less_than_sign_are_accepted():
    cards = reworded(0, "<i>Two < three</i> <3")
    assert cc.check_contribution(submission({"srt": srt(cards)})).accepted


def test_a_line_pysubs2_drops_from_a_checked_srt_cue_is_still_seen():
    state = checked(0)
    tampered = srt(reworded(3)).replace(b"pier 0.\n", b"pier 0.\n7\n", 1)
    verdict = replacement(state, files={"ass": ass(reworded(3)), "srt": tampered})
    assert not verdict.accepted
    assert codes(verdict) <= {"needs_second_install", "bad_format"}


@pytest.mark.parametrize(
    "files",
    [
        {"srt": srt(reworded(0, "a" * 200_000))},
        {"srt": srt(reworded(0, "{" * 200_000))},
        {"srt": srt(reworded(0, "www.-" * 40_000))},
        {"srt": srt() + b"a\n" * 200_000},
        {"ass": ass(reworded(0, "{" * 200_000))},
        {"ass": ass(extra="Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,," + "a" * 1_000_000 + "\n")},
        {"ass": ass(header="; " + "www.-" * 200_000 + "\n")},
    ],
    ids=["no-at", "braces", "dotted", "one-huge-cue", "ass-braces", "long-sign", "long-header"],
)
def test_hostile_text_is_judged_quickly(files):
    started = time.process_time()
    cc.check_contribution(submission(files))
    assert time.process_time() - started < 3


@pytest.mark.parametrize("kind", ["ass", "srt"])
def test_an_overlong_spoken_line_is_refused(kind):
    build = {"ass": ass, "srt": srt}[kind]
    verdict = cc.check_contribution(submission({kind: build(reworded(0, "word " * 1000))}))
    assert codes(verdict) == {"line_too_long"}


# --- the envelope -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "over, code",
    [
        ({"rights_confirmed": False}, "rights_not_confirmed"),
        ({"rights_confirmed": "yes"}, "rights_not_confirmed"),
        ({"status": "reviewed"}, "bad_submission"),
        ({"episode_key": "../../etc/passwd"}, "bad_episode_key"),
        ({"episode_key": 7}, "bad_episode_key"),
        ({"duration_seconds": None}, "bad_duration"),
        ({"duration_seconds": float("nan")}, "bad_duration"),
        ({"duration_seconds": True}, "bad_duration"),
        ({"duration_seconds": 10**400}, "bad_duration"),
        ({"base_sha256": "11" * 32}, "stale_base"),
        ({"files": {}}, "bad_submission"),
        ({"files": {"ass": None, "srt": None}}, "bad_submission"),
        ({"files": {"ass": "text"}}, "bad_submission"),
        ({"files": {"exe": b"x"}}, "bad_submission"),
        ({"files": [srt()]}, "bad_submission"),
    ],
)
def test_a_bad_envelope_is_refused(over, code):
    verdict = cc.check_contribution(submission(**over))
    assert not verdict.accepted
    assert code in codes(verdict)
    assert verdict.files is None and verdict.record is None


@pytest.mark.parametrize("junk", [None, [], "x", 3, {}, {"files": {"srt": srt()}}])
def test_a_junk_submission_is_refused_not_raised(junk):
    verdict = cc.check_contribution(junk)
    assert not verdict.accepted and verdict.reasons


# --- format and safety ------------------------------------------------------------------


@pytest.mark.parametrize(
    "files, code",
    [
        ({"srt": b"\xff\xfe\x00bad"}, "bad_encoding"),
        ({"srt": b"just some text"}, "no_dialogue"),
        ({"ass": b"just some text"}, "bad_format"),
        ({"srt": srt() + b"9\n00:00:59,000 -> nonsense --> x\nhi\n"}, "bad_format"),
        ({"ass": ass(extra="Dialogue: broken\n")}, "bad_format"),
        ({"ass": ass(header="\n[Fonts]\nfontname: x.ttf\nAAAA\n")}, "embedded_data"),
        ({"ass": ass(header="\n[Graphics]\nfilename: x.png\nAAAA\n")}, "embedded_data"),
        ({"ass": ass(header="Audio File: /home/someone/a.wav\n")}, "local_path"),
        ({"srt": srt(reworded(0, "Open C:\\Users\\someone\\list.txt now."))}, "local_path"),
        ({"srt": srt(reworded(0, "Visit https://example.org today."))}, "link_or_email"),
        ({"srt": srt(reworded(0, "Mail me at someone@example.org."))}, "link_or_email"),
        ({"ass": ass(reworded(0, "Visit www.example.org today."))}, "link_or_email"),
        ({"srt": srt(reworded(0, "A bad\x07bell."))}, "control_chars"),
        ({"srt": srt(reworded(0, "Turned \u202earound."))}, "control_chars"),
        ({"ass": ass(reworded(0, "Turned \u202earound."))}, "control_chars"),
        ({"ass": ass() + b"\x00"}, "control_chars"),
    ],
)
def test_a_format_or_safety_fault_is_refused(files, code):
    verdict = cc.check_contribution(submission(files))
    assert not verdict.accepted
    assert code in codes(verdict), verdict.reasons
    assert all(reason.message for reason in verdict.reasons)


def test_ass_line_breaks_are_not_mistaken_for_a_path():
    assert cc.check_contribution(submission({"ass": ass(reworded(0, "Wait:\\Nno\\Nway."))})).accepted


def test_an_oversized_file_is_refused_before_parsing(monkeypatch):
    monkeypatch.setitem(cc.MAX_BYTES, "srt", 100)
    verdict = cc.check_contribution(submission({"srt": srt()}))
    assert codes(verdict) == {"too_large"}


def test_too_many_lines_for_a_record_is_refused(monkeypatch):
    monkeypatch.setattr(rr, "MAX_LINES", 4)
    assert "bad_format" in codes(cc.check_contribution(submission()))


# --- timing -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cards, code",
    [
        ([(1000, 1000, "Now."), *CARDS[1:]], "bad_time"),
        ([CARDS[1], CARDS[0], *CARDS[2:]], "out_of_order"),
        ([(1000, 9500, "Long."), *CARDS[1:]], "overlap"),
        ([*CARDS[:-1], (56000, 61000, "Late.")], "past_end"),
        (CARDS[:6], "low_coverage"),
        ([CARDS[0], CARDS[-1]], "too_few_cards"),
    ],
)
@pytest.mark.parametrize("kind", ["ass", "srt"])
def test_a_timing_fault_is_refused(kind, cards, code):
    build = {"ass": ass, "srt": srt}[kind]
    verdict = cc.check_contribution(submission({kind: build(cards)}))
    assert not verdict.accepted
    assert code in codes(verdict), verdict.reasons


def test_touching_cues_and_half_a_second_past_the_end_are_accepted():
    cards = [(1000, 9000, "One."), *CARDS[1:-1], (56000, 60500, "Two.")]
    assert cc.check_contribution(submission({"srt": srt(cards)})).accepted


def test_a_good_srt_does_not_excuse_a_truncated_ass():
    verdict = cc.check_contribution(submission({"ass": ass(CARDS[:2]), "srt": srt()}))
    assert "low_coverage" in codes(verdict)
    assert any(".ass" in reason.message for reason in verdict.reasons)


# --- replacing a published episode ------------------------------------------------------


def test_replacing_an_unreviewed_file_names_what_it_replaces():
    state = published(first())
    verdict = replacement(state, reworded(0))
    assert verdict.accepted, verdict.reasons
    assert verdict.status == "unreviewed"
    assert verdict.replaces == {
        "sha256": state["entry"]["sha256"],
        "record_sha256": state["entry"]["review"]["sha256"],
        "files": state["entry"]["files"],
    }
    assert rr.load_record(verdict.record)["supersedes"]["record_sha256"] == state["entry"]["review"]["sha256"]


def test_the_published_duration_wins_over_the_claimed_one():
    state = published(first())
    cards = [*CARDS[:-1], (56000, 90000, "Late.")]
    assert "past_end" in codes(replacement(state, cards, duration_seconds=100.0))


@pytest.mark.parametrize("base", [None, "22" * 32])
def test_a_missing_or_stale_base_is_refused(base):
    state = published(first())
    verdict = cc.check_contribution(submission({"ass": ass(reworded(0)), "srt": srt(reworded(0))}, base_sha256=base), state)
    assert codes(verdict) == {"stale_base"}


def test_an_identical_file_is_refused():
    assert codes(replacement(published(first()))) == {"unchanged"}


@pytest.mark.parametrize("files", [{"srt": srt(reworded(0))}, {"ass": ass(reworded(0))}])
def test_a_published_format_cannot_be_dropped(files):
    assert "format_dropped" in codes(replacement(published(first()), files=files))


def test_a_reviewed_file_is_never_replaced():
    state = checked(declare=True)
    verdict = replacement(state, reworded(0))
    assert not verdict.accepted
    assert "reviewed" in codes(verdict)


def test_a_reviewed_status_with_no_declaration_still_refuses():
    state = published(first(), status="reviewed")
    assert "reviewed" in codes(replacement(state, reworded(0)))


def test_an_unchecked_line_of_a_partially_reviewed_file_may_change():
    state = checked(0)
    verdict = replacement(state, reworded(3))
    assert verdict.accepted, verdict.reasons
    assert verdict.status == "partially_reviewed"
    assert [line["checked"] for line in rr.load_record(verdict.record)["lines"]] == [True] + [False] * 7


def test_a_changed_checked_line_needs_the_second_install_path():
    assert "needs_second_install" in codes(replacement(checked(0), reworded(0)))


def test_a_retimed_checked_line_is_a_change():
    cards = [(1100, 3000, CARDS[0][2]), *CARDS[1:]]
    assert "needs_second_install" in codes(replacement(checked(0), cards))


def test_a_checked_line_cannot_be_changed_through_the_srt_alone():
    state = checked(0)
    verdict = replacement(state, files={"ass": ass(), "srt": srt(reworded(0))})
    assert codes(verdict) == {"needs_second_install"}


@pytest.mark.parametrize(
    "new_ass",
    [
        ass(reworded(3), style_size=1),
        ass(reworded(3), extra="Dialogue: 0,0:00:01.00,0:00:02.00,Sign,,0,0,0,,Not what you heard\n"),
        ass(reworded(0, "{\\alpha&HFF&}" + CARDS[0][2])),
        ass(reworded(3), header="WrapStyle: 2\n"),
    ],
    ids=["restyled", "covered", "hidden", "script-info"],
)
def test_nothing_on_screen_during_a_checked_line_can_change(new_ass):
    state = checked(0)
    verdict = replacement(state, files={"ass": new_ass, "srt": srt(reworded(3))})
    assert codes(verdict) == {"needs_second_install"}


def test_a_sign_away_from_checked_lines_may_change():
    extra = "Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,Harbor Office\n"
    verdict = replacement(checked(0), files={"ass": ass(extra=extra), "srt": srt()})
    assert verdict.accepted, verdict.reasons
    assert verdict.status == "partially_reviewed"


@pytest.mark.parametrize(
    "spoil",
    [
        lambda s: s.update(record=None),
        lambda s: s.update(record=s["record"] + b" "),
        lambda s: s["entry"].pop("review"),
        lambda s: s["files"].update(srt=None),
        lambda s: s["files"].update(ass=ass(reworded(5))),
        lambda s: s["entry"].update(show="Another Show"),
        lambda s: s.update(entry=None),
    ],
    ids=["no-record", "record-changed", "no-pointer", "no-srt", "ass-changed", "other-episode", "no-entry"],
)
def test_published_state_that_cannot_be_verified_refuses(spoil):
    state = checked(0)
    base = state["entry"]["sha256"]
    spoil(state)
    verdict = cc.check_contribution(submission({"ass": ass(reworded(3)), "srt": srt(reworded(3))}, base_sha256=base), state)
    assert codes(verdict) == {"published_unverifiable"}


def test_an_unreviewed_entry_published_before_records_existed_may_be_replaced():
    state = published(first())
    del state["entry"]["review"]
    state["record"] = None
    verdict = replacement(state, reworded(0))
    assert verdict.accepted, verdict.reasons
    assert verdict.replaces["record_sha256"] is None


def test_the_published_state_is_not_modified():
    state = checked(0)
    before = (dict(state["entry"]), state["record"], dict(state["files"]))
    replacement(state, reworded(3))
    assert (state["entry"], state["record"], state["files"]) == before


def test_an_ass_the_exporter_cannot_recognise_is_a_format_fault():
    header = "; a long comment\n" * 1000
    assert codes(cc.check_contribution(submission({"ass": ass(header=header)}))) == {"bad_format"}


_EVENT_FORMAT = b"Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
_REORDERED = b"Format: Layer, Start, End, Text, Style, Name, MarginL, MarginR, MarginV, Effect\n"


def _disguised(cards=CARDS):
    """Files a player lays out differently from what a lenient reader takes from them."""
    plain = ass(cards)
    styles = plain.replace(
        b"[V4+ Styles]\nFormat: Name, Fontname, Fontsize,", b"[V4+ Styles] x\nFormat: Name, Fontsize, Fontname,"
    )
    events = plain.replace(b"[Events]\n" + _EVENT_FORMAT, b"[Events] x\n" + _REORDERED + b"[Events]\n")
    return {
        "styles-header": styles,
        "events-header": events,
        "fonts-header": ass(cards, header="\n[Fonts] x\nfontname: x.ttf\nAAAA\n"),
        "nbsp-header": plain.replace(b"[Events]", b"\xc2\xa0[Events]"),
        "no-event-format": plain.replace(_EVENT_FORMAT, b""),
        "late-event-format": plain.replace(_EVENT_FORMAT, b"") + _EVENT_FORMAT,
        "two-event-formats": plain.replace(_EVENT_FORMAT, _EVENT_FORMAT * 2),
        "two-style-sections": plain.replace(b"[Events]", b"[V4+ Styles]\n[Events]"),
        "style-outside-styles": plain + b"Style: Dubtitles,Arial,1\n",
        "event-outside-events": ass(cards, header="Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,x\n"),
    }


@pytest.mark.parametrize("name", _disguised())
def test_a_new_ass_with_a_disguised_layout_is_refused(name):
    assert _disguised()[name] != ass()
    verdict = cc.check_contribution(submission({"ass": _disguised()[name]}))
    assert "bad_format" in codes(verdict), verdict.reasons


@pytest.mark.parametrize("name", _disguised())
def test_a_disguised_layout_cannot_replace_a_checked_file(name):
    verdict = replacement(checked(0), files={"ass": _disguised(reworded(3))[name], "srt": srt(reworded(3))})
    assert not verdict.accepted


def test_a_style_value_a_reader_replaces_with_a_default_is_still_a_change():
    state = checked(0)
    spoiled = ass(reworded(3)).replace(b"&H00FFFFFF", b"nonsense", 1)
    assert codes(replacement(state, files={"ass": spoiled, "srt": srt(reworded(3))})) == {"needs_second_install"}


# --- agreement with the library that reads the file ---------------------------------------


def _ass_only_checked():
    """A published .ass-only episode whose first line a person has checked."""
    verdict = cc.check_contribution(submission({"ass": ass()}))
    record = rr.load_record(verdict.record)
    return published(verdict, record=rr.set_checked(record, [record["lines"][0]["id"]]))


_FIRST_TIMES = b"00:00:01,000 --> 00:00:03,000"

_ODD_TIMINGS = [
    b"0:0:1,000 --> 0:0:3,000",
    b"100:00:01,000 --> 100:00:03,000",
    b"-00:00:01,000 --> 00:00:03,000",
    b"00:00:01,000 00:00:03,000",
    b"00:00:01,000 --> 00:00:03,000 X1:0",
    b"00:00:01.0 --> 00:00:03,000",
    "00:00:0\u0661,000 --> 00:00:03,000".encode(),
]


@pytest.mark.parametrize("times", _ODD_TIMINGS)
def test_a_new_srt_timing_line_in_another_form_is_refused(times):
    data = srt().replace(_FIRST_TIMES, times)
    assert "bad_format" in codes(cc.check_contribution(submission({"srt": data})))


@pytest.mark.parametrize("times", _ODD_TIMINGS)
def test_an_added_srt_cannot_change_a_checked_line_through_its_timing_line(times):
    data = srt(reworded(0, "DIFFERENT TEXT SHOWN NOW.")).replace(_FIRST_TIMES, times)
    verdict = replacement(_ass_only_checked(), files={"ass": ass(), "srt": data})
    assert not verdict.accepted, verdict.status


def test_balancing_a_bogus_arrow_with_an_arrowless_timing_line_is_refused():
    data = srt().replace(b"00:00:09,000 --> 00:00:11,000", b"00:00:09,000 00:00:11,000").replace(b"pier 0.", b"pier 0. -->")
    assert "bad_format" in codes(cc.check_contribution(submission({"srt": data})))


@pytest.mark.parametrize("text", ["{extra words}The ferry leaves from pier 0.", "Wait\\Nhere.", "< i >Pier 0.</ i >"])
def test_srt_text_that_is_read_differently_from_what_is_written_is_refused(text):
    verdict = cc.check_contribution(submission({"srt": srt(reworded(0, text))}))
    assert not verdict.accepted
    assert codes(verdict) <= {"bad_format", "markup"}, verdict.reasons


def test_an_old_srt_that_cannot_be_read_exactly_cannot_hide_a_change():
    state = checked(0)
    old = state["files"]["srt"].replace(b"pier 0.", b"pier 0.{secret words}")
    record = rr.load_record(state["record"])
    record["subtitle"]["srt_sha256"] = hashlib.sha256(old).hexdigest()
    record["subtitle_fingerprint"] = rr.subtitle_fingerprint(record["subtitle"])
    data = rr.dumps_record(record).encode()
    state["files"]["srt"], state["record"] = old, data
    state["entry"]["files"]["srt"]["sha256"] = hashlib.sha256(old).hexdigest()
    state["entry"]["review"]["sha256"] = hashlib.sha256(data).hexdigest()
    assert codes(replacement(state, reworded(3))) == {"needs_second_install"}


@pytest.mark.parametrize(
    "header",
    ["x[Fonts]\nfontname: x.ttf\nAAAA\n", "; [Fonts]\nfontname: x.ttf\nAAAA\n", "x[Graphics]\nfilename: x.png\nAAAA\n"],
)
def test_a_section_heading_only_the_parser_sees_is_refused(header):
    verdict = cc.check_contribution(submission({"ass": ass(header="\n" + header)}))
    assert "bad_format" in codes(verdict), verdict.reasons


@pytest.mark.parametrize("stamp", [b"0:00:01.0", b"0:00:01.000", b"00:00:01.00", b"0:00:61.00"])
def test_an_ass_time_in_another_form_is_refused(stamp):
    data = _ass_with(b"Dialogue: 0,0:00:01.00,", b"Dialogue: 0," + stamp + b",")
    assert "bad_format" in codes(cc.check_contribution(submission({"ass": data})))


@pytest.mark.parametrize(
    "line",
    [
        "\u00a0Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,x\n",
        "dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,x\n",
    ],
)
def test_an_event_line_the_parser_and_a_player_may_disagree_on_is_refused(line):
    assert "bad_format" in codes(cc.check_contribution(submission({"ass": ass(extra=line)})))


@pytest.mark.parametrize(
    "text",
    [
        "Visit bit.ly/abc now.",
        "Go to example.org now.",
        "Visit www.exa\u200bmple.org now.",
        "Visit www.exa\u00admple.org now.",
        "Visit www\uff0eexample\uff0eorg now.",
        "Join discord.gg/abc now.",
    ],
)
@pytest.mark.parametrize("kind", ["ass", "srt"])
def test_a_disguised_or_bare_link_is_refused(kind, text):
    build = {"ass": ass, "srt": srt}[kind]
    assert "link_or_email" in codes(cc.check_contribution(submission({kind: build(reworded(0, text))})))


@pytest.mark.parametrize(
    "text", ["Wait.\\NNet profit is up.", "I said no.Me too.", "It is done.It is.", "Dr.Stone and/or Mr.Osomatsu."]
)
def test_ordinary_punctuation_is_not_a_link(text):
    assert cc.check_contribution(submission({"ass": ass(reworded(0, text))})).accepted


def test_a_dotted_show_name_is_not_a_link():
    key = "Mr.Osomatsu/Season 01/Mr.Osomatsu - S01E01"
    assert cc.check_contribution(submission(episode_key=key)).accepted


@pytest.mark.parametrize(
    "event, code",
    [
        ("Dialogue: 0,0:00:00.00,9:59:59.99,Sign,,0,0,0,,Harbor", "past_end"),
        ("Dialogue: 0,0:02:00.00,0:00:01.00,Sign,,0,0,0,,Harbor", "bad_time"),
        ("Dialogue: 0,0:00:40.00,0:00:30.00,Sign,,0,0,0,,Harbor", "bad_time"),
    ],
)
def test_a_timing_fault_in_a_sign_is_refused(event, code):
    assert code in codes(cc.check_contribution(submission({"ass": ass(extra=event + "\n")})))


def test_a_sign_that_never_shows_is_accepted_and_does_not_stand_in_for_dialogue():
    extra = "Dialogue: 0,0:00:30.00,0:00:30.00,Sign,,0,0,0,,x\n"
    assert cc.check_contribution(submission({"ass": ass(extra=extra)})).accepted
    late = "Dialogue: 0,0:00:58.00,0:00:59.00,Sign,,0,0,0,,x\n"
    assert "low_coverage" in codes(cc.check_contribution(submission({"ass": ass(CARDS[:6], extra=late)})))


def _cues(body, count):
    return "".join(f"{n}\n00:00:01,000 --> 00:00:03,000\n{body}\n\n" for n in range(1, count + 1)).encode()


@pytest.mark.parametrize(
    "files",
    [
        {"ass": ass(header="x[" + "a" * 60_000 + "\n")},
        {"ass": ass(header="\ufeffxxx[" + "a" * 60_000 + "\n")},
        {"srt": srt() + b"<a\n\n" * 100_000},
        {"srt": _cues("<" + " " * 3999, 200)},
        {"srt": _cues("a" + "\n" * 7000 + "b", 40)},
    ],
    ids=["open-bracket", "open-bracket-after-bom", "open-tag-across-blank-lines", "space-run", "blank-line-run"],
)
def test_text_the_parser_would_choke_on_is_refused_quickly(files):
    started = time.process_time()
    assert not cc.check_contribution(submission(files)).accepted
    assert time.process_time() - started < 3


_PIECES = ["0", "1", "9", ":", ",", ".", " ", "-", ">", "<", "i", "/", "{", "}", "\\", "N", "\n", "\n\n", "-->", "\u00a0"]


def test_every_accepted_mutation_of_an_srt_is_what_the_parser_writes_back():
    """Whatever the checks accept, writing the parser's cues out again gives the file they read."""
    rng = random.Random(224)
    plain = srt([(1000, 3000, "<i>Pier one.</i>"), *CARDS[1:]]).decode()
    stamp = pysubs2.formats.SubripFormat.ms_to_timestamp
    accepted = 0
    for _ in range(1500):
        at = rng.randrange(len(plain))
        text = plain[:at] + rng.choice(_PIECES) + plain[at + rng.randrange(3) :]
        verdict = cc.check_contribution(submission({"srt": text.encode()}))
        if not verdict.accepted:
            continue
        accepted += 1
        written = [
            f"{stamp(e.start)} --> {stamp(e.end)}\n{e.plaintext}" for e in pysubs2.SSAFile.from_string(text, format_="srt")
        ]
        read = re.sub(r"(?m)^ *\d+ *\n(?=.*-->)", "", re.sub(r"</?[ibus]>", "", text))
        assert " ".join(read.split()) == " ".join(" ".join(written).split()), repr(text)
    assert accepted > 100


def test_text_before_the_first_srt_cue_is_not_silently_dropped():
    data = b"1\n00:00:00,100 -\n-> 00:00:00,900\nNever read.\n\n" + srt()
    assert "bad_format" in codes(cc.check_contribution(submission({"srt": data})))


@pytest.mark.parametrize("text", ["www.example.{a{b}org", "bit.{a{b}ly/abc", "see {x}www.{{y}example.org{"])
def test_a_tag_ends_at_the_first_closing_brace_as_a_player_reads_it(text):
    extra = f"Dialogue: 0,0:00:30.00,0:00:31.00,Sign,,0,0,0,,{text}\n"
    assert codes(cc.check_contribution(submission({"ass": ass(extra=extra)}))) == {"link_or_email"}
