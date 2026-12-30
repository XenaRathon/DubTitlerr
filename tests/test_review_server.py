"""[S-7] the review server: handlers only, no socket is ever opened.

Security posture, and why it is not the LAN default: container_run.sh runs as root so
generate.py can chown into the media tree; this server adds WRITE routes to that same
process tree -- routes that rewrite subtitles and force re-muxes. A downstream user on host
networking would otherwise expose an unauthenticated root-owned endpoint. So an unset
REVIEW_TOKEN generates one; only an explicitly empty REVIEW_TOKEN disables auth."""

import json
import os
import re
import stat
import time
from typing import Any

import pytest

import common
import decisions
import review_server
import unresolved

# Card texts and queue entries are kept in CORRESPONDENCE on purpose. repair.py only ever
# queues a line it processed, so every entry's original_text is a real card of this episode.
# An earlier version of this fixture queued "a"/"c"/"d" against a single card -- a state the
# pipeline cannot produce, and the same class of trap that cost two earlier sprints. It also
# matters directly now: [S-6]'s orphan filter releases an episode whose queue entries match
# no current conf.json row, so a careless fixture would quietly describe an orphaned queue.
_CARDS = ["I saw spondum", "the ship sailed", "he went thataway", "we run this joint"]


def _episode(tmp_path, name="ep"):
    """An episode with a queue holding one of each reason that matters here."""
    stem = str(tmp_path / name)
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": i * 2.0, "end": i * 2.0 + 2.0, "text": t} for i, t in enumerate(_CARDS)], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text=_CARDS[0], proposed_text="I saw Spandam")
    unresolved.record(
        stem, "repair", "rejected_guard", original_text=_CARDS[1], proposed_text="the ship has sailed", reference="ref"
    )
    unresolved.record(stem, "repair", "no_reference", original_text=_CARDS[2])
    unresolved.record(stem, "repair", "llm_empty", original_text=_CARDS[3])
    return stem


def test_an_unset_token_is_generated_persisted_0600_and_required(tmp_path, monkeypatch):
    """The unsafe default is the thing being tested away.

    An earlier draft of the spec had unset mean "no auth, which is the LAN default". That
    reasoning was about the MAINTAINER's convenience and did not transfer to a downstream
    install running as root on host networking. Reversed after adversarial review."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "_GENERATED", None)  # one minted earlier in this process would be returned, unwritten
    tok = review_server.resolve_token(str(tmp_path))

    assert tok and len(tok) >= 32, "a generated token must not be guessable"
    path = os.path.join(str(tmp_path), "review_token")
    assert os.path.exists(path), "it must survive a restart, or every restart locks the operator out"
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600, "0600: the media tree is group-writable, this must not be"
    assert open(path).read().strip() == tok
    assert review_server.resolve_token(str(tmp_path)) == tok, "a second start reuses it rather than rotating"


def test_an_explicitly_empty_token_still_generates_one(tmp_path, monkeypatch):
    """An earlier version of this server treated REVIEW_TOKEN= as an opt-out of auth. Too
    many installs left it blank by accident -- a stray .env line, or Compose's
    ${REVIEW_TOKEN:-} rendering an unset variable as an empty string -- and got an
    unauthenticated root-owned endpoint without meaning to. An empty value is now treated
    exactly like an unset one: a token is still generated, and auth stays on."""
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setenv("REVIEW_TOKEN", "")
    tok = review_server.resolve_token(str(tmp_path))

    assert tok and len(tok) >= 32, "an empty REVIEW_TOKEN must still generate a real token"
    assert review_server.auth_required(str(tmp_path)) is True, "an empty REVIEW_TOKEN must not disable auth"


def test_review_auth_off_is_the_only_way_to_disable_auth(tmp_path, monkeypatch):
    """REVIEW_TOKEN's value -- unset, empty, or set -- must never disable auth by itself.
    Only REVIEW_AUTH=off does, and it does so regardless of REVIEW_TOKEN."""
    monkeypatch.delenv("REVIEW_AUTH", raising=False)

    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    assert review_server.auth_required(str(tmp_path)) is True, "unset REVIEW_TOKEN must not disable auth"

    monkeypatch.setenv("REVIEW_TOKEN", "")
    assert review_server.auth_required(str(tmp_path)) is True, "empty REVIEW_TOKEN must not disable auth"

    monkeypatch.setenv("REVIEW_TOKEN", "hunter2")
    assert review_server.auth_required(str(tmp_path)) is True, "a real REVIEW_TOKEN must not disable auth"

    monkeypatch.setenv("REVIEW_AUTH", "off")
    assert review_server.auth_required(str(tmp_path)) is False, "REVIEW_AUTH=off is the only disable"


def test_review_auth_off_on_the_wide_bind_gets_a_startup_warning(tmp_path, monkeypatch, capsys):
    """REVIEW_AUTH=off and the default 0.0.0.0 bind are each individually fine and
    documented; together they mean every write route is open to the network. That
    combination lived only in the module docstring -- an operator who finds the opt-out in
    a forum thread should see the risk in their own logs."""
    monkeypatch.setenv("REVIEW_AUTH", "off")
    review_server.announce_token(str(tmp_path), bind="0.0.0.0")
    out = capsys.readouterr().out
    assert "WARNING" in out and "0.0.0.0" in out


def test_no_warning_when_the_bind_is_host_only_or_auth_is_on(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("REVIEW_AUTH", "off")
    review_server.announce_token(str(tmp_path), bind="127.0.0.1")
    assert "WARNING" not in capsys.readouterr().out

    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setenv("REVIEW_TOKEN", "")
    review_server.announce_token(str(tmp_path), bind="0.0.0.0")
    assert "WARNING" not in capsys.readouterr().out, "an empty REVIEW_TOKEN alone must not warn -- only REVIEW_AUTH=off does"

    monkeypatch.setenv("REVIEW_TOKEN", "hunter2")
    review_server.announce_token(str(tmp_path), bind="0.0.0.0")
    assert "WARNING" not in capsys.readouterr().out


def test_a_write_route_without_the_token_is_refused_and_a_read_route_is_not(tmp_path, monkeypatch):
    """All routes are gated when auth is enabled: the token is the boundary. WRITES are what
    rewrite subtitles and force re-muxes, but every read exposes what is already on the
    operator's disk too -- so nothing bypasses the token."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    tok = review_server.resolve_token(str(tmp_path))
    assert review_server.route("POST", "/api/decide", {}, None)[0] == 401
    assert review_server.route("POST", "/api/decide", {}, "wrong-token")[0] == 401
    assert review_server.route("POST", "/api/decide", {}, tok)[0] != 401
    assert review_server.route("GET", "/api/episodes", {}, None)[0] == 401, "/api/ reads require token"
    assert review_server.route("GET", "/api/episodes", {}, tok)[0] == 200


def test_an_unknown_stem_is_refused_by_every_route(tmp_path, monkeypatch):
    """A stem is a FILE PATH. Honouring one from a request would let any caller read or
    overwrite anything this root process can reach -- /etc/shadow, another user's library,
    the decision store itself. Every route resolves against the set discovered by walking
    MERGE_ROOTS, and anything else is refused before a single file is touched."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    for probe in ("/etc/passwd", str(tmp_path / "../../etc/shadow"), stem + "/../ep", ""):
        assert review_server.handle_episode(probe).get("error") == "unknown episode", probe
        assert review_server.handle_decide(probe, 0, "reject").get("error") == "unknown episode", probe
        assert review_server.handle_apply(probe).get("error") == "unknown episode", probe


def test_one_torn_multibyte_queue_does_not_fail_the_episode_list(tmp_path, monkeypatch):
    """#354: a damaged queue for one episode must not break /api/episodes for the library."""
    torn = _episode(tmp_path, "torn")
    healthy = _episode(tmp_path, "healthy")
    with open(torn + unresolved.SUFFIX, "ab") as f:
        f.write(b'{"stage": "repair", "original_text": "Caf\xe2\x80')
    monkeypatch.setattr(review_server, "known_stems", lambda: [torn, healthy])
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_MISSING_SIDECARS", {})
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, [torn, healthy]))

    data = review_server.handle_index()

    names = {e["name"]: e["pending"] for e in data["episodes"]}
    assert names.get("healthy") == 2


def test_one_torn_multibyte_queue_does_not_fail_the_shared_list(tmp_path, monkeypatch):
    """#354: a damaged queue for one episode must not fail /api/shared for all episodes."""
    torn = _episode(tmp_path, "torn")
    with open(torn + unresolved.SUFFIX, "ab") as f:
        f.write(b'{"stage": "repair", "original_text": "Caf\xe2\x80')
    shared = []
    for name in ("e01", "e02"):
        stem = str(tmp_path / name)
        with open(stem + review_server.CONF_SUFFIX, "w") as f:
            json.dump([{"start": 1.0, "end": 2.0, "text": "Shared alpha line"}], f)
        unresolved.record(stem, "repair_applied", "accepted", original_text="Shared alpha line", proposed_text="Shared ALFA line")
        shared.append(stem)
    monkeypatch.setattr(review_server, "known_stems", lambda: [torn, *shared])
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "Show")

    rows = review_server.handle_shared()["pairs"]

    assert any(r["original_text"] == "Shared alpha line" for r in rows), rows


def test_decide_batch_refuses_a_damaged_store_and_leaves_it_byte_for_byte(tmp_path, monkeypatch):
    """#355: /api/decide must not overwrite a store that exists but cannot be parsed."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    store_path = tmp_path / "One Pace.json"
    raw = b'{"show": "One Pace", "decisions": [{"orig": "alpha"'
    store_path.write_bytes(raw)

    res = review_server.handle_decide_batch(stem, [{"index": 0, "verdict": "reject"}])

    assert res.get("error"), res
    assert res.get("saved", 0) == 0
    assert store_path.read_bytes() == raw
    assert unresolved.items(stem)[0].get("resolved") is False


def test_shared_decide_refuses_a_damaged_store_and_leaves_it_byte_for_byte(tmp_path, monkeypatch):
    """#355: /api/shared must not overwrite a store that exists but cannot be parsed."""
    pairs = _two_shared_pairs(tmp_path, monkeypatch)
    store_path = tmp_path / "S.json"
    raw = b'{"show": "S", "decisions": [{"orig": "alpha"'
    store_path.write_bytes(raw)
    rows = review_server.handle_shared()["pairs"]
    row = next(r for r in rows if r["original_text"] == pairs[0][0])

    res = review_server.handle_shared_decide([{"id": row["id"], "verdict": "reject"}])

    assert res["saved"] == 0 and res["errors"], res
    assert store_path.read_bytes() == raw


def test_the_default_view_omits_non_primary_reasons(tmp_path, monkeypatch):
    """Asserted on the ABSENCE. unresolved.pending() applies no stage filter of its own, so
    a server that simply returned everything would pass a presence-only check."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    reasons = {e["reason"] for e in review_server.handle_episode(stem)["entries"]}
    assert "no_reference" not in reasons and "llm_empty" not in reasons
    assert {"accepted", "rejected_guard"} <= reasons

    all_reasons = {e["reason"] for e in review_server.handle_episode(stem, all_reasons=True)["entries"]}
    assert {"no_reference", "llm_empty"} <= all_reasons, "the full walk is still reachable"


def test_the_verdicts_offered_depend_on_the_entry(tmp_path, monkeypatch):
    """An `accept` on an entry the gate REFUSED is a `force` with no distinct record, which
    defeats the counting force exists for -- the whole later argument about whether
    accept_repair is too strict rests on knowing how often a human overrode it."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    by_reason = {e["reason"]: e for e in review_server.handle_episode(stem)["entries"]}

    assert "force" not in by_reason["accepted"]["offered"]
    assert "accept" in by_reason["accepted"]["offered"]
    assert "force" in by_reason["rejected_guard"]["offered"]
    assert "accept" not in by_reason["rejected_guard"]["offered"], "an accept here would be an unlabelled force"


def test_forcing_an_unanchored_card_is_labelled_permanent(tmp_path, monkeypatch):
    """A card with no fansub reference cannot be repaired by anything downstream, so a bad
    force there is unrecoverable. Every S31 card is unanchored, which is why this warning
    exists rather than being a nicety."""
    stem = str(tmp_path / "ep_unanch")
    # BOTH originals are real cards of this episode. An entry whose text is not in conf.json
    # is an orphan and is now filtered out of the view, so a fixture that invents originals
    # would silently test an empty list.
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "x"}, {"start": 2.0, "end": 4.0, "text": "p"}], f)
    unresolved.record(stem, "repair", "rejected_guard", original_text="x", proposed_text="y", reference="the fansub line")
    unresolved.record(stem, "repair", "rejected_guard", original_text="p", proposed_text="q")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    entries = review_server.handle_episode(stem)["entries"]
    assert entries[0]["permanent"] is False, "an anchored card can be repaired again later"
    assert entries[1]["permanent"] is True, "an unanchored one cannot"


