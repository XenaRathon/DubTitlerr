"""#391: the episode list and the shared-lines list build each show's decided set once per request, not once per episode."""

import json
import os

import pytest

import decisions
import review_server
import unresolved


def _episode(root, show, number, lines=2):
    season = os.path.join(root, show, "Season 01")
    os.makedirs(season, exist_ok=True)
    stem = os.path.join(season, f"{show} - S01E{number:02d}")
    with open(stem + ".dubtitles.conf.json", "w", encoding="utf-8") as f:
        json.dump([{"start": i * 2.0, "end": i * 2.0 + 1.0, "text": f"line {i}"} for i in range(lines)], f)
    for i in range(lines):
        unresolved.record(stem, "repair_applied", "accepted", original_text=f"line {i}", proposed_text=f"fixed {i}")
    return stem


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = str(tmp_path / "media")
    for show in ("Alpha", "Beta"):
        for number in (1, 2, 3):
            _episode(root, show, number)
    ddir = str(tmp_path / "decisions")
    os.makedirs(ddir)
    # Settled for Alpha only: the same pair in Beta is still open.
    assert decisions.save({"decisions": [{"orig": "line 0", "proposed": "fixed 0", "verdict": "reject"}]}, "Alpha", ddir)
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", ddir)
    monkeypatch.setattr(review_server, "show_for", lambda stem: os.path.basename(os.path.dirname(os.path.dirname(stem))))
    monkeypatch.setattr(review_server, "ROOTS", [root])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})

    scans = []
    real = unresolved.undecided

    def counting(entries, store):
        if store:
            scans.append(len(entries))
        return real(entries, store)

    monkeypatch.setattr(review_server.unresolved, "undecided", counting)
    return scans


def test_the_episode_list_scans_each_show_store_once_and_counts_are_unchanged(library):
    episodes = review_server.handle_index()["episodes"]

    assert sorted((e["show"], e["pending"]) for e in episodes) == [("Alpha", 1)] * 3 + [("Beta", 2)] * 3
    assert len(library) <= 1, f"one scan for the one show that has verdicts, got {len(library)}"


def test_the_shared_list_scans_each_show_store_once_and_rows_are_unchanged(library):
    rows = review_server.handle_shared()["pairs"]

    assert sorted((r["show"], r["original_text"], r["episodes"]) for r in rows) == [
        ("Alpha", "line 1", 3),
        ("Beta", "line 0", 3),
        ("Beta", "line 1", 3),
    ]
    assert len(library) <= 1, f"one scan for the one show that has verdicts, got {len(library)}"
