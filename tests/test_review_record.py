"""The per-episode checked-lines record (review_record.py) -- pure schema, IDs, proposals.

The module owns the record format from #326 only: it has no caller in export, download or
the review page yet. Tests use invented shows and dialogue throughout.
"""

import json

import pytest

import review_record as rr

SHOW = "Maple Harbor Chronicles"
EPISODE = f"{SHOW}/Season 01/{SHOW} - S01E01"
SUBTITLE = {
    "ass_uncompressed_sha256": "11" * 32,
    "srt_sha256": "22" * 32,
}
SECRET_A = "aa" * 32
SECRET_B = "bb" * 32
PEER_A = rr.derive_peer(SECRET_A, EPISODE)
PEER_B = rr.derive_peer(SECRET_B, EPISODE)
AT = "2026-12-27T18:04:11Z"
AT2 = "2026-12-27T18:10:02Z"

CARDS = [
    {"start_ms": 1000, "end_ms": 2500, "text": "The ferry leaves at dawn."},
    {"start_ms": 3000, "end_ms": 4500, "text": "Bring the lantern."},
    {"start_ms": 5000, "end_ms": 7000, "text": "We walk until the harbor lights appear."},
]


def record():
    return rr.new_record(EPISODE, SUBTITLE, CARDS)


def checked_record():
    return rr.declare_reviewed(record(), PEER_A, AT)


def base_of(rec):
    return {"lines_digest": rec["lines_digest"], "subtitle_fingerprint": rec["subtitle_fingerprint"]}


def base_from(line):
    return {
        "start_ms": line["start_ms"],
        "end_ms": line["end_ms"],
        "text_sha256": line["text_sha256"],
    }


def edit_op(line, *, start_ms=None, end_ms=None, text):
    return {
        "op": "edit",
        "line_id": line["id"],
        "from": base_from(line),
        "to": {
            "start_ms": line["start_ms"] if start_ms is None else start_ms,
            "end_ms": line["end_ms"] if end_ms is None else end_ms,
            "text": text,
        },
    }


def split_op(line, parts):
    return {
        "op": "split",
        "line_id": line["id"],
        "from": base_from(line),
        "parts": [
            {
                "id": rr.child_line_id(line["id"], index),
                "start_ms": part["start_ms"],
                "end_ms": part["end_ms"],
                "text": part["text"],
            }
            for index, part in enumerate(parts, 1)
        ],
    }


def move_op(source, target, *, words, source_text, target_text):
    return {
        "op": "move_words",
        "from_line_id": source["id"],
        "to_line_id": target["id"],
        "words": words,
        "from": {
            "before": base_from(source),
            "after": {"start_ms": source["start_ms"], "end_ms": source["end_ms"], "text": source_text},
        },
        "to": {
            "before": base_from(target),
            "after": {"start_ms": target["start_ms"], "end_ms": target["end_ms"], "text": target_text},
        },
    }


# --- round-trip and strict validation --------------------------------------------------


def test_a_record_round_trips_through_serialized_validation():
    original = checked_record()
    restored = rr.load_record(rr.dumps_record(original))
    assert restored == original
    assert rr.manifest_status(restored) == "reviewed"


def test_validation_is_idempotent_and_derives_hashes():
    rec = record()
    assert rec["format"] == rr.FORMAT == "dubtitlerr-review-lines"
    assert rec["version"] == 1
    assert rec["episode_key"] == EPISODE
    assert rec["lines_digest"] == rr.lines_digest(rec["lines"])
    assert rec["subtitle_fingerprint"] == rr.subtitle_fingerprint(SUBTITLE)


def test_malformed_json_and_malformed_record_types_are_refused():
    with pytest.raises(rr.ValidationError):
        rr.load_record("{not json")
    with pytest.raises(rr.ValidationError):
        rr.load_record(b"\xff\xfe")
    with pytest.raises(rr.ValidationError):
        rr.load_record('{"format": "dubtitlerr-review-lines", "format": "dubtitlerr-review-lines"}')
    with pytest.raises(rr.ValidationError):
        rr.load_record('{"x": NaN}')

    rec = record()
    bad = dict(rec, version=True)
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["lines"][0]["checked"] = 1
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["lines"][0]["start_ms"] = "1000"
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["lines"][0]["end_ms"] = 1
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["lines"][0]["id"] = bad["lines"][1]["id"]
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["lines_digest"] = "00" * 32
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)
    bad = json.loads(json.dumps(rec))
    bad["subtitle_fingerprint"] = "00" * 32
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)


def test_unknown_fields_are_refused_at_every_level():
    rec = record()
    bad = dict(rec, status="reviewed")
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)

    bad = json.loads(json.dumps(rec))
    bad["lines"][0]["note"] = "free text"
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)

    bad = json.loads(json.dumps(rec))
    bad["subtitle"]["extra"] = "x"
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)

    bad = json.loads(json.dumps(rec))
    bad["declared_reviewed"] = {
        "by": PEER_A,
        "at": AT,
        "lines_digest": rec["lines_digest"],
        "subtitle_fingerprint": rec["subtitle_fingerprint"],
        "extra": 1,
    }
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)


def test_oversized_input_is_refused():
    huge = b"{" + b" " * (rr.MAX_RECORD_BYTES + 1) + b"}"
    with pytest.raises(rr.ValidationError):
        rr.load_record(huge)

    rec = record()
    rec["pending"] = [
        {
            "id": "p_" + "A" * 26,
            "change_sha256": "00" * 32,
            "base": base_of(rec),
            "line_ids": [rec["lines"][0]["id"]],
            "ops": [edit_op(rec["lines"][0], text="x" * (rr.MAX_TEXT_CHARS + 1))],
            "confirmations": [{"peer": PEER_A, "at": AT}],
        }
    ]
    with pytest.raises(rr.ValidationError):
        rr.validate_record(rec)


