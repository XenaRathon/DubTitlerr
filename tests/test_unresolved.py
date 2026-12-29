"""Per-stage unresolved queue -- the missing human rung of the deterministic -> LLM -> human
ladder for the subtitle path (glossary_acquire already has one; repair/punctuation did not)."""

import json
import os
import stat

import decisions
import unresolved


def test_records_per_stage_and_survives_reread(tmp_path):
    stem = str(tmp_path / "ep")
    assert (
        unresolved.record(
            stem, "repair", "no_reference", original_text="Gum -gum!", source_start=1.0, source_end=1.4, avg_logprob=-0.79
        )
        is True
    )
    assert unresolved.record(stem, "punctuation", "llm_empty", original_text="who are you") is True
    got = unresolved.items(stem)
    assert [e["stage"] for e in got] == ["repair", "punctuation"]
    assert got[0]["reason"] == "no_reference"
    assert got[0]["original_text"] == "Gum -gum!"
    assert got[0]["source_start"] == 1.0


def test_rejected_guard_keeps_the_model_proposal(tmp_path):
    """repair.py currently increments `rejected` and DISCARDS what the model proposed. The
    proposal is the whole evidence a human needs to judge whether the guard was right."""
    stem = str(tmp_path / "ep")
    unresolved.record(
        stem, "repair", "rejected_guard", original_text="catch Hirohoshi", proposed_text="catch Crocodile", avg_logprob=-1.2
    )
    e = unresolved.items(stem)[0]
    assert e["original_text"] == "catch Hirohoshi"
    assert e["proposed_text"] == "catch Crocodile"


def test_never_raises_and_never_blocks_an_episode(tmp_path):
    """Same contract as qc.write: this is observability. It must not fail an episode that
    otherwise generated correctly."""
    assert unresolved.record("/nonexistent/dir/ep", "repair", "no_reference") is False
    assert unresolved.items("/nonexistent/dir/ep") == []


def test_sidecar_is_group_writable(tmp_path):
    """A non-root writer must be able to append later -- see common.SIDECAR_MODE."""
    import common

    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference")
    mode = stat.S_IMODE(os.stat(stem + unresolved.SUFFIX).st_mode)
    assert mode == common.SIDECAR_MODE


def test_append_is_o1_and_readable_at_every_step(tmp_path):
    """JSONL: one entry per line, appended. The array version re-read and re-wrote the whole
    file per card -- O(n^2) I/O on a path that fires ~86x per episode, one CIFS round-trip
    each. The file must still parse after every append."""
    stem = str(tmp_path / "ep")
    for i in range(5):
        unresolved.record(stem, "repair", "no_reference", original_text=f"line {i}")
        assert len(unresolved.items(stem)) == i + 1


def test_torn_final_line_costs_only_that_entry(tmp_path):
    """The one failure an append can produce. Everything before it must survive."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="intact")
    with open(stem + unresolved.SUFFIX, "a") as f:
        f.write('{"stage": "repair", "reas')  # torn mid-write
    got = unresolved.items(stem)
    assert len(got) == 1 and got[0]["original_text"] == "intact"


def test_torn_multibyte_final_line_is_skipped_with_the_intact_rows(tmp_path):
    """#354: a tail cut inside a multi-byte character must not raise from items()."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="Alpha intact")
    with open(stem + unresolved.SUFFIX, "ab") as f:
        f.write(b'{"stage": "repair", "original_text": "Caf\xe2\x80')  # cut inside a 3-byte character

    got = unresolved.items(stem)

    assert [e["original_text"] for e in got] == ["Alpha intact"]


def test_record_after_a_torn_multibyte_line_keeps_both_intact_rows(tmp_path):
    """#354: later appends start on a fresh line, and every intact row stays readable."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="Alpha intact")
    with open(stem + unresolved.SUFFIX, "ab") as f:
        f.write(b'{"stage": "repair", "original_text": "Caf\xe2\x80')

    assert unresolved.record(stem, "repair", "no_reference", original_text="Beta after") is True
    got = unresolved.items(stem)

    assert [e["original_text"] for e in got] == ["Alpha intact", "Beta after"]


def test_resolve_marks_without_deleting_evidence(tmp_path):
    """A reviewed entry keeps its evidence -- the queue is the audit trail, not a worklist
    that shrinks. Mirrors glossary_acquire.record_decision."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="Gum -gum!")
    assert unresolved.resolve(stem, 0, accept=True, note="fansub missing, text is fine") is True
    e = unresolved.items(stem)[0]
    assert e["resolved"] is True
    assert e["note"] == "fansub missing, text is fine"
    assert e["original_text"] == "Gum -gum!"
    assert unresolved.pending(stem) == []


