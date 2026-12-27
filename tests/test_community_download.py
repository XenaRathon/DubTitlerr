"""Community glossary download: fixed-host fetch, preview, additive apply and failure safety.

No real network: every test serves its own index and entry bytes from a loopback HTTP server.
"""

import hashlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

import pytest

import community_glossary as cg
import decisions
import glossary_lock

SHOW = "Neon Harbor"
ENTRY_ID = "tvdb:42"
ENTRY_FILE = "Neon Harbor (2020) {tvdb-42}.json"


class _FakeServer:
    def __init__(self):
        self.routes = {}
        self.requests = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path = unquote(urlparse(self.path).path)
                owner.requests.append(path)
                spec = owner.routes.get(path)
                if spec is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status, headers, body = spec
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def put(self, path, body, status=200, headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.routes[path] = (status, headers or {"Content-Type": "application/json"}, body)

    def redirect(self, path, location):
        self.routes[path] = (302, {"Location": location}, b"")

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


@pytest.fixture
def server(monkeypatch):
    s = _FakeServer()
    monkeypatch.setattr(cg, "INDEX_URL", s.base + "/index.json")
    monkeypatch.setattr(cg, "RAW_BASE_URL", s.base + "/")
    yield s
    s.close()


@pytest.fixture
def gdir(tmp_path, monkeypatch):
    d = tmp_path / "glossaries"
    d.mkdir()
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(d))
    monkeypatch.setenv("GLOSSARY_LOCK_WAIT", "0")
    return d


