"""The split editor's pure core (#308): split a card, move words between neighbours, validate."""

import copy

import pytest

import split_edit


def card(start, end, text, **extra):
    return {"start": start, "end": end, "text": text, **extra}


def words(*records):
    return {"words": [{"text": t, "start": s, "end": e} for t, s, e in records]}


def times(cards):
    return [(c["start"], c["end"]) for c in cards]


def texts(cards):
    return [c["text"] for c in cards]


def rules(failures):
    return {(f["rule"], f["part"]) for f in failures}


PREV = card(5.0, 8.0, "Before.")
CARD = card(10.0, 14.0, "Get out. I said leave now.")
NEXT = card(16.0, 18.0, "After.")
WORDS = words(
    (" Get", 10.0, 10.4),
    (" out.", 10.5, 11.0),
    (" I", 12.0, 12.2),
    (" said", 12.3, 12.6),
    (" leave", 12.7, 13.2),
    (" now.", 13.3, 14.0),
)


# --- window ----------------------------------------------------------------------------


def test_window_takes_the_silent_gap_on_both_sides_less_the_minimum_gap():
    assert split_edit.window(CARD, PREV, NEXT) == (8.083, 15.917)


def test_window_never_pushes_a_card_off_its_own_time_when_a_neighbour_is_closer_than_the_minimum_gap():
    assert split_edit.window(CARD, card(5.0, 9.99, "a"), card(14.01, 16.0, "b")) == (10.0, 14.0)


def test_window_of_the_first_and_last_card():
    assert split_edit.window(CARD, None, None) == (0.0, 14.0)
    assert split_edit.window(CARD, None, None, audio_duration=20.0) == (0.0, 20.0)


# --- split -----------------------------------------------------------------------------


def test_split_prefills_the_cut_and_times_from_word_timings():
    got = split_edit.split_card(CARD, PREV, NEXT, words=WORDS)

    assert got["timing"] == "words"
    assert texts(got["parts"]) == ["Get out.", "I said leave now."]
    assert times(got["parts"]) == [(10.0, 11.0), (12.0, 14.0)]
    assert split_edit.check_split(got["parts"], got["window"]) == []


def test_split_into_three_parts_at_the_callers_cuts():
    got = split_edit.split_card(CARD, PREV, NEXT, words=WORDS, cuts=[2, 4])

    assert texts(got["parts"]) == ["Get out.", "I said", "leave now."]
    assert times(got["parts"]) == [(10.0, 11.0), (12.0, 12.6), (12.7, 14.0)]


@pytest.mark.parametrize("cuts", [[], [0], [6], [3, 3], [4, 2]])
def test_split_refuses_cuts_that_leave_an_empty_part(cuts):
    with pytest.raises(split_edit.EditError) as err:
        split_edit.split_card(CARD, PREV, NEXT, cuts=cuts)
    assert err.value.rule == "bad_cut"


def test_split_refuses_a_one_word_card():
    with pytest.raises(split_edit.EditError) as err:
        split_edit.split_card(card(1.0, 3.0, "No!"))
    assert err.value.rule == "bad_cut"


@pytest.mark.parametrize(
    "doc",
    [
        None,
        {"words": []},
        words((" Get", 10.0, 10.4), (" out.", None, None)),
        words((" Get out. I said leave now.", 10.0, 14.0)),  # one record for a whole segment
    ],
)
def test_split_without_usable_word_timings_shares_time_by_characters(doc):
    got = split_edit.split_card(CARD, PREV, NEXT, words=doc, cuts=[2])

    assert got["timing"] == "proportional"
    first, second = got["parts"]
    assert (first["start"], second["end"]) == (10.0, 14.0)
    assert second["start"] - first["end"] == pytest.approx(0.083)
    assert first["end"] - first["start"] == pytest.approx((4.0 - 0.083) * 8 / 25, abs=0.001)


def test_split_of_a_rewritten_text_with_another_word_count_falls_back_to_characters():
    got = split_edit.split_card(CARD, PREV, NEXT, words=WORDS, text="Get out of here. Now.")

    assert got["timing"] == "proportional"
    assert texts(got["parts"]) == ["Get out of here.", "Now."]


def test_split_counts_a_hyphenated_pair_of_records_as_one_word():
    doc = words((" Gum", 1.0, 1.3), ("-gum", 1.3, 1.6), (" no", 3.0, 3.4), (" more", 3.5, 4.0))
    got = split_edit.split_card(card(1.0, 4.0, "Gum-gum no more"), words=doc, cuts=[1])

    assert got["timing"] == "words"
    assert times(got["parts"]) == [(1.0, 1.83), (3.0, 4.0)]  # first part stretched into the pause