def test_unsafe_paths_and_unknown_pointer_fields_are_refused():
    assert rr.is_safe_record_path(f"subtitles/{EPISODE}.review.json")
    assert not rr.is_safe_record_path("subtitles/../secret.review.json")
    assert not rr.is_safe_record_path("/subtitles/Show/Season/E.review.json")
    assert not rr.is_safe_record_path("subtitles\\Show\\Season\\E.review.json")
    assert not rr.is_safe_record_path("subtitles/Show/Season/E.review.json?x=1")
    assert not rr.is_safe_record_path("subtitles/Show/Season/E.review.json#x")
    assert not rr.is_safe_record_path("subtitles/Show/%2e%2e/Season/E.review.json")
    assert not rr.is_safe_record_path("subtitles/Show/Season/%252e%252e/E.review.json")
    assert not rr.is_safe_record_path("subtitles/Show/Season/E.srt")
    assert not rr.is_safe_record_path("subtitles/Show/Season/.review.json")
    assert rr.record_path(EPISODE) == f"subtitles/{EPISODE}.review.json"
    with pytest.raises(rr.ValidationError):
        rr.record_path("Maple Harbor Chronicles/Season 01/../Escape")

    pointer = {"path": f"subtitles/{EPISODE}.review.json", "sha256": "33" * 32}
    assert rr.validate_review_pointer(pointer) == pointer
    with pytest.raises(rr.ValidationError):
        rr.validate_review_pointer({**pointer, "path": "subtitles/../../x.review.json"})
    with pytest.raises(rr.ValidationError):
        rr.validate_review_pointer({**pointer, "sha256": "nope"})
    with pytest.raises(rr.ValidationError):
        rr.validate_review_pointer({**pointer, "extra": "x"})
    with pytest.raises(rr.ValidationError):
        rr.validate_record(dict(record(), episode_key="Show/Season/../escape"))


# --- canonical text and timings --------------------------------------------------------


def test_canonical_text_strips_ass_tags_and_collapses_breaks_and_spaces():
    assert rr.canonical_text(r"{\pos(10,20)}Hello\N  there,\nfriend.") == "Hello there, friend."
    assert rr.canonical_text("  one\t\t two  ") == "one two"
    assert rr.text_sha256(r"{\an8}Hi\Nthere") == rr.text_sha256("Hi there")
    rec = rr.new_record(
        EPISODE,
        SUBTITLE,
        [{"start_ms": 0, "end_ms": 1000, "text": r"{\fad(100,200)} A\Nline "}],
    )
    assert rec["lines"][0]["text_sha256"] == rr.text_sha256("A line")


# --- line IDs --------------------------------------------------------------------------


def test_random_line_ids_are_stable_tokens_and_new_records_get_fresh_ones():
    first = record()
    second = record()
    ids = [line["id"] for line in first["lines"]]
    assert all(line_id.startswith("l_") for line_id in ids)
    assert len(set(ids)) == len(ids)
    assert set(ids).isdisjoint(line["id"] for line in second["lines"])
    assert first["lines_digest"] != second["lines_digest"]


def test_legacy_bootstrap_ids_are_deterministic_and_unchecked():
    first = rr.legacy_record(EPISODE, SUBTITLE, CARDS)
    second = rr.legacy_record(EPISODE, SUBTITLE, CARDS)
    other_episode = rr.legacy_record(f"{SHOW}/Season 01/{SHOW} - S01E02", SUBTITLE, CARDS)
    assert first["lines"] == second["lines"]
    assert [line["id"] for line in first["lines"]] != [line["id"] for line in other_episode["lines"]]
    assert first["lines_digest"] == second["lines_digest"]
    assert all(line["id"].startswith("b_") for line in first["lines"])
    assert not any(line["checked"] for line in first["lines"])
    assert first["declared_reviewed"] is None
    assert rr.manifest_status(first) == "unreviewed"


def test_bootstrap_ids_change_with_episode_ordinal_and_line_fingerprint():
    line = rr.legacy_record(EPISODE, SUBTITLE, CARDS)["lines"][0]
    a = rr.bootstrap_line_id(EPISODE, 1, line["start_ms"], line["end_ms"], line["text_sha256"])
    b = rr.bootstrap_line_id(f"{SHOW}/Season 01/{SHOW} - S01E02", 1, line["start_ms"], line["end_ms"], line["text_sha256"])
    c = rr.bootstrap_line_id(EPISODE, 2, line["start_ms"], line["end_ms"], line["text_sha256"])
    d = rr.bootstrap_line_id(EPISODE, 1, line["start_ms"] + 1, line["end_ms"], line["text_sha256"])
    assert len({a, b, c, d}) == 4
    assert a.startswith("b_")


def test_child_ids_are_derived_from_the_parent_and_can_nest():
    assert rr.child_line_id("l_ABCDEFGHIJKLMNOPQRSTUVWXYZ", 1) == "l_ABCDEFGHIJKLMNOPQRSTUVWXYZ.1"
    assert rr.child_line_id(rr.child_line_id("l_ABCDEFGHIJKLMNOPQRSTUVWXYZ", 1), 2) == "l_ABCDEFGHIJKLMNOPQRSTUVWXYZ.1.2"
    with pytest.raises(rr.ValidationError):
        rr.child_line_id("l_ABCDEFGHIJKLMNOPQRSTUVWXYZ", 0)


# --- peer token ------------------------------------------------------------------------


def test_peer_token_is_per_episode_and_never_exposes_the_secret():
    assert PEER_A == rr.derive_peer(SECRET_A, EPISODE)
    assert PEER_A != PEER_B
    assert PEER_A != rr.derive_peer(SECRET_A, f"{SHOW}/Season 01/{SHOW} - S01E02")
    assert SECRET_A not in PEER_A
    assert len(PEER_A) == 26
    assert rr.new_install_secret() != rr.new_install_secret()
    assert len(rr.new_install_secret()) == 64
    assert rr.derive_peer(bytes.fromhex(SECRET_A), EPISODE) == PEER_A
    with pytest.raises(rr.ValidationError):
        rr.derive_peer("short", EPISODE)
    with pytest.raises(rr.ValidationError):
        rr.derive_peer(SECRET_A, "Show/Season/../Escape")


# --- reconciliation --------------------------------------------------------------------


def test_reconciliation_keeps_ids_and_checks_for_unchanged_lines_and_freshens_changed_ones():
    rec = checked_record()
    ids = [line["id"] for line in rec["lines"]]
    cards = [
        dict(CARDS[0]),
        {"start_ms": CARDS[1]["start_ms"], "end_ms": CARDS[1]["end_ms"], "text": "Bring the lantern and rope."},
        dict(CARDS[2]),
    ]
    new = rr.reconcile(rec, SUBTITLE, cards)
    assert new["lines"][0]["id"] == ids[0] and new["lines"][0]["checked"] is True
    assert new["lines"][2]["id"] == ids[2] and new["lines"][2]["checked"] is True
    assert new["lines"][1]["id"] not in ids
    assert new["lines"][1]["id"].startswith("l_")
    assert new["lines"][1]["checked"] is False
    assert new["lines_digest"] != rec["lines_digest"]
    assert new["declared_reviewed"] is None
    assert rr.manifest_status(new) == "partially_reviewed"