def _raw(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def _entry(file=ENTRY_FILE, raw_bytes=None, **overrides):
    if raw_bytes is None:
        raw_bytes = _raw({"show": SHOW, "names": ["Nami"], "phrases": ["Gear Two"]})
    entry = {
        "id": ENTRY_ID,
        "slug": "neon-harbor-2020",
        "title": SHOW,
        "year": 2020,
        "tvdb": 42,
        "file": file,
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "scope": {"kind": "show"},
        "aliases": ["Neon Harbor (2020) {tvdb-42}"],
        "updated": "2026-12-24",
    }
    entry.update(overrides)
    return entry


def _index_bytes(entries, **overrides):
    doc = {"schema": 1, "generated": "2026-12-24", "entries": entries}
    doc.update(overrides)
    return _raw(doc)


def _serve_entry(server, entry, raw_bytes):
    server.put("/index.json", _index_bytes([entry]))
    server.put("/" + entry["file"], raw_bytes)


def _local_data():
    return {
        "show": SHOW,
        "names": ["Luffy", "Zoro"],
        "phrases": ["Gear Five"],
        "hard_fixes": {"zoro": "Roronoa Zoro", "sanji": "Vinsmoke Sanji"},
        "wiki": "https://local.fandom.com",
        "initial_prompt": "Local prompt",
        "verified": ["Luffy"],
        "flagged": {"Bad": "no-match"},
        "known": ["Zoro"],
        "acquired": {"Nami": "wiki"},
        "_curated": True,
        "unanchored_repair": True,
        "arc_tags": {"Luffy": ["1"]},
        "unknown_key": {"keep": True},
    }


def _shared_data():
    return {
        "show": "Shared Show",
        "names": ["luffy", "Nami", "Zoro", "Chopper"],
        "phrases": ["gear five", "Gear Two"],
        "hard_fixes": {"zoro": "WRONG FIX", "sanji": "Vinsmoke Sanji", "Luffy": "Monkey D. Luffy"},
        "wiki": "https://shared.fandom.com",
        "initial_prompt": "Shared prompt",
        "arc_aliases": {"A": "Alpha"},
        "arc_waived": ["S1"],
        "verified": ["Nami"],
        "flagged": ["x"],
        "unknown_shared": "drop",
    }


def _put_local(gdir, data=None, name=SHOW):
    p = gdir / f"{name}.json"
    p.write_text(json.dumps(_local_data() if data is None else data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


def _version(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _files(gdir):
    return sorted(f.name for f in gdir.iterdir())


# --- fetching index and entry --------------------------------------------------


def test_fetch_index_and_fetch_entry_validate_and_download_under_the_checksum(server):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)

    index = cg.fetch_index()
    assert index["schema"] == 1
    assert index["entries"] == [entry]
    assert cg.fetch_entry(entry) == raw_bytes
    assert server.requests == ["/index.json", "/" + ENTRY_FILE]


def test_fetch_entry_refuses_a_checksum_mismatch_without_parsing(server):
    raw_bytes = _raw({"show": SHOW})
    entry = _entry(raw_bytes=raw_bytes, sha256="0" * 64)
    _serve_entry(server, entry, raw_bytes)
    with pytest.raises(ValueError, match="checksum"):
        cg.fetch_entry(entry)


def test_fetch_entry_refuses_a_path_in_the_index_without_asking_the_server(server):
    for bad in ("../secret.json", "dir/show.json", "show\\x.json", "show\x00.json", ".", ".."):
        entry = _entry(file=bad)
        with pytest.raises(ValueError, match="file|basename|path"):
            cg.fetch_entry(entry)
    assert server.requests == []


def test_fetch_entry_and_index_refuse_responses_over_their_size_caps(server, monkeypatch):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    monkeypatch.setattr(cg, "MAX_RAW", 10)
    with pytest.raises(ValueError, match="large|size"):
        cg.fetch_entry(entry)
    server.put("/index.json", b"x" * 200)
    monkeypatch.setattr(cg, "MAX_INDEX", 50)
    with pytest.raises(ValueError, match="large|size"):
        cg.fetch_index()


def test_fetch_refuses_redirects_off_the_glossary_host(server):
    server.redirect("/index.json", "https://evil.example/index.json")
    with pytest.raises(ValueError, match="redirect|host"):
        cg.fetch_index()


def test_fetch_refuses_any_host_but_the_fixed_repository_host(monkeypatch):
    for bad in (
        "http://evil.example/index.json",
        "https://evil.example/index.json",
        "https://raw.githubusercontent.com/other/repo/index.json",
    ):
        monkeypatch.setattr(cg, "INDEX_URL", bad)
        with pytest.raises(ValueError, match="host|https|repository"):
            cg.fetch_index()


@pytest.mark.parametrize(
    "url",
    [
        "https://raw.githubusercontent.com/XenaRathon/DubTitlerr-glossaries/master/../../other/repo/main/x.json",
        "https://raw.githubusercontent.com/XenaRathon/DubTitlerr-glossaries/master/%2e%2e/%2e%2e/other/repo/main/x.json",
        "https://raw.githubusercontent.com/XenaRathon/DubTitlerr-glossaries/master/%2E%2E/other/x.json",
        "https://raw.githubusercontent.com/XenaRathon/DubTitlerr-glossaries/master/./index.json",
    ],
)
def test_fetch_refuses_dot_segments_and_encoded_dot_segments(url):
    with pytest.raises(ValueError, match="dot|segment|repository|path"):
        cg._check_fetch_url(url)


def test_fetch_reports_http_and_offline_errors_cleanly(server):
    with pytest.raises(ValueError, match="404|HTTP|failed"):
        cg.fetch_index()
    server.close()
    with pytest.raises(ValueError, match="offline|nothing changed"):
        cg.fetch_index()


def test_fetch_timeout_bounds_a_slow_drip_reply(monkeypatch):
    stop = threading.Event()

    class Drip(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "100000")
            self.end_headers()
            for _ in range(14):
                if stop.is_set():
                    return
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except OSError:
                    return
                stop.wait(0.05)

        def log_message(self, *args):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Drip)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    monkeypatch.setattr(cg, "INDEX_URL", base + "/index.json")
    monkeypatch.setattr(cg, "RAW_BASE_URL", base + "/")
    monkeypatch.setattr(cg, "FETCH_TIMEOUT", 0.25)
    monkeypatch.setattr(cg, "FETCH_CONNECT_TIMEOUT", 0.15)
    started = time.monotonic()
    try:
        with pytest.raises(ValueError, match="timed out"):
            cg.fetch_index()
        elapsed = time.monotonic() - started
    finally:
        stop.set()
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)
    assert elapsed < 0.5, elapsed


@pytest.mark.parametrize(
    "doc, match",
    [
        ({"schema": 2, "entries": []}, "schema"),
        ({"schema": 1, "entries": "nope"}, "entries"),
        ({"schema": 1, "entries": [{"id": "x", "file": "a.json", "sha256": "bad"}]}, "sha256"),
        ({"schema": 1, "entries": [{"id": "x", "file": "../a.json", "sha256": "0" * 64}]}, "file|basename|path"),
        ({"schema": 1, "entries": [{"id": "x", "file": "a.txt", "sha256": "0" * 64}]}, "json|file"),
    ],
)
def test_invalid_index_schema_is_refused_before_any_entry_fetch(doc, match):
    with pytest.raises(ValueError, match=match):
        cg.validate_index(_raw(doc))


# --- matching library shows to index entries ----------------------------------


def _index_doc():
    return {
        "schema": 1,
        "entries": [
            {
                "id": "tvdb:76885",
                "slug": "cowboy-bebop-1998",
                "title": "Cowboy Bebop",
                "year": 1998,
                "tvdb": 76885,
                "file": "Cowboy Bebop (1998) {tvdb-76885}.json",
                "sha256": "1" * 64,
                "scope": {"kind": "show"},
                "aliases": ["Cowboy Bebop (1998) {tvdb-76885}"],
                "updated": "2026-12-22",
            },
            {
                "id": "repo:one-pace",
                "slug": "one-pace",
                "title": "One Pace",
                "file": "One Pace.json",
                "sha256": "2" * 64,
                "scope": {"kind": "show"},
                "aliases": [],
                "updated": "2026-12-22",
            },
            {
                "id": "tvdb:9",
                "slug": "neon-harbor-2020",
                "title": SHOW,
                "year": 2020,
                "tvdb": 9,
                "file": ENTRY_FILE,
                "sha256": "3" * 64,
                "scope": {"kind": "show"},
                "aliases": [],
                "updated": "2026-12-22",
            },
        ],
    }


def test_matching_uses_tvdb_first_then_title_year_and_aliases():
    index = _index_doc()
    assert [e["id"] for e in cg.matching_entries("Cowboy Bebop (1998) {tvdb-76885}", index)] == ["tvdb:76885"]
    assert [e["id"] for e in cg.matching_entries("Cowboy Bebop (1998)", index)] == ["tvdb:76885"]
    assert [e["id"] for e in cg.matching_entries("One Pace", index)] == ["repo:one-pace"]
    assert [e["id"] for e in cg.matching_entries(SHOW, index)] == ["tvdb:9"]
    assert cg.match_entry(SHOW, index)["id"] == "tvdb:9"


def test_matching_never_uses_the_glossary_show_field_alone_and_checks_tvdb_conflicts():
    index = _index_doc()
    assert cg.matching_entries("Cowboy Bebop (1998) {tvdb-999}", index) == []
    assert cg.matching_entries("Neon Harbor (2021)", index) == []
    assert cg.matching_entries("Not A Show", index) == []
    # Ambiguous title with two years and no local year: the UI can choose; no single match is claimed.
    index["entries"].append(
        {
            "id": "tvdb:10",
            "slug": "neon-harbor-2021",
            "title": SHOW,
            "year": 2021,
            "tvdb": 10,
            "file": "Neon Harbor (2021) {tvdb-10}.json",
            "sha256": "4" * 64,
            "scope": {"kind": "show"},
            "aliases": [],
            "updated": "2026-12-22",
        }
    )
    assert len(cg.matching_entries(SHOW, index)) == 2
    assert cg.match_entry(SHOW, index) is None


def test_matching_ignores_empty_normalized_names_and_keeps_tvdb_matching():
    index = {
        "entries": [
            {
                "id": "tvdb:1",
                "slug": "jp",
                "title": "日本語",
                "file": "jp.json",
                "aliases": [],
                "updated": "2026-12-22",
            },
            {
                "id": "tvdb:2",
                "slug": "punct",
                "title": "---",
                "file": "p.json",
                "aliases": [],
                "updated": "2026-12-22",
            },
            {
                "id": "tvdb:3",
                "slug": "neon",
                "title": SHOW,
                "year": 2020,
                "tvdb": 3,
                "file": "neon.json",
                "aliases": ["---"],
                "updated": "2026-12-22",
            },
        ]
    }
    assert cg.matching_entries("日本語", index) == []
    assert cg.matching_entries("!!!", index) == []
    assert cg.matching_entries("日本語 {tvdb-1}", index) == [index["entries"][0]]
    assert cg.matching_entries("---", index) == []


# --- preview and apply through the handler ------------------------------------


def test_preview_lists_exact_additions_conflicts_and_rejected_fields_without_writing(server, gdir):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before = p.read_bytes()

    status, payload = cg.handle("GET", "/api/community/glossaries", {"show": SHOW, "entry": ENTRY_ID})

    assert status == 200, payload
    assert payload["matched_ids"] == [ENTRY_ID]
    assert payload["local"]["version"] == _version(p)
    preview = payload["preview"]
    assert preview["source"]["id"] == ENTRY_ID
    assert preview["source"]["sha256"] == entry["sha256"]
    assert preview["added"]["names"] == ["Nami", "Chopper"]
    assert preview["added"]["phrases"] == ["Gear Two"]
    assert preview["added"]["hard_fixes"] == {}
    assert preview["available_hard_fixes"] == {"Luffy": "Monkey D. Luffy"}
    assert preview["added"]["arc_aliases"] == {"A": "Alpha"}
    assert preview["added"]["arc_waived"] == ["S1"]
    assert preview["added"]["fields"] == {}
    assert preview["changed"] is True and preview["update_available"] is True
    assert preview["skipped"]["hard_fixes"] == ["sanji"]
    assert preview["skipped_reasons"] == []
    assert any(c["field"] == "hard_fixes" and c["key"] == "zoro" and c["local"] == "Roronoa Zoro" for c in preview["conflicts"])
    rejected_fields = {r["field"] for r in preview["rejected"]}
    assert {"verified", "flagged", "unknown_shared"} <= rejected_fields
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []
    assert [f for f in gdir.iterdir() if f.name.startswith(".glossary-")] == []


def test_preview_lists_new_hard_fixes_as_opt_in_choices_without_writing(server, gdir):
    local = _local_data()
    local["names"] = ["Luffy"]
    local["phrases"] = ["Gear Five"]
    local["hard_fixes"] = {"gomu gomu": "Gum Gum"}
    p = _put_local(gdir, local)
    before = p.read_bytes()
    raw_bytes = _raw(
        {
            "show": SHOW,
            "names": ["Luffy"],
            "phrases": ["Gear Five"],
            "hard_fixes": {
                "luffy": "Monkey",
                "the": "teh",
                "gomu gomu no": "Rubber",
                "xyzzy": "Plugh",
                "gomu gomu": "Gum Gum",
                "zoro's": "Zolo's",
            },
        }
    )
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    status, payload = cg.handle("GET", "/api/community/glossaries", {"show": SHOW, "entry": ENTRY_ID})
    assert status == 200, payload
    preview = payload["preview"]
    assert preview["added"]["hard_fixes"] == {}
    assert preview["available_hard_fixes"] == {
        "luffy": "Monkey",
        "the": "teh",
        "gomu gomu no": "Rubber",
        "xyzzy": "Plugh",
        "zoro's": "Zolo's",
    }
    assert preview["skipped"]["hard_fixes"] == ["gomu gomu"]
    assert preview["skipped_reasons"] == []
    assert preview["added"]["names"] == []
    assert preview["added"]["phrases"] == []
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


def test_preview_skips_shared_names_that_would_change_local_words_with_reasons(server, gdir):
    local = _local_data()
    local["names"] = ["Zoro", "Nami"]
    local["phrases"] = ["Straw Hat"]
    local["hard_fixes"] = {"sanjy": "Sanji"}
    p = _put_local(gdir, local)
    before = p.read_bytes()
    raw_bytes = _raw(
        {
            "show": SHOW,
            "names": ["Sanjo", "Strow", "Chopper"],
            "phrases": ["Gear Two"],
            "hard_fixes": {},
        }
    )
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    status, payload = cg.handle("GET", "/api/community/glossaries", {"show": SHOW, "entry": ENTRY_ID})
    assert status == 200, payload
    preview = payload["preview"]
    assert preview["added"]["names"] == ["Chopper"]
    assert preview["added"]["phrases"] == ["Gear Two"]
    assert preview["skipped"]["names"] == ["Sanjo", "Strow"]
    reasons = {(r["field"], r["key"]): r["reason"].lower() for r in preview["skipped_reasons"]}
    assert "hard-fix value" in reasons[("names", "Sanjo")]
    assert "sanji" in reasons[("names", "Sanjo")] and "sanjo" in reasons[("names", "Sanjo")]
    assert "phrase" in reasons[("names", "Strow")]
    assert "straw" in reasons[("names", "Strow")] and "strow" in reasons[("names", "Strow")]
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


def test_listing_without_show_returns_the_index_and_requires_no_local_file(server, gdir):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    status, payload = cg.handle("GET", "/api/community/glossaries", {})
    assert status == 200
    assert payload["entries"] == [entry]
    assert "preview" not in payload


def test_apply_adds_only_preserves_local_fixes_and_review_state_and_writes_one_audit_line(server, gdir, capsys):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before_bytes = p.read_bytes()
    before = json.loads(before_bytes)
    version = _version(p)

    status, payload = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {"show": SHOW, "entry": ENTRY_ID, "expected_version": version, "expected_sha256": entry["sha256"]},
        operator="session:root",
        role="admin",
    )

    assert status == 200, payload
    assert payload["ok"] is True and payload["changed"] is True
    assert payload["version"] == _version(p)
    assert payload["backup"].startswith(f"{SHOW}.json.bak-")
    assert (gdir / payload["backup"]).read_bytes() == before_bytes
    disk = json.loads(p.read_text(encoding="utf-8"))
    assert disk["names"] == before["names"] + ["Nami", "Chopper"]
    assert disk["phrases"] == before["phrases"] + ["Gear Two"]
    assert disk["hard_fixes"] == {"zoro": "Roronoa Zoro", "sanji": "Vinsmoke Sanji"}
    assert payload["added"]["hard_fixes"] == {}
    assert payload["available_hard_fixes"] == {"Luffy": "Monkey D. Luffy"}
    for key in ("verified", "flagged", "known", "acquired", "_curated", "unanchored_repair", "arc_tags", "unknown_key"):
        assert disk[key] == before[key], key
    assert disk["show"] == SHOW and disk["wiki"] == "https://local.fandom.com"
    assert disk["initial_prompt"] == "Local prompt"
    assert disk["_community"]["id"] == ENTRY_ID
    assert disk["_community"]["sha256"] == entry["sha256"]
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "glossary download:" in ln]
    assert len(lines) == 1, lines
    line = lines[0]
    assert "operator=session:root" in line and f"source={ENTRY_ID}" in line and entry["sha256"] in line
    assert "added=" in line and "skipped=" in line and "conflicts=" in line and "rejected=" in line
    assert f"backup={payload['backup']}" in line

    # A second apply of the same source is a no-op and does not create another backup.
    backups = sorted(f.name for f in gdir.iterdir() if ".bak-" in f.name)
    again = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {"show": SHOW, "entry": ENTRY_ID, "expected_version": payload["version"], "expected_sha256": entry["sha256"]},
        operator="session:root",
        role="admin",
    )
    assert again[0] == 200 and again[1]["changed"] is False and again[1]["backup"] is None
    assert sorted(f.name for f in gdir.iterdir() if ".bak-" in f.name) == backups
    assert json.loads(p.read_text(encoding="utf-8")) == disk


