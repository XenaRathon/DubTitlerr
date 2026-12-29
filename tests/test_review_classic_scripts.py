"""#402: each classic page's script parses, Save on /shared works, and the index survives a non-UTF-8 file name."""

import json
import os
import re
import shutil
import subprocess
import threading
import urllib.request
from html.parser import HTMLParser

import pytest

import decisions
import review_server
import unresolved

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")


def _episode(root, name, lines=("line zero", "line one")):
    season = os.path.join(root, "Show", "Season 01")
    os.makedirs(season, exist_ok=True)
    stem = os.path.join(season, name)
    with open(stem + ".dubtitles.conf.json", "w", encoding="utf-8") as f:
        json.dump([{"start": i * 2.0, "end": i * 2.0 + 1.0, "text": t} for i, t in enumerate(lines)], f)
    for text in lines:
        unresolved.record(stem, "repair_applied", "accepted", original_text=text, proposed_text=text + " fixed")
    return stem


@pytest.fixture
def root(tmp_path, monkeypatch):
    ddir = str(tmp_path / "decisions")
    os.makedirs(ddir)
    monkeypatch.setattr(review_server.decisions, "DECISIONS_DIR", ddir)
    monkeypatch.setattr(review_server, "show_for", lambda stem: "Show")
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path / "media")])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    return str(tmp_path / "media")


class _Scripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside, self.text = False, []

    def handle_starttag(self, tag, attrs):
        self.inside = tag == "script"

    def handle_endtag(self, tag):
        self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.text.append(data)


def _script(page):
    parser = _Scripts()
    parser.feed(page)
    parser.close()
    assert parser.text, "no script on the page"
    return "".join(parser.text)


@needs_node
def test_every_classic_page_script_parses(root, tmp_path):
    stem = _episode(root, "Show - S01E01")
    _episode(root, "Show - S01E02")

    for name, page in (
        ("index", review_server.render_page()),
        ("episode", review_server.render_page(stem)),
        ("shared", review_server.render_shared()),
    ):
        path = tmp_path / f"{name}.js"
        path.write_text(_script(page), encoding="utf-8")
        run = subprocess.run([NODE, "--check", str(path)], capture_output=True, text=True)
        assert run.returncode == 0, f"{name}: {run.stderr}"


# Just the DOM the /shared script touches. Each <ul> keeps its own rows, so a sort that appends elsewhere shows up.
_STUB = """
const PAGE = %s;
const handlers = {};
const radios = [];
const lists = PAGE.lists.map(rows => {
  const ul = {rows: rows.map(r => ({id: r.id, dataset: r.dataset}))};
  ul.querySelectorAll = () => [...ul.rows];
  ul.appendChild = row => { ul.rows.splice(ul.rows.indexOf(row), 1); ul.rows.push(row); };
  rows.forEach(r => r.offered.forEach(v => radios.push({name: 'p' + r.id, value: v, type: 'radio', checked: false})));
  return ul;
});
const elements = {
  'shared-sort': {value: 'repeated', addEventListener: () => {}},
  save: {addEventListener: (type, fn) => { handlers.save = fn; }},
  tally: {},
};
globalThis.document = {
  getElementById: id => elements[id] || {value: ''},
  querySelectorAll: sel => sel === '#list ul' ? lists
    : sel.endsWith(':checked') ? radios.filter(r => r.checked) : radios,
  addEventListener: () => {},
};
globalThis.localStorage = {getItem: () => null, setItem: () => {}};
globalThis.location = {reload: () => {}};
globalThis.alert = () => {};
let sent = null;
globalThis.fetch = async (url, opts) => { sent = {url, body: JSON.parse(opts.body)}; return {json: async () => ({saved: 1})}; };
"""

_DRIVE = """
;(async () => {
  radios.find(r => r.value === 'reject').checked = true;
  await handlers.save();
  console.log(JSON.stringify({sent, lists: lists.map(ul => ul.rows.map(r => r.id))}));
})();
"""


@needs_node
def test_save_on_the_shared_page_posts_a_verdict_the_route_accepts(root, tmp_path):
    for number in (1, 2):
        _episode(root, f"Show - S01E{number:02d}")
    page = review_server.render_shared()
    lists = []
    for ul in re.findall(r"<ul>(.*?)</ul>", page, re.S):
        rows = []
        for li in re.findall(r"<li (.*?)</li>", ul, re.S):
            data = dict(re.findall(r'data-(pair|risk|repeats)="([^"]*)"', li))
            radios = re.findall(r'name="p([^"]+)" value="([^"]+)"', li)
            rows.append({"id": radios[0][0], "dataset": data, "offered": [v for _, v in radios]})
        lists.append(rows)
    path = tmp_path / "drive.js"
    path.write_text(_STUB % json.dumps({"lists": lists}) + _script(page) + _DRIVE, encoding="utf-8")

    run = subprocess.run([NODE, str(path)], capture_output=True, text=True, timeout=30)

    assert run.returncode == 0, run.stderr
    out = json.loads(run.stdout)
    assert sorted(map(sorted, out["lists"])) == sorted(sorted(r["id"] for r in rows) for rows in lists)
    assert out["sent"]["url"] == "/api/shared"
    result = review_server.handle_shared_decide(out["sent"]["body"]["decisions"])
    assert (result["saved"], result.get("errors", [])) == (1, [])
    stored = decisions.load("Show", decisions.DECISIONS_DIR)["decisions"]
    assert stored and {d["verdict"] for d in stored} == {"reject"}


def test_the_index_is_served_and_links_back_to_an_episode_with_a_non_utf8_name(root, monkeypatch):
    monkeypatch.setenv("REVIEW_AUTH", "off")
    try:
        _episode(root, os.fsdecode(b"Show - S01E01 \xff"), lines=("the odd line",))
    except OSError:
        pytest.skip("this filesystem refuses non-UTF-8 file names")
    _episode(root, "Show - S01E02", lines=("the other line",))
    srv = review_server.BoundedHTTPServer(("127.0.0.1", 0), review_server.Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        index = urllib.request.urlopen(base + "/", timeout=10).read().decode("utf-8")
        hrefs = re.findall(r'href="(/\?stem=[^"]+)"', index)
        assert len(hrefs) == 2
        odd = next(h for h in hrefs if "%FF" in h)
        page = urllib.request.urlopen(base + odd, timeout=10).read().decode("utf-8")
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=5)

    assert "the odd line" in page
