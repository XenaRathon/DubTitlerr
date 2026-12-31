"""Flagging a wrong shared-glossary entry from the app (#231): it stops being used here, however the glossary file is
rewritten, can be restored, and is sent through Contribute as the job's `flag` payload. Invented shows only."""

import json
import os

import pytest

import community_glossary
import contribute
import decisions
import glossary
import glossary_acquire
import review_apply
import review_glossary
from tools import glossary_flags
from tools import submission_content as sc

SHOW = "Maple Harbor Chronicles (2020) {tvdb-1}"
DOC = {
    "show": "Maple Harbor Chronicles",
    "names": ["Quorra", "Kaede Morisato"],
    "phrases": ["Lantern Guild"],
    "hard_fixes": {"Kwora": "Quorra", "Pier Ate": "Pier Eight"},
    "initial_prompt": "Spell names correctly: Quorra, Kaede Morisato.",
}
ENTRIES = [("names", "Quorra", None), ("phrases", "Lantern Guild", None), ("hard_fixes", "Kwora", "Quorra")]


@pytest.fixture
def path(tmp_path, monkeypatch):
    directory = tmp_path / "glossaries"
    directory.mkdir()
    monkeypatch.setattr(review_glossary, "_dir", lambda: str(directory))
    target = directory / f"{SHOW}.json"
    target.write_text(json.dumps(DOC), encoding="utf-8")
    return target


def post(op, field, term, value=None, version=None):
    version = version or review_glossary.read_show(SHOW)[1]["version"]
    body = {"show": SHOW, "expected_version": version, "op": op, "key": field, "term": term, "value": value}
    return review_glossary.handle("POST", "/api/glossary", body)


def used(loaded, field, entry):
    if field == "hard_fixes":
        return entry.lower() in {**loaded["token_fixes"], **loaded["phrase_fixes"]}
    return entry in loaded[field]


@pytest.mark.parametrize("field,entry,value", ENTRIES)
def test_a_flagged_entry_is_not_used_and_can_be_restored(path, field, entry, value):
    status, reply = post("flag", field, entry)

    assert status == 200, reply
    assert not used(glossary.load(str(path)), field, entry)
    shown = review_glossary.read_show(SHOW)[1]
    assert entry not in shown[field]
    assert shown["flagged"] == [{"field": field, "entry": entry, **({"value": value} if value else {})}]

    assert post("restore", field, entry, value)[0] == 200
    assert used(glossary.load(str(path)), field, entry)
    assert review_glossary.read_show(SHOW)[1]["flagged"] == []
    assert json.loads(path.read_text(encoding="utf-8")) == DOC


@pytest.mark.parametrize("field,entry,value", ENTRIES)
def test_a_flag_survives_the_shared_glossary_syncing_again(path, field, entry, value):
    post("flag", field, entry)

    # Both ways a shared copy arrives: written over the file, or merged into what is there.
    path.write_text(json.dumps(DOC), encoding="utf-8")
    assert not used(glossary.load(str(path)), field, entry)
    merged, _report = community_glossary.merge_into({"show": DOC["show"]}, DOC)
    path.write_text(json.dumps(merged), encoding="utf-8")
    assert not used(glossary.load(str(path)), field, entry)


def test_a_flagged_name_leaves_the_transcription_prompt(path):
    post("flag", "names", "Quorra")

    assert glossary.load(str(path))["initial_prompt"] == "Spell names correctly: Kaede Morisato."


def test_a_flagged_name_inside_a_longer_name_leaves_that_one(path):
    doc = {**DOC, "names": ["Kaede", "Kaede Morisato"], "initial_prompt": "Names: Kaede Morisato, Kaede."}
    path.write_text(json.dumps(doc), encoding="utf-8")

    post("flag", "names", "Kaede")

    assert glossary.load(str(path))["initial_prompt"] == "Names: Kaede Morisato."


@pytest.mark.parametrize(
    "prompt,expected",
    [
        (
            "This is English Harbor, a Japanese anime (English dub). Spell names correctly: English, Kaede Morisato.",
            "This is English Harbor, a Japanese anime (English dub). Spell names correctly: Kaede Morisato.",
        ),
        (
            "This is X, a Japanese anime (English dub). Spell names correctly: English.",
            "This is X, a Japanese anime (English dub). Spell names correctly:",
        ),
        ("Kaede Morisato, english, English Harbor", "Kaede Morisato, English Harbor"),
        ("They speak English in the harbor.", "They speak English in the harbor."),
        (
            "This is X. Spell names correctly: English, Kaede Morisato. Attack names: Lantern Strike, English.",
            "This is X. Spell names correctly: Kaede Morisato. Attack names: Lantern Strike.",
        ),
        (
            "Spell names correctly: Kaede Morisato, English. Transcribe naturally.",
            "Spell names correctly: Kaede Morisato. Transcribe naturally.",
        ),
    ],
)
def test_only_whole_list_items_leave_the_prompt(path, prompt, expected):
    path.write_text(json.dumps({**DOC, "names": ["English"], "initial_prompt": prompt}), encoding="utf-8")

    post("flag", "names", "English")

    assert glossary.load(str(path))["initial_prompt"] == expected