def test_duplicate_queue_entries_from_a_rerun_collapse_to_one_row(tmp_path, monkeypatch):
    """Reported 2026-09-01 on a real review page: the same line, same reason, same
    timestamp, rendered four times in a row. Root cause is real and not itself a bug --
    unresolved.record() is a deliberate O(1) append (see its own docstring: the array
    version was O(n^2) I/O on a path that fires ~86x per episode), so calling repair.py
    again on an episode still holding open queue entries -- exactly what a glossary
    improvement or a model swap asks for -- appends a second identical line rather than
    updating the first. The fix belongs at READ time, not at record() time: undecided()
    already treats a text pair as settled everywhere once ANY one occurrence is decided
    (see its own docstring, "a line with a stored verdict IS settled, whatever its queue
    flag says"), so collapsing duplicate rows for DISPLAY is safe -- the redundant
    siblings need no separate resolution, they are hidden by the same text-keyed check
    the moment the one visible row is decided."""
    stem = str(tmp_path / "ep_dup")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    for _ in range(4):
        unresolved.record(stem, "repair", "rejected_guard", original_text="I saw spondum", proposed_text="I saw Spandam")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    entries = review_server.handle_episode(stem)["entries"]

    assert len(entries) == 1, "four identical reruns of the same event must render as one question, not four"


def test_deciding_the_collapsed_row_clears_every_duplicate_next_load(tmp_path, monkeypatch):
    """The other half of the same fix: collapsing for display only works if answering the
    one visible row genuinely settles the ones hidden behind it, not just re-hides them
    until the cache clears."""
    stem = str(tmp_path / "ep_dup2")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    for _ in range(3):
        unresolved.record(stem, "repair", "rejected_guard", original_text="I saw spondum", proposed_text="I saw Spandam")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    collapsed_index = review_server.handle_episode(stem)["entries"][0]["index"]

    res = review_server.handle_decide(stem, collapsed_index, "reject", note="regression")
    review_server.forget(stem)

    assert res.get("saved") is True
    assert review_server.handle_episode(stem)["entries"] == [], "all three duplicates must be gone, not just the one decided"


def test_decide_persists_a_verdict_and_resolves_the_queue_entry(tmp_path, monkeypatch):
    """Both writes, or neither is useful: the DECISION is what stops repair.py re-applying
    and re-queueing the line, the RESOLVED flag is what takes it out of the reviewer's
    queue. Sprint 006 found the gate holding forever when only one of the two happened."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")

    res = review_server.handle_decide(stem, 0, "reject", note="regression")

    assert res.get("saved") is True
    assert unresolved.items(stem)[0]["resolved"] is True, "the entry leaves the reviewer's queue"
    hit = decisions.lookup(decisions.load("Show", str(tmp_path)), "I saw spondum", "I saw Spandam")
    assert hit is not None and hit["verdict"] == "reject", "and repair.py can see the verdict"


def test_decide_batch_records_episode_and_line_start_on_the_verdict(tmp_path, monkeypatch):
    """New text-pair rulings must record the episode and the line start so a rebuild can
    match its own line instead of applying the pair show-wide."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    entry = next(e for e in review_server.handle_episode(stem)["entries"] if e["original_text"] == "I saw spondum")

    res = review_server.handle_decide(stem, entry["index"], "reject")

    assert res.get("saved") is True
    hit = decisions.lookup(decisions.load("Show", str(tmp_path)), "I saw spondum", "I saw Spandam")
    assert hit is not None
    assert hit["episode"] == stem
    assert hit["line_start"] == 0.0

    second = next(e for e in review_server.handle_episode(stem)["entries"] if e["original_text"] == "the ship sailed")
    res = review_server.handle_decide(stem, second["index"], "correct", text="The ship sailed.", line_start=2.5)
    assert res.get("saved") is True
    hit = decisions.lookup(decisions.load("Show", str(tmp_path)), "the ship sailed", "the ship has sailed")
    assert hit["episode"] == stem and hit["line_start"] == 2.5


def test_deciding_the_same_pair_in_two_episodes_keeps_both_rulings(tmp_path, monkeypatch):
    """WHICH: the same pair ruled differently in A and B stays two scoped entries, and B's
    response uses B's verdict for the queue resolution."""
    stem_a = _episode(tmp_path, "epA")
    stem_b = _episode(tmp_path, "epB")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem_a, stem_b])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    entry_a = next(e for e in review_server.handle_episode(stem_a)["entries"] if e["original_text"] == "I saw spondum")
    entry_b = next(e for e in review_server.handle_episode(stem_b)["entries"] if e["original_text"] == "I saw spondum")

    assert review_server.handle_decide(stem_a, entry_a["index"], "reject").get("saved") is True
    res_b = review_server.handle_decide(stem_b, entry_b["index"], "correct", text="I saw Spandam")
    assert res_b.get("saved") is True

    store = decisions.load("Show", str(tmp_path))
    pair = [
        d
        for d in store["decisions"]
        if d.get("orig") == decisions.key("I saw spondum") and d.get("proposed") == decisions.key("I saw Spandam")
    ]
    assert len(pair) == 2
    by_ep = {d["episode"]: d for d in pair}
    assert by_ep[stem_a]["verdict"] == "reject"
    assert by_ep[stem_b]["verdict"] == "correct" and by_ep[stem_b]["text"] == "I saw Spandam"
    assert unresolved.items(stem_b)[entry_b["index"]]["accepted"] is True


def test_decide_refuses_a_verdict_the_entry_does_not_offer(tmp_path, monkeypatch):
    """The offered set is enforced server-side, not merely rendered. A client is not a
    trust boundary, and `force` on an accepted entry would be an unlabelled bypass."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")

    res = review_server.handle_decide(stem, 0, "force")

    assert res.get("error") == "verdict not offered for this entry"
    assert unresolved.items(stem)[0].get("resolved") is False, "and nothing was written"


def test_apply_invokes_the_write_back(tmp_path, monkeypatch):
    """The server holds no durable logic: applying is [S-5]'s job, and this route is a call
    into it. Asserted on the delegation, because a route that reported success while doing
    nothing would look identical from outside."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    seen = {}

    def fake_apply(s, store, apply=False):
        seen.update({"stem": s, "apply": apply})
        return {"stem": s, "changed": 1}

    monkeypatch.setattr(review_server.review_apply, "apply_episode", fake_apply)

    res = review_server.handle_apply(stem)

    assert res["changed"] == 1
    assert seen == {"stem": stem, "apply": True}, "the route must actually write, not dry-run"


def _applyable_episode(tmp_path, name="Frieren - S01E05 - Title"):
    """An episode under a show folder that ANIME_ROOT and MERGE_ROOTS both name."""
    root = tmp_path / "Anime"
    folder = root / "Frieren" / "Season 1"
    folder.mkdir(parents=True)
    stem = str(folder / name)
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    open(stem + ".mkv", "w").close()
    assert common.write_pending(stem, video=stem + ".mkv")  # as generate leaves a fresh build
    return root, stem


def _store_reject():
    return decisions.record({}, "I saw spondum", "I saw Spandam", "reject")


def test_apply_queues_a_rebuild_request_for_the_episode(tmp_path, monkeypatch):
    """Re-opening the sidecar is not enough with LIBRARY_SWEEP=false: merge_pass only
    scans shows that have a run request. Applying must create one scoped to the episode."""
    root, stem = _applyable_episode(tmp_path)
    rdir = tmp_path / "requests"
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = _store_reject()
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Frieren"))

    res = review_server.handle_apply(stem)

    assert res["changed"] == 1 and res["queued"] is True, res
    assert res.get("request_id")
    assert os.path.exists(stem + ".eng.dubtitles.srt") and not os.path.exists(stem + ".dubtitles.done")
    reqs = list(rdir.glob("*.json"))
    assert len(reqs) == 1
    doc = json.loads(reqs[0].read_text())
    assert doc["show"] == "Frieren" and doc["season"] == 1 and doc["status"] == "pending"
    rx = re.compile(doc["generate_only_re"])
    assert rx.search(os.path.basename(stem) + ".mkv")
    assert not rx.search("Frieren - S01E06 - Title.mkv")


def test_apply_reports_no_queue_when_the_request_could_not_be_scoped(tmp_path, monkeypatch):
    """A filename without SxxEyy cannot be scoped to one episode. The subtitle is still
    re-opened, but the result must not claim a rebuild is queued."""
    root, stem = _applyable_episode(tmp_path, name="finale")
    rdir = tmp_path / "requests"
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = _store_reject()
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Frieren"))

    res = review_server.handle_apply(stem)

    assert res["changed"] == 1
    assert res.get("queued") is False and res.get("queue_error")
    assert not res.get("error"), "applying still succeeded; only the queue step failed"
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert not (list(rdir.glob("*.json")) if rdir.exists() else [])


def test_apply_reports_no_queue_when_the_show_is_not_under_anime_root(tmp_path, monkeypatch):
    """review_requests refuses a show outside ANIME_ROOT, as gen_loop.sh would too."""
    root, stem = _applyable_episode(tmp_path)
    other = tmp_path / "OtherAnime"
    other.mkdir()
    rdir = tmp_path / "requests"
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(other))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = _store_reject()
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Frieren"))

    res = review_server.handle_apply(stem)

    assert res["changed"] == 1
    assert res.get("queued") is False and "not found" in res.get("queue_error", "")
    assert not list(rdir.glob("*.json"))


def test_nothing_to_apply_queues_no_request(tmp_path, monkeypatch):
    root, stem = _applyable_episode(tmp_path)
    rdir = tmp_path / "requests"
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: ({}, "Frieren"))

    res = review_server.handle_apply(stem)

    assert res["changed"] == 0
    assert not res.get("queued")
    assert not list(rdir.glob("*.json"))


def test_the_old_page_reports_queued_only_when_the_result_queued(tmp_path, monkeypatch):
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page(stem)

    assert "r.queued" in page and "rebuild NOT queued" in page


def test_the_index_lists_only_episodes_with_something_pending(tmp_path, monkeypatch):
    """An index padded with episodes that need nothing is how a review queue stops being
    read. Counted on the PRIMARY view, matching what the episode page opens with."""
    busy = _episode(tmp_path, "busy")
    quiet = str(tmp_path / "quiet")
    with open(quiet + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 1.0, "text": "q"}], f)
    unresolved.record(quiet, "repair", "no_reference", original_text="q")
    monkeypatch.setattr(review_server, "known_stems", lambda: [busy, quiet])

    names = {e["name"]: e["pending"] for e in review_server.handle_index()["episodes"]}

    assert names == {"busy": 2}, "no_reference alone is not a reason to open an episode"


def test_known_stems_only_finds_episodes_under_the_configured_roots(tmp_path, monkeypatch):
    """The allow-list is built from MERGE_ROOTS, so an episode outside them is not merely
    unlisted -- it is unreachable by every route."""
    inside = tmp_path / "lib"
    inside.mkdir()
    (inside / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / ("b" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(inside)])

    found = review_server.known_stems()

    assert found == [str(inside / "a")]
    assert review_server.handle_episode(str(outside / "b"))["error"] == "unknown episode"