def test_reconciliation_without_a_change_preserves_the_declaration():
    rec = checked_record()
    same = rr.reconcile(rec, dict(SUBTITLE), CARDS)
    assert [line["id"] for line in same["lines"]] == [line["id"] for line in rec["lines"]]
    assert same["declared_reviewed"] == rec["declared_reviewed"]
    assert rr.manifest_status(same) == "reviewed"


def test_reconciliation_survives_reordering_unchanged_lines():
    rec = record()
    reversed_cards = list(reversed(CARDS))
    new = rr.reconcile(rec, SUBTITLE, reversed_cards)
    assert [line["id"] for line in new["lines"]] == [line["id"] for line in reversed(rec["lines"])]


def test_reconciliation_never_invents_checks_for_a_legacy_record():
    rec = rr.legacy_record(EPISODE, SUBTITLE, CARDS)
    new = rr.reconcile(rec, SUBTITLE, [dict(CARDS[0], text="Different line."), *CARDS[1:]])
    assert new["declared_reviewed"] is None
    assert not any(line["checked"] for line in new["lines"])
    assert rr.manifest_status(new) == "unreviewed"


def test_a_declaration_with_mismatched_hashes_or_unchecked_lines_is_dropped_on_validation():
    rec = checked_record()
    tampered = json.loads(json.dumps(rec))
    tampered["declared_reviewed"]["lines_digest"] = "00" * 32
    out = rr.validate_record(tampered)
    assert out["declared_reviewed"] is None
    assert rr.manifest_status(out) == "partially_reviewed"

    unchecked = json.loads(json.dumps(rec))
    unchecked["lines"][0]["checked"] = False
    out = rr.validate_record(unchecked)
    assert out["declared_reviewed"] is None
    assert rr.manifest_status(out) == "partially_reviewed"


# --- declaring and derived status ------------------------------------------------------


def test_declaring_marks_every_line_checked_in_the_same_write():
    rec = record()
    declared = rr.declare_reviewed(rec, PEER_A, AT)
    assert all(line["checked"] for line in declared["lines"])
    assert declared["declared_reviewed"] == {
        "by": PEER_A,
        "at": AT,
        "lines_digest": declared["lines_digest"],
        "subtitle_fingerprint": declared["subtitle_fingerprint"],
    }
    assert rr.manifest_status(declared) == "reviewed"
    assert rec["declared_reviewed"] is None and not any(line["checked"] for line in rec["lines"])


def test_status_is_derived_only_from_the_record_and_uses_the_three_existing_values():
    rec = record()
    assert rr.manifest_status(rec) == "unreviewed"
    partial = json.loads(json.dumps(rec))
    partial["lines"][0]["checked"] = True
    assert rr.manifest_status(partial) == "partially_reviewed"
    assert rr.manifest_status(checked_record()) == "reviewed"
    with pytest.raises(rr.ValidationError):
        rr.validate_record(dict(rec, status="reviewed"))


def test_a_checked_line_lost_by_reconciliation_is_refused_by_the_replacement_guard():
    prior = checked_record()
    proposed = rr.reconcile(
        prior,
        SUBTITLE,
        [dict(CARDS[0], text="The ferry leaves at noon."), CARDS[1], CARDS[2]],
    )
    losses = rr.check_loss(prior, proposed)
    assert losses
    with pytest.raises(rr.CheckLossError):
        rr.guard_replacement(prior, proposed)
    assert rr.guard_replacement(prior, proposed, confirmed_change=True) == proposed
    assert rr.guard_replacement(None, proposed) == proposed


def test_guard_refuses_a_checked_line_whose_content_changed_under_the_same_id():
    prior = checked_record()
    mutated = json.loads(json.dumps(prior))
    mutated["lines"][0]["text_sha256"] = rr.text_sha256("The ferry leaves at noon.")
    mutated["lines_digest"] = rr.lines_digest(mutated["lines"])
    with pytest.raises(rr.CheckLossError):
        rr.guard_replacement(prior, rr.validate_record(mutated))


def test_guard_refuses_losing_a_declaration_or_downgrading_a_checked_file():
    prior = checked_record()
    no_decl = json.loads(json.dumps(prior))
    no_decl["declared_reviewed"] = None
    with pytest.raises(rr.CheckLossError):
        rr.guard_replacement(prior, no_decl)
    partial = json.loads(json.dumps(prior))
    partial["lines"][0]["checked"] = False
    with pytest.raises(rr.CheckLossError):
        rr.guard_replacement(prior, partial)
    unchecked_prior = record()
    no_checks = json.loads(json.dumps(unchecked_prior))
    assert rr.guard_replacement(unchecked_prior, no_checks) == no_checks


# --- proposals on checked lines and two-install confirmation ---------------------------


def test_a_change_to_an_unchecked_line_applies_immediately():
    rec = record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    after = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert after["pending"] == []
    assert after["lines"][0]["id"] == rec["lines"][0]["id"]
    assert after["lines"][0]["text_sha256"] == rr.text_sha256("The ferry leaves at noon.")
    assert after["lines_digest"] != rec["lines_digest"]


def test_first_submission_on_a_checked_line_only_records_a_pending_proposal():
    rec = checked_record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    after = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert after["lines"] == rec["lines"]
    assert after["lines_digest"] == rec["lines_digest"]
    assert after["declared_reviewed"] == rec["declared_reviewed"]
    assert rr.manifest_status(after) == "reviewed"
    assert len(after["pending"]) == 1
    pending = after["pending"][0]
    assert pending["base"] == base_of(rec)
    assert pending["line_ids"] == [rec["lines"][0]["id"]]
    assert pending["ops"][0]["to"]["text"] == "The ferry leaves at noon."
    assert pending["confirmations"] == [{"peer": PEER_A, "at": AT}]
    assert pending["change_sha256"] == rr.proposal_change_sha256(base_of(rec), [op])


def test_the_same_peer_twice_does_not_confirm():
    rec = checked_record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    twice = rr.submit_proposal(once, [op], PEER_A, AT2)
    assert twice["lines"] == rec["lines"]
    assert len(twice["pending"]) == 1
    assert twice["pending"][0]["confirmations"] == [{"peer": PEER_A, "at": AT}]
    assert twice["declared_reviewed"] == rec["declared_reviewed"]