def test_split_selects_words_by_source_times_when_the_card_was_displaced():
    doc = words((" Go", 9.8, 10.4), (" now", 11.5, 12.0))
    got = split_edit.split_card(card(10.1, 12.0, "Go now", source_start=9.8, source_end=12.0), words=doc, cuts=[1])

    assert got["timing"] == "words"
    assert times(got["parts"]) == [(10.1, 10.93), (11.17, 12.0)]


def test_split_stretches_short_outer_parts_into_the_silent_gap():
    got = split_edit.split_card(card(10.0, 11.0, "No. Stop."), PREV, NEXT, cuts=[1])

    first, second = got["parts"]
    assert first["end"] - first["start"] >= 0.83 - 1e-6
    assert second["end"] - second["start"] >= 0.83 - 1e-6
    assert first["start"] < 10.0 and second["end"] > 11.0
    assert split_edit.check_split(got["parts"], got["window"]) == []


def test_split_does_not_change_its_inputs():
    before = copy.deepcopy((CARD, PREV, NEXT, WORDS))
    split_edit.split_card(CARD, PREV, NEXT, words=WORDS)
    assert (CARD, PREV, NEXT, WORDS) == before


# --- split validation ------------------------------------------------------------------

WINDOW = (8.083, 15.917)


def check(*parts):
    return rules(split_edit.check_split([card(*p) for p in parts], WINDOW))


def test_parts_may_use_the_whole_window_and_exceed_reading_speed():
    assert check((8.083, 9.0, "x" * 42), (9.083, 15.917, "ok")) == set()


@pytest.mark.parametrize(
    "parts,expected",
    [
        ([(10.0, 14.0, "a")], {("too_few_parts", None)}),
        ([(8.0, 11.0, "a"), (12.0, 14.0, "b")], {("overlaps_previous", 0)}),
        ([(10.0, 11.0, "a"), (12.0, 16.0, "b")], {("overlaps_next", 1)}),
        ([(10.0, 12.0, "a"), (12.0, 14.0, "b")], {("parts_overlap", 1)}),
        ([(12.0, 14.0, "a"), (10.0, 11.0, "b")], {("parts_overlap", 1)}),
        ([(10.0, 10.5, "a"), (12.0, 14.0, "b")], {("under_min_dur", 0)}),
        ([(11.0, 10.0, "a"), (12.0, 14.0, "b")], {("bad_time", 0)}),
        ([(float("nan"), 11.0, "a"), (12.0, 14.0, "b")], {("bad_time", 0)}),
        ([(None, 11.0, "a"), (12.0, 14.0, "b")], {("bad_time", 0)}),
        ([(10.0, 11.0, " \u200b"), (12.0, 14.0, "b")], {("empty_text", 0)}),
        ([(10.0, 11.0, "x" * 43), (12.0, 14.0, "b")], {("over_line_len", 0)}),
        ([(10.0, 11.0, "a"), (12.0, 14.0, " ".join(["abcdefghi"] * 9))], {("over_line_len", 1), ("over_chars", 1)}),
    ],
)
def test_split_validation_names_the_rule_and_part(parts, expected):
    assert check(*parts) == expected


def test_line_breaks_are_rewrapped_before_the_limits_are_checked():
    assert check((10.0, 11.0, "one\ntwo\nthree"), (12.0, 14.0, "b")) == set()


# --- moving words ----------------------------------------------------------------------

LEFT = card(1.0, 3.0, "Where are you going? I")
RIGHT = card(3.5, 6.0, "don't know yet.")
MOVE_WORDS = words(
    (" Where", 1.0, 1.2),
    (" are", 1.3, 1.4),
    (" you", 1.5, 1.6),
    (" going?", 1.7, 2.2),
    (" I", 2.8, 3.0),
    (" don't", 3.5, 3.9),
    (" know", 4.0, 4.5),
    (" yet.", 4.6, 6.0),
)


def test_move_to_the_next_card_moves_the_boundary_with_the_words():
    got = split_edit.move_words(LEFT, RIGHT, 1, "next", words=MOVE_WORDS)

    assert got["timing"] == "words"
    assert texts(got["cards"]) == ["Where are you going?", "I don't know yet."]
    assert times(got["cards"]) == [(1.0, 2.2), (2.8, 6.0)]
    assert got["failures"] == []