def test_apply_adds_only_selected_hard_fixes_and_preserves_local_conflicts(server, gdir, capsys):
    local = _local_data()
    local["names"] = ["Luffy", "Zoro"]
    local["phrases"] = ["Gear Five"]
    local["hard_fixes"] = {"zoro": "Roronoa Zoro", "sanji": "Vinsmoke Sanji"}
    p = _put_local(gdir, local)
    raw_bytes = _raw(
        {
            "show": SHOW,
            "names": [],
            "phrases": [],
            "hard_fixes": {
                "zoro": "WRONG FIX",
                "sanji": "Vinsmoke Sanji",
                "Luffy": "Monkey D. Luffy",
                "the": "teh",
            },
        }
    )
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    version = _version(p)

    status, payload = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {
            "show": SHOW,
            "entry": ENTRY_ID,
            "expected_version": version,
            "expected_sha256": entry["sha256"],
            "selected_hard_fixes": ["Luffy", "zoro", "ghost"],
        },
        operator="session:root",
        role="admin",
    )

    assert status == 200, payload
    assert payload["changed"] is True
    assert payload["added"]["hard_fixes"] == {"Luffy": "Monkey D. Luffy"}
    assert payload["available_hard_fixes"] == {"the": "teh"}
    assert payload["skipped"]["hard_fixes"] == ["sanji"]
    assert any(c["field"] == "hard_fixes" and c["key"] == "zoro" and c["local"] == "Roronoa Zoro" for c in payload["conflicts"])
    disk = json.loads(p.read_text(encoding="utf-8"))
    assert disk["hard_fixes"] == {"zoro": "Roronoa Zoro", "sanji": "Vinsmoke Sanji", "Luffy": "Monkey D. Luffy"}
    assert "the" not in disk["hard_fixes"] and "ghost" not in disk["hard_fixes"]
    assert p.read_bytes()

    # The alias key hard_fixes (a list of selected keys) opts in the remaining choice.
    status, again = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {
            "show": SHOW,
            "entry": ENTRY_ID,
            "expected_version": payload["version"],
            "expected_sha256": entry["sha256"],
            "hard_fixes": ["the"],
        },
        operator="session:root",
        role="admin",
    )
    assert status == 200, again
    assert again["added"]["hard_fixes"] == {"the": "teh"}
    assert again["available_hard_fixes"] == {}
    disk = json.loads(p.read_text(encoding="utf-8"))
    assert disk["hard_fixes"]["the"] == "teh"
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "glossary download:" in ln]
    assert len(lines) == 2


