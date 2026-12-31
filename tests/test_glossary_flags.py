"""Flags on shared glossary entries (#232): what one does to a tree, the wiki signal and the job's run loop."""

import json

import pytest
import test_submission_content
import test_submission_job
from test_submission_content import SHOW_FILE, body, glossary_payload, refused, tree
from test_submission_job import git, item_id, outcome

import glossary_verify
from tools import glossary_flags as flags
from tools import submission_content as sc
from tools import submission_job as job
from tools import submission_remote as remote

glossaries, world = test_submission_content.glossaries, test_submission_job.world  # the fixtures

DOC = {
    "show": "Maple Harbor",
    "names": ["Vell", "Quorra", "Brannoc"],
    "phrases": ["Tin Lantern"],
    "exact_only": ["Quorra", "Vell"],
    "hard_fixes": {"Kwora": "Quorra"},
    "verified": ["Brannoc"],
}


def flag(entry="Quorra", field="names", filename=SHOW_FILE, **extra):
    return {"show_file": filename, "field": field, "entry": entry, **extra}


def seed(root, doc=DOC):
    (root / SHOW_FILE).write_text(json.dumps(doc, indent=2) + "\n")


def doc_of(root):
    return json.loads((root / SHOW_FILE).read_text())


def remove(root, payload):
    return flags.apply_removal(root, flags.parse_flag(payload), "second_install", [item_id(1), item_id(2)])


# --- the tree --------------------------------------------------------------------------------


def test_a_flag_body_is_accepted_by_the_envelope():
    assert sc.parse(body("flag", flag()))[0] == "flag"


@pytest.mark.parametrize(
    "payload",
    [
        flag(filename="../x.json"),
        flag(field="verified"),
        flag(field=["names"]),
        flag(entry=""),
        flag(entry="a\nb"),
        flag(entry="x" * 300),
        flag(entry=3),
        flag(value="x"),
        flag(field="hard_fixes", entry="Kwora"),
        flag(note="free text"),
        {"show_file": SHOW_FILE, "field": "names"},
    ],
)
def test_a_malformed_flag_is_refused(payload):
    with pytest.raises(sc.Refused):
        flags.parse_flag(payload)


def test_removal_takes_the_entry_and_its_mark_and_records_it(glossaries):
    seed(glossaries)
    assert remove(glossaries, flag("quorra")).changed
    doc = doc_of(glossaries)
    assert doc["names"] == ["Vell", "Brannoc"] and doc["exact_only"] == ["Vell"]
    assert doc["hard_fixes"] == {"Kwora": "Quorra"}
    [record] = sc.removals(glossaries)
    assert record["entry"] == "Quorra" and record["reason"] == "second_install" and record["marked"] is True
    assert (glossaries / "index.json").read_text() == "indexed\n"


def test_a_hard_fix_is_removed_only_with_its_value(glossaries):
    seed(glossaries)
    assert refused(remove, glossaries, flag("Kwora", "hard_fixes", value="Vell")) == {"not_found"}
    remove(glossaries, flag("Kwora", "hard_fixes", value="Quorra"))
    assert doc_of(glossaries)["hard_fixes"] == {}


@pytest.mark.parametrize(
    "extra, payload",
    [
        ({}, flag("Brannoc")),
        ({"_curated": True}, flag("Quorra")),
        ({"verified": ["Quorra"]}, flag("Kwora", "hard_fixes", value="Quorra")),
    ],
    ids=["verified", "curated", "verified-fix"],
)
def test_a_verified_entry_is_never_removed(glossaries, extra, payload):
    seed(glossaries, DOC | extra)
    before = tree(glossaries)
    assert refused(remove, glossaries, payload) == {"protected"}
    assert tree(glossaries) == before


def test_an_unreadable_verified_list_stops(glossaries):
    seed(glossaries, DOC | {"verified": "Brannoc"})
    with pytest.raises(sc.RepoError):
        remove(glossaries, flag())


def test_a_flag_on_a_missing_entry_or_show_is_refused(glossaries):
    seed(glossaries)
    assert refused(remove, glossaries, flag("Nobody")) == {"not_found"}
    assert refused(remove, glossaries, flag(filename="Tin Orchard (2025) {tvdb-2}.json")) == {"not_found"}