def test_a_second_distinct_peer_confirms_the_identical_change_atomically():
    rec = checked_record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    confirmed = rr.submit_proposal(once, [op], PEER_B, AT2)
    assert confirmed["pending"] == []
    assert confirmed["lines"][0]["id"] == rec["lines"][0]["id"]
    assert confirmed["lines"][0]["checked"] is True
    assert confirmed["lines"][0]["text_sha256"] == rr.text_sha256("The ferry leaves at noon.")
    assert confirmed["declared_reviewed"] is None
    assert confirmed["lines_digest"] != rec["lines_digest"]
    assert rr.manifest_status(confirmed) == "partially_reviewed"


def test_a_different_change_on_the_same_checked_line_is_refused_while_one_is_pending():
    rec = checked_record()
    first = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    second = edit_op(rec["lines"][0], text="The ferry departs at noon.")
    once = rr.submit_proposal(rec, [first], PEER_A, AT)
    with pytest.raises(rr.PendingConflictError):
        rr.submit_proposal(once, [second], PEER_B, AT2)
    assert once["pending"][0]["ops"] == [first]


def test_proposals_are_identical_across_installs_even_with_different_dict_key_order():
    rec = record()
    line = rec["lines"][0]
    ops_a = [
        {
            "to": {"text": "Hello", "end_ms": 2000, "start_ms": 500},
            "from": base_from(line),
            "line_id": line["id"],
            "op": "edit",
        }
    ]
    ops_b = [edit_op(line, start_ms=500, end_ms=2000, text="Hello")]
    assert rr.proposal_change_sha256(base_of(rec), ops_a) == rr.proposal_change_sha256(base_of(rec), ops_b)
    ops_c = [edit_op(line, start_ms=500, end_ms=2000, text="Different")]
    assert rr.proposal_change_sha256(base_of(rec), ops_a) != rr.proposal_change_sha256(base_of(rec), ops_c)


def test_a_stale_base_is_refused_for_both_new_and_pending_submissions():
    rec = json.loads(json.dumps(record()))
    rec["lines"][0]["checked"] = True
    rec = rr.validate_record(rec)
    old_base = base_of(rec)
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [op], PEER_A, AT)

    # An unchecked line changed in between, so the pending proposal's base is stale.
    other_op = edit_op(rec["lines"][2], text="We walk until the lights appear.")
    moved = rr.submit_proposal(once, [other_op], PEER_B, AT2)
    assert moved["pending"] == once["pending"]

    with pytest.raises(rr.StaleBaseError):
        rr.submit_proposal(moved, [op], PEER_B, AT2, base=old_base)
    with pytest.raises(rr.StaleBaseError):
        rr.submit_proposal(moved, [op], PEER_B, AT2, base=once["pending"][0]["base"])

    # The stale pending entry does not poison a fresh submission on the new base.
    fresh = rr.submit_proposal(moved, [op], PEER_B, AT2)
    assert len(fresh["pending"]) == 2
    assert fresh["pending"][0]["base"] == old_base
    assert fresh["pending"][1]["base"] == base_of(moved)


def test_a_proposal_built_against_an_earlier_checked_line_is_stale():
    rec = checked_record()
    op = edit_op(rec["lines"][0], text="A new line.")
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    confirmed = rr.submit_proposal(once, [op], PEER_B, AT2)
    with pytest.raises(rr.StaleBaseError):
        rr.submit_proposal(confirmed, [op], PEER_A, AT2)


def test_explicit_stale_base_argument_is_refused():
    rec = record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    old_base = base_of(rec)
    changed = rr.submit_proposal(rec, [op], PEER_A, AT)
    next_op = edit_op(changed["lines"][1], text="Bring the lantern and map.")
    with pytest.raises(rr.StaleBaseError):
        rr.submit_proposal(changed, [next_op], PEER_B, AT2, base=old_base)


# --- split, move_words, add, remove ----------------------------------------------------


def test_a_split_of_a_checked_line_waits_for_confirmation_and_derives_child_ids():
    rec = checked_record()
    parent = rec["lines"][0]
    op = split_op(
        parent,
        [
            {"start_ms": 1000, "end_ms": 1700, "text": "The ferry leaves"},
            {"start_ms": 1800, "end_ms": 2500, "text": "at dawn."},
        ],
    )
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert once["lines"] == rec["lines"]
    assert once["pending"][0]["line_ids"] == [parent["id"], f"{parent['id']}.1", f"{parent['id']}.2"]
    assert once["pending"][0]["change_sha256"] == rr.proposal_change_sha256(base_of(rec), [op])

    confirmed = rr.submit_proposal(once, [op], PEER_B, AT2)
    assert confirmed["pending"] == []
    assert [line["id"] for line in confirmed["lines"][:2]] == [f"{parent['id']}.1", f"{parent['id']}.2"]
    assert all(line["checked"] for line in confirmed["lines"][:2])
    assert confirmed["lines"][0]["text_sha256"] == rr.text_sha256("The ferry leaves")
    assert confirmed["lines"][2] == rec["lines"][1]
    assert confirmed["declared_reviewed"] is None
    assert rr.manifest_status(confirmed) == "partially_reviewed"


def test_two_installs_derive_the_same_child_ids_for_the_same_split():
    first = checked_record()
    second = json.loads(json.dumps(first))
    parent = first["lines"][0]
    op = split_op(
        parent,
        [
            {"start_ms": 1000, "end_ms": 1600, "text": "The ferry leaves"},
            {"start_ms": 1700, "end_ms": 2500, "text": "at dawn, early."},
        ],
    )
    a = rr.submit_proposal(rr.submit_proposal(first, [op], PEER_A, AT), [op], PEER_B, AT2)
    b = rr.submit_proposal(rr.submit_proposal(second, [op], PEER_B, AT), [op], PEER_A, AT2)
    assert [line["id"] for line in a["lines"]] == [line["id"] for line in b["lines"]]