def test_pending_is_what_review_shows(tmp_path):
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="a")
    unresolved.record(stem, "punctuation", "llm_empty", original_text="b")
    unresolved.resolve(stem, 0, accept=True)
    assert [e["original_text"] for e in unresolved.pending(stem)] == ["b"]


def test_repair_llm_empty_is_a_declared_reason(tmp_path):
    """A repair call that times out returns "" -- it fails accept_repair, but the
    `if new and ...` guard is falsy so nothing was incremented and nothing recorded. That
    is the silent-fallback class this module exists to remove, and it survived inside the
    fix for it until an end-to-end run against a dead endpoint exposed it."""
    assert "llm_empty" in unresolved.REASONS["repair"]
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "llm_empty", original_text="garbled line", reference="the fansub line", avg_logprob=-1.4)
    e = unresolved.items(stem)[0]
    assert e["reason"] == "llm_empty" and e["reference"] == "the fansub line"


def test_repair_applied_is_a_known_stage_with_its_own_evidence(tmp_path):
    """Breaks if the accepted-repair stage is missing from REASONS, or is rendered without
    the two texts a reviewer compares.

    REASONS exists so "the --review CLI and the call sites cannot drift apart, and so a
    typo'd reason is visible rather than silently creating a new bucket"
    (unresolved.py:45). A stage recorded but not declared is exactly that silent bucket."""
    assert "accepted" in unresolved.REASONS["repair_applied"]
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair_applied", "accepted", original_text="my fellow Samadai", proposed_text="my fellow Samurai.")
    rendered = unresolved._render(0, unresolved.items(stem)[0])
    assert "my fellow Samadai" in rendered and "my fellow Samurai." in rendered