def test_apply_sees_a_flag_and_a_restore_at_once(path, monkeypatch):
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(path.parent))
    monkeypatch.setattr(decisions, "show_for", lambda _stem, _dir: SHOW)
    review_apply._show_glossary.cache_clear()

    def names():
        return review_apply._accept_glossary("/media/x", "accept")["names"]

    assert "Quorra" in names()

    post("flag", "names", "Quorra")
    assert "Quorra" not in names()

    post("restore", "names", "Quorra")
    assert "Quorra" in names()


def test_a_flagged_hard_fix_can_be_given_the_right_spelling(path):
    post("flag", "hard_fixes", "Kwora")

    status, reply = post("add", "hard_fixes", "Kwora", "Quora")

    assert status == 200, reply
    assert glossary.load(str(path))["token_fixes"]["kwora"] == "Quora"
    status, reply = post("add", "hard_fixes", "Kwora", "Quorra")
    assert status == 400


@pytest.mark.parametrize("field,entry,value", ENTRIES)
def test_adding_the_flagged_entry_again_says_to_restore_it(path, field, entry, value):
    post("flag", field, entry)

    status, reply = post("add", field, entry, value)

    assert status == 400 and "restore" in reply["error"], reply


@pytest.mark.parametrize("field,entry,value", ENTRIES)
def test_restore_puts_back_an_entry_a_sync_took_out(path, field, entry, value):
    post("flag", field, entry)
    path.write_text(json.dumps({"show": DOC["show"]}), encoding="utf-8")

    status, reply = post("restore", field, entry, value)

    assert status == 200, reply
    assert used(glossary.load(str(path)), field, entry)
    assert reply["version"] == review_glossary.read_show(SHOW)[1]["version"]


def test_restore_does_not_overwrite_a_newer_spelling(path):
    post("flag", "hard_fixes", "Kwora")
    path.write_text(json.dumps({**DOC, "hard_fixes": {"Kwora": "Quora"}}), encoding="utf-8")

    status, reply = post("restore", "hard_fixes", "Kwora", "Quorra")

    assert status == 400 and "Quora" in reply["error"], reply
    assert review_glossary.read_show(SHOW)[1]["flagged"]


def test_acquisition_does_not_anchor_new_fixes_to_a_flagged_name(path):
    post("flag", "names", "Quorra")

    anchors = glossary_acquire.local_anchors(json.loads(path.read_text(encoding="utf-8")), str(path))

    assert "Quorra" not in anchors and "Kaede Morisato" in anchors


def test_a_hard_fix_whose_spelling_was_corrected_since_is_used(path):
    post("flag", "hard_fixes", "Kwora")

    path.write_text(json.dumps({**DOC, "hard_fixes": {"Kwora": "Quora"}}), encoding="utf-8")

    assert glossary.load(str(path))["token_fixes"] == {"kwora": "Quora"}


def test_a_flag_record_that_cannot_be_read_uses_nothing(path):
    post("flag", "names", "Quorra")
    record = path.parent / ".flagged" / path.name
    record.write_text("{", encoding="utf-8")

    assert glossary.load(str(path))["names"] == []
    assert review_glossary.read_show(SHOW)[0] == 500
    assert post("flag", "phrases", "Lantern Guild", version="x")[0] != 200
    assert record.read_text(encoding="utf-8") == "{"


def test_the_record_is_not_listed_as_a_glossary(path):
    post("flag", "names", "Quorra")

    assert review_glossary.list_shows() == [SHOW]


def test_refused_flag_requests(path):
    assert post("flag", "names", "Nobody")[0] == 400
    assert post("flag", "verified", "Quorra")[0] == 400
    assert post("restore", "names", "Quorra")[0] == 400
    assert post("flag", "names", "Quorra", version="stale")[0] == 409
    post("flag", "names", "Quorra")
    assert post("flag", "names", "Quorra")[0] == 400
    status, reply = post("add", "names", "quorra")
    assert status == 400 and "restore" in reply["error"]