def test_changing_roots_does_not_serve_stems_from_the_previous_walk(tmp_path, monkeypatch):
    """The cache belongs to the roots it was built from: a roots change at runtime must miss
    the old walk instead of serving its stems until the TTL expires."""
    first = tmp_path / "first"
    first.mkdir()
    (first / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    second = tmp_path / "second"
    second.mkdir()
    (second / ("b" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(first)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    assert review_server.known_stems() == [str(first / "a")]

    monkeypatch.setattr(review_server, "ROOTS", [str(second)])

    assert review_server.known_stems() == [str(second / "b")]


def test_changing_output_root_does_not_serve_stems_from_the_previous_walk(tmp_path, monkeypatch):
    """The walk follows common.out_path(root), so OUTPUT_ROOT is part of what the cached
    result depends on: changing it must re-walk, not serve the previous walk's stems."""
    media = tmp_path / "media"
    root = media / "show"
    first_out = tmp_path / "out1"
    (first_out / "show").mkdir(parents=True)
    (first_out / "show" / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    second_out = tmp_path / "out2"
    (second_out / "show").mkdir(parents=True)
    (second_out / "show" / ("b" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(first_out))
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    assert review_server.known_stems() == [str(media / "show" / "a")]

    monkeypatch.setattr(common, "OUTPUT_ROOT", str(second_out))

    assert review_server.known_stems() == [str(media / "show" / "b")]


def test_changing_media_root_does_not_serve_stems_from_the_previous_walk(tmp_path, monkeypatch):
    """A mirrored stem is mapped back through common.MEDIA_ROOT, so MEDIA_ROOT is part of
    what the cached result depends on: changing it must re-walk, not serve old stems."""
    outer = tmp_path / "lib"
    inner = outer / "anime"
    root = inner / "show"
    out = tmp_path / "out"
    (out / "anime" / "show").mkdir(parents=True)
    (out / "anime" / "show" / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    (out / "show").mkdir(parents=True)
    (out / "show" / ("b" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    monkeypatch.setattr(common, "MEDIA_ROOT", str(outer))
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    assert review_server.known_stems() == [str(outer / "anime" / "show" / "a")]

    monkeypatch.setattr(common, "MEDIA_ROOT", str(inner))

    assert review_server.known_stems() == [str(inner / "show" / "b")]


def test_the_router_gates_writes_and_passes_reads(tmp_path, monkeypatch):
    """route() is the whole request surface, tested directly -- no socket is opened."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    tok = review_server.resolve_token(str(tmp_path))

    assert review_server.route("GET", "/api/episodes", {}, tok)[0] == 200, "GET /api/episodes requires token"
    assert review_server.route("GET", "/api/episodes", {}, None)[0] == 401, "GET /api/episodes without token → 401"
    assert review_server.route("POST", "/api/decide", {"stem": stem, "index": 0, "verdict": "reject"}, None)[0] == 401
    assert review_server.route("POST", "/api/decide", {"stem": stem, "index": 0, "verdict": "reject"}, "nope")[0] == 401
    assert review_server.route("POST", "/api/apply", {"stem": stem}, tok)[0] == 200
    assert review_server.route("GET", "/api/nothing-here", {}, tok)[0] == 404, "unknown /api/ route → 404"
    assert review_server.route("GET", "/api/nothing-here", {}, None)[0] == 401, "unknown /api/ route without token → 401"


def test_episode_text_is_escaped_into_the_page(tmp_path, monkeypatch):
    """Card text is ASR and model output -- data this pipeline did not author, rendered into
    a page served by a root process. An episode whose dialogue happens to contain markup
    would otherwise execute in the reviewer's browser."""
    stem = str(tmp_path / "ep_xss")
    # The hostile text is the CARD's text, which is the realistic shape: original_text comes
    # from conf.json, so a card whose dialogue contains markup is how this actually arrives.
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "<script>alert(1)</script>"}], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text="<script>alert(1)</script>", proposed_text="a & b")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page(stem)

    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page and "a &amp; b" in page


def test_surrounding_context_is_visually_distinguished_from_the_current_line(tmp_path, monkeypatch):
    """Reported 2026-09-01: a reviewer on a real episode page could not tell the surrounding
    cards were there at all. `unresolved.card_context` really does thread real before/after
    text into every entry (`_decorate` -> `handle_episode` -> the `ctx` div in `render_page`),
    but `_CSS` had no rule for `.ctx` at all -- the neighbouring lines rendered in default
    black text, indistinguishable from the bolded repeat of the CURRENT line sitting right
    above the colored `.o`/`.p` pair. Present in the DOM is not the same as visible on the
    page; this pins that a reviewer can actually SEE the distinction, not just that the text
    is technically there (a prior state that already passed on text-presence alone)."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page(stem)

    assert "the ship sailed" in page, "card 0's only neighbour must reach the page"
    assert ".ctx" in review_server._CSS, "the context block needs its own rule or it is invisible"
    # The neighbour text sits in a plain <span> inside .ctx; the current line is the <b>
    # inside the same block. A rule on bare `.ctx` alone (no `.ctx b` override) would mute
    # the CURRENT line along with its neighbours, which is the opposite of legible.
    assert ".ctx b" in review_server._CSS, "the current line must stay visually distinct from its muted neighbours"


def test_the_token_is_never_placed_in_a_url(tmp_path, monkeypatch):
    """A token in a query string lands in every proxy log, browser history and Referer
    header it passes. The page must carry it in a header instead."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    tok = review_server.resolve_token(str(tmp_path))

    page = review_server.render_page(stem)

    assert tok not in page, "the operator pastes the token; the page must never embed it"


def test_a_show_with_an_ampersand_in_its_name_is_still_usable(tmp_path, monkeypatch):
    """html.escape is right for HTML TEXT and wrong for the JS and URL contexts.

    A stem is a real file path, and directory names legitimately contain `&`. Escaped into
    the page's `const STEM`, the value the browser posts back is `Tom &amp; Jerry`, which is
    not the stem `_resolve()` knows -- so every verdict on that show is refused as "unknown
    episode". The href has the same fault for a different reason: a raw `&` in a query value
    terminates the parameter.

    Not a security hole -- html.escape does neutralise `</script>` -- but a total functional
    failure for an ordinary filename, and silent apart from a refusal the reviewer cannot
    explain."""
    show = tmp_path / "Tom & Jerry (1940)"
    show.mkdir()
    stem = str(show / "ep01")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "x"}], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text="x", proposed_text="y")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page(stem)
    embedded = json.loads(page.split("const STEM=")[1].split(";")[0])

    assert embedded == stem, "the page must post back the REAL stem, not an HTML-escaped one"
    assert review_server.handle_episode(embedded).get("error") is None, "and that value must resolve"


def test_an_angle_bracket_in_a_stem_is_escaped_for_the_script_block(tmp_path, monkeypatch):
    """A stem cannot contain `</script>` -- `/` is a path separator, so that exact sequence
    is not a legal filename, and the breakout risk from a stem is nil. `<` alone IS legal,
    and is escaped anyway: the rule "never emit a raw `<` inside a script block" is the one
    worth holding, because the next value interpolated there may not be a filename.

    The `</script>` case that IS reachable is card text, covered by
    test_episode_text_is_escaped_into_the_page."""
    stem = str(tmp_path / "a<b")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([], f)

    page = review_server.render_page(stem)
    js = page.split("const STEM=")[1].split(";")[0]

    assert "\\u003c" in js, "a raw < must never be emitted inside a script block"
    assert json.loads(js) == stem, "and it must still decode to the real stem"


def test_the_index_link_url_encodes_the_stem(tmp_path, monkeypatch):
    """A raw `&` in a query VALUE terminates the parameter, so the link to an episode of
    "Tom & Jerry" would arrive at the server as a truncated stem and resolve to nothing.
    html.escape does not help -- `&amp;` is still an ampersand once the HTML is parsed.
    Caught by a mutation, not by design: the JS fix had a test and this one did not."""
    show = tmp_path / "Tom & Jerry (1940)"
    show.mkdir()
    stem = str(show / "ep01")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "x"}], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text="x", proposed_text="y")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page()
    # By NAME, not by position: the index carries other links (the shared-lines page), and a
    # test that took the first href would pass or fail on their ordering rather than on the
    # encoding it is about.
    href = next(h for h in page.split('href="')[1:] if h.startswith("/?stem=")).split('"')[0]

    assert "%26" in href, "the ampersand must be percent-encoded, not left to split the query"
    from urllib.parse import parse_qs, urlparse

    assert parse_qs(urlparse(href).query)["stem"][0] == stem, "and the link must round-trip to the real stem"


# --- the transport layer -----------------------------------------------------
# Driven directly, still without a socket: Handler is constructed unbound and given fake
# streams. The previous suite tested route() only, and the body-cap defect below lived
# entirely in the layer that gap left uncovered.


class _Wire:
    """A fake rfile/wfile pair, so do_POST can be driven with no network."""

    def __init__(self, body=b"", declared=None):
        import io

        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.headers = {"Content-Length": str(len(body) if declared is None else declared)}
        self.status: int | None = None

    def as_handler(self, path="/api/decide"):
        wire = self

        class _H(review_server.Handler):
            """A subclass rather than attribute assignment: BaseHTTPRequestHandler declares
            these, so patching them onto an instance is a type error and, more to the point,
            a subclass is what actually proves the real methods are the ones being driven."""

            def __init__(self):  # no socket, no server, no __init__ chain
                self.rfile, self.wfile, self.path = wire.rfile, wire.wfile, path
                self.headers = wire.headers  # type: ignore[assignment]

            def send_response(self, code, message=None):
                wire.status = code

            def send_header(self, keyword, value):
                pass

            def end_headers(self):
                pass

        return _H()


def test_a_negative_content_length_cannot_defeat_the_body_cap(tmp_path, monkeypatch):
    """`int("-1")` does not raise, so a declared length of -1 slips past `n > 1<<20`, and
    `rfile.read(-1)` reads to EOF rather than to the cap. The body is read BEFORE
    review_auth.decide() runs, so any unauthenticated caller on the LAN could stream until this root
    process ran out of memory -- while the docstring claimed the read was bounded."""
    monkeypatch.setattr(review_server, "known_stems", lambda: [])
    wire = _Wire(b'{"stem":"x"}' + b" " * 4096, declared=-1)

    wire.as_handler().do_POST()

    assert wire.status == 411, "a length that is absent, negative or unparseable must be refused"
    assert wire.rfile.tell() == 0, "and nothing may be read from the socket first"


def test_an_oversized_body_is_refused_without_being_read(tmp_path, monkeypatch):
    monkeypatch.setattr(review_server, "known_stems", lambda: [])
    wire = _Wire(b"x" * 32, declared=(1 << 20) + 1)

    wire.as_handler().do_POST()

    assert wire.status == 413
    assert wire.rfile.tell() == 0, "the refusal must come before the read, or the cap buys nothing"


def test_a_generated_token_is_stable_when_it_cannot_be_persisted(tmp_path, monkeypatch):
    """If persistence fails, resolve_token() is called fresh on every write request, so a
    new random token would be minted per request -- none matching the one printed at
    startup. Every write becomes 401 forever, including for the operator holding the logged
    token: a total, silent denial of the write API rather than a missing convenience."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    unwritable = str(tmp_path / "nope")
    monkeypatch.setattr(review_server, "TOKEN_DIR", unwritable)
    monkeypatch.setattr(review_server, "_GENERATED", None)

    def boom(*a, **k):
        raise OSError("read-only filesystem")

    monkeypatch.setattr(review_server.os, "makedirs", boom)

    first = review_server.resolve_token(unwritable)
    second = review_server.resolve_token(unwritable)

    assert first and first == second, "the token must survive for the life of the process"
    assert review_server.route("GET", "/api/episodes", {}, first)[0] == 200, "the token that was logged must still work"


def test_the_stem_walk_is_cached_so_an_unauthenticated_get_cannot_thrash_the_disk(tmp_path, monkeypatch):
    """GET routes are never gated, and every one of them resolved a stem by walking the
    whole media root. On a 20,000-episode library over CIFS that is a full recursive walk
    per unauthenticated request -- a denial of service that costs the caller one HTTP GET.

    Cached with a short TTL rather than forever: an episode appearing mid-session should
    still show up without a restart."""
    root = tmp_path / "lib"
    root.mkdir()
    (root / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    walks = []
    real_walk = review_server.os.walk
    monkeypatch.setattr(review_server.os, "walk", lambda *a, **k: (walks.append(1), real_walk(*a, **k))[1])

    for _ in range(5):
        review_server.known_stems()

    assert len(walks) == 1, "five requests, one walk"


def test_the_stem_cache_expires(tmp_path, monkeypatch):
    """The counterpart: a cache that never expires means a newly generated episode is
    invisible to the reviewer until the container restarts."""
    root = tmp_path / "lib"
    root.mkdir()
    (root / ("a" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    # BOTH, because the TTL is now a floor and the walk's own cost is the other term. On a
    # tmp_path the walk is sub-millisecond, so the derived ceiling is tiny -- but not zero,
    # and this test needs the cache genuinely disabled to say anything.
    monkeypatch.setattr(review_server, "STEMS_TTL", 0.0)
    monkeypatch.setattr(review_server, "STEMS_TTL_FACTOR", 0.0)

    assert len(review_server.known_stems()) == 1
    (root / ("b" + review_server.CONF_SUFFIX)).write_text("[]")

    assert len(review_server.known_stems()) == 2, "a new episode must appear without a restart"


def test_the_token_never_lands_at_the_filesystem_root(monkeypatch):
    """os.path.dirname("/decisions") is "/", which is truthy, so an `or "/config"` fallback
    never fires and the credential would be written to /review_token."""
    assert review_server.token_dir_for("/config/decisions") == "/config"
    assert review_server.token_dir_for("/decisions") == "/config", "not the filesystem root"
    assert review_server.token_dir_for("decisions") == "/config"
    assert review_server.token_dir_for("/srv/dub/decisions") == "/srv/dub"


def test_a_symlinked_conf_outside_the_roots_is_not_in_the_allow_list(tmp_path, monkeypatch):
    """The media tree is deliberately group-writable, so anything with local write access
    could plant a symlinked conf.json whose stem then entered the allow-list -- and
    handle_apply would follow it out of the roots. Needs a pre-existing local capability, so
    it is a second line of defence rather than the first, but membership in known_stems() is
    documented as the boundary and should actually be one."""
    root = tmp_path / "lib"
    root.mkdir()
    secret = tmp_path / "elsewhere"
    secret.mkdir()
    (secret / ("evil" + review_server.CONF_SUFFIX)).write_text("[]")
    os.symlink(secret / ("evil" + review_server.CONF_SUFFIX), root / ("evil" + review_server.CONF_SUFFIX))
    (root / ("good" + review_server.CONF_SUFFIX)).write_text("[]")
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    found = review_server.known_stems()

    assert found == [str(root / "good")], "a symlink out of the roots is not an episode of this library"


def test_the_handler_has_a_socket_deadline():
    """Without one, an unauthenticated caller pins a worker thread forever.

    `BaseHTTPRequestHandler.timeout` is None by default, and
    `socketserver.StreamRequestHandler.setup()` only calls `connection.settimeout()` when it
    is not None -- so `rfile.read(n)` blocks with no deadline. The 1MB cap bounds MEMORY per
    request and nothing else: a client declaring a legal length and dripping one byte a
    minute holds a thread, before `review_auth.decide()` is ever reached, and `ThreadingHTTPServer`
    spawns those threads without a cap.

    This asserts the attribute because the attribute IS the mechanism -- setup() reads it
    off the class. It is not a source-text assertion standing in for behaviour."""
    import socketserver

    assert review_server.Handler.timeout is not None, "a None timeout means setup() never calls settimeout"
    assert 0 < review_server.Handler.timeout <= 120, "long enough for a real review POST, short enough to shed a drip"
    assert "settimeout" in __import__("inspect").getsource(socketserver.StreamRequestHandler.setup)


def test_an_offered_verdict_is_encoded_for_the_javascript_context(monkeypatch, tmp_path):
    """`html.escape` is not JavaScript escaping.

    Today `OFFERED` is a closed constant set, so nothing reachable exploits this -- the
    finding is latent, not live. It is fixed anyway because the renderer's contract is that
    it handles queue data, and the cost of being right here is one call. A quote in an
    offered value would otherwise close the JS string inside the onclick attribute."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(review_server, "DEFAULT_OFFERED", ("x');alert(1);//",))
    monkeypatch.setattr(review_server, "OFFERED", {})

    page = review_server.render_page(stem)

    # Decoded the way a browser decodes an attribute value BEFORE the JS in it is parsed.
    # Asserting on the raw page is the vacuous version of this test: html.escape turns the
    # quote into &#x27;, which the HTML parser turns back into a quote, and the injection
    # fires anyway. The first draft of this test asserted exactly that and passed.
    import html as _html

    assert "onclick=" not in page, "no inline handler: the value must not reach a JS literal at all"
    # The payload appearing as attribute DATA and as button text is fine and expected -- both
    # are inert. What must hold is that it never lands inside the script block, where
    # attribute-entity decoding would hand it to the JS parser. Asserting it is absent from
    # the whole page would fail on the harmless copies and prove nothing about the JS.
    script = page[page.index("<script>") : page.index("</script>")]

    assert "alert(1)" not in _html.unescape(script), "the value must never reach the script block"
    assert 'type="radio" name="v' in page, (
        "it travels as an inert attribute VALUE, read back through .value at submit time -- "
        "the mechanism changed from data-* to a radio group, the property did not"
    )