@pytest.mark.parametrize("bad_selection", ["luffy", ["luffy", None], 7])
def test_apply_refuses_a_malformed_hard_fix_selection_without_writing(server, gdir, bad_selection):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before = p.read_bytes()
    status, payload = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {
            "show": SHOW,
            "entry": ENTRY_ID,
            "expected_version": _version(p),
            "expected_sha256": entry["sha256"],
            "selected_hard_fixes": bad_selection,
        },
        role="admin",
    )
    assert status == 400, payload
    assert isinstance(payload.get("error"), str) and payload["error"]
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


def test_apply_refuses_a_remote_content_change_since_preview(server, gdir):
    old_raw = _raw({"show": SHOW, "names": ["Old Name"]})
    old_entry = _entry(raw_bytes=old_raw)
    new_raw = _raw({"show": SHOW, "names": ["New Name"]})
    new_entry = _entry(raw_bytes=new_raw)
    p = _put_local(gdir)
    before = p.read_bytes()
    _serve_entry(server, old_entry, old_raw)
    status, preview = cg.handle("GET", "/api/community/glossaries", {"show": SHOW, "entry": ENTRY_ID})
    assert status == 200
    assert preview["preview"]["source"]["sha256"] == old_entry["sha256"]

    # The remote index updates to a different file after the preview.
    _serve_entry(server, new_entry, new_raw)
    status, payload = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {
            "show": SHOW,
            "entry": ENTRY_ID,
            "expected_version": _version(p),
            "expected_sha256": old_entry["sha256"],
        },
        role="admin",
    )
    assert status == 409, payload
    assert isinstance(payload.get("error"), str) and payload["error"]
    assert p.read_bytes() == before
    assert "New Name" not in p.read_text(encoding="utf-8")
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []

    # Missing or malformed expected_sha256 is a bad request and never writes.
    for missing in (None, "", "not-a-sha", "f" * 64):
        body = {"show": SHOW, "entry": ENTRY_ID, "expected_version": _version(p)}
        if missing is not None:
            body["expected_sha256"] = missing
        status, payload = cg.handle("POST", "/api/community/glossaries/apply", body, role="admin")
        assert status in (400, 409), payload
        assert isinstance(payload.get("error"), str) and payload["error"]
        assert p.read_bytes() == before
        assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


