"""#393: the warm thread refreshes the library list before it expires, and a request never walks while it is doing so."""

import os
import threading
import time
import types

import pytest

import review_server
import unresolved


def _episode(root, name):
    stem = os.path.join(root, name)
    with open(stem + ".dubtitles.conf.json", "w", encoding="utf-8") as f:
        f.write('[{"start": 0.0, "end": 1.0, "text": "line"}]')
    unresolved.record(stem, "repair_applied", "accepted", original_text="line", proposed_text="lines")
    return stem


@pytest.fixture
def library(tmp_path, monkeypatch):
    root = str(tmp_path / "media")
    os.makedirs(root)
    monkeypatch.setattr(review_server, "ROOTS", [root])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    return root


@pytest.mark.parametrize(
    "walk_s,queue_s",
    [(16.82, 0.0), (1.0, 0.0), (1.0, 60.0), (16.82, 200.0)],
    ids=["slow-walk", "fast-walk", "fast-walk-slow-queues", "slow-walk-slow-queues"],
)
def test_the_list_never_expires_between_warm_refreshes(library, monkeypatch, walk_s, queue_s):
    _episode(library, "e01")
    clock = [1000.0]
    warming = threading.current_thread()
    between = [False]  # true once the first warm has finished
    expired, request_walks, stuck, warm_walks = [], [], [], []

    def probe():
        if review_server._STEMS_CACHE is None:
            return  # nothing to serve yet: a request can only wait for the first walk
        if between[0] and clock[0] >= review_server._STEMS_CACHE[0]:
            expired.append(clock[0])
        request = threading.Thread(target=review_server.known_stems, daemon=True)
        request.start()
        request.join(2)
        if request.is_alive():
            stuck.append(clock[0])

    def advance(seconds):
        while seconds > 0:
            step = min(1.0, seconds)
            clock[0] += step
            seconds -= step
            probe()

    real_walk, real_pending = os.walk, unresolved.pending

    def slow_walk(top, *args, **kwargs):
        if threading.current_thread() is warming:
            warm_walks.append(clock[0])
            advance(walk_s)
        else:
            request_walks.append(clock[0])
        return real_walk(top, *args, **kwargs)

    def slow_pending(stem, *args, **kwargs):
        if threading.current_thread() is warming:
            advance(queue_s)
        return real_pending(stem, *args, **kwargs)

    class Stop:
        cycles = 0

        def is_set(self):
            return False

        def wait(self, delay):
            between[0] = True
            Stop.cycles += 1
            if Stop.cycles > 4:
                return True
            advance(delay)
            return False

    monkeypatch.setattr(review_server.os, "walk", slow_walk)
    monkeypatch.setattr(review_server.unresolved, "pending", slow_pending)
    monkeypatch.setattr(review_server, "time", types.SimpleNamespace(monotonic=lambda: clock[0], time=time.time))

    review_server._warm_cache_forever(Stop())

    assert len(warm_walks) == 5, "every wake-up refreshes the list"
    assert not expired, f"the list was expired at {expired[:3]}"
    assert not request_walks and not stuck, "no request walked or waited, the first warm's queue reads included"
    # A new episode appears by the next walk: the queue reads delay it once, they are not multiplied into the list's lifetime.
    longest = review_server._stems_ttl(walk_s) + walk_s + queue_s + review_server.STEMS_TTL + review_server._WARM_MARGIN_S
    gaps = [b - a for a, b in zip(warm_walks, warm_walks[1:], strict=False)]
    assert max(gaps) <= longest, f"walks started {gaps} apart"


def test_a_request_is_served_the_old_list_while_a_slow_refresh_is_running(library, monkeypatch):
    stem = _episode(library, "e01")
    review_server.warm_cache()
    cache = review_server._STEMS_CACHE
    monkeypatch.setattr(review_server, "_STEMS_CACHE", review_server._StemsCache(0.0, cache[1], cache[2], cache.key))
    inside, release = threading.Event(), threading.Event()
    real_walk = os.walk

    def held_walk(top, *args, **kwargs):
        inside.set()
        assert release.wait(10)
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(review_server.os, "walk", held_walk)
    refresh = threading.Thread(target=review_server.warm_cache, daemon=True)
    refresh.start()
    try:
        assert inside.wait(10)
        served: list = []
        request = threading.Thread(target=lambda: served.append(review_server.known_stems()), daemon=True)
        request.start()
        request.join(2)
        assert served == [[stem]], "the request must not wait for, or repeat, the walk"
    finally:
        release.set()
        refresh.join(10)


def test_concurrent_requests_with_no_list_share_one_walk(library, monkeypatch):
    stem = _episode(library, "e01")
    walks, release = [], threading.Event()
    real_walk = os.walk

    def held_walk(top, *args, **kwargs):
        walks.append(top)
        release.wait(10)
        return real_walk(top, *args, **kwargs)

    monkeypatch.setattr(review_server.os, "walk", held_walk)
    results: list = []
    threads = [threading.Thread(target=lambda: results.append(review_server.known_stems()), daemon=True) for _ in range(4)]
    for thread in threads:
        thread.start()
    time.sleep(0.3)
    release.set()
    for thread in threads:
        thread.join(10)

    assert results == [[stem]] * 4
    assert len(walks) == 1


def test_a_write_during_a_refresh_is_not_overwritten_by_what_the_refresh_had_read(library, monkeypatch):
    first, second = _episode(library, "e01"), _episode(library, "e02")
    review_server.warm_cache()
    real_pending = unresolved.pending
    written = []

    def pending_with_a_write_midway(stem, *args, **kwargs):
        # The refresh has read e01 and is now reading e02: e01's queue changes under it.
        if stem == second and not written:
            written.append(True)
            unresolved.record(first, "repair_applied", "accepted", original_text="line", proposed_text="a newer row")
            review_server.forget(first)
        return real_pending(stem, *args, **kwargs)

    monkeypatch.setattr(review_server.unresolved, "pending", pending_with_a_write_midway)
    review_server.warm_cache()

    assert written
    assert "a newer row" in [e["proposed_text"] for e in review_server.open_entries(first)]