def test_decide_reports_a_failed_resolve_instead_of_claiming_success(tmp_path, monkeypatch):
    """The two writes are independent files and cannot be made atomic across them. What CAN
    be honest is the report: if the verdict is durable but the queue entry did not clear,
    saying `saved: true` tells the reviewer the line is settled when their queue will still
    show it. The gate itself is unaffected -- mux trusts the durable verdict, not the flag
    -- so this is a reporting fix, not a correctness one."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(unresolved, "resolve_many", lambda *a, **k: False)

    res = review_server.handle_decide(stem, 0, "reject")

    assert res.get("saved") is True, "the verdict IS durable and must be reported as such"
    assert res.get("queue_cleared") is False, "but the queue entry did not clear, and that must not be hidden"
    assert "warning" in res


def test_concurrent_requests_are_bounded(monkeypatch):
    """[F-4]. The 30s deadline bounds how LONG one unauthenticated request holds a worker;
    it does not bound HOW MANY. `ThreadingHTTPServer` spawns a daemon thread per connection
    with no cap, so a LAN client can still open many at once -- each now dying after 30s
    instead of never, which turns an indefinite pin into a sustained churn.

    Refused promptly rather than queued: an unbounded queue is the same exhaustion with an
    extra step. Asserted without opening a socket, matching the rest of this file."""
    assert review_server.MAX_CONCURRENT > 0
    assert issubclass(review_server.BoundedHTTPServer, review_server.http.server.ThreadingHTTPServer)

    srv: Any = review_server.BoundedHTTPServer.__new__(review_server.BoundedHTTPServer)
    srv._slots = review_server.threading.Semaphore(1)
    handled, refused = [], []
    monkeypatch.setattr(
        review_server.http.server.ThreadingHTTPServer,
        "process_request",
        lambda self, req, addr: handled.append(addr),
    )
    srv.close_request = lambda req: refused.append(req)

    srv.process_request("r1", ("10.0.0.1", 1))  # takes the only slot, never released here
    srv.process_request("r2", ("10.0.0.2", 2))

    assert handled == [("10.0.0.1", 1)], "the first is served"
    assert refused == ["r2"], "the second is closed immediately, not queued behind it"


def test_the_slot_is_returned_after_a_request(monkeypatch):
    """A semaphore that is never released is a server that stops answering after N requests
    -- a worse outage than the one being prevented."""
    srv: Any = review_server.BoundedHTTPServer.__new__(review_server.BoundedHTTPServer)
    srv._slots = review_server.threading.Semaphore(1)
    srv.close_request = lambda req: None
    monkeypatch.setattr(review_server.http.server.ThreadingHTTPServer, "process_request", lambda self, req, addr: None)
    monkeypatch.setattr(review_server.http.server.ThreadingHTTPServer, "process_request_thread", lambda self, req, addr: None)

    # Through the REAL pair: process_request acquires, process_request_thread releases.
    # Calling only the release half never takes a slot, so the semaphore stays full and the
    # assertion below passes whether or not the release exists -- which is how the first
    # draft of this test let a "never release the slot" mutation through.
    for _ in range(3):
        srv.process_request("req", ("10.0.0.1", 1))
        srv.process_request_thread("req", ("10.0.0.1", 1))

    assert srv._slots.acquire(blocking=False), "the slot must come back, or the server dies after MAX_CONCURRENT requests"


def test_serve_exits_when_require_token_and_auth_off(monkeypatch, tmp_path, capsys):
    """With REQUIRE_TOKEN=1 and REVIEW_AUTH=off both set, serve() exits with status 2
    and logs the exact message before BoundedHTTPServer is constructed."""
    monkeypatch.setenv("REQUIRE_TOKEN", "1")
    monkeypatch.setenv("REVIEW_AUTH", "off")
    # We'll mock BoundedHTTPServer to ensure it's not called
    constructed = {}

    class _Fake:
        def __init__(self, addr, handler):
            constructed["addr"] = addr
            constructed["handler"] = handler

        def serve_forever(self):
            constructed["served"] = True

    monkeypatch.setattr(review_server, "BoundedHTTPServer", _Fake)

    with pytest.raises(SystemExit) as excinfo:
        review_server.serve(port=1)

    assert excinfo.value.code == 2
    # Ensure BoundedHTTPServer was never constructed
    assert not constructed, "BoundedHTTPServer should not be constructed"
    # Check the log message
    out = capsys.readouterr().out
    assert "review server: REQUIRE_TOKEN=1 but auth is disabled (REVIEW_AUTH=off)" in out


def test_serve_uses_the_bounded_server(monkeypatch, tmp_path):
    """serve() constructing a plain ThreadingHTTPServer would leave the cap unreachable in
    production while every unit test above still passed."""
    monkeypatch.setenv("REVIEW_TOKEN", "t")
    built = {}

    class _Fake:
        def __init__(self, addr, handler):
            built["addr"], built["handler"] = addr, handler

        def serve_forever(self):
            built["served"] = True

    monkeypatch.setattr(review_server, "BoundedHTTPServer", _Fake)
    monkeypatch.setattr(review_server, "_warm_cache_forever", lambda *a, **k: None)
    review_server.serve(port=1)

    assert built.get("served") is True, "serve() must construct BoundedHTTPServer, not the unbounded one"
    assert built["handler"] is review_server.Handler


def test_the_page_offers_a_way_to_apply_decisions_to_an_episode(tmp_path, monkeypatch):
    """Recording a verdict and APPLYING it are two different things for an episode that is
    already muxed: the verdict changes what the next repair run ships, and the write-back is
    what re-opens an episode that has already shipped. `/api/apply` existed and nothing in
    the page called it, so the write-back was reachable only by hand-crafting a POST.

    The button says what it does. It rewrites the subtitle and drops the stamp, which costs
    a re-mux of a multi-GB file -- not something to trigger by accident."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page(stem)

    assert 'id="apply"' in page, "an episode page needs a control that applies its decisions"
    assert "/api/apply" in page, "wired to the route, not just present"
    assert "re-mux" in page.lower(), "and it says what it costs before you press it"


def test_every_start_says_where_the_token_is_even_when_it_is_not_new(tmp_path, monkeypatch, capsys):
    """The value is printed only when GENERATED. On every later start the token is read from
    the file and nothing was logged, so an operator coming back a week later -- after the log
    rotated -- had no way to find it short of knowing the docker exec incantation.

    The value still appears once and only once. What every start gets is the PATH and how to
    read it, which is not a credential."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "_GENERATED", None)
    first = review_server.resolve_token(str(tmp_path))
    out_new = capsys.readouterr().out
    assert first in out_new, "a newly generated token is shown once, or nobody can ever use it"

    monkeypatch.setattr(review_server, "_GENERATED", None)
    review_server.announce_token(str(tmp_path))
    out_again = capsys.readouterr().out

    assert first not in out_again, "the value is not re-printed on a restart"
    assert "review_token" in out_again and "docker exec" in out_again, "but where to find it is"


def test_the_episode_view_hides_entries_orphaned_by_a_re_transcription(tmp_path, monkeypatch):
    """Measured on the live library 2026-08-27: 6,364 One Pace entries describe text no
    episode contains any more, against 0 that still matched. Nothing will re-queue them, so
    nothing will ever resolve them -- they are not questions a human can answer, and showing
    them is how a queue of thousands of dead items happens. The mux gate already ignores
    them; the page was still listing them."""
    stem = str(tmp_path / "ep_orph")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "a line the episode still has"}], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text="a line the episode still has", proposed_text="fix")
    unresolved.record(stem, "repair_applied", "accepted", original_text="text from an OLD transcript", proposed_text="fix2")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    entries = review_server.handle_episode(stem)["entries"]

    assert [e["original_text"] for e in entries] == ["a line the episode still has"]


def test_the_index_separates_admitted_repairs_from_refusals(tmp_path, monkeypatch):
    """One number for both was misleading in exactly the way that matters.

    An ADMITTED repair is a change nothing checked the meaning of -- it shipped, and
    `factory -> needle` passes every gate. A REFUSAL means the ASR text shipped, which is the
    safe outcome; reviewing it asks whether the guard was too strict. The first is the reason
    this loop exists, the second is an audit. A single "pending: 23" told the operator they
    had 23 of the first when they had 0."""
    stem = _episode(tmp_path)  # 1 accepted + 1 rejected_guard, both live against its conf
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    ep = review_server.handle_index()["episodes"][0]

    assert ep["admitted"] == 1, "repairs that shipped unchecked"
    assert ep["refused"] == 1, "repairs the gate turned down"
    assert ep["pending"] == 2, "and the total still adds up"


def test_the_index_page_shows_both_counts(tmp_path, monkeypatch):
    """The split has to reach the page, or it is a field nobody sees."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    page = review_server.render_page()

    assert "admitted" in page.lower() and "refused" in page.lower()


# --- the index has to survive a real library ---------------------------------
# Rendered against the owner's 294 episodes it was a flat wall of links, every row reading
# "0 admitted", with no way to find a show. Built without ever being looked at at that size.


def _lib(tmp_path, spec):
    """spec: {(show, season): [(name, n_admitted, n_refused)]} -> stems on disk."""
    stems = []
    for (show, season), eps in spec.items():
        d = tmp_path / show / season
        d.mkdir(parents=True, exist_ok=True)
        for name, adm, ref in eps:
            stem = str(d / name)
            cards = [{"start": i * 2.0, "end": i * 2.0 + 2.0, "text": f"card {i}"} for i in range(adm + ref)]
            with open(stem + ".dubtitles.conf.json", "w") as f:
                json.dump(cards, f)
            for i in range(adm):
                unresolved.record(stem, "repair_applied", "accepted", original_text=f"card {i}", proposed_text=f"fix {i}")
            for i in range(adm, adm + ref):
                unresolved.record(stem, "repair", "rejected_guard", original_text=f"card {i}", proposed_text=f"no {i}")
            stems.append(stem)
    return stems


def test_the_index_carries_show_and_season_and_sorts_by_admitted(tmp_path, monkeypatch):
    """Ordering is the whole point: with everything at 0 admitted the flat list had no
    meaningful order at all, so the one episode that later gains an accepted repair has to
    surface without the reviewer hunting for it."""
    stems = _lib(
        tmp_path,
        {
            ("One Pace", "Season 31"): [("ep_a", 3, 1)],
            ("Trigun", "Season 01"): [("ep_b", 0, 40)],
            ("JUJUTSU KAISEN", "Season 01"): [("ep_c", 7, 2)],
        },
    )
    monkeypatch.setattr(review_server, "known_stems", lambda: stems)

    eps = review_server.handle_index()["episodes"]

    assert [e["admitted"] for e in eps] == [7, 3, 0], "most admitted first, refusals last"
    assert eps[0]["show"] == "JUJUTSU KAISEN" and eps[0]["season"] == "Season 01"
    assert {e["show"] for e in eps} == {"One Pace", "Trigun", "JUJUTSU KAISEN"}


def test_the_page_groups_by_show_and_season(tmp_path, monkeypatch):
    """294 flat rows become a handful of collapsed groups. One Pace alone is 457 episodes in
    this library, so show-level grouping is not enough on its own."""
    stems = _lib(tmp_path, {("One Pace", "Season 31"): [("a", 2, 0)], ("One Pace", "Season 30"): [("b", 1, 0)]})
    monkeypatch.setattr(review_server, "known_stems", lambda: stems)

    page = review_server.render_page()

    assert page.count("<details") >= 2, "a group per show, and per season inside it"
    assert "One Pace" in page and "Season 31" in page and "Season 30" in page