def test_the_primary_filter_returns_only_the_judgement_worthy_reasons(tmp_path):
    """Breaks if the primary filter stops excluding the non-actionable reasons.

    Asserted on ABSENCE. pending() applies no stage filter of its own
    (unresolved.py:89), so a filter that returned everything would satisfy any
    presence-only assertion while burying the owner: ~25 judgement-worthy entries per
    episode against ~86 recorded. no_reference is mostly "this release has no fansub" --
    true, and not actionable line by line."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair_applied", "accepted", original_text="a", proposed_text="b")
    unresolved.record(stem, "repair", "rejected_guard", original_text="c", proposed_text="d")
    unresolved.record(stem, "repair", "rejected_name_invented", original_text="e", proposed_text="f")
    unresolved.record(stem, "repair", "no_reference", original_text="g")
    unresolved.record(stem, "repair", "llm_empty", original_text="h")
    unresolved.record(stem, "punctuation", "llm_empty", original_text="i")
    # REASONS["punctuation"] also carries "rejected_guard", so a filter keyed on the reason
    # alone would sweep this in. The stage is half the identity.
    unresolved.record(stem, "punctuation", "rejected_guard", original_text="j", proposed_text="k")

    primary = unresolved.pending(stem, primary_only=True)
    assert {(e["stage"], e["reason"]) for e in primary} == {
        ("repair_applied", "accepted"),
        ("repair", "rejected_guard"),
        ("repair", "rejected_name_invented"),
    }
    assert not any(e["reason"] in ("no_reference", "llm_empty") for e in primary)
    # Excluded by SCOPE, not because it cannot be judged: punctuation records both texts
    # too. If the owner widens PRIMARY, this line is the one to change -- deliberately, not
    # by discovering it broke.
    assert not any(e["stage"] == "punctuation" for e in primary)
    assert len(unresolved.pending(stem)) == 7, "the unfiltered walk must still return everything"


# --- [F-1] a CLI verdict must reach the decision store -----------------------
# `resolve()` sets a flag and writes nothing durable. repair.py suppresses re-application
# only on a stored VERDICT, so a "needs fixing" answered here was dropped in silence while
# the audit trail recorded that a human had judged the line.


def _queued(tmp_path, name, stage, reason, orig, proposed):
    import unresolved as u

    stem = str(tmp_path / name)
    u.record(stem, stage, reason, original_text=orig, proposed_text=proposed)
    return stem


def _answers(monkeypatch, *replies):
    """Drive the interactive walk: one reply per input() call, then EOF."""
    it = iter(replies)

    def fake_input(_prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None  # the walk ends the way a real Ctrl-D ends it

    monkeypatch.setattr("builtins.input", fake_input)


def test_needs_fixing_on_an_applied_repair_records_a_reject(tmp_path, monkeypatch):
    """The card currently shows the REPAIR, so "needs fixing" means the repair is wrong.

    Without this the answer set a flag, repair.py re-applied the same repair on the next
    run, and the re-queue suppression kept it out of the queue -- so the reviewer's
    judgement was invisible to the pipeline AND to the reviewer."""
    import decisions
    import unresolved as u

    stem = _queued(tmp_path, "ep_f", "repair_applied", "accepted", "I saw spondum", "I saw Spandam")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(u, "show_for", lambda p: "Show")
    _answers(monkeypatch, "f", "a regression")

    u.main([stem, "--review"])

    hit = decisions.lookup(decisions.load("Show", str(tmp_path)), "I saw spondum", "I saw Spandam")
    assert hit is not None, "the verdict must be durable, not just a flag on the queue entry"
    assert hit["verdict"] == "reject"
    assert u.items(stem)[0]["resolved"] is True, "and the entry still leaves the queue"


def test_keep_as_is_and_needs_fixing_are_distinguishable_in_the_store(tmp_path, monkeypatch):
    """Both answers currently produce an identical queue state apart from one boolean, and
    neither reaches the store at all. If only one of them recorded a verdict the CLI would
    still be lossy, so this asserts the PAIR."""
    import decisions
    import unresolved as u

    stem = str(tmp_path / "ep_both")
    u.record(stem, "repair_applied", "accepted", original_text="line one", proposed_text="fix one")
    u.record(stem, "repair_applied", "accepted", original_text="line two", proposed_text="fix two")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(u, "show_for", lambda p: "Show")
    _answers(monkeypatch, "k", "", "f", "")

    u.main([stem, "--review"])

    store = decisions.load("Show", str(tmp_path))
    one, two = decisions.lookup(store, "line one", "fix one"), decisions.lookup(store, "line two", "fix two")
    assert one is not None and two is not None, "both answers must reach the store, or the CLI is still lossy"
    assert one["verdict"] == "accept"
    assert two["verdict"] == "reject"


def test_needs_fixing_on_a_refused_repair_records_a_force(tmp_path, monkeypatch):
    """The mapping is per STAGE, because "keep as-is" is about the CARD, not the proposal.

    On a `rejected_guard` entry the card shows the ASR text -- the repair was refused -- so
    "keep as-is" endorses that refusal (a `reject` of the proposal) and "needs fixing" says
    the ASR is wrong and the refused proposal should stand, which is exactly `force`.
    Recording `reject` for both stages would silently invert the reviewer's meaning here."""
    import decisions
    import unresolved as u

    stem = _queued(tmp_path, "ep_guard", "repair", "rejected_guard", "asr text", "model text")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(u, "show_for", lambda p: "Show")
    _answers(monkeypatch, "f", "")

    u.main([stem, "--review"])

    hit = decisions.lookup(decisions.load("Show", str(tmp_path)), "asr text", "model text")
    assert hit is not None and hit["verdict"] == "force"


def test_a_store_write_failure_is_reported_not_swallowed(tmp_path, monkeypatch, capsys):
    """A review that silently discards the human's decision is worse than one that errors,
    because the human believes the line is settled. The queue entry must NOT be marked
    resolved either -- that would hide the unsaved verdict from the next walk."""
    import decisions
    import unresolved as u

    stem = _queued(tmp_path, "ep_fail", "repair_applied", "accepted", "orig", "prop")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(u, "show_for", lambda p: "Show")
    monkeypatch.setattr(decisions, "save", lambda *a, **k: False)
    _answers(monkeypatch, "f", "")

    u.main([stem, "--review"])

    assert "not saved" in capsys.readouterr().out.lower()
    assert u.items(stem)[0].get("resolved") is False, "an unsaved verdict must stay in the queue"