def test_apply_requires_admin_and_a_stale_version_writes_nothing(server, gdir):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before = p.read_bytes()

    user = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {"show": SHOW, "entry": ENTRY_ID, "expected_version": _version(p), "expected_sha256": entry["sha256"]},
        role="user",
    )
    assert user[0] == 403
    status, payload = cg.handle(
        "POST",
        "/api/community/glossaries/apply",
        {"show": SHOW, "entry": ENTRY_ID, "expected_version": "0" * 64, "expected_sha256": entry["sha256"]},
        role="admin",
    )
    assert status == 409 and payload["error"] == "version conflict"
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


def test_a_busy_lock_returns_503_and_leaves_local_untouched(server, gdir):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before = p.read_bytes()
    with glossary_lock.locked(str(p), "verify") as held:
        assert held is True
        status, payload = cg.handle(
            "POST",
            "/api/community/glossaries/apply",
            {"show": SHOW, "entry": ENTRY_ID, "expected_version": _version(p), "expected_sha256": entry["sha256"]},
            role="admin",
        )
    assert (status, payload) == (503, {"error": "glossary busy"})
    assert p.read_bytes() == before
    assert [f for f in gdir.iterdir() if ".bak-" in f.name] == []


@pytest.mark.parametrize("failure", ["offline", "http", "checksum", "oversize", "json", "schema", "bad-file"])
def test_failed_or_invalid_download_leaves_local_files_untouched(failure, server, gdir, monkeypatch):
    raw_bytes = _raw(_shared_data())
    entry = _entry(raw_bytes=raw_bytes)
    _serve_entry(server, entry, raw_bytes)
    if failure == "offline":
        server.close()
    elif failure == "http":
        server.put("/index.json", b"oops", status=500)
    elif failure == "checksum":
        entry = _entry(raw_bytes=raw_bytes, sha256="f" * 64)
        _serve_entry(server, entry, raw_bytes)
    elif failure == "oversize":
        server.put("/" + ENTRY_FILE, b"{" + b" " * 300000 + b"}")
    elif failure == "json":
        bad = b"{not json"
        entry = _entry(raw_bytes=bad)
        _serve_entry(server, entry, bad)
    elif failure == "schema":
        server.put("/index.json", _index_bytes([entry], schema=9))
    elif failure == "bad-file":
        entry = _entry(file="../escape.json")
        _serve_entry(server, entry, raw_bytes)
    p = _put_local(gdir)
    before = p.read_bytes()
    backups = sorted(f.name for f in gdir.iterdir() if ".bak-" in f.name)

    for call in (
        lambda: cg.handle("GET", "/api/community/glossaries", {"show": SHOW, "entry": ENTRY_ID}),
        lambda: cg.handle(
            "POST",
            "/api/community/glossaries/apply",
            {"show": SHOW, "entry": ENTRY_ID, "expected_version": _version(p), "expected_sha256": entry["sha256"]},
            role="admin",
        ),
    ):
        status, payload = call()
        assert status >= 400, payload
        assert isinstance(payload.get("error"), str) and payload["error"]
        assert p.read_bytes() == before
        assert sorted(f.name for f in gdir.iterdir() if ".bak-" in f.name) == backups
        assert [f for f in gdir.iterdir() if f.name.startswith(".glossary-")] == []