def test_a_shared_copy_of_the_glossary_leaves_flagged_entries_out(path, monkeypatch):
    monkeypatch.setattr(contribute, "enabled", lambda: True)
    monkeypatch.setattr(contribute, "_prepare", lambda kind, _r, _v, payload, _f: payload)
    monkeypatch.setattr(contribute, "_private", lambda _payload: [])
    post("flag", "names", "Quorra")

    shared = contribute.preview_glossary(SHOW)["glossary"]

    assert "Quorra" not in shared["names"]


# --- sending the flag ----------------------------------------------------------------------


@pytest.fixture
def intake(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv(contribute.ADDRESS, "https://intake.test")
    monkeypatch.setattr(contribute, "_PENDING", {})
    calls = []
    monkeypatch.setattr(contribute, "http_call", lambda *args, **kwargs: calls.append(args) or (500, b""))
    return calls


@pytest.mark.parametrize("field,entry,value", ENTRIES)
def test_the_preview_is_the_flag_the_job_accepts(path, intake, field, entry, value):
    post("flag", field, entry)

    shown = contribute.preview_flag(SHOW, field, entry, value)

    assert shown["state"] == "ready", shown
    kind, payload = sc.parse(shown["body"].encode("utf-8"))
    assert kind == "flag"
    assert glossary_flags.parse_flag(payload) == glossary_flags.Target(f"{SHOW}.json", field, entry, value)
    assert shown["rights"] == contribute.FLAG_RIGHTS
    assert {f["name"] for f in shown["fields"]} == {
        "schema",
        "kind",
        "app_version",
        "rights_text_version",
        *(f"payload.{name}" for name in payload),
    }
    assert intake == []  # nothing leaves before the confirmation
    assert contribute.send(shown["token"], False)["state"] == "failed"
    assert intake == []
    contribute.send(shown["token"], True)
    assert intake[0][3] == shown["body"].encode("utf-8")


def test_only_a_flagged_entry_can_be_sent(path, intake):
    assert contribute.preview_flag(SHOW, "names", "Quorra")["state"] == "refused"
    assert contribute.preview_flag("../x", "names", "Quorra")["state"] == "refused"
    post("flag", "hard_fixes", "Kwora")
    assert contribute.preview_flag(SHOW, "hard_fixes", "Kwora", "Other")["state"] == "refused"
    assert intake == []


def test_a_flag_holding_something_private_is_not_offered(path, intake):
    path.write_text(json.dumps({**DOC, "names": ["someone@example.org"]}), encoding="utf-8")
    post("flag", "names", "someone@example.org")

    assert contribute.preview_flag(SHOW, "names", "someone@example.org")["state"] == "refused"


def test_without_an_address_hiding_works_and_nothing_is_offered(path, monkeypatch):
    monkeypatch.delenv(contribute.ADDRESS, raising=False)

    assert post("flag", "names", "Quorra")[0] == 200
    assert not used(glossary.load(str(path)), "names", "Quorra")
    assert contribute.preview_flag(SHOW, "names", "Quorra")["state"] == "refused"


# --- no request reaches a path outside the glossary folder ---------------------------------

TRAVERSALS = ["../outside", "../../outside", "a/../../outside", "/etc/passwd", "..", "..\\outside"]


@pytest.mark.parametrize("show", TRAVERSALS)
def test_a_show_name_cannot_leave_the_glossary_folder(path, intake, show):
    root = os.path.realpath(path.parent)
    outside = path.parent.parent / "outside.json"
    outside.write_text(json.dumps(DOC), encoding="utf-8")
    body = {"show": show, "expected_version": "x", "op": "flag", "key": "names", "term": "Quorra"}

    assert review_glossary.read_show(show)[0] != 200
    assert review_glossary.handle("POST", "/api/glossary", body)[0] != 200
    assert contribute.preview_flag(show, "names", "Quorra")["state"] == "refused"
    assert contribute.preview_glossary(show)["state"] == "refused"
    # The path builders hold on their own, without the check in front of them.
    assert os.path.dirname(review_glossary._path(show)) == root
    assert glossary.flags_path(review_glossary._path(show)).startswith(root + os.sep)
    assert not (path.parent.parent / ".flagged").exists()


@pytest.mark.parametrize("entry", TRAVERSALS)
def test_an_entry_is_never_part_of_a_path(path, entry):
    post("flag", "names", entry)

    assert not (path.parent / ".flagged").exists()


def test_a_flag_record_that_resolves_outside_the_folder_is_refused(path):
    elsewhere = path.parent.parent / "elsewhere"
    elsewhere.mkdir()
    (path.parent / ".flagged").symlink_to(elsewhere)

    with pytest.raises(ValueError):
        glossary.flags_path(str(path))
    assert review_glossary.read_show(SHOW)[0] == 500
    assert post("flag", "names", "Quorra", version="x")[0] != 200
    assert list(elsewhere.iterdir()) == []
    assert glossary.load(str(path))["names"] == []