def test_the_page_hides_zero_admitted_behind_a_toggle_that_names_the_count(tmp_path, monkeypatch):
    """Hiding is right -- 8,662 refusals is a backlog the owner explicitly does not want to
    start on -- but hiding it SILENTLY would make real work invisible to someone who does not
    know the toggle exists. So the control says how many it is concealing."""
    stems = _lib(tmp_path, {("Trigun", "Season 01"): [("only_refusals", 0, 40)]})
    monkeypatch.setattr(review_server, "known_stems", lambda: stems)

    page = review_server.render_page()

    assert 'id="showall"' in page, "a toggle, not a permanent hide"
    assert "40" in page, "and it names what it is hiding"


def test_the_page_has_a_filter(tmp_path, monkeypatch):
    stems = _lib(tmp_path, {("One Pace", "Season 31"): [("a", 1, 0)]})
    monkeypatch.setattr(review_server, "known_stems", lambda: stems)

    assert 'id="filter"' in review_server.render_page()


def _triage_episode(tmp_path, name="triage"):
    """One episode holding one admitted repair of each risk class, queued WORST LAST.

    Queued in the reverse of the wanted order on purpose: the ordering under test has to be
    doing the work, not the append order of the jsonl agreeing with it by luck."""
    cards = [
        "Roger's treasure belongs to me",  # punctuation only
        "We're looking for a factory.",  # one word substituted
        "There's only one who deserves the flame flame fruit.",  # a word deleted
    ]
    props = [
        "Roger's treasure belongs to me.",
        "We're looking for a needle.",
        "There's only one who deserves the flame fruit.",
    ]
    stem = str(tmp_path / name)
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 60.0 + i * 30, "end": 62.0 + i * 30, "text": t} for i, t in enumerate(cards)], f)
    for c, p in zip(cards, props, strict=True):
        unresolved.record(stem, "repair_applied", "accepted", original_text=c, proposed_text=p)
    return stem


def test_risk_class_separates_a_changed_word_from_a_changed_comma():
    """78% of the admitted repairs (529 of 682, measured 2026-08-28) change no word at all.
    Every regression the owner's 45-line read found changed one -- so this is the difference
    between the reviewer's first decision and their five-hundredth."""
    assert review_server.risk_class("That's right, we're shining,", "That's right, we're shining.") == "punctuation"
    assert review_server.risk_class("roger's treasure belongs to me", "Roger's treasure belongs to me.") == "punctuation"
    assert review_server.risk_class("we" + chr(0x2019) + "re shining", "we're shining.") == "punctuation", (
        "U+2019 and U+0027 are one character rendered two ways -- decisions.key folds them "
        "for the same reason, and not folding here would file most contractions as risky"
    )
    assert (
        review_server.risk_class(
            "They don't believe it—that's Cyan Boo from Kano,", "They don't believe it. That's Cyan Boo from Kano."
        )
        == "punctuation"
    ), (
        "an em dash split into a full stop adds a token on one side only -- filed as a word "
        "change it would put pure punctuation at the top of the queue, which is the noise "
        "this ordering exists to remove"
    )
    assert review_server.risk_class("We're looking for a factory.", "We're looking for a needle.") == "substitution"
    assert review_server.risk_class("That come together.", "That comes together.") == "substitution"
    assert review_server.risk_class("deserves the flame flame fruit.", "deserves the flame fruit.") == "words"
    assert review_server.risk_class("and that's not Chin Down behind them.", "That's not Chin Down behind them.") == "words"
    assert review_server.risk_class("CP-0.", "CP 0.") == "words", (
        "the HYPHEN stays word-internal: Flame-Flame, non-stop and CP-0 are one word each"
    )


def test_the_episode_queue_puts_the_word_changing_repairs_first(tmp_path, monkeypatch):
    """A queue in queue order is 78% punctuation, and the reviewer meets the dangerous 22%
    only after wading through it. Ordered by what the change actually did instead."""
    stem = _triage_episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    entries = review_server.handle_episode(stem)["entries"]

    assert [e["risk"] for e in entries] == ["words", "substitution", "punctuation"], (
        "words added or dropped first -- that is where the flame-flame deletion lives and no "
        "gate in this pipeline can see it; punctuation-only last"
    )
    assert entries[0]["proposed_text"].endswith("the flame fruit.")


def test_a_refusal_sorts_after_every_admitted_repair(tmp_path, monkeypatch):
    """Two different jobs, not one queue ordered by risk. An admitted repair SHIPPED with
    nothing checking its meaning; a refusal means the ASR text shipped, which is the safe
    outcome, and asks the audit question of whether the guard was too strict. Interleaving
    them by risk class would make the reviewer switch jobs line by line."""
    stem = str(tmp_path / "mixed")
    # FIRST in the jsonl, and it substitutes a word -- so both the append order and the risk
    # ordering argue for showing it first. Only the stage rule puts it last.
    unresolved.record(
        stem,
        "repair",
        "rejected_guard",
        original_text="Roger's treasure belongs to me",
        proposed_text="Rogers treasure belongs to Luffy",
        reference="ref",
    )
    _triage_episode(tmp_path, "mixed")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    stages = [e["stage"] for e in review_server.handle_episode(stem)["entries"]]

    assert stages == ["repair_applied"] * 3 + ["repair"], "the refusal sorts last despite substituting a word"


def test_an_entry_carries_the_times_its_card_appears_at(tmp_path, monkeypatch):
    """So the reviewer can seek to the line and hear what was actually said."""
    stem = _triage_episode(tmp_path, "timed")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    by_risk = {e["risk"]: e for e in review_server.handle_episode(stem)["entries"]}

    assert by_risk["punctuation"]["starts"] == [60.0]
    assert by_risk["words"]["starts"] == [120.0]
    page = review_server.render_page(stem)
    assert "2:00" in page and "1:00" in page, "rendered as mm:ss, not raw seconds"


def test_hms_is_readable_at_both_ends_of_an_episode():
    assert review_server.hms(0) == "0:00"
    assert review_server.hms(65.4) == "1:05"
    assert review_server.hms(3725) == "1:02:05"


def test_decide_batch_saves_every_verdict_in_one_store_write(tmp_path, monkeypatch):
    """The whole point. Per-verdict posting meant one store load, one store save and one
    queue rewrite EACH, all over the media mount, plus a full page reload between them."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    saves = []
    real_save = review_server.decisions.save
    monkeypatch.setattr(review_server.decisions, "save", lambda st, sh, d: (saves.append(1), real_save(st, sh, d))[1])

    res = review_server.handle_decide_batch(
        stem, [{"index": 0, "verdict": "reject"}, {"index": 1, "verdict": "correct", "text": "the ship has sailed."}]
    )

    assert res["saved"] == 2 and not res.get("errors"), res
    assert len(saves) == 1, "one store write for the whole batch, not one per verdict"
    pending = review_server.handle_episode(stem)["entries"]
    assert [e["index"] for e in pending] == [], "and both entries left the queue"
    store = review_server.decisions.load("One Pace", str(tmp_path))
    first = review_server.decisions.lookup(store, _CARDS[0], "I saw Spandam") or {}
    second = review_server.decisions.lookup(store, _CARDS[1], "the ship has sailed") or {}
    assert first.get("verdict") == "reject"
    assert second.get("text") == "the ship has sailed.", "a `correct` carries the human's own text, not the model's"


def test_decide_batch_lands_the_good_verdicts_and_names_the_bad_one(tmp_path, monkeypatch):
    """A reviewer who spent twenty minutes on an episode must not lose nineteen good
    verdicts to one malformed twentieth. The refusal is REPORTED, not swallowed -- silently
    discarding a decision is the failure this whole loop exists to prevent."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")

    res = review_server.handle_decide_batch(
        stem,
        [
            {"index": 0, "verdict": "force"},  # not offered on an ACCEPTED entry
            {"index": 1, "verdict": "force"},  # offered on a guard refusal
            {"index": 99, "verdict": "reject"},  # no such entry
        ],
    )

    assert res["saved"] == 1
    assert len(res["errors"]) == 2
    assert {e["index"] for e in res["errors"]} == {0, 99}
    assert "not offered" in res["errors"][0]["error"]
    left = {e["index"] for e in review_server.handle_episode(stem)["entries"]}
    assert 1 not in left and 0 in left, "the accepted entry is still queued, the forced one is not"


def test_decide_batch_refuses_an_unknown_episode_and_an_unresolvable_show(tmp_path, monkeypatch):
    """Same two refusals the single-verdict path already makes, and for the same reasons:
    the client is not a trust boundary, and a decision with no show has nowhere to go."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    assert review_server.handle_decide_batch(str(tmp_path / "nope"), [{"index": 0, "verdict": "reject"}])["error"]
    monkeypatch.setattr(review_server, "show_for", lambda s: "")
    assert "show" in review_server.handle_decide_batch(stem, [{"index": 0, "verdict": "reject"}])["error"]


def test_the_batch_route_is_gated_by_the_token_like_every_other_write(tmp_path, monkeypatch):
    monkeypatch.setenv("REVIEW_TOKEN", "sekrit")
    status, _ = review_server.route("POST", "/api/decide", {"stem": "x", "decisions": []}, None)
    assert status == 401, "a batch of verdicts is still a write"


def test_the_page_offers_radios_and_posts_nothing_until_save(tmp_path, monkeypatch):
    """A verdict per click meant a POST and a full page reload each time, so a reviewer
    working an episode lost their scroll position 31 times. Radios hold the answers; one
    button hands the whole episode back."""
    stem = _triage_episode(tmp_path, "radios")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    page = review_server.render_page(stem)

    assert 'type="radio"' in page and 'name="v0"' in page, "one group per entry, keyed on its index"
    assert "<button data-v=" not in page and 'data-v="accept"' not in page, "no per-entry submit remains"
    assert 'id="save"' in page and 'id="apply"' in page, "saving verdicts and re-muxing stay two buttons"
    assert "decisions:" in page, "the client posts the batch shape"


def test_only_the_offered_verdicts_get_a_radio(tmp_path, monkeypatch):
    """Same closed set the server enforces. Rendering `force` on an accepted entry would
    invite a click the server then refuses, with the reviewer unable to tell why."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    entries = {e["reason"]: e for e in review_server.handle_episode(stem)["entries"]}
    page = review_server.render_page(stem)

    admitted = entries["accepted"]["index"]
    assert f'name="v{admitted}" value="accept"' in page
    assert f'name="v{admitted}" value="force"' not in page, "force on an admitted entry is a gate bypass"
    refused = entries["rejected_guard"]["index"]
    assert f'name="v{refused}" value="force"' in page
    assert f'name="v{refused}" value="accept"' not in page


def test_a_line_decided_on_one_episode_is_hidden_on_every_other(tmp_path, monkeypatch):
    """The opening song is 24 episodes of the same question. mux has treated a stored
    verdict as settled since [S-6]; the page was the one place that did not, so judging it
    on E01 bought nothing on E02."""
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    monkeypatch.setattr(review_server.decisions, "show_for", lambda p, *a, **k: "One Pace")
    stems = [_triage_episode(tmp_path, n) for n in ("e01", "e02")]

    e01 = review_server.handle_episode(stems[0])["entries"]
    # By INDEX, which addresses the jsonl row -- not by display position, which the triage
    # sort reorders. Picking the deletion deliberately: it is the class no gate can see.
    target = next(e for e in e01 if "flame fruit" in e["proposed_text"])
    before = len(review_server.handle_episode(stems[1])["entries"])

    review_server.handle_decide_batch(stems[0], [{"index": target["index"], "verdict": "reject"}])
    after = review_server.handle_episode(stems[1])["entries"]

    assert len(after) == before - 1, "the same line, decided next door, is no longer asked"
    assert all("flame fruit" not in e["proposed_text"] for e in after)
    assert review_server.handle_episode(stems[1])["settled_elsewhere"] == 1, "and the page says so"
    idx = {e["stem"]: e for e in review_server.handle_index()["episodes"]}
    assert idx[stems[1]]["admitted"] == before - 1, "and the index count agrees with the page"


def test_deciding_a_repeated_line_without_line_start_records_every_occurrence(tmp_path, monkeypatch):
    """S3: the review page sends no line_start for ordinary verdicts, and repair dedupes a
    repeated line into ONE queue row with source_start at the first card. Ruling once must
    record one scoped entry for every remaining occurrence, not only the first."""
    stem = str(tmp_path / "ep_repeat_decide")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump(
            [
                {"start": 0.0, "end": 2.0, "text": "I saw spondum"},
                {"start": 5.0, "end": 7.0, "text": "I saw spondum"},
            ],
            f,
        )
    unresolved.record(
        stem, "repair_applied", "accepted", original_text="I saw spondum", proposed_text="I saw Spandam", source_start=0.0
    )
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")

    entry = review_server.handle_episode(stem)["entries"][0]
    res = review_server.handle_decide(stem, entry["index"], "accept")

    assert res.get("saved") is True, res
    store = decisions.load("Show", str(tmp_path))
    entries = [
        d
        for d in store["decisions"]
        if d.get("orig") == decisions.key("I saw spondum")
        and d.get("proposed") == decisions.key("I saw Spandam")
        and d.get("episode") == stem
    ]
    assert sorted(d.get("line_start") for d in entries) == [0.0, 5.0]
    assert {d.get("verdict") for d in entries} == {"accept"}