def test_two_installs_bootstrapping_the_same_legacy_file_derive_the_same_split_ids():
    install_a = rr.legacy_record(EPISODE, SUBTITLE, CARDS)
    install_b = rr.legacy_record(EPISODE, SUBTITLE, CARDS)
    assert [line["id"] for line in install_a["lines"]] == [line["id"] for line in install_b["lines"]]
    parent = install_a["lines"][0]
    op = split_op(
        parent,
        [
            {"start_ms": 1000, "end_ms": 1600, "text": "The ferry leaves"},
            {"start_ms": 1700, "end_ms": 2500, "text": "at dawn."},
        ],
    )
    after_a = rr.submit_proposal(install_a, [op], PEER_A, AT)
    after_b = rr.submit_proposal(install_b, [op], PEER_B, AT)
    assert [line["id"] for line in after_a["lines"]] == [line["id"] for line in after_b["lines"]]


def test_a_split_with_arbitrary_part_ids_or_one_part_is_refused():
    rec = record()
    parent = rec["lines"][0]
    op = split_op(
        parent,
        [
            {"start_ms": 1000, "end_ms": 1500, "text": "a"},
            {"start_ms": 1600, "end_ms": 2000, "text": "b"},
        ],
    )
    op["parts"][0]["id"] = "l_WRONGWRONGWRONGWRONG"
    with pytest.raises(rr.ValidationError):
        rr.submit_proposal(rec, [op], PEER_A, AT)
    one = split_op(parent, [{"start_ms": 1000, "end_ms": 2000, "text": "a b"}])
    with pytest.raises(rr.ValidationError):
        rr.submit_proposal(rec, [one], PEER_A, AT)


def test_a_word_move_keeps_both_ids_and_on_checked_lines_needs_confirmation():
    rec = checked_record()
    source, target = rec["lines"][0], rec["lines"][1]
    op = move_op(
        source,
        target,
        words="dawn",
        source_text="The ferry leaves at",
        target_text="Bring the lantern. dawn",
    )
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert once["pending"] and set(once["pending"][0]["line_ids"]) == {source["id"], target["id"]}
    confirmed = rr.submit_proposal(once, [op], PEER_B, AT2)
    assert confirmed["pending"] == []
    assert confirmed["lines"][0]["id"] == source["id"]
    assert confirmed["lines"][1]["id"] == target["id"]
    assert confirmed["lines"][0]["text_sha256"] == rr.text_sha256("The ferry leaves at")
    assert confirmed["lines"][1]["text_sha256"] == rr.text_sha256("Bring the lantern. dawn")
    assert confirmed["lines"][0]["checked"] is True and confirmed["lines"][1]["checked"] is True
    assert confirmed["declared_reviewed"] is None


def test_add_and_remove_apply_and_a_removed_checked_line_needs_confirmation():
    rec = record()
    added = rr.submit_proposal(
        rec,
        [
            {
                "op": "add",
                "id": rr.new_line_id(),
                "after_line_id": rec["lines"][2]["id"],
                "line": {"start_ms": 7500, "end_ms": 9000, "text": "A new spoken line."},
            }
        ],
        PEER_A,
        AT,
    )
    assert len(added["lines"]) == 4 and added["lines"][3]["checked"] is False

    checked = checked_record()
    remove = {"op": "remove", "line_id": checked["lines"][1]["id"], "from": base_from(checked["lines"][1])}
    once = rr.submit_proposal(checked, [remove], PEER_A, AT)
    assert len(once["lines"]) == 3 and once["pending"]
    confirmed = rr.submit_proposal(once, [remove], PEER_B, AT2)
    assert len(confirmed["lines"]) == 2 and confirmed["pending"] == []
    assert confirmed["declared_reviewed"] is None


def test_tampered_pending_hash_and_duplicate_confirmations_fail_validation():
    rec = checked_record()
    op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [op], PEER_A, AT)

    bad = json.loads(json.dumps(once))
    bad["pending"][0]["change_sha256"] = "00" * 32
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)

    bad = json.loads(json.dumps(once))
    bad["pending"][0]["confirmations"].append({"peer": PEER_A, "at": AT2})
    with pytest.raises(rr.ValidationError):
        rr.validate_record(bad)


# --- critic fix round: pending preservation, add confirmation, stale entries -----------


def test_an_immediate_change_preserves_unrelated_pending_proposals():
    rec = json.loads(json.dumps(record()))
    rec["lines"][0]["checked"] = True
    rec = rr.validate_record(rec)
    pending_op = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [pending_op], PEER_A, AT)
    assert len(once["pending"]) == 1
    other_op = edit_op(rec["lines"][2], text="We walk until the lights appear.")
    after = rr.submit_proposal(once, [other_op], PEER_B, AT2)
    assert after["pending"] == once["pending"]
    assert after["lines"][0] == once["lines"][0]
    assert after["lines"][2]["text_sha256"] == rr.text_sha256("We walk until the lights appear.")


def test_an_add_on_a_reviewed_episode_waits_for_a_second_distinct_peer():
    rec = checked_record()
    added_id = rr.new_line_id()
    op = {
        "op": "add",
        "id": added_id,
        "after_line_id": rec["lines"][0]["id"],
        "line": {"start_ms": 8000, "end_ms": 9000, "text": "A new spoken line."},
    }
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert once["lines"] == rec["lines"]
    assert once["declared_reviewed"] == rec["declared_reviewed"]
    assert rr.manifest_status(once) == "reviewed"
    assert len(once["pending"]) == 1
    assert set(once["pending"][0]["line_ids"]) == {added_id, rec["lines"][0]["id"]}

    same_peer = rr.submit_proposal(once, [op], PEER_A, AT2)
    assert same_peer["lines"] == rec["lines"] and len(same_peer["pending"]) == 1

    confirmed = rr.submit_proposal(once, [op], PEER_B, AT2)
    assert confirmed["pending"] == []
    assert len(confirmed["lines"]) == 4
    added = next(line for line in confirmed["lines"] if line["id"] == added_id)
    assert added["checked"] is False
    assert confirmed["declared_reviewed"] is None
    assert rr.manifest_status(confirmed) == "partially_reviewed"
    assert [line["checked"] for line in confirmed["lines"] if line["id"] != added_id] == [True, True, True]


def test_an_append_on_a_reviewed_episode_waits_for_confirmation():
    rec = checked_record()
    op = {
        "op": "add",
        "id": rr.new_line_id(),
        "after_line_id": None,
        "line": {"start_ms": 8000, "end_ms": 9000, "text": "A closing line."},
    }
    once = rr.submit_proposal(rec, [op], PEER_A, AT)
    assert once["lines"] == rec["lines"]
    assert len(once["pending"]) == 1