def test_an_applied_flag_can_be_undone(glossaries):
    seed(glossaries)
    remove(glossaries, flag())
    assert flags.apply_restore(glossaries, flags.parse_flag(flag())).changed
    doc = doc_of(glossaries)
    assert sorted(doc["names"]) == sorted(DOC["names"]) and sorted(doc["exact_only"]) == sorted(DOC["exact_only"])
    assert not flags.apply_restore(glossaries, flags.parse_flag(flag())).changed
    assert refused(remove, glossaries, flag()) == {"restored"}  # flags do not take it out again


def test_undoing_what_was_not_removed_is_refused(glossaries):
    seed(glossaries)
    assert refused(flags.apply_restore, glossaries, flags.parse_flag(flag())) == {"not_found"}


def test_a_removed_hard_fix_can_be_undone(glossaries):
    seed(glossaries)
    payload = flag("Kwora", "hard_fixes", value="Quorra")
    remove(glossaries, payload)
    flags.apply_restore(glossaries, flags.parse_flag(payload))
    assert doc_of(glossaries)["hard_fixes"] == {"Kwora": "Quorra"}


def test_a_glossary_share_does_not_add_a_removed_entry_again(glossaries):
    seed(glossaries)
    remove(glossaries, flag())
    remove(glossaries, flag("Kwora", "hard_fixes", value="Quorra"))
    share = glossary_payload(["quorra", "Ostrel"], hard_fixes={"Kwora": "Quorra"}, exact_only=["quorra"])
    change = sc.apply_glossary(glossaries, share)
    doc = doc_of(glossaries)
    assert doc["names"] == ["Vell", "Brannoc", "Ostrel"] and doc["hard_fixes"] == {} and doc["exact_only"] == ["Vell"]
    assert any(note.startswith("removed by flags") for note in change.notes)


def test_a_damaged_removal_record_stops(glossaries):
    seed(glossaries)
    (glossaries / sc.REMOVALS).write_text("nonsense\n")
    with pytest.raises(sc.RepoError):
        sc.apply_glossary(glossaries, glossary_payload(["Ostrel"]))


# --- the wiki signal ---------------------------------------------------------------------------


@pytest.fixture
def wiki(tmp_path, monkeypatch):
    """A shipped glossary naming a wiki, and the wiki's listing in two pages."""
    (tmp_path / SHOW_FILE).write_text(json.dumps({"wiki": "https://mapleharbor.fandom.com/api.php"}))
    replies = [
        {"query": {"allpages": [{"title": "Vell Ostrander"}]}, "continue": {"apcontinue": "B"}},
        {"query": {"allpages": [{"title": "Tin Lanterns (item)"}, {"title": "Sérah"}]}},
    ]

    def fetch(url):
        reply = replies[1 if "apcontinue=B" in url else 0]
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(glossary_verify, "_http_json", fetch)
    return tmp_path, replies


@pytest.mark.parametrize(
    "entry, field, expected",
    [
        ("Quorra", "names", True),
        ("Vell", "names", False),  # a given name of a page counts
        ("Serah", "names", False),
        ("Tin Lantern", "phrases", False),
        ("Vel", "names", True),
    ],
)
def test_the_wiki_disagrees_only_with_what_it_does_not_list(wiki, entry, field, expected):
    shipped, _replies = wiki
    assert flags.wiki_check(shipped)(flags.parse_flag(flag(entry, field))) is expected


@pytest.mark.parametrize(
    "broken",
    [OSError("down"), {"error": {"code": "x"}}, {"query": {"allpages": []}, "continue": {"apcontinue": "B"}}],
    ids=["unreachable", "error", "never-ends"],
)
def test_a_listing_that_fails_or_does_not_end_says_nothing(wiki, broken):
    shipped, replies = wiki
    replies[1] = broken
    assert flags.wiki_check(shipped)(flags.parse_flag(flag())) is False


def test_an_empty_listing_and_an_unshipped_show_say_nothing(wiki):
    shipped, replies = wiki
    replies[0] = {"query": {"allpages": []}}
    assert flags.wiki_check(shipped)(flags.parse_flag(flag())) is False
    assert flags.wiki_check(shipped / "none")(flags.parse_flag(flag())) is False