# --- review server route table and dispatch -----------------------------------


def test_community_routes_are_authenticated_and_apply_is_admin_only(server, gdir):
    import review_auth
    import review_server

    monkeypatch_env = pytest.MonkeyPatch()
    try:
        monkeypatch_env.setenv("CONFIG_DIR", str(gdir.parent / "config"))
        monkeypatch_env.delenv("REVIEW_AUTH", raising=False)
        monkeypatch_env.setattr(review_auth, "SCRYPT_N", 2**4)
        monkeypatch_env.setattr(review_auth, "_TOKEN_FALLBACK", lambda: "the-api-key")
        monkeypatch_env.setattr(review_server, "TOKEN_DIR", str(gdir.parent / "config"))
        review_auth.create_user("root", "admin", "admin password")
        review_auth.create_user("alice", "user", "user password!")
        user = {"Cookie": f"dubtitlerr_session={review_auth.sessions().create('alice', False)}", "X-DubTitlerr-Request": "1"}
        admin = {"Cookie": f"dubtitlerr_session={review_auth.sessions().create('root', False)}", "X-DubTitlerr-Request": "1"}
        assert review_auth.role_for("GET", "/api/community/glossaries", {}) == (None, 401)
        assert review_auth.role_for("GET", "/api/community/glossaries", user) == ("user", None)
        assert review_auth.role_for("POST", "/api/community/glossaries/apply", user) == (None, 403)
        assert review_auth.role_for("POST", "/api/community/glossaries/apply", admin) == ("admin", None)
    finally:
        monkeypatch_env.undo()


def test_invalid_json_on_apply_is_400_invalid_json():
    import review_server

    assert ("POST", "/api/community/glossaries/apply") in review_server._JSON_REQUIRED