@pytest.mark.parametrize("append_first", [True, False])
def test_an_append_and_an_edit_of_the_last_checked_line_conflict_in_either_order(append_first):
    rec = checked_record()
    append = {
        "op": "add",
        "id": rr.new_line_id(),
        "after_line_id": None,
        "line": {"start_ms": 8000, "end_ms": 9000, "text": "A closing line."},
    }
    edit = edit_op(rec["lines"][-1], text="We reach the harbor.")
    first, second = (append, edit) if append_first else (edit, append)
    waiting = rr.submit_proposal(rec, [first], PEER_A, AT)
    waiting = rr.load_record(rr.dumps_record(waiting))
    with pytest.raises(rr.PendingConflictError):
        rr.submit_proposal(waiting, [second], PEER_B, AT2)


def test_an_add_after_a_checked_line_waits_but_after_an_unchecked_line_applies():
    rec = json.loads(json.dumps(record()))
    rec["lines"][0]["checked"] = True
    rec = rr.validate_record(rec)
    after_checked = {
        "op": "add",
        "id": rr.new_line_id(),
        "after_line_id": rec["lines"][0]["id"],
        "line": {"start_ms": 2000, "end_ms": 2400, "text": "Inserted line."},
    }
    assert len(rr.submit_proposal(rec, [after_checked], PEER_A, AT)["pending"]) == 1
    after_unchecked = {
        "op": "add",
        "id": rr.new_line_id(),
        "after_line_id": rec["lines"][2]["id"],
        "line": {"start_ms": 7200, "end_ms": 7600, "text": "Appended line."},
    }
    applied = rr.submit_proposal(rec, [after_unchecked], PEER_A, AT)
    assert applied["pending"] == [] and len(applied["lines"]) == 4


def test_a_stale_pending_entry_does_not_block_resubmitting_after_a_sibling_confirmation():
    rec = checked_record()
    edit0 = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    edit1 = edit_op(rec["lines"][1], text="Bring the lantern and map.")
    once = rr.submit_proposal(rec, [edit0], PEER_A, AT)
    both = rr.submit_proposal(once, [edit1], PEER_A, AT)
    assert len(both["pending"]) == 2
    confirmed = rr.submit_proposal(both, [edit1], PEER_B, AT2)
    assert len(confirmed["pending"]) == 1
    assert confirmed["pending"][0]["base"] != base_of(confirmed)

    fresh = rr.submit_proposal(confirmed, [edit0], PEER_B, AT2)
    assert len(fresh["pending"]) == 2
    assert fresh["pending"][-1]["base"] == base_of(confirmed)
    assert fresh["pending"][-1]["ops"][0]["line_id"] == rec["lines"][0]["id"]
    assert fresh["pending"][-1]["ops"][0]["to"]["text"] == "The ferry leaves at noon."


def test_a_stale_pending_entry_does_not_block_resubmitting_after_reconciliation():
    rec = checked_record()
    edit0 = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    once = rr.submit_proposal(rec, [edit0], PEER_A, AT)
    reconciled = rr.reconcile(once, SUBTITLE, [CARDS[0], dict(CARDS[1], text="Changed second line."), CARDS[2]])
    assert reconciled["pending"][0]["base"] != base_of(reconciled)

    fresh = rr.submit_proposal(reconciled, [edit0], PEER_B, AT2)
    assert fresh["pending"][-1]["base"] == base_of(reconciled)


def test_prune_stale_pending_drops_entries_built_on_an_old_base():
    rec = checked_record()
    edit0 = edit_op(rec["lines"][0], text="The ferry leaves at noon.")
    edit1 = edit_op(rec["lines"][1], text="Bring the lantern and map.")
    once = rr.submit_proposal(rec, [edit0], PEER_A, AT)
    both = rr.submit_proposal(once, [edit1], PEER_A, AT)
    confirmed = rr.submit_proposal(both, [edit1], PEER_B, AT2)
    resubmitted = rr.submit_proposal(confirmed, [edit0], PEER_A, AT2)
    assert len(resubmitted["pending"]) == 2

    pruned = rr.prune_stale_pending(resubmitted)
    assert len(pruned["pending"]) == 1
    assert pruned["pending"][0]["base"] == base_of(confirmed)
    assert pruned["pending"][0]["ops"][0]["line_id"] == rec["lines"][0]["id"]


def test_an_add_with_a_dotted_child_line_id_is_refused():
    rec = record()
    dotted = f"{rec['lines'][0]['id']}.1"
    op = {
        "op": "add",
        "id": dotted,
        "after_line_id": rec["lines"][0]["id"],
        "line": {"start_ms": 8000, "end_ms": 9000, "text": "A new spoken line."},
    }
    with pytest.raises(rr.ValidationError):
        rr.submit_proposal(rec, [op], PEER_A, AT)


def test_record_paths_refuse_bidi_controls_and_whitespace_only_segments():
    assert not rr.is_safe_record_path("subtitles/Show/Season 01/Episode\u202e.review.json")
    assert not rr.is_safe_record_path("subtitles/Show\u200e/Season 01/Episode.review.json")
    assert not rr.is_safe_record_path("subtitles/ /Season 01/Episode.review.json")
    assert not rr.is_safe_record_path("subtitles/Show/   /Episode.review.json")
    pointer = {"path": "subtitles/Show/Season 01/Episode\u202e.review.json", "sha256": "33" * 32}
    with pytest.raises(rr.ValidationError):
        rr.validate_review_pointer(pointer)
    with pytest.raises(rr.ValidationError):
        rr.record_path("Maple Harbor Chronicles/Season 01/\u200e")
    with pytest.raises(rr.ValidationError):
        rr.record_path("Maple Harbor Chronicles/   /Maple Harbor Chronicles - S01E01")


def test_an_empty_record_cannot_be_declared_reviewed():
    rec = rr.new_record(EPISODE, SUBTITLE, [])
    assert rec["lines"] == []
    assert rr.manifest_status(rec) == "unreviewed"
    with pytest.raises(rr.ValidationError):
        rr.declare_reviewed(rec, PEER_A, AT)
    claimed = json.loads(json.dumps(rec))
    claimed["declared_reviewed"] = {
        "by": PEER_A,
        "at": AT,
        "lines_digest": rec["lines_digest"],
        "subtitle_fingerprint": rec["subtitle_fingerprint"],
    }
    assert rr.validate_record(claimed)["declared_reviewed"] is None
    assert rr.manifest_status(claimed) == "unreviewed"