def test_a_shared_ruling_records_every_listed_episode_and_occurrence_only(tmp_path, monkeypatch):
    """I4: a Shared lines ruling writes scoped entries for every episode and occurrence the
    shared list shows, and for no episode it does not list. Listed queue rows are resolved
    so a rebuild's own-queue gate accepts those scoped entries."""
    orig, prop = "running forever Let's go", "Running forever. Let's go."
    stems = []
    for name, starts in (("e01", [100.0, 200.0]), ("e02", [100.0]), ("e03", [100.0])):
        stem = str(tmp_path / name)
        with open(stem + ".dubtitles.conf.json", "w") as f:
            json.dump([{"start": s, "end": s + 2.0, "text": orig} for s in starts], f)
        unresolved.record(stem, "repair_applied", "accepted", original_text=orig, proposed_text=prop, source_start=starts[0])
        stems.append(stem)
    unlisted = str(tmp_path / "e04")
    with open(unlisted + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 100.0, "end": 102.0, "text": orig}], f)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "known_stems", lambda: [*stems, unlisted])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")

    row = review_server.handle_shared()["pairs"][0]
    res = review_server.handle_shared_decide([{"id": row["id"], "verdict": "accept"}])

    assert res["saved"] == 1 and not res["errors"], res
    store = decisions.load("Show", str(tmp_path))
    entries = [
        d
        for d in store["decisions"]
        if d.get("orig") == decisions.key(orig) and d.get("proposed") == decisions.key(prop) and d.get("verdict") == "accept"
    ]
    by_ep = {}
    for d in entries:
        by_ep.setdefault(d.get("episode"), []).append(d.get("line_start"))
    assert set(by_ep) == set(stems), "every listed episode gets scoped entries, and only those"
    assert sorted(by_ep[stems[0]]) == [100.0, 200.0], "every occurrence in a listed episode is covered"
    assert sorted(by_ep[stems[1]]) == [100.0]
    assert sorted(by_ep[stems[2]]) == [100.0]
    assert unlisted not in by_ep
    for stem in stems:
        assert all(e.get("resolved") is True for e in unresolved.items(stem)), "listed queue rows resolve"


def _shared_library(tmp_path):
    """Three episodes sharing an opening-song line, each with one line of its own."""
    song = ("running forever Let's go along with curiosity", "Running forever. Let's go along with curiosity.")
    stems = []
    for i, name in enumerate(("e01", "e02", "e03")):
        own = (f"line {i} as heard", f"Line {i} as heard.")
        stem = str(tmp_path / name)
        with open(stem + ".dubtitles.conf.json", "w") as f:
            json.dump([{"start": 100.0, "end": 102.0, "text": song[0]}, {"start": 300.0, "end": 302.0, "text": own[0]}], f)
        for o, p in (song, own):
            unresolved.record(stem, "repair_applied", "accepted", original_text=o, proposed_text=p)
        stems.append(stem)
    return stems


def test_shared_lists_each_repeated_line_once_with_its_episode_count(tmp_path, monkeypatch):
    """One question, asked once. The opening song is the same repair in 24 episodes, and
    reading it 24 times is 23 decisions that carry no information."""
    _shared_library(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")

    rows = review_server.handle_shared()["pairs"]

    assert len(rows) == 1, "only lines in MORE than one episode -- the rest belong to their episode"
    assert rows[0]["episodes"] == 3
    assert rows[0]["proposed_text"].startswith("Running forever.")
    assert rows[0]["risk"] == "punctuation" and rows[0]["offered"] == ["accept", "reject", "correct"]
    assert rows[0]["id"] and rows[0]["id"] == review_server.handle_shared()["pairs"][0]["id"], (
        "a stable handle the client sends back, so raw text never has to be trusted"
    )


def test_deciding_a_shared_line_clears_it_from_every_episode(tmp_path, monkeypatch):
    """The whole point, and it needs no write to any queue file: the verdict is show-wide,
    and unresolved.undecided already hides a settled line wherever it appears."""
    stems = _shared_library(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    assert [len(review_server.handle_episode(s)["entries"]) for s in stems] == [2, 2, 2]

    res = review_server.handle_shared_decide([{"id": review_server.handle_shared()["pairs"][0]["id"], "verdict": "accept"}])

    assert res["saved"] == 1 and not res["errors"]
    assert [len(review_server.handle_episode(s)["entries"]) for s in stems] == [1, 1, 1], "gone from all three"
    assert review_server.handle_shared()["pairs"] == [], "and off the shared page too"


def test_a_shared_verdict_is_refused_for_a_pair_that_is_not_on_the_list(tmp_path, monkeypatch):
    """The client sends an INDEX into a list the server recomputes, never the text itself.
    A client is not a trust boundary, and accepting raw text here would let it write a
    decision for any line in the show -- including one nobody was ever shown."""
    _shared_library(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")

    real = review_server.handle_shared()["pairs"][0]["id"]
    res = review_server.handle_shared_decide([{"id": "0" * 16, "verdict": "accept"}, {"id": real, "verdict": "force"}])

    assert res["saved"] == 0
    assert {e["id"] for e in res["errors"]} == {"0" * 16, real}
    assert "not offered" in [e["error"] for e in res["errors"] if e["id"] == real][0], (
        "force on an admitted repair is a gate bypass here exactly as it is on an episode page"
    )


def _two_shared_pairs(tmp_path, monkeypatch):
    """Two episodes that each hold the shared pairs A and B (Sol's F1 fixture)."""
    pairs = [("A harmless line", "A corrected line"), ("B harmless line", "B WRONG line")]
    for name in ("e01", "e02"):
        stem = str(tmp_path / name)
        with open(stem + ".dubtitles.conf.json", "w") as f:
            json.dump([{"start": 100.0, "end": 102.0, "text": o} for o, _ in pairs], f)
        for o, p in pairs:
            unresolved.record(stem, "repair_applied", "accepted", original_text=o, proposed_text=p)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "S")
    return pairs


def test_a_stale_tab_is_refused_and_never_approves_a_different_pair(tmp_path, monkeypatch):
    """Two tabs load the page with A first. Tab one decides A; tab two, still showing A, decides A too. By index, B had become
    row 0 and the second verdict approved B's WRONG line. By stable id it is refused as stale."""
    pairs = _two_shared_pairs(tmp_path, monkeypatch)
    shown = review_server.handle_shared()["pairs"]
    a = next(r for r in shown if r["original_text"] == pairs[0][0])
    first = review_server.handle_shared_decide([{"id": a["id"], "verdict": "reject"}])
    stale = review_server.handle_shared_decide([{"id": a["id"], "verdict": "accept"}])
    store = review_server.decisions.load("S", str(tmp_path))
    assert first["saved"] == 1 and not first["errors"]
    assert stale["saved"] == 0 and "stale" in stale["errors"][0]["error"]
    assert review_server.decisions.lookup(store, *pairs[1]) is None, "B was never shown to tab two and is not decided"
    assert review_server.decisions.lookup(store, *pairs[0])["verdict"] == "reject"


def test_ids_do_not_move_when_another_pair_is_decided(tmp_path, monkeypatch):
    pairs = _two_shared_pairs(tmp_path, monkeypatch)
    before = {r["original_text"]: r["id"] for r in review_server.handle_shared()["pairs"]}
    review_server.handle_shared_decide([{"id": before[pairs[0][0]], "verdict": "reject"}])
    after = {r["original_text"]: r["id"] for r in review_server.handle_shared()["pairs"]}
    assert after == {pairs[1][0]: before[pairs[1][0]]}


def test_an_index_only_verdict_is_refused(tmp_path, monkeypatch):
    """The old protocol sent a list offset, which stops meaning anything the moment the list changes."""
    _two_shared_pairs(tmp_path, monkeypatch)
    res = review_server.handle_shared_decide([{"pair": 0, "verdict": "accept"}])
    assert res["saved"] == 0 and res["errors"]
    assert review_server.decisions.load("S", str(tmp_path)).get("decisions", []) == []


def test_the_shared_page_submits_ids_not_offsets(tmp_path, monkeypatch):
    _two_shared_pairs(tmp_path, monkeypatch)
    page = review_server.render_shared()
    row = review_server.handle_shared()["pairs"][0]
    assert f'name="p{row["id"]}"' in page and "id:r.name.slice(1)" in page


def test_the_shared_route_is_gated_like_every_other_write(tmp_path, monkeypatch):
    """Reads are open and writes are not, the same split the rest of the surface makes."""
    monkeypatch.setenv("REVIEW_TOKEN", "sekrit")
    assert review_server.route("POST", "/api/shared", {"decisions": []}, None)[0] == 401
    assert review_server.route("GET", "/api/shared", {}, "sekrit")[0] == 200, "GET /api/shared requires token"


def test_the_shared_page_renders_one_row_per_line_with_its_count(tmp_path, monkeypatch):
    """Radios and a Save, like an episode page -- and no Apply: a shared verdict spans
    episodes, and re-muxing is a per-episode act with a per-episode cost."""
    _shared_library(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")

    page = review_server.render_shared()

    assert "in 3 episodes" in page
    sid = review_server.handle_shared()["pairs"][0]["id"]
    assert f'name="p{sid}" value="accept"' in page and f'name="p{sid}" value="force"' not in page
    assert 'id="save"' in page and 'id="apply"' not in page


def test_the_stem_cache_outlives_the_walk_that_fills_it(tmp_path, monkeypatch):
    """A cache that expires faster than its own refresh is not a cache.

    Measured on the live library 2026-08-28: known_stems() takes 297s over 989 episodes on a
    network mount, against a 30s TTL — so every request re-walked the whole media tree and
    the cache had never once been hit. The TTL cannot be a constant when the cost it is
    hiding is a property of someone else's filesystem."""
    walks = []
    clock = {"t": 1000.0}
    real_walk = os.walk

    def slow_walk(root):
        walks.append(root)
        clock["t"] += 300.0  # what the live library actually costs
        return real_walk(root)

    stem = str(tmp_path / "ep")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "x"}], f)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(os, "walk", slow_walk)

    assert review_server.known_stems() == [stem]
    clock["t"] += 60.0  # twice the old TTL later
    assert review_server.known_stems() == [stem]

    assert len(walks) == 1, "a 300s walk must not be redone a minute later"
    assert review_server._stems_ttl(300.0) > 300.0, "the list outlives the cost of rebuilding it"
    assert review_server._stems_ttl(0.01) == review_server.STEMS_TTL, "a fast mount keeps the short TTL"


def test_the_index_reads_each_queue_once_per_walk_not_once_per_request(tmp_path, monkeypatch):
    """Validating the cache must not cost what the cache saves.

    The first version of this stat-ed both files per episode to check freshness. Measured on
    the live library that was 176s -- 989 episodes x 2 stats x ~90ms, almost exactly the
    read it replaced. On this mount ANY per-episode filesystem touch costs the same, so the
    queue cache is tied to the walk that discovered the episodes instead: filled once,
    dropped when that walk is redone."""
    [_triage_episode(tmp_path, n) for n in ("e01", "e02")]
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    # Counts every TOUCH, not just every read: a stat is what the previous version used to
    # check freshness, and on the live mount it cost the same as the read it was avoiding.
    touched = []
    real_stat, real_open = os.stat, open

    def watch(fn):
        def wrapped(path, *a, **k):
            if str(tmp_path) in str(path):
                touched.append(str(path))
            return fn(path, *a, **k)

        return wrapped

    review_server.handle_index()
    monkeypatch.setattr(os, "stat", watch(real_stat))
    monkeypatch.setattr("builtins.open", watch(real_open))

    review_server.handle_index()
    review_server.handle_shared()

    assert touched == [], f"a warm pass must not touch the media tree at all, but hit {touched[:3]}"


def test_a_fresh_walk_drops_the_queue_cache_with_it(tmp_path, monkeypatch):
    """The counterpart. Nothing else expires the queue entries, so if the walk did not clear
    them a re-repaired episode would keep its old queue until the container restarted."""
    _triage_episode(tmp_path, "e01")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "STEMS_TTL", 0.0)
    monkeypatch.setattr(review_server, "STEMS_TTL_FACTOR", 0.0)
    review_server.handle_index()
    assert review_server._QUEUE_CACHE

    review_server.known_stems()

    assert review_server._QUEUE_CACHE == {}, "the two caches are filled together and die together"


def test_deciding_re_reads_that_episode_and_leaves_the_rest_cached(tmp_path, monkeypatch):
    """A write is the one thing that changes a queue file, and the writer knows which one.
    Dropping the whole cache would make every save cost a full library walk -- precisely
    when the reviewer is working."""
    stems = [_triage_episode(tmp_path, n) for n in ("e01", "e02")]
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (float("inf"), stems))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    review_server.handle_index()
    target = next(e for e in review_server.handle_episode(stems[0])["entries"] if "flame fruit" in e["proposed_text"])
    reads = []
    real = unresolved.items
    monkeypatch.setattr(unresolved, "items", lambda s: (reads.append(s), real(s))[1])

    review_server.handle_decide_batch(stems[0], [{"index": target["index"], "verdict": "reject"}])
    review_server.handle_index()

    assert stems[1] not in reads, "the untouched episode stays cached"
    assert stems[0] in reads, "and the one that was written to is read again"