def test_move_to_the_previous_card_moves_the_boundary_with_the_words():
    got = split_edit.move_words(LEFT, RIGHT, 2, "previous", words=MOVE_WORDS)

    assert texts(got["cards"]) == ["Where are you going? I don't know", "yet."]
    assert times(got["cards"]) == [(1.0, 4.5), (4.6, 6.0)]
    assert got["failures"] == []


def test_move_keeps_the_minimum_gap_when_the_words_touch():
    doc = words((" a", 1.0, 2.0), (" b", 2.0, 3.0), (" c", 3.5, 4.5))
    got = split_edit.move_words(card(1.0, 3.0, "a b"), card(3.5, 4.5, "c"), 1, "next", words=doc)

    assert times(got["cards"]) == [(1.0, 1.917), (2.0, 4.5)]


@pytest.mark.parametrize("to,expected", [("next", ["Where are you going?", "I don't know yet."]), ("previous", None)])
def test_move_without_word_timings_estimates_the_boundary(to, expected):
    got = split_edit.move_words(LEFT, RIGHT, 1, to)

    left, right = got["cards"]
    assert got["timing"] == "proportional"
    assert (left["start"], right["end"]) == (1.0, 6.0)
    assert right["start"] - left["end"] == pytest.approx(0.083)
    if expected:
        assert texts(got["cards"]) == expected
        assert right["start"] < 3.0  # took time from the donor
    else:
        assert right["start"] > 3.5


@pytest.mark.parametrize("count", [0, 3, 4])
def test_move_refuses_to_move_nothing_or_empty_the_card(count):
    with pytest.raises(split_edit.EditError) as err:
        split_edit.move_words(LEFT, RIGHT, count, "previous")
    assert err.value.rule == "bad_count"


def test_move_refuses_an_unknown_direction():
    with pytest.raises(split_edit.EditError):
        split_edit.move_words(LEFT, RIGHT, 1, "up")


def test_joined_card_over_the_character_limits_is_reported():
    long_right = card(3.5, 6.0, " ".join(["abcdefgh"] * 10))
    got = split_edit.move_words(LEFT, long_right, 1, "next")

    assert {("over_line_len", 1), ("over_chars", 1)} <= rules(got["failures"])


def test_joined_card_spanning_a_long_silence_is_reported():
    doc = words((" Hey", 1.0, 1.9), (" you", 2.0, 3.0), (" there", 20.0, 22.0))
    got = split_edit.move_words(card(1.0, 3.0, "Hey you"), card(20.0, 22.0, "there"), 1, "next", words=doc)

    assert rules(got["failures"]) == {("over_max_dur", 1)}


def test_taking_words_off_an_already_over_long_card_is_not_reported_against_it():
    donor = card(1.0, 6.0, " ".join(["abcdefgh"] * 12) + " go")
    got = split_edit.move_words(donor, card(6.5, 9.0, "home"), 1, "next")

    assert got["failures"] == []


def test_adjusted_move_may_not_change_the_outer_times():
    moved = [card(0.5, 2.2, "Where are you going?"), card(2.8, 6.5, "I don't know yet.")]

    got = rules(split_edit.check_move(moved, LEFT, RIGHT, "next"))

    assert got == {("outer_time_changed", 0), ("outer_time_changed", 1)}


def test_adjusted_move_boundary_may_not_overlap():
    moved = [card(1.0, 3.0, "Where are you going?"), card(2.8, 6.0, "I don't know yet.")]

    assert rules(split_edit.check_move(moved, LEFT, RIGHT, "next")) == {("parts_overlap", 1)}


def test_move_does_not_change_its_inputs():
    before = copy.deepcopy((LEFT, RIGHT, MOVE_WORDS))
    split_edit.move_words(LEFT, RIGHT, 1, "next", words=MOVE_WORDS)
    assert (LEFT, RIGHT, MOVE_WORDS) == before


@pytest.mark.parametrize("end", [2.019, 2.031, 2.394, 2.397])
def test_prefilled_parts_keep_the_minimum_gap_after_millisecond_rounding(end):
    got = split_edit.split_card(card(0.0005, end, "aa bb cc"), cuts=[1, 2])

    assert ("parts_overlap", 1) not in rules(split_edit.check_split(got["parts"], got["window"]))
    assert ("parts_overlap", 2) not in rules(split_edit.check_split(got["parts"], got["window"]))


def test_a_word_span_that_rounds_to_nothing_falls_back_to_characters():
    doc = words((" a", 1.0001, 1.0004), (" b", 2.0, 3.0))
    got = split_edit.split_card(card(1.0001, 3.0, "a b"), card(0.0, 1.0001, "p"), words=doc, cuts=[1])

    assert got["timing"] == "proportional"