def test_review_cli_refuses_to_overwrite_a_damaged_store(tmp_path, monkeypatch, capsys):
    """#355: a store that exists but cannot be parsed is not treated as empty by --review."""
    import decisions
    import unresolved as u

    stem = _queued(tmp_path, "ep_corrupt", "repair_applied", "accepted", "Alpha orig", "Alpha fixed")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(u, "show_for", lambda p: "Show")
    store_path = tmp_path / "Show.json"
    raw = b'{"show": "Show", "decisions": [{"orig": "alpha"'
    store_path.write_bytes(raw)
    _answers(monkeypatch, "f", "")

    u.main([stem, "--review"])

    assert store_path.read_bytes() == raw, "the damaged store must be left byte-for-byte unchanged"
    assert "not saved" in capsys.readouterr().out.lower()
    assert u.items(stem)[0].get("resolved") is False, "an unsaved verdict must stay in the queue"


# --- live vs orphaned entries ------------------------------------------------
# mux.held_for_review already had to answer this; the review page needs the same answer, and
# two implementations of "is this entry still about a line the episode contains" would drift.


def test_live_only_drops_entries_whose_original_is_gone(tmp_path):
    """An entry orphaned by a re-transcription describes text the episode no longer has.
    Nothing will re-queue it, so nothing will ever resolve it -- it is not a question anyone
    can answer, and showing it is how a review queue of 6,000 dead items happens."""
    import json as _j

    import unresolved as u

    stem = str(tmp_path / "ep")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        _j.dump([{"start": 0.0, "end": 2.0, "text": "a line the episode still has"}], f)
    entries = [
        {"stage": "repair_applied", "reason": "accepted", "original_text": "a line the episode still has"},
        {"stage": "repair_applied", "reason": "accepted", "original_text": "text from an OLD transcript"},
    ]

    live = u.live_only(stem, entries)

    assert [e["original_text"] for e in live] == ["a line the episode still has"]


def test_live_only_normalises_like_the_decision_store(tmp_path):
    """Matched through decisions.key, so whitespace or case cannot orphan a live entry."""
    import json as _j

    import unresolved as u

    stem = str(tmp_path / "ep_ws")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        _j.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)

    assert len(u.live_only(stem, [{"stage": "repair_applied", "original_text": "  I saw   SPONDUM "}])) == 1


def test_live_only_keeps_everything_when_conf_is_unreadable(tmp_path):
    """Without conf.json an orphan cannot be told from a live entry. The mux gate fails
    CLOSED there (holds everything) because the cost of guessing wrong is shipping an
    unreviewed repair; the review page fails OPEN for the same reason inverted -- hiding a
    live question is worse than showing a dead one."""
    import unresolved as u

    stem = str(tmp_path / "ep_noconf")
    entries = [{"stage": "repair_applied", "original_text": "anything"}]

    assert u.live_only(stem, entries) == entries


def test_card_starts_maps_a_line_to_every_time_it_appears(tmp_path):
    """The review page needs a timestamp so a reviewer can scrub to the line and hear it.

    repair.py records no timing on an accepted repair, so this is DERIVED from conf.json
    rather than stored -- which is also why the 682 entries already queued get timestamps
    with no backfill. Matched on decisions.key, the same identity live_only uses, so a line
    that differs only in case or whitespace is still the same line."""
    stem = str(tmp_path / "ep")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump(
            [
                {"start": 12.5, "end": 14.0, "text": "Roger's treasure belongs to me"},
                {"start": 90.0, "end": 92.0, "text": "we run this joint"},
                {"start": 300.25, "end": 302.0, "text": "ROGER'S   TREASURE belongs to me"},
            ],
            f,
        )
    starts = unresolved.card_starts(stem)

    assert starts[decisions.key("roger's treasure belongs to me")] == [12.5, 300.25], (
        "both occurrences, in order -- the same line repaired once is one queue entry, and "
        "the reviewer must be able to check either card"
    )
    assert starts[decisions.key("we run this joint")] == [90.0]
    assert decisions.key("never said") not in starts


def test_card_starts_is_empty_rather_than_raising_without_conf(tmp_path):
    """Same contract as the rest of this module: observability never fails an episode."""
    assert unresolved.card_starts(str(tmp_path / "gone")) == {}