def test_the_wiki_says_nothing_about_a_hard_fix(wiki):
    shipped, _replies = wiki
    target = flags.parse_flag(flag("Kwora", "hard_fixes", value="Quorra"))
    assert flags.wiki_check(shipped)(target) is False


# --- the run loop ------------------------------------------------------------------------------


def publish_glossary(world, doc=DOC):
    work = world.tmp / "maintainer"
    git(world.tmp, "clone", "-q", str(world.gloss_origin), str(work))
    seed(work, doc)
    git(work, "add", "-A")
    git(work, "commit", "-qm", "glossary")
    git(work, "push", "-q", "origin", "master")


def shared(world):
    return json.loads(world.published(SHOW_FILE, world.gloss_origin))


def send(world, n, payload=None, ip="net-a"):
    world.intake.queue(n, body("flag", payload or flag()), ip=ip)


def test_one_report_changes_nothing_shared(world):
    publish_glossary(world)
    send(world, 1)
    before = world.refs(world.gloss_origin)
    assert world.run() == 0
    assert world.refs(world.gloss_origin) == before and world.forge.pulls == []
    assert world.intake.item(1)["result"] == {"state": "waiting_second_install"}
    assert world.intake.item(1)["body"] is not None


def test_the_same_network_twice_counts_once(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, flag("quorra"))
    assert world.run() == 0
    assert world.run() == 0
    assert world.forge.pulls == [] and shared(world) == DOC
    assert outcome(world, 2)[0] == "waiting_second_install"


def test_an_item_without_a_network_hash_is_no_second_report(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, ip=None)
    assert world.run() == 0
    assert world.forge.pulls == []


def test_a_second_report_applies_it_and_answers_every_reporter(world):
    publish_glossary(world)
    send(world, 1)
    assert world.run() == 0
    send(world, 2, ip="net-b")
    assert world.run() == 0
    assert shared(world)["names"] == ["Vell", "Brannoc"] and len(world.forge.pulls) == 1
    url = world.forge.pulls[0]["url"]
    for n in (1, 2):
        assert world.intake.item(n)["result"] == {"state": "published", "pr_url": url}
        assert world.intake.item(n)["body"] is None
    record = world.published(sc.REMOVALS, world.gloss_origin)
    assert item_id(1) in record and item_id(2) in record and "net-" not in record
    assert job.State(world.tmp / "state").flags == {}


def test_a_report_under_a_misspelt_file_name_does_not_cancel_a_waiting_one(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, flag(filename=SHOW_FILE.lower()), ip="net-b")
    assert world.run() == 0
    assert outcome(world, 1)[0] == "waiting_second_install" and outcome(world, 2) == ("refused", ["name_mismatch"])
    send(world, 3, ip="net-b")
    assert world.run() == 0
    assert outcome(world, 1)[0] == "published" and outcome(world, 3)[0] == "published"


@pytest.mark.parametrize("show_file", sorted(flags.SHARED_ONLY_WIKIS))
def test_a_show_only_the_shared_repository_has_is_asked_at_the_maintainers_address(tmp_path, monkeypatch, show_file):
    asked = []

    def fetch(url):
        asked.append(url)
        return {"query": {"allpages": [{"title": "Vell"}]}}

    monkeypatch.setattr(glossary_verify, "_http_json", fetch)
    assert flags.wiki_check(tmp_path)(flags.parse_flag(flag(filename=show_file))) is True
    assert asked[0].startswith(flags.SHARED_ONLY_WIKIS[show_file] + "?")


def test_reports_on_different_entries_do_not_add_up(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, flag("Vell"), ip="net-b")
    assert world.run() == 0
    assert world.forge.pulls == []


def test_a_report_the_maintainer_deleted_does_not_count(world):
    publish_glossary(world)
    send(world, 1)
    assert world.run() == 0
    world.intake.item(1)["body"] = None
    send(world, 2, ip="net-b")
    assert world.run() == 0
    assert world.forge.pulls == [] and outcome(world, 2)[0] == "waiting_second_install"


def test_a_wiki_that_disagrees_applies_one_report(world):
    publish_glossary(world)
    send(world, 1)
    assert world.run(wiki=lambda target: target.entry == "Quorra") == 0
    assert "Quorra" not in shared(world)["names"] and outcome(world, 1)[0] == "published"
    assert '"wiki"' in world.published(sc.REMOVALS, world.gloss_origin)