@pytest.mark.parametrize(
    "to,doc,cards,expected",
    [
        # "I" lands after a pause at the end of the card where someone else starts talking.
        ("next", ((" Go.", 1.0, 1.3), (" I", 2.8, 3.0), (" do.", 3.5, 5.0)), ("Go. I", "do."), [(1.0, 1.83), (2.8, 5.0)]),
        # The word left on the right-hand donor is short: it starts earlier, in the pause.
        (
            "previous",
            ((" Hi", 1.0, 2.0), (" there", 2.1, 2.5), (" Go.", 4.7, 5.0)),
            ("Hi", "there Go."),
            [(1.0, 2.5), (4.17, 5.0)],
        ),
    ],
)
def test_move_lengthens_a_short_card_into_the_pause_at_the_boundary(to, doc, cards, expected):
    left, right = card(1.0, 3.0 if to == "next" else 2.0, cards[0]), card(3.5 if to == "next" else 2.1, 5.0, cards[1])

    got = split_edit.move_words(left, right, 1, to, words=words(*doc))

    assert times(got["cards"]) == expected
    assert got["failures"] == []


def test_a_donor_that_was_already_too_short_is_still_reported_for_losing_more_time():
    doc = words((" a", 1.0, 1.1), (" b", 1.2, 1.5), (" c", 1.6, 3.0))
    got = split_edit.move_words(card(1.0, 1.5, "a b"), card(1.6, 3.0, "c"), 1, "next", words=doc)

    assert rules(got["failures"]) == {("under_min_dur", 0)}


def test_edge_words_are_found_when_the_cards_source_times_were_rounded_to_milliseconds():
    # conf.json rounds source times to 3 places; the words sidecar keeps the raw values.
    doc = words((" Go", 0.9996, 2.0), (" now", 2.5, 4.0004))
    got = split_edit.split_card(card(1.0, 4.0, "Go now", source_start=1.0, source_end=4.0), words=doc, cuts=[1])

    assert got["timing"] == "words"


def test_an_estimated_move_boundary_leaves_both_cards_long_enough_when_the_pair_has_room():
    got = split_edit.move_words(card(1.0, 3.0, "Go. Extraordinarily"), card(3.5, 6.0, "so."), 1, "next")

    assert got["timing"] == "proportional"
    assert times(got["cards"]) == [(1.0, 1.83), (1.913, 6.0)]
    assert got["failures"] == []


def test_estimated_split_parts_are_long_enough_when_the_card_has_room_and_no_gap():
    got = split_edit.split_card(
        card(10.0, 13.0, "No. Extraordinarily complicated. Go."), card(1.0, 10.0, "p"), card(13.0, 15.0, "n"), cuts=[1, 3]
    )

    assert got["timing"] == "proportional"
    assert times(got["parts"]) == [(10.0, 10.83), (10.913, 12.087), (12.17, 13.0)]
    assert split_edit.check_split(got["parts"], got["window"]) == []


# --- exact minimum room ----------------------------------------------------------------

STARTS_MS = [*range(0, 1_800_000, 997), 2466, 6_417_560]


@pytest.mark.parametrize("n", [2, 3, 4])
def test_estimated_split_parts_are_long_enough_at_exactly_the_minimum_room(n):
    failed = []
    for start in STARTS_MS:
        end = start + n * 830 + (n - 1) * 83
        got = split_edit.split_card(
            card(start / 1000, end / 1000, " ".join(["a"] * (n - 1) + ["extraordinarily"])),
            card(0.0, start / 1000, "p"),
            card(end / 1000, end / 1000 + 1, "n"),
            cuts=list(range(1, n)),
        )
        if split_edit.check_split(got["parts"], got["window"]):
            failed.append(start)

    assert failed == []


def test_a_card_with_exactly_the_minimum_room_is_not_stretched_into_the_silence():
    got = split_edit.split_card(card(2.466, 4.209, "a extraordinarily"), None, card(4.209, 5.209, "n"), cuts=[1])

    assert times(got["parts"]) == [(2.466, 3.296), (3.379, 4.209)]


def test_a_card_one_millisecond_short_of_the_minimum_room_is_reported():
    got = split_edit.split_card(card(2.466, 4.208, "a extraordinarily"), card(0.0, 2.466, "p"), card(4.208, 5.2, "n"), cuts=[1])

    assert "under_min_dur" in {f["rule"] for f in split_edit.check_split(got["parts"], got["window"])}