# --- #360: waiting proposals expire, and one peer cannot take the whole queue ----------

PEERS = [rr.derive_peer(f"{n:02x}" * 32, EPISODE) for n in range(1, 11)]
JUST_INSIDE = "2027-01-26T18:04:11Z"  # AT + 30 days
JUST_OUTSIDE = "2027-01-26T18:04:12Z"


def long_record(count):
    cards = [{"start_ms": n * 1000, "end_ms": n * 1000 + 500, "text": f"Line number {n}."} for n in range(count)]
    return rr.declare_reviewed(rr.new_record(EPISODE, SUBTITLE, cards), PEER_A, AT)


def submit_edits(rec, indexes, peer, at=AT):
    for index in indexes:
        rec = rr.submit_proposal(rec, [edit_op(rec["lines"][index], text=f"Fixed line {index}.")], peer, at)
    return rec


def full_record(extra_lines=1):
    rec = long_record(rr.MAX_OPS + extra_lines)
    per_peer = rr.MAX_PEER_PENDING
    for n in range(rr.MAX_OPS // per_peer):
        rec = submit_edits(rec, range(n * per_peer, (n + 1) * per_peer), PEERS[n])
    assert len(rec["pending"]) == rr.MAX_OPS
    return rec


def test_an_abandoned_proposal_stops_blocking_its_line_after_it_expires():
    rec = checked_record()
    once = submit_edits(rec, [0], PEER_A)
    other = edit_op(rec["lines"][0], text="The ferry leaves at dusk.")
    with pytest.raises(rr.PendingConflictError):
        rr.submit_proposal(once, [other], PEER_B, JUST_INSIDE)
    after = rr.submit_proposal(once, [other], PEER_B, JUST_OUTSIDE)
    assert [entry["ops"] for entry in after["pending"]] == [[other]]


def test_a_proposal_dated_in_the_future_does_not_block():
    rec = checked_record()
    once = submit_edits(rec, [0], PEER_A, at="9999-01-01T00:00:00Z")
    other = edit_op(rec["lines"][0], text="The ferry leaves at dusk.")
    after = rr.submit_proposal(once, [other], PEER_B, AT)
    assert [entry["ops"] for entry in after["pending"]] == [[other]]


@pytest.mark.parametrize("ahead", ["2026-12-27T18:05:11Z", "2026-12-27T18:09:11Z"])
def test_a_proposal_dated_within_the_clock_skew_still_blocks(ahead):
    rec = checked_record()
    once = submit_edits(rec, [0], PEER_A, at=ahead)
    with pytest.raises(rr.PendingConflictError):
        rr.submit_proposal(once, [edit_op(rec["lines"][0], text="The ferry leaves at dusk.")], PEER_B, AT)


def test_a_proposal_dated_just_past_the_clock_skew_does_not_block():
    rec = checked_record()
    once = submit_edits(rec, [0], PEER_A, at="2026-12-27T18:09:12Z")
    other = edit_op(rec["lines"][0], text="The ferry leaves at dusk.")
    after = rr.submit_proposal(once, [other], PEER_B, AT)
    assert [entry["ops"] for entry in after["pending"]] == [[other]]


def test_an_expired_proposal_cannot_be_confirmed():
    rec = checked_record()
    once = submit_edits(rec, [0], PEER_A)
    again = rr.submit_proposal(once, once["pending"][0]["ops"], PEER_B, JUST_OUTSIDE)
    assert again["lines"] == rec["lines"]
    assert [entry["confirmations"] for entry in again["pending"]] == [[{"peer": PEER_B, "at": JUST_OUTSIDE}]]


def test_one_peer_cannot_take_the_whole_pending_queue():
    rec = submit_edits(long_record(rr.MAX_PEER_PENDING + 2), range(rr.MAX_PEER_PENDING), PEER_A)
    with pytest.raises(rr.PendingLimitError):
        submit_edits(rec, [rr.MAX_PEER_PENDING], PEER_A)
    rec = submit_edits(rec, [rr.MAX_PEER_PENDING], PEER_B)
    # At the cap, a peer can still confirm someone else's proposal.
    confirmed = rr.submit_proposal(rec, rec["pending"][-1]["ops"], PEER_A, AT2)
    assert len(confirmed["pending"]) == rr.MAX_PEER_PENDING


def test_one_peer_cannot_fill_the_record_with_large_proposals():
    rec = checked_record()
    line = rec["lines"][0]
    parts = [{"start_ms": 1000, "end_ms": 2500, "text": "x" * rr.MAX_TEXT_CHARS} for _ in range(20)]
    with pytest.raises(rr.PendingLimitError):
        rr.submit_proposal(rec, [split_op(line, parts)], PEER_A, AT)


def test_one_peers_proposals_are_limited_in_total_size():
    rec = checked_record()

    def big_split(line):
        step = (line["end_ms"] - line["start_ms"]) // 9
        parts = [
            {
                "start_ms": line["start_ms"] + n * step,
                "end_ms": line["start_ms"] + (n + 1) * step,
                "text": "x" * rr.MAX_TEXT_CHARS,
            }
            for n in range(9)
        ]
        return split_op(line, parts)

    once = rr.submit_proposal(rec, [big_split(rec["lines"][0])], PEER_A, AT)
    second = big_split(rec["lines"][1])
    with pytest.raises(rr.PendingLimitError):
        rr.submit_proposal(once, [second], PEER_A, AT)
    assert len(rr.submit_proposal(once, [second], PEER_B, AT)["pending"]) == 2


def test_a_record_full_of_expired_proposals_accepts_a_new_one():
    rec = full_record()
    after = submit_edits(rec, [rr.MAX_OPS], PEERS[-1], at=JUST_OUTSIDE)
    assert len(after["pending"]) == 1


def test_a_record_full_of_stale_proposals_accepts_a_new_one():
    rec = full_record(extra_lines=2)
    rec = rr.set_checked(rec, [rec["lines"][-1]["id"]], checked=False)
    moved = submit_edits(rec, [-1], PEER_B)
    assert len(moved["pending"]) == rr.MAX_OPS
    after = submit_edits(moved, [0], PEERS[-1])
    assert [entry["base"] for entry in after["pending"]] == [base_of(moved)]


# --- #360: the 1 MiB limit is measured on the file dumps_record() writes ---------------


def wide_split(line, count, text):
    step = (line["end_ms"] - line["start_ms"]) // count
    parts = [
        {"start_ms": line["start_ms"] + n * step, "end_ms": line["start_ms"] + (n + 1) * step, "text": text} for n in range(count)
    ]
    return split_op(line, parts)


def nudge(rec, text):
    """An unchecked edit: it publishes at once, so every waiting proposal is left on an old base."""
    return rr.submit_proposal(rec, [edit_op(rec["lines"][-1], text=text)], PEER_B, AT)


def stale_proposals(count, parts, text):
    rec = long_record(3)
    rec = rr.set_checked(rec, [rec["lines"][-1]["id"]], checked=False)
    for n in range(count):
        rec = rr.submit_proposal(rec, [wide_split(rec["lines"][0], parts, text)], PEER_A, AT)
        rec = nudge(rec, f"Nudge {n}.")
    return rec


def file_size(rec):
    return len(rr.dumps_record(rec).encode("utf-8"))


def test_stale_proposals_are_dropped_when_the_written_file_would_be_too_large():
    rec = stale_proposals(15, 15, "x" * rr.MAX_TEXT_CHARS)
    big = wide_split(rec["lines"][1], 15, "x" * rr.MAX_TEXT_CHARS)
    after = rr.submit_proposal(rec, [big], PEER_A, AT)

    # Keeping everything would fit as compact JSON but not as the written file.
    kept = dict(rec, pending=[*rec["pending"], after["pending"][-1]])
    assert len(json.dumps(kept, separators=(",", ":")).encode()) <= rr.MAX_RECORD_BYTES
    assert len(json.dumps(kept, indent=2).encode()) > rr.MAX_RECORD_BYTES

    assert [entry["base"] for entry in after["pending"]] == [base_of(rec)]
    assert file_size(after) <= rr.MAX_RECORD_BYTES
    assert rr.submit_proposal(after, [big], PEER_B, AT2)["pending"] == []


def test_an_unchecked_edit_drops_stale_proposals_that_no_longer_fit():
    rec = stale_proposals(15, 15, "x" * rr.MAX_TEXT_CHARS)
    for batch in range(3):
        ops = [
            {
                "op": "add",
                "id": rr.new_line_id(),
                "after_line_id": None,
                "line": {"start_ms": 10_000, "end_ms": 10_500, "text": f"Added {batch} {n}."},
            }
            for n in range(rr.MAX_OPS)
        ]
        rec = rr.submit_proposal(rec, ops, PEER_B, AT)
    assert rec["pending"] == []
    assert file_size(nudge(rec, "Still editable.")) <= rr.MAX_RECORD_BYTES


def test_reconciliation_drops_stale_proposals_that_no_longer_fit(monkeypatch):
    rec = stale_proposals(1, 9, "x" * rr.MAX_TEXT_CHARS)
    cards = [{"start_ms": n * 1000, "end_ms": n * 1000 + 500, "text": f"New card {n}."} for n in range(20)]
    monkeypatch.setattr(rr, "MAX_RECORD_BYTES", file_size(rec) + 10)
    assert rr.reconcile(rec, SUBTITLE, cards)["pending"] == []


def test_declaring_drops_stale_proposals_that_no_longer_fit(monkeypatch):
    rec = stale_proposals(1, 9, "x" * rr.MAX_TEXT_CHARS)
    monkeypatch.setattr(rr, "MAX_RECORD_BYTES", file_size(rec) + 10)
    after = rr.declare_reviewed(rec, PEER_A, AT)
    assert after["declared_reviewed"] is not None
    assert after["pending"] == []


def test_a_proposal_that_cannot_be_written_to_the_file_is_refused(monkeypatch):
    rec = checked_record()
    result = submit_edits(rec, [0], PEER_A)
    limit = file_size(result) - 1
    assert len(json.dumps(result, separators=(",", ":")).encode()) <= limit
    monkeypatch.setattr(rr, "MAX_RECORD_BYTES", limit)
    with pytest.raises(rr.ValidationError):
        submit_edits(rec, [0], PEER_A)


def test_pruning_drops_expired_proposals():
    once = submit_edits(checked_record(), [0], PEER_A)
    assert rr.prune_stale_pending(once, JUST_INSIDE)["pending"] == once["pending"]
    assert rr.prune_stale_pending(once, JUST_OUTSIDE)["pending"] == []


@pytest.mark.parametrize(
    "char", ["\u2028", "\u2029", "\u3164", "\uffa0", "\u2800", "\ufe0f", "\ue000", "\u034f", "%E3%85%A4"], ids=ascii
)
def test_a_blank_or_private_use_character_is_not_a_safe_path(char):
    key = f"Maple{char}Harbor/Season 01/Episode"
    assert not rr.is_safe_record_path(f"subtitles/{key}.review.json")
    with pytest.raises(rr.ValidationError):
        rr.record_path(key)


@pytest.mark.parametrize("key", ["Room #9/Season 01/Room #9 - S01E01", "Who?/Season 01/Who? - S01E01 - Why#Not"])
def test_a_hash_or_question_mark_is_part_of_a_name(key):
    path = rr.record_path(key)
    assert path == f"subtitles/{key}.review.json" and rr.is_safe_record_path(path)
    assert rr.validate_review_pointer({"path": path, "sha256": "33" * 32})["path"] == path


@pytest.mark.parametrize(
    "key",
    [
        "Room #9/../E",
        "Who?/./E",
        "../Who?/E",
        "#/ /E",
        "/Who?/Season 01/E",
        "Who?\\Season 01/Season 01/E",
        "Who?/%2e%2e/E",
        "Who#/%252e%252e/E",
        "Who#%2F..%2F..%2Fout/Season 01/E",
        "Who?/Season 01/E%00",
        "Who?/Season 01/E\x00",
        "Who%5C?/Season 01/E",
        "Who?/Season 01/E\u202e",
    ],
    ids=ascii,
)
def test_a_hash_or_question_mark_does_not_carry_an_unsafe_key_through(key):
    assert not rr.is_safe_record_path(f"subtitles/{key}.review.json")
    with pytest.raises(rr.ValidationError):
        rr.record_path(key)


@pytest.mark.parametrize("key", ["Who?/Season 01", "Who?/Season 01/Extra/E"])
def test_a_key_with_a_hash_or_question_mark_still_has_three_parts(key):
    with pytest.raises(rr.ValidationError):
        rr.record_path(key)