@pytest.mark.parametrize(
    "payload, code", [(flag("Brannoc"), "protected"), (flag("Nobody"), "not_found"), (flag(field="x"), "bad_flag")]
)
def test_a_flag_that_cannot_apply_is_refused_at_once(world, payload, code):
    publish_glossary(world)
    send(world, 1, payload)
    assert world.run(wiki=lambda target: True) == 0
    assert set(world.intake.item(1)["result"]) == {"state", "reasons"}  # no `kind`: the intake would turn it away
    assert outcome(world, 1) == ("refused", [code]) and world.forge.pulls == []


def test_waiting_reports_are_refused_once_the_entry_is_verified(world):
    publish_glossary(world)
    send(world, 1)
    assert world.run() == 0
    work = world.tmp / "maintainer"
    seed(work, DOC | {"verified": ["Quorra"]})
    git(work, "commit", "-qam", "verified")
    git(work, "push", "-q", "origin", "master")
    send(world, 2, ip="net-b")
    assert world.run() == 0
    assert outcome(world, 1) == ("refused", ["protected"]) and outcome(world, 2) == ("refused", ["protected"])


@pytest.mark.parametrize("step", ["before_create", "after_create", "after_merge"])
def test_a_run_that_dies_applies_the_flag_once(world, step):
    publish_glossary(world)
    send(world, 1)
    assert world.run() == 0
    send(world, 2, ip="net-b")
    world.forge.crash_on = step
    with pytest.raises(BaseException, match=step):
        world.run()
    assert world.run() == 0
    assert world.merges(world.gloss_origin) == 1
    assert outcome(world, 1)[0] == "published" and outcome(world, 2)[0] == "published"


def test_a_lost_result_reply_is_sent_again(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, ip="net-b")
    world.intake.fail[("POST", item_id(1))] = 503
    assert world.run() == 1
    world.intake.fail.clear()
    assert world.run() == 0
    assert outcome(world, 1)[0] == "published" and outcome(world, 2)[0] == "published"
    assert world.merges(world.gloss_origin) == 1


def test_a_dry_run_records_no_report(world):
    publish_glossary(world)
    send(world, 1)
    assert world.run(publish=False) == 0
    assert not (world.tmp / "state").exists() and world.intake.item(1)["state"] == "queued"


def test_a_state_file_from_before_flags_still_loads(tmp_path):
    (tmp_path / "state.json").write_text(json.dumps({"outbox": {}, "branches": {}, "alerted": [], "new_shows": []}))
    assert job.State(tmp_path).flags == {}


def test_a_stored_flag_does_not_block_a_takedown(world):
    send(world, 1)
    assert job._stored_for(world.config(), "a/b/c", {}) == ([], True)


def test_restore_undoes_a_removal_once(world):
    publish_glossary(world)
    send(world, 1)
    send(world, 2, ip="net-b")
    assert world.run() == 0
    target = flags.parse_flag(flag())
    refs = world.refs(world.gloss_origin)
    assert job.restore(world.config(publish=False), target) == 0
    assert world.refs(world.gloss_origin) == refs
    assert job.restore(world.config(), target) == 0
    assert "Quorra" in shared(world)["names"]
    assert job.restore(world.config(), target) == 0
    assert world.merges(world.gloss_origin) == 2


def test_restore_of_what_was_not_removed_fails(world):
    publish_glossary(world)
    assert job.restore(world.config(), flags.parse_flag(flag())) == 1


def test_the_restore_command_needs_its_target():
    base = ["restore", "--intake-url", "https://x.invalid", "--subs-repo", "a", "--glossary-repo", "b", "--state-dir", "c"]
    with pytest.raises(SystemExit):
        job._arguments(base)
    args = job._arguments([*base, "--show-file", SHOW_FILE, "--field", "names", "--entry", "Quorra"])
    assert args.entry == "Quorra"


def test_the_fake_intake_refuses_a_kind_the_worker_does_not_know(world):
    world.intake.queue(1, b"{}")
    with pytest.raises(remote.RemoteError):
        world.config().intake.result(item_id(1), {"state": "waiting_second_install", "kind": "flag"})