def test_an_estimated_move_leaves_both_cards_long_enough_at_exactly_the_minimum_room():
    failed = []
    for start in STARTS_MS:
        left = card(start / 1000, (start + 900) / 1000, "Go. Extraordinarily")
        right = card((start + 1000) / 1000, (start + 1743) / 1000, "so.")
        if split_edit.move_words(left, right, 1, "next")["failures"]:
            failed.append(start)

    assert failed == []


# --- degraded cards --------------------------------------------------------------------


@pytest.mark.parametrize(
    "left,right,count",
    [
        (card(6417.56, 6417.632, "a a ok hi"), card(6417.76, 6419.227, "no b yo"), 3),
        (card(4717.399, 4717.478, "a b"), card(4718.402, 4718.718, "c"), 1),
    ],
)
def test_an_estimated_move_off_a_tiny_card_keeps_both_cards_positive(left, right, count):
    got = split_edit.move_words(left, right, count, "next")

    first, second = got["cards"]
    assert first["start"] < first["end"] < second["start"] < second["end"]
    assert (first["start"], second["end"]) == (left["start"], right["end"])
    assert "bad_time" not in {f["rule"] for f in got["failures"]}
    assert ("under_min_dur", 0) in rules(got["failures"])


@pytest.mark.parametrize(
    "shot,previous,following,cuts",
    [
        (card(94.997, 95.045, "w0 w1"), None, None, [1]),
        (card(10.0, 10.10, "a b c"), card(5.0, 6.0, "p"), card(15.0, 16.0, "n"), [1, 2]),
        (card(10.0, 10.17, "a extraordinarilylongword b"), card(5.0, 6.0, "p"), card(15.0, 16.0, "n"), [1, 2]),
    ],
)
def test_a_split_of_a_card_too_short_for_its_parts_borrows_from_the_window(shot, previous, following, cuts):
    got = split_edit.split_card(shot, previous, following, cuts=cuts)

    assert split_edit.check_split(got["parts"], got["window"]) == []


def test_a_split_with_no_room_anywhere_is_reported():
    got = split_edit.split_card(card(10.0, 10.05, "a b"), card(9.0, 10.0, "p"), card(10.05, 11.0, "n"), cuts=[1])

    assert "bad_time" in {f["rule"] for f in split_edit.check_split(got["parts"], got["window"])}


# --- caller input ----------------------------------------------------------------------


def refused(call):
    with pytest.raises(split_edit.EditError) as err:
        call()
    return err.value.rule


@pytest.mark.parametrize("cuts", [[2.0], [True], ["2"], [None], 2])
def test_split_refuses_cuts_that_are_not_word_indices(cuts):
    assert refused(lambda: split_edit.split_card(CARD, PREV, NEXT, cuts=cuts)) == "bad_cut"


@pytest.mark.parametrize("count", [1.0, True, "1", None])
def test_move_refuses_a_count_that_is_not_a_whole_number(count):
    assert refused(lambda: split_edit.move_words(LEFT, RIGHT, count, "next")) == "bad_count"


def test_move_check_refuses_an_unknown_direction():
    assert refused(lambda: split_edit.check_move([LEFT, RIGHT], LEFT, RIGHT, "up")) == "bad_direction"


def test_boolean_times_are_not_times():
    assert check((False, True, "a"), (12.0, 14.0, "b")) == {("bad_time", 0)}


@pytest.mark.parametrize("bad", [None, "1.0", True, float("nan"), float("inf")])
def test_an_edit_on_a_card_without_usable_times_is_refused(bad):
    broken = card(bad, 14.0, "Get out. Now.")

    assert refused(lambda: split_edit.split_card(broken, words=WORDS)) == "bad_time"
    assert refused(lambda: split_edit.split_card(CARD, card(5.0, bad, "p"), NEXT)) == "bad_time"
    assert refused(lambda: split_edit.split_card(CARD, PREV, card(bad, 18.0, "n"))) == "bad_time"
    assert refused(lambda: split_edit.move_words(broken, RIGHT, 1, "next")) == "bad_time"
    assert refused(lambda: split_edit.move_words(LEFT, card(3.5, bad, "a b"), 1, "previous")) == "bad_time"
    assert refused(lambda: split_edit.check_move([LEFT, RIGHT], broken, RIGHT, "next")) == "bad_time"
    assert refused(lambda: split_edit.check_split([CARD, NEXT], (bad, 20.0))) == "bad_time"