def test_resolve_many_marks_every_entry_in_a_single_rewrite(tmp_path, monkeypatch):
    """One rewrite, not one per verdict.

    resolve() re-reads and re-writes the WHOLE jsonl per call, and the same is true of the
    decisions store behind it. A reviewer settling 30 lines on one episode was 30 of each,
    every one a CIFS round trip -- and, because the server is threaded, 30 read-modify-write
    windows in which two open tabs lose each other's entries."""
    stem = str(tmp_path / "ep")
    for t in ("a", "b", "c"):
        unresolved.record(stem, "repair_applied", "accepted", original_text=t, proposed_text=t.upper())
    calls = []
    real = unresolved._rewrite
    monkeypatch.setattr(unresolved, "_rewrite", lambda s, d: (calls.append(1), real(s, d))[1])

    assert unresolved.resolve_many(stem, [(0, True, ""), (2, False, "regression")]) is True
    assert len(calls) == 1, "the whole point of the batch"

    got = unresolved.items(stem)
    assert [e.get("resolved") for e in got] == [True, False, True], "and only the two named"
    assert got[0]["accepted"] is True
    assert got[2]["accepted"] is False and got[2]["note"] == "regression"
    assert "accepted" not in got[1], "an untouched entry is not rewritten into a decided one"


def test_resolve_many_writes_nothing_when_any_index_is_out_of_range(tmp_path):
    """All or nothing on a bad index. Partially applying a batch whose caller miscounted
    would leave the reviewer with some verdicts landed and no way to tell which."""
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair_applied", "accepted", original_text="a", proposed_text="A")

    assert unresolved.resolve_many(stem, [(0, True, ""), (9, True, "")]) is False
    assert unresolved.items(stem)[0].get("resolved") is False, "the good index did not land either"


def test_an_append_during_resolve_many_is_not_lost(tmp_path, monkeypatch):
    """#356: an append between a rewrite's read and replace must survive the replace."""
    import threading
    import time

    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair_applied", "accepted", original_text="Alpha old", proposed_text="Alpha OLD")
    started, release = threading.Event(), threading.Event()
    real_rewrite = unresolved._rewrite

    def paused_rewrite(stem_arg, doc):
        started.set()
        release.wait(5)
        return real_rewrite(stem_arg, doc)

    monkeypatch.setattr(unresolved, "_rewrite", paused_rewrite)
    result = {}
    resolver = threading.Thread(target=lambda: result.setdefault("resolved", unresolved.resolve_many(stem, [(0, True, "")])))
    resolver.start()
    assert started.wait(5), "resolve_many did not reach its rewrite"

    appended = {}

    def append():
        appended["ok"] = unresolved.record(stem, "repair_applied", "accepted", original_text="Beta new", proposed_text="Beta NEW")

    adder = threading.Thread(target=append)
    adder.start()
    time.sleep(0.1)
    release.set()
    resolver.join(5)
    adder.join(5)

    assert result.get("resolved") is True and appended.get("ok") is True
    got = unresolved.items(stem)
    assert [e.get("original_text") for e in got] == ["Alpha old", "Beta new"], got


def test_concurrent_appends_and_resolve_many_lose_no_rows(tmp_path):
    """#356: all queue writers hold one cross-process lock, so no row is dropped."""
    import threading

    stem = str(tmp_path / "ep")
    for i in range(20):
        unresolved.record(stem, "repair_applied", "accepted", original_text=f"Base {i}", proposed_text=f"BASE {i}")
    failures = []

    def append_many():
        for i in range(100):
            if not unresolved.record(stem, "repair_applied", "accepted", original_text=f"Added {i}", proposed_text=f"ADDED {i}"):
                failures.append(i)

    def batch_resolve():
        for _ in range(40):
            unresolved.resolve_many(stem, [(0, True, "")])

    threads = [threading.Thread(target=append_many), threading.Thread(target=batch_resolve)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)

    got = unresolved.items(stem)
    assert not failures
    assert len(got) == 120, f"expected all 120 rows, got {len(got)}"
    assert len({e.get("original_text") for e in got}) == 120