def test_a_verdict_is_visible_immediately_despite_the_queue_cache(tmp_path, monkeypatch):
    """The cache keys on the QUEUE file, and a verdict also writes the decisions store —
    a second file it does not watch. Saving must not leave the reviewer looking at a line
    they just settled, so the store is consulted outside the cache, every time."""
    stems = [_triage_episode(tmp_path, n) for n in ("e01", "e02")]
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")
    before = len(review_server.handle_episode(stems[1])["entries"])
    target = next(e for e in review_server.handle_episode(stems[0])["entries"] if "flame fruit" in e["proposed_text"])

    review_server.handle_decide_batch(stems[0], [{"index": target["index"], "verdict": "reject"}])

    assert len(review_server.handle_episode(stems[1])["entries"]) == before - 1, (
        "the sibling episode's queue file did not change, but the answer did"
    )


def test_warm_cache_fills_both_caches_so_the_first_request_does_not_pay_for_them(tmp_path, monkeypatch):
    """The walk is unavoidable once; who waits for it is a choice.

    Measured on the live library: a cold index took over 900s and the reviewer was the one
    sitting in front of it, after every deploy. Doing it at startup instead costs the
    container a few minutes it has anyway and hands the page over ready."""
    stems = [_triage_episode(tmp_path, n) for n in ("e01", "e02")]
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})

    review_server.warm_cache()

    assert sorted(review_server._QUEUE_CACHE) == sorted(stems), "every episode's queue, read once"
    touched = []
    real_open = open

    def watch(path, *a, **k):
        if str(tmp_path) in str(path):
            touched.append(str(path))
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", watch)
    review_server.handle_index()

    assert touched == [], "so the first real request reads nothing"


def test_warm_cache_never_raises(tmp_path, monkeypatch):
    """It runs on a background thread at startup. A media tree that is not mounted yet must
    delay the first page, never take the server down with it."""
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path / "not-mounted")])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "known_stems", lambda **_: (_ for _ in ()).throw(OSError("mount went away")))

    review_server.warm_cache()  # must not propagate


def test_next_warm_delay_re_warms_before_the_current_cache_expires(monkeypatch):
    """Reported live 2026-09-01: warm_cache() only ever ran once, at server startup.
    Measured on the real 968-episode library: the stems TTL (STEMS_TTL_FACTOR=20 against a
    16.82s walk) expires in ~336s, but nothing re-warmed the cache after that -- so every
    request landing after the FIRST five minutes of the container's life paid the full cold
    cost again (measured live: 115-157s), not just the very first request after a deploy.
    The delay must land BEFORE the tracked expiry, not after it -- the gap between expiry
    and refresh is exactly the window a real request could still land cold in."""
    now = 1_000_000.0
    stems_cache = (now + 336.4, ["a", "b"])  # matches the real measured expiry above

    delay = review_server._next_warm_delay(stems_cache, now)

    assert delay < 336.4, "must fire before the tracked cache actually expires"
    assert now + delay < stems_cache[0], "the re-warm must land inside the still-valid window"


def test_next_warm_delay_falls_back_to_stems_ttl_with_no_cache_yet(monkeypatch):
    """The very first call, or a walk that just failed, leaves no expiry to read -- must
    still produce a sane, bounded delay rather than raising or looping immediately."""
    delay = review_server._next_warm_delay(None, 1_000_000.0)

    assert 0 < delay <= review_server.STEMS_TTL


def test_next_warm_delay_is_floored_against_a_fast_walks_short_ttl(monkeypatch):
    """Found live 2026-09-01: _stems_ttl() scales the cache's OWN lifetime to how long its
    walk took, so a walk that happens to land fast (real NFS latency varies, especially
    while merge_pass concurrently muxes multi-GB files on the same mount) gets assigned a
    short TTL -- which schedules another re-warm soon, which if ALSO fast keeps
    compounding. Observed live as a burst of "cache warm ... in 0s" lines seconds apart. An
    expiry just barely in the future (a fast walk's own short TTL) must not produce a delay
    anywhere near that short -- it must floor at STEMS_TTL, the codebase's own answer to
    "the shortest sane cache lifetime", the same floor _stems_ttl() itself already uses."""
    now = 1_000_000.0
    stems_cache = (now + 2.0, ["a"])  # a fast walk's own tiny self-assigned TTL

    delay = review_server._next_warm_delay(stems_cache, now)

    assert delay >= review_server.STEMS_TTL, "must not compound into a tight loop"


def test_an_entry_carries_the_cards_either_side_of_it(tmp_path, monkeypatch):
    """A card is not a sentence -- reflow splits on duration and line length, so a queued
    line routinely starts or ends mid-clause and the reviewer cannot tell whether a repair
    fits the sentence it belongs to. The page gets the neighbours so they can.

    The break this catches: drop the context off _decorate and every entry is judged on one
    fragment again."""
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    stem = _episode(tmp_path)
    out = review_server.handle_episode(stem)

    by_orig = {e["original_text"]: e for e in out["entries"]}
    mid = by_orig["the ship sailed"]  # _CARDS[1] -- a neighbour on each side
    assert mid["context"] == [{"start": 2.0, "before": ["I saw spondum"], "after": ["he went thataway"]}]

    first = by_orig["I saw spondum"]  # _CARDS[0] -- nothing before it
    assert first["context"] == [{"start": 0.0, "before": [], "after": ["the ship sailed"]}]


def test_the_episode_page_renders_the_surrounding_cards(tmp_path, monkeypatch):
    """Carrying the context in the JSON is not enough -- the reviewer reads the HTML. Text
    is escaped like every other field on this page.

    The break this catches: add the field to _decorate but never render it, and the feature
    is invisible to the only person it is for."""
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    stem = _episode(tmp_path)
    html_out = review_server.render_page(stem)

    assert "he went thataway" in html_out, "the following card must reach the page"
    assert "ctx" in html_out, "and be marked up so it can be styled apart from the entry itself"


def test_the_episode_page_offers_client_side_sort_modes_with_risk_default(tmp_path, monkeypatch):
    """Risk-first remains the measured default, while chronological is the reviewer mode
    that permits one forward scrub. Queue order and longest-first are cheap extra views and
    make the control useful for debugging and long-card triage too."""
    stem = _triage_episode(tmp_path, "sort_modes")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))

    page = review_server.render_page(stem)

    assert '<select id="episode-sort">' in page
    assert '<option value="risk" selected>risk first</option>' in page
    assert '<option value="chronological">chronological</option>' in page
    assert '<option value="queue">queue order</option>' in page
    assert '<option value="longest">longest first</option>' in page
    assert "function sortEpisode" in page
    assert "localStorage" in page and "dubtitlerr_episode_sort" in page


def test_episode_sort_reorders_rows_without_changing_the_posted_index_set(tmp_path, monkeypatch):
    """The one thing sorting must never do: land a verdict on a different queue entry.

    A verdict posts the JSONL row number, carried in each radio's name. `_triage_episode`
    queues WORST LAST on purpose, so risk-first display order is the REVERSE of the stored
    order -- which makes this checkable without a JS runtime. If the names were ever
    generated from the display position (an `enumerate` over the sorted rows) they would
    read 0,1,2 down the page; because they come from the stored index they read 2,1,0.

    Breaks the moment radio names are derived from position rather than from `e["index"]`,
    which is exactly the regression that would silently misfile a reviewer's decision.

    The client-side reorder itself cannot be executed here -- there is no JS runtime in this
    suite and adding one for this is not worth it -- so what is pinned instead is that the
    names are position-INDEPENDENT at the source, plus that the handler only moves existing
    nodes and never re-requests the page."""
    import re

    stem = _triage_episode(tmp_path, "sort_identity")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    page = review_server.render_page(stem)

    rows = re.findall(r'data-index="(\d+)".*?name="v(\d+)"', page, re.S)
    assert rows, "no queue rows rendered"
    assert all(dom == radio for dom, radio in rows), "a row's radio name must be its own stored index"

    displayed = [int(radio) for _dom, radio in rows]
    assert displayed == sorted(displayed, reverse=True), (
        "the fixture queues worst last, so risk-first display order must expose the stored "
        "indexes in reverse -- reading 0,1,.. would mean the names follow the page position"
    )
    assert set(displayed) == {0, 1, 2}, "every queued entry is still addressable exactly once"

    sort_body = page.split("function sortEpisode", 1)[1].split("async function post", 1)[0]
    assert "appendChild(row)" in sort_body, "reordering must move existing nodes"
    assert "fetch(" not in sort_body and "location.reload" not in sort_body, "no round trip"
    assert "name.slice(1)" in page, "posted indexes come from stable radio names, not visual position"


def test_shared_page_keeps_most_repeated_default_and_offers_risk_sort(tmp_path, monkeypatch):
    """Shared lines keep their measured most-repeated-first default: one decision clears the
    most duplicate questions. Risk-first is available when the reviewer wants to audit the
    dangerous word changes instead."""
    _shared_library(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "One Pace")

    page = review_server.render_shared()

    assert '<select id="shared-sort">' in page
    assert '<option value="repeated" selected>most repeated first</option>' in page
    assert '<option value="risk">risk first</option>' in page
    assert "function sortShared" in page
    assert "localStorage" in page and "dubtitlerr_shared_sort" in page


def test_shared_lines_are_grouped_by_show(tmp_path, monkeypatch):
    """Reported 2026-09-01: shared lines from every show rendered as one flat, interleaved
    list with the show name buried in small text per row -- a reviewer working through one
    show's shared lines had no way to see them apart from another's without reading every
    row. handle_shared()'s own identity key already scopes a group to one show
    (`groups.setdefault((show, ...))`); the page just never reflected that. Matches the
    <details class=show> convention the episode index already uses for exactly this job."""
    song_a = ("running forever curiosity", "Running forever. Curiosity.")
    song_b = ("we are the pirates of the sea", "We are the pirates of the sea!")
    for show, song in (("Show A", song_a), ("Show B", song_b)):
        d = tmp_path / show
        d.mkdir()
        for name in ("ep1", "ep2"):
            stem = str(d / name)
            with open(stem + ".dubtitles.conf.json", "w") as f:
                json.dump([{"start": 0.0, "end": 2.0, "text": song[0]}], f)
            unresolved.record(stem, "repair_applied", "accepted", original_text=song[0], proposed_text=song[1])
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", (0.0, []))
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "show_for", lambda s: "Show A" if str(tmp_path / "Show A") in s else "Show B")

    page = review_server.render_shared()

    assert page.count("<details class=show") == 2, "one group per show, not a flat interleaved list"
    blocks = page.split("<details class=show")[1:]
    a_block = next(b for b in blocks if "Show A" in b.split("</summary>")[0])
    b_block = next(b for b in blocks if "Show B" in b.split("</summary>")[0])
    assert "Running forever" in a_block and "pirates" not in a_block, "Show A's group must not leak Show B's line"
    assert "pirates" in b_block and "Running forever" not in b_block, "Show B's group must not leak Show A's line"


def test_every_queued_row_offers_a_way_to_clear_its_verdict(tmp_path, monkeypatch):
    """A radio group cannot be un-set by clicking, so a reviewer who picks one and THEN
    realises they need to check the timestamp has no way back to undecided -- they either
    save a verdict they are not sure of, or reload and lose the rest of the page.

    `chosen()` already submits only `:checked` rows, so clearing a row is enough to take it
    out of the batch; the missing piece is the control. One per row, not one for the page:
    the reviewer is undoing a single line, not abandoning the episode."""
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    entries = review_server.handle_episode(stem)["entries"]
    page = review_server.render_page(stem)

    assert page.count('class="clear"') == len(entries), "one clear control per queued row"
    for e in entries:
        assert f'data-clear="v{e["index"]}"' in page, f"row {e['index']} has no clear control"