def test_undecided_drops_the_entries_a_stored_verdict_already_settles(tmp_path):
    """A line with a stored verdict is settled, whatever its queue flag says.

    mux.held_for_review has applied this rule since [S-6] -- the verdict is what stops
    repair.py re-queueing a line, the flag is only what the --review CLI sets. The review
    page never got it, so a reviewer who judged the opening song on E01 met it again on
    E02..E24. Measured on the live library: 665 pending admitted entries, 487 distinct text
    pairs -- 178 of them (27%) a question already answered.

    Lives here, beside live_only, for live_only's reason: two answers to "is this entry
    still open" would drift, and the drift would be invisible until a reviewer was shown a
    queue the gate disagreed with."""
    entries = [
        {
            "stage": "repair_applied",
            "original_text": "roger's treasure belongs to me",
            "proposed_text": "Roger's treasure belongs to me.",
        },
        {
            "stage": "repair_applied",
            "original_text": "We're looking for a factory.",
            "proposed_text": "We're looking for a needle.",
        },
    ]
    store = decisions.record({}, "Roger's treasure belongs to me", "roger's treasure belongs to me.", "accept")

    left = unresolved.undecided(entries, store)

    assert [e["original_text"] for e in left] == ["We're looking for a factory."], (
        "matched through decisions.key, so the case difference between the queued text and "
        "the decided text is not a second question"
    )
    assert unresolved.undecided(entries, {}) == entries, "no store, nothing settled -- fails OPEN like live_only"

    # BOTH sides are the key, exactly as decisions.lookup requires. A verdict on one proposal
    # must not settle a different proposal for the same line -- including the one that fixes
    # it. This is the property the index below has to preserve.
    other = decisions.record({}, "We're looking for a factory.", "We're looking for a windmill.", "reject")
    assert len(unresolved.undecided(entries, other)) == 2, "a different proposal is a different question"


def test_card_context_gives_the_neighbouring_cards_for_every_occurrence(tmp_path):
    """A queue entry shows one card's text, and a card is not a sentence -- reflow splits on
    duration and line length, so a line routinely starts or ends mid-clause. Judging whether
    a repair is right needs the cards either side of it.

    Per OCCURRENCE, not per line, for card_starts' reason: the same sentence can be on
    several cards and duplicate-pair suppression makes those one queue entry, so the reviewer
    is owed the context of each place it appears, not an arbitrary first.

    The break this catches: return a flat list per line instead of one entry per occurrence
    and a repeated line shows the wrong neighbours for every card after the first."""
    stem = str(tmp_path / "ep")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump(
            [
                {"start": 1.0, "end": 2.0, "text": "We're looking"},
                {"start": 2.0, "end": 3.0, "text": "for a factory"},
                {"start": 3.0, "end": 4.0, "text": "somewhere near here"},
                {"start": 90.0, "end": 91.0, "text": "unrelated line"},
                {"start": 300.0, "end": 301.0, "text": "FOR A   FACTORY"},
                {"start": 301.0, "end": 302.0, "text": "he said again"},
            ],
            f,
        )
    ctx = unresolved.card_context(stem, width=1)
    occ = ctx[decisions.key("for a factory")]
    assert len(occ) == 2, "both occurrences, in card order"
    assert occ[0] == {"start": 2.0, "before": ["We're looking"], "after": ["somewhere near here"]}
    assert occ[1] == {"start": 300.0, "before": ["unrelated line"], "after": ["he said again"]}


def test_card_context_at_the_episode_edges_returns_what_exists(tmp_path):
    """The first and last cards have no neighbour on one side. Empty, never a padded blank
    or an IndexError -- the page renders whatever is there.

    The break this catches: index arithmetic that wraps, so the first card shows the LAST
    card of the episode as its predecessor."""
    stem = str(tmp_path / "edge")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump(
            [
                {"start": 1.0, "end": 2.0, "text": "first line"},
                {"start": 2.0, "end": 3.0, "text": "middle line"},
                {"start": 3.0, "end": 4.0, "text": "last line"},
            ],
            f,
        )
    ctx = unresolved.card_context(stem, width=1)
    assert ctx[decisions.key("first line")][0]["before"] == []
    assert ctx[decisions.key("last line")][0]["after"] == []