def test_healthz_ok_on_a_fresh_heartbeat(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(
        last_sweep_start=time.time() - 100,
        last_sweep_end=time.time() - 10,
        roots_readable=True,
        order_file_present=True,
    )

    status, payload = review_server.handle_healthz()

    assert (status, payload) == (200, {"ok": True})


def test_healthz_stale_after_3x_rescan_interval(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    monkeypatch.setenv("RESCAN_INTERVAL", "100")
    common.heartbeat(
        last_sweep_start=time.time() - 1000,
        last_sweep_end=time.time() - 301,
        roots_readable=True,
        order_file_present=True,
    )

    status, payload = review_server.handle_healthz()

    assert status == 503
    assert payload["ok"] is False
    assert any(r.startswith("stale: last sweep ended") for r in payload["reasons"])
    assert "/" not in __import__("json").dumps(payload), "no filesystem path may leak through /healthz"


def test_healthz_recent_sweep_start_does_not_rescue_a_stale_sweep_end(tmp_path, monkeypatch):
    """last_sweep_start alone proves nothing: it is written once, when the pass starts. A sign of life is alive_at, which the
    loop keeps writing for as long as it works (see the next tests)."""
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    monkeypatch.setenv("RESCAN_INTERVAL", "100")
    common.heartbeat(
        last_sweep_start=time.time() - 5,
        last_sweep_end=time.time() - 301,
        roots_readable=True,
        order_file_present=True,
    )

    status, _ = review_server.handle_healthz()

    assert status == 503


def _hb(tmp_path, monkeypatch, **fields):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    monkeypatch.setenv("RESCAN_INTERVAL", "100")
    common.heartbeat(roots_readable=True, order_file_present=True, **fields)
    return review_server.handle_healthz()


def test_healthz_a_recent_alive_at_rescues_a_stale_sweep_end(tmp_path, monkeypatch):
    # a closed schedule window longer than 3 x RESCAN_INTERVAL: the last sweep ended long ago, the loop still checks the window
    now = time.time()
    assert _hb(tmp_path, monkeypatch, last_sweep_end=now - 5000, alive_at=now - 30) == (200, {"ok": True})


def test_healthz_a_long_first_pass_is_healthy_while_alive_at_moves(tmp_path, monkeypatch):
    # no sweep has ever completed (a first sweep of a large library), but the builder is working
    now = time.time()
    assert _hb(tmp_path, monkeypatch, last_sweep_start=now - 86400, alive_at=now - 30) == (200, {"ok": True})


def test_healthz_is_503_when_both_last_sweep_end_and_alive_at_are_stale(tmp_path, monkeypatch):
    now = time.time()
    status, payload = _hb(tmp_path, monkeypatch, last_sweep_end=now - 5000, alive_at=now - 400)
    assert status == 503
    assert payload["reasons"][0].startswith("stale: no sign of life for ")
    assert "/" not in __import__("json").dumps(payload)


def test_healthz_a_recent_sweep_end_still_counts_without_alive_at(tmp_path, monkeypatch):
    # an older builder that never wrote alive_at: today's rule on last_sweep_end
    now = time.time()
    assert _hb(tmp_path, monkeypatch, last_sweep_end=now - 10) == (200, {"ok": True})
    status, payload = _hb(tmp_path, monkeypatch, last_sweep_end=now - 400)
    assert status == 503 and payload["reasons"][0].startswith("stale: last sweep ended ")


def test_healthz_an_unreadable_alive_at_is_ignored_not_trusted(tmp_path, monkeypatch):
    now = time.time()
    status, _ = _hb(tmp_path, monkeypatch, last_sweep_end=now - 5000, alive_at="soon")
    assert status == 503
    status, _ = _hb(tmp_path, monkeypatch, last_sweep_end=now - 5000, alive_at=True)
    assert status == 503


def test_healthz_alive_at_does_not_hide_an_unreadable_root_or_a_missing_order_file(tmp_path, monkeypatch):
    now = time.time()
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(alive_at=now, roots_readable=False, order_file_present=False)
    status, payload = review_server.handle_healthz()
    assert status == 503
    assert "roots_readable is false" in payload["reasons"] and "order_file_present is false" in payload["reasons"]


def test_healthz_roots_unreadable(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(
        last_sweep_start=time.time(),
        last_sweep_end=time.time(),
        roots_readable=False,
        order_file_present=True,
    )

    status, payload = review_server.handle_healthz()

    assert status == 503
    assert "roots_readable is false" in payload["reasons"]


def test_healthz_order_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(
        last_sweep_start=time.time(),
        last_sweep_end=time.time(),
        roots_readable=True,
        order_file_present=False,
    )

    status, payload = review_server.handle_healthz()

    assert status == 503
    assert "order_file_present is false" in payload["reasons"]


def test_healthz_missing_heartbeat_file(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "does-not-exist.json"))

    status, payload = review_server.handle_healthz()

    assert (status, payload) == (503, {"ok": False, "reasons": ["no heartbeat yet"]})


def test_healthz_never_shipped_no_sweep_completed_yet(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(last_sweep_start=time.time())  # no last_sweep_end at all

    status, payload = review_server.handle_healthz()

    assert status == 503
    assert "stale: no sweep has completed yet" in payload["reasons"]


def test_get_healthz_is_open_without_a_token(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(
        last_sweep_start=time.time(),
        last_sweep_end=time.time(),
        roots_readable=True,
        order_file_present=True,
    )

    wire = _Wire()
    h = wire.as_handler("/healthz")
    h.do_GET()

    assert wire.status == 200


def test_render_locked_shared_uses_the_shared_title():
    out = review_server.render_locked("shared")
    assert "Shared lines" in out
    assert "needs-token" in out


def test_get_index_without_a_token_shows_the_locked_shell_not_the_queue(tmp_path, monkeypatch):
    """Verified: handle_index() appends `{"stem": stem, "name": os.path.basename(stem),
    ...}` per episode with anything pending, and render_page renders that name into
    an <a href> -- so an unauthenticated GET / must never reach render_page() at all."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path, name="S01E01")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    wire = _Wire()
    h = wire.as_handler("/")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "needs-token" in body
    assert "S01E01" not in body


def test_get_index_with_the_cookie_shows_the_real_queue(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path, name="S01E01")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    tok = review_server.resolve_token(str(tmp_path))

    wire = _Wire()
    wire.headers["Cookie"] = f"dubtitlerr_token={tok}"
    h = wire.as_handler("/")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "needs-token" not in body
    assert "S01E01" in body


def test_get_index_with_the_header_also_shows_the_real_queue(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path, name="S01E01")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    tok = review_server.resolve_token(str(tmp_path))

    wire = _Wire()
    wire.headers[review_server.review_auth.API_KEY_HEADER] = tok
    h = wire.as_handler("/")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "S01E01" in body


def test_get_shared_without_a_token_shows_the_locked_shell(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    wire = _Wire()
    h = wire.as_handler("/shared")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "needs-token" in body
    assert 'id="shared-sort"' not in body, "the real shared page's sort control must not render"


def test_get_shared_with_the_cookie_shows_the_real_page(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    tok = review_server.resolve_token(str(tmp_path))

    wire = _Wire()
    wire.headers["Cookie"] = f"dubtitlerr_token={tok}"
    h = wire.as_handler("/shared")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "needs-token" not in body
    assert 'id="shared-sort"' in body


def test_get_healthz_is_never_gated_by_the_token(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "does-not-exist.json"))

    wire = _Wire()
    h = wire.as_handler("/healthz")
    h.do_GET()

    assert wire.status != 401


def test_review_auth_off_keeps_every_page_open_with_no_token(tmp_path, monkeypatch):
    """REVIEW_AUTH=off is sprint 010's contract for disabling auth entirely; this task
    must not add a second, cookie-shaped way to accidentally require one."""
    monkeypatch.setenv("REVIEW_AUTH", "off")
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    stem = _episode(tmp_path, name="S01E01")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    wire = _Wire()
    h = wire.as_handler("/")
    h.do_GET()
    body = wire.wfile.getvalue().decode()

    assert wire.status == 200
    assert "needs-token" not in body
    assert "S01E01" in body


def test_get_api_episodes_without_token_is_401_with_the_literal_body(tmp_path, monkeypatch):
    """review_auth.decide() gates GET the same as POST for every /api/* route -- route()
    is reached only from api paths (verified: do_GET serves /, /index.html and
    /shared directly, before route() is ever called), so this cannot affect those
    three paths or /healthz (Task 16)."""
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "known_stems", lambda: [])
    tok = review_server.resolve_token(str(tmp_path))

    wire = _Wire()
    h = wire.as_handler("/api/episodes")
    h.do_GET()
    assert wire.status == 401
    assert json.loads(wire.wfile.getvalue()) == {"error": "login required"}

    wire2 = _Wire()
    wire2.headers[review_server.review_auth.API_KEY_HEADER] = tok
    h2 = wire2.as_handler("/api/episodes")
    h2.do_GET()
    assert wire2.status == 200


def test_head_on_api_paths_is_gated_the_same_as_get():
    """No do_HEAD is defined (verified: Handler defines only do_GET and do_POST), so
    HEAD is exercised against route() directly -- the one function every method goes
    through. A future do_HEAD inherits the same gate for free."""
    assert review_server.route("HEAD", "/api/episodes", {}, None)[0] == 401
    assert review_server.route("HEAD", "/api/episodes", {}, "wrong")[0] == 401


def test_get_index_page_stays_open_without_a_token(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "known_stems", lambda: [])

    wire = _Wire()
    h = wire.as_handler("/")
    h.do_GET()
    assert wire.status == 200


def _strip_ts(stem):
    """Rewrite the queue the way an old build left it: entries with no ts."""
    entries = [{k: v for k, v in e.items() if k != "ts"} for e in unresolved.items(stem)]
    with open(unresolved.path_for(stem), "w") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")


def test_oldest_pending_at_is_the_earliest_entry_ts_among_the_undecided(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "busy")
    rows = unresolved.items(stem)
    rows[0]["ts"] = "2026-01-03T00:00:00Z"
    rows[1]["ts"] = "2026-01-02T00:00:00Z"  # rejected_guard: pending, the oldest
    rows[2]["ts"] = "2026-01-04T00:00:00Z"
    rows[3]["ts"] = "2025-12-01T00:00:00Z"  # llm_empty is not a primary reason: not counted
    with open(unresolved.path_for(stem), "w") as f:
        for e in rows:
            f.write(json.dumps(e) + "\n")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] == "2026-01-02T00:00:00Z"


def test_oldest_pending_at_ignores_a_decided_entry(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "busy")
    rows = unresolved.items(stem)
    stamps = ("2026-01-05T00:00:00Z", "2026-01-01T00:00:00Z", "2026-01-06T00:00:00Z", "2026-01-07T00:00:00Z")
    for e, ts in zip(rows, stamps, strict=False):
        e["ts"] = ts
    rows[1]["resolved"] = True  # the oldest is settled
    with open(unresolved.path_for(stem), "w") as f:
        for e in rows:
            f.write(json.dumps(e) + "\n")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] == "2026-01-05T00:00:00Z"


def test_oldest_pending_at_falls_back_to_the_sidecar_mtime_when_no_entry_has_a_ts(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "busy")
    _strip_ts(stem)
    os.utime(unresolved.path_for(stem), (1_700_000_000, 1_700_000_000))
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] == "2023-11-14T22:13:20Z"


def test_oldest_pending_at_is_null_when_there_is_no_ts_and_the_file_cannot_be_stat(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "busy")
    _strip_ts(stem)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(review_server.os.path, "getmtime", lambda p: (_ for _ in ()).throw(OSError("gone")))

    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] is None


def test_forget_drops_the_cached_mtime_with_the_cached_queue(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "busy")
    _strip_ts(stem)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    os.utime(unresolved.path_for(stem), (1_700_000_000, 1_700_000_000))
    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] == "2023-11-14T22:13:20Z"

    os.utime(unresolved.path_for(stem), (1_800_000_000, 1_800_000_000))
    review_server.forget(stem)

    assert review_server.handle_index()["episodes"][0]["oldest_pending_at"] == "2027-01-15T08:00:00Z"


def test_a_fresh_walk_drops_the_cached_mtime_too(tmp_path, monkeypatch):
    _triage_episode(tmp_path, "e01")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    monkeypatch.setattr(review_server, "STEMS_TTL", 0.0)
    monkeypatch.setattr(review_server, "STEMS_TTL_FACTOR", 0.0)
    stem = review_server.known_stems()[0]
    _strip_ts(stem)
    review_server.queue_written_at(stem)
    assert review_server._QUEUE_MTIME

    review_server.known_stems()

    assert review_server._QUEUE_MTIME == {}


def _shows_route(tmp_path, monkeypatch, root):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setenv("ANIME_ROOT", str(root))
    return review_server.route("GET", "/api/shows", {}, review_server.resolve_token(str(tmp_path)))


def test_api_shows_lists_only_directories_the_run_validator_accepts(tmp_path, monkeypatch):
    import review_requests

    root = tmp_path / "lib"
    for name in ("Frieren", "Bleach", "a..b"):
        (root / name / "Season 1").mkdir(parents=True)
    (root / "notes.txt").write_text("x")
    (root / "linked").symlink_to(tmp_path)
    (root / "alias").symlink_to(root / "Bleach")  # inside the root, but a link: not followed
    for name in (".hidden", "@eaDir", "lost+found"):
        (root / name).mkdir()

    status, body = _shows_route(tmp_path, monkeypatch, root)

    assert status == 200
    assert body == {"shows": ["Bleach", "Frieren"]}
    for s in body["shows"]:
        review_requests.validate({"show": s}, anime_root=str(root))


def test_api_shows_requires_the_token(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setenv("ANIME_ROOT", str(tmp_path))
    assert review_server.route("GET", "/api/shows", {}, None)[0] == 401


def test_api_shows_is_empty_when_the_root_is_missing(tmp_path, monkeypatch):
    assert _shows_route(tmp_path, monkeypatch, tmp_path / "nope") == (200, {"shows": []})


@pytest.mark.parametrize("kind", ["store", "directory"])
def test_apply_refuses_a_store_that_looks_absent_but_is_unreadable(tmp_path, monkeypatch, kind):
    root, stem = _applyable_episode(tmp_path)
    ddir = tmp_path / "decisions"
    if kind == "store":
        ddir.mkdir()
        os.symlink("Frieren.json", ddir / "Frieren.json")
    else:
        os.symlink("decisions", ddir)
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    monkeypatch.setattr(decisions, "show_for", lambda *a, **k: "Frieren")

    res = review_server.handle_apply(stem)

    assert "decision store" in res.get("error", ""), res
    assert not os.path.exists(stem + ".eng.dubtitles.srt")


def test_apply_still_runs_when_the_store_is_truly_absent(tmp_path, monkeypatch):
    root, stem = _applyable_episode(tmp_path)
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    monkeypatch.setattr(decisions, "show_for", lambda *a, **k: "Frieren")

    res = review_server.handle_apply(stem)

    assert not res.get("error") and res["changed"] == 0, res