def test_card_context_width_two_reaches_two_cards_either_side(tmp_path):
    """One card of context is often not a sentence either. Width is a parameter so the page
    can widen it without a second implementation.

    The break this catches: hard-code width 1 and this returns one neighbour."""
    stem = str(tmp_path / "wide")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": float(i), "end": i + 1.0, "text": f"line {i}"} for i in range(5)], f)
    occ = unresolved.card_context(stem, width=2)[decisions.key("line 2")][0]
    assert occ["before"] == ["line 0", "line 1"]
    assert occ["after"] == ["line 3", "line 4"]


def test_card_context_is_empty_rather_than_raising_without_conf(tmp_path):
    """Same contract as card_starts: observability never fails an episode."""
    assert unresolved.card_context(str(tmp_path / "gone")) == {}


# ---- phase 28 F4: an append after a torn tail starts on its own line ---------------------------------------------------------


def test_the_first_append_after_a_torn_tail_is_readable_and_the_damage_is_kept(tmp_path):
    """Sol's probe: the unterminated bytes of a crashed write followed by a normal record. The new object used to be joined to the
    broken tail on one physical line, so `items` rejected the combination and the successful write vanished."""
    stem = str(tmp_path / "ep")
    torn = '{"stage":"repair_applied","reas'
    with open(unresolved.path_for(stem), "w") as f:
        f.write(torn)
    assert unresolved.record(stem, "repair_applied", "accepted", original_text="the old line", proposed_text="the wrong line")
    got = unresolved.items(stem)
    assert [e["proposed_text"] for e in got] == ["the wrong line"]
    raw = open(unresolved.path_for(stem)).read()
    assert raw.startswith(torn + "\n"), "the damaged bytes stay, on their own line, for audit"


def test_appends_to_a_clean_file_add_no_blank_lines(tmp_path):
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "no_reference", original_text="a")
    unresolved.record(stem, "repair", "no_reference", original_text="b")
    raw = open(unresolved.path_for(stem)).read()
    assert raw.count("\n") == 2 and "\n\n" not in raw


def test_a_torn_tail_does_not_hold_back_an_opted_in_episode_from_being_held(tmp_path, monkeypatch):
    import mux

    stem = str(tmp_path / "ep")
    with open(unresolved.path_for(stem), "w") as f:
        f.write('{"stage":"repair_applied","reas')
    with open(stem + ".dubtitles.conf.json", "w") as f:
        f.write('[{"text": "the old line"}]')
    unresolved.record(stem, "repair_applied", "accepted", original_text="the old line", proposed_text="the wrong line")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["S"])
    monkeypatch.setattr(mux, "show_for", lambda _: "S")
    assert mux.held_for_review(stem) is True


def test_record_stamps_each_new_entry_with_a_utc_ts(tmp_path):
    import re

    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "rejected_guard", original_text="a")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", unresolved.items(stem)[0]["ts"])


def test_resolve_and_resolve_many_keep_the_ts_of_every_entry_they_rewrite(tmp_path):
    stem = str(tmp_path / "ep")
    for t in ("a", "b", "c"):
        unresolved.record(stem, "repair", "rejected_guard", original_text=t)
    before = [e["ts"] for e in unresolved.items(stem)]
    assert unresolved.resolve(stem, 0, True)
    assert unresolved.resolve_many(stem, [(1, False, "no")])
    after = unresolved.items(stem)
    assert [e["ts"] for e in after] == before
    assert after[0]["resolved"] and after[1]["resolved"] and not after[2]["resolved"]


def test_resolve_many_with_no_updates_leaves_a_torn_only_queue_byte_for_byte(tmp_path):
    stem = str(tmp_path / "ep")
    raw = b'{"stage":"repair","original_text":"caf\xc3'
    with open(unresolved.path_for(stem), "wb") as f:
        f.write(raw)

    assert unresolved.resolve_many(stem, []) is True
    with open(unresolved.path_for(stem), "rb") as f:
        assert f.read() == raw


def test_a_queue_lock_that_cannot_be_taken_is_reported_once_and_does_not_fail_the_write(tmp_path, capsys):
    stem = str(tmp_path / "ep")
    os.mkdir(unresolved.path_for(stem) + ".lock")

    assert unresolved.record(stem, "repair", "rejected_guard", original_text="a") is True
    assert unresolved.record(stem, "repair", "rejected_guard", original_text="b") is True

    err = capsys.readouterr().err
    assert err.count("without the queue lock") == 1 and ".lock" in err, err
    assert [e["original_text"] for e in unresolved.items(stem)] == ["a", "b"]
