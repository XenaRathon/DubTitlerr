"""The app's Contribute action (contribute.py, #223): the preview is the request, nothing private is in it, and nothing
leaves without an intake address and a confirmation. One local server stands in for GitHub and for the intake; invented
shows and dialogue."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

import pytest
from ass_fixtures import ass

import common
import contribute
import glossary
import review_auth
import review_glossary
import review_server
from tools import submission_content as sc

SHOW, SEASON, TITLE = "Maple Harbor Chronicles (2020) {tvdb-1}", "Season 01", "Maple Harbor Chronicles - S01E01"
KEY = f"{SHOW}/{SEASON}/{TITLE}"
TEXTS = [f"The ferry leaves from pier {n}." for n in range(7)] + ["Bring the lantern."]
SHA, MANIFEST_SHA = "c" * 40, "d" * 40
INTAKE = "https://intake.test"
ITEM = "a" * 48
SUBS = "/repos/XenaRathon/DubTitlerr-subtitles"
GLOSS = "/repos/XenaRathon/DubTitlerr-glossaries"


class Fake:
    """GitHub's read routes for the two shared repositories, and the intake's POST."""

    def __init__(self):
        self.published = {}  # path -> bytes in the subtitle repository
        self.posts = []
        self.gets = []
        self.broken = {}  # url path prefix -> (status, bytes)
        self.reply = (202, None)
        self.delay = 0.0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _answer(self, status, body=b"", headers=()):
                self.send_response(status)
                for name, value in headers:
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = unquote(self.path)
                fake.gets.append(path)
                for prefix, (status, body) in fake.broken.items():
                    if path.startswith(prefix):
                        return self._answer(status, body)
                status, body = fake.read(path)
                self._answer(status, body)

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fake.posts.append((self.path, dict(self.headers), body))
                threading.Event().wait(fake.delay)
                status, reply = fake.reply
                if reply is None:
                    reply = json.dumps({"id": ITEM, "status_url": f"{INTAKE}/v1/submissions/{ITEM}"}).encode()
                self._answer(status, reply, [("Location", "/elsewhere")] if 300 <= status < 400 else ())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def read(self, path):
        if path == f"{SUBS}/git/ref/heads/master":
            return 200, json.dumps({"object": {"sha": SHA}}).encode()
        if path == f"{SUBS}/git/trees/{SHA}":
            names = {p.split("/")[0] for p in self.published} | {"README.md"}
            rows = [{"path": n, "type": "tree", "sha": MANIFEST_SHA if n == "manifest" else "e" * 40} for n in sorted(names)]
            return 200, json.dumps({"tree": rows, "truncated": False}).encode()
        if path == f"{SUBS}/git/trees/{MANIFEST_SHA}":
            rows = [{"path": p[9:], "type": "blob", "sha": "f" * 40} for p in self.published if p.startswith("manifest/")]
            return 200, json.dumps({"tree": rows, "truncated": False}).encode()
        raw = f"/XenaRathon/DubTitlerr-subtitles/{SHA}/"
        if path.startswith(raw) and path[len(raw) :] in self.published:
            return 200, self.published[path[len(raw) :]]
        return 404, b"not found"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake(monkeypatch):
    server = Fake()
    real = contribute.http_call

    def local(method, url, headers, data=None, cap=contribute.MAX_REPLY):
        for host in (INTAKE, "https://api.github.com", "https://raw.githubusercontent.com"):
            if url.startswith(host):
                url = server.url + url[len(host) :]
                break
        else:
            raise AssertionError(f"unexpected address {url}")
        return real(method, url, headers, data, cap)

    monkeypatch.setattr(contribute, "http_call", local)
    monkeypatch.setenv(contribute.ADDRESS, INTAKE)
    monkeypatch.setattr(contribute, "_PENDING", {})
    yield server
    server.close()


@pytest.fixture(autouse=True)
def config(tmp_path, monkeypatch):
    directory = tmp_path / "config"
    directory.mkdir()
    monkeypatch.setenv("CONFIG_DIR", str(directory))
    return directory


def make_episode(tmp_path, monkeypatch, texts=TEXTS):
    season = tmp_path / "media" / SHOW / SEASON
    season.mkdir(parents=True, exist_ok=True)
    stem = str(season / TITLE)
    Path(stem + ".mkv").write_bytes(b"x")
    common.write_stamp(stem + common.STAMP_SUFFIX, stem + ".mkv")
    track = ass(*[(1 + 8 * n, 3 + 8 * n, "Dubtitles", text) for n, text in enumerate(texts)], (0.5, 2.0, "Signs", "SHOP"))

    def extractor(video, index, path):
        Path(path).write_text(track, encoding="utf-8")
        return True

    kwargs = {"probe": lambda video: 60.0, "stream_finder": lambda video: 3, "extractor": extractor}
    monkeypatch.setattr(contribute, "EXPORT_OPTIONS", kwargs)
    return stem


@pytest.fixture
def stem(tmp_path, monkeypatch):
    return make_episode(tmp_path, monkeypatch)


def preview(stem):
    return contribute.preview_lines(stem, {})


def reasons(answer) -> str:
    assert answer["state"] == "refused", answer
    return " ".join(answer["reasons"])


def leaves(value, prefix=""):
    """Every field path of a JSON value, list items folded into `[]`."""
    if isinstance(value, dict):
        return set().union(*(leaves(v, f"{prefix}.{k}" if prefix else k) for k, v in value.items())) if value else {prefix}
    if isinstance(value, list):
        return set().union(*(leaves(v, f"{prefix}[]") for v in value)) if value else {prefix}
    return {prefix}


# --- lines ---------------------------------------------------------------------------------------


def test_what_the_intake_receives_is_exactly_what_was_previewed_and_the_job_takes_it(tmp_path, fake, stem):
    shown = preview(stem)
    assert shown["state"] == "ready"
    assert fake.posts == []

    answer = contribute.send(shown["token"], True)

    assert answer == {"state": "sent", "id": ITEM, "status_url": f"{INTAKE}/v1/submissions/{ITEM}"}
    ((path, headers, body),) = fake.posts
    assert path == "/v1/submissions"
    assert body == shown["body"].encode("utf-8")
    assert headers["Content-Type"] == "application/json"
    kind, payload = sc.parse(body)
    assert kind == "lines"
    repo = tmp_path / "subs"
    repo.mkdir()
    assert sc.apply_lines(repo, payload).new_show
    assert payload["episode_key"] == KEY
    assert payload["base_sha256"] is None
    assert [line["text"] for line in payload["lines"]] == TEXTS
    assert str(tmp_path) not in body.decode()


def test_the_preview_lists_every_field_and_file(fake, stem):
    shown = preview(stem)

    assert {field["name"] for field in shown["fields"]} == leaves(json.loads(shown["body"]))
    assert all(field["value"] for field in shown["fields"])
    assert [item["name"] for item in shown["files"]] == [f"{TITLE}.mkv"]
    assert shown["rights"] == contribute.SUBTITLE_RIGHTS


def published_repo(tmp_path, texts) -> dict:
    """What the shared repository holds after an earlier contribution of `texts`."""
    repo = tmp_path / "earlier"
    repo.mkdir()
    lines = [{"start_ms": 1000 + 8000 * n, "end_ms": 3000 + 8000 * n, "text": t} for n, t in enumerate(texts)]
    sc.apply_lines(
        repo, {"episode_key": KEY, "rights_confirmed": True, "duration_seconds": 60.0, "base_sha256": None, "lines": lines}
    )
    return {p.relative_to(repo).as_posix(): p.read_bytes() for p in repo.rglob("*") if p.is_file()}


def test_a_correction_names_the_published_version(tmp_path, fake, stem):
    fake.published = published_repo(tmp_path, ["The ferry leaves from beer 0.", *TEXTS[1:]])
    sha = json.loads(fake.published[f"manifest/{SHOW}.json"])[0]["sha256"]

    shown = preview(stem)

    assert shown["state"] == "ready", shown
    assert json.loads(shown["body"])["payload"]["base_sha256"] == sha


def test_the_published_lines_themselves_are_not_offered(tmp_path, fake, stem):
    fake.published = published_repo(tmp_path, TEXTS)

    assert "unchanged" in reasons(preview(stem))


def test_a_show_published_under_another_case_is_refused_not_called_new(tmp_path, fake, stem):
    fake.published = {f"manifest/{SHOW.lower()}.json": b"[]"}

    assert "name_mismatch" in reasons(preview(stem))


@pytest.mark.parametrize(
    "broken",
    [
        {f"{SUBS}/git/ref/": (500, b"")},
        {f"{SUBS}/git/ref/": (403, b'{"message": "rate limit"}')},
        {f"{SUBS}/git/trees/{SHA}": (200, b'{"tree": [], "truncated": false}')},
        {f"{SUBS}/git/trees/{SHA}": (200, b'{"tree": [{"path": "x", "type": "blob", "sha": "1"}], "truncated": true}')},
        {f"{SUBS}/git/trees/{MANIFEST_SHA}": (200, b"<html>")},
        {f"/XenaRathon/DubTitlerr-subtitles/{SHA}/manifest/": (404, b"")},
        {f"/XenaRathon/DubTitlerr-subtitles/{SHA}/subtitles/": (500, b"")},
    ],
)
def test_a_failed_lookup_is_never_read_as_nothing_published(tmp_path, fake, stem, broken):
    fake.published = published_repo(tmp_path, ["The ferry leaves from beer 0.", *TEXTS[1:]])
    fake.broken = broken

    answer = preview(stem)

    assert answer["state"] == "refused", answer
    assert "token" not in answer
    assert fake.posts == []


@pytest.mark.parametrize(
    "secret",
    [
        "/home/someone/Videos/ep1.mkv",
        "/data/Media/Anime Library/x",
        "write to someone@example.org",
        "the box at 192.168.1.20",
        "sk-abcdefghijklmnopqrstuvwx",
        "hunter2-plex-token-value",
    ],
)
def test_private_data_in_the_subtitle_is_refused_and_never_sent(tmp_path, monkeypatch, fake, secret):
    monkeypatch.setenv("PLEX_TOKEN", "hunter2-plex-token-value")
    stem = make_episode(tmp_path, monkeypatch, [secret, *TEXTS[1:]])

    answer = preview(stem)

    assert answer["state"] == "refused", answer
    assert secret not in " ".join(answer["reasons"])
    assert fake.posts == []


def test_an_episode_the_publisher_would_not_export_is_refused(tmp_path, fake, stem):
    Path(stem + common.STAMP_SUFFIX).unlink()

    assert reasons(preview(stem))


# --- nothing without an address or a confirmation --------------------------------------------------


@pytest.mark.parametrize(
    "address",
    ["", "http://intake.test", "https://user:pw@intake.test", "https://intake.test/?k=1", "ftp://intake.test", "https://"],
)
def test_without_a_usable_address_the_action_is_off_and_nothing_is_requested(monkeypatch, fake, stem, address):
    monkeypatch.setenv(contribute.ADDRESS, address)

    assert contribute.enabled() is False
    assert preview(stem)["state"] == "refused"
    assert fake.gets == [] and fake.posts == []


def test_the_address_has_no_default(monkeypatch):
    monkeypatch.delenv(contribute.ADDRESS, raising=False)

    assert contribute.enabled() is False


def test_an_address_removed_or_changed_after_the_preview_sends_nothing(monkeypatch, fake, stem):
    shown = preview(stem)
    for address in ("", "https://other.test"):
        monkeypatch.setenv(contribute.ADDRESS, address)
        assert contribute.send(shown["token"], True)["state"] == "failed"
    assert fake.posts == []


@pytest.mark.parametrize("confirmed", [False, None, "true", 1, "yes"])
def test_only_a_literal_true_confirms(fake, stem, confirmed):
    shown = preview(stem)

    assert contribute.send(shown["token"], confirmed)["state"] == "failed"
    assert fake.posts == []


def test_an_unknown_or_old_preview_sends_nothing(monkeypatch, fake, stem):
    assert contribute.send("nothing", True)["state"] == "failed"
    shown = preview(stem)
    monkeypatch.setattr(contribute, "PREVIEW_SECONDS", -1)

    assert contribute.send(shown["token"], True)["state"] == "failed"
    assert fake.posts == []


# --- sending ------------------------------------------------------------------------------------


def test_a_double_click_sends_once(fake, stem):
    fake.delay = 0.2
    token = preview(stem)["token"]
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(contribute.send(token, True))) for _ in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert len(fake.posts) == 1
    assert [a["state"] for a in answers] == ["sent"] * 3


def test_the_link_is_kept_on_disk(fake, stem, config):
    contribute.send(preview(stem)["token"], True)

    (row,) = (config / contribute.SENT_FILE).read_text().splitlines()
    assert json.loads(row)["status_url"] == f"{INTAKE}/v1/submissions/{ITEM}"


def test_no_answer_is_uncertain_and_resending_sends_the_same_bytes(monkeypatch, fake, stem):
    shown = preview(stem)
    real = contribute.http_call

    def lost(method, url, *args, **kwargs):
        real(method, url, *args, **kwargs)
        raise TimeoutError

    monkeypatch.setattr(contribute, "http_call", lost)
    assert contribute.send(shown["token"], True)["state"] == "uncertain"
    assert len(fake.posts) == 1  # never retried by itself
    monkeypatch.setattr(contribute, "http_call", real)

    assert contribute.send(shown["token"], True)["state"] == "sent"
    assert fake.posts[0][2] == fake.posts[1][2]


@pytest.mark.parametrize(
    "status,body,state,words",
    [
        (429, b"", "failed", "Too many"),
        (503, b"", "failed", "paused"),
        (507, b"", "failed", "full"),
        (400, b"", "failed", "400"),
        (302, b"", "failed", "redirect"),
        (500, b"", "uncertain", "may have"),
        (202, b"<html>", "uncertain", "may have"),
        (202, json.dumps({"id": ITEM, "status_url": "javascript:alert(1)"}).encode(), "uncertain", "may have"),
        (202, json.dumps({"id": ITEM, "status_url": f"https://evil.test/v1/submissions/{ITEM}"}).encode(), "uncertain", "may"),
    ],
)
def test_what_the_intake_answers_is_said_honestly(fake, stem, status, body, state, words):
    fake.reply = (status, body)

    answer = contribute.send(preview(stem)["token"], True)

    assert answer["state"] == state, answer
    assert words in answer["message"]
    assert "status_url" not in answer
    assert len(fake.posts) == 1


# --- glossaries -------------------------------------------------------------------------------------


@pytest.fixture
def glossaries(tmp_path, monkeypatch):
    directory = tmp_path / "glossaries"
    directory.mkdir()
    monkeypatch.setattr(review_glossary, "_dir", lambda: str(directory))

    def write(**doc):
        (directory / f"{SHOW}.json").write_text(json.dumps({"show": "Maple Harbor Chronicles", **doc}), encoding="utf-8")

    return write


@pytest.fixture
def shared_glossaries(tmp_path, monkeypatch):
    """A checkout of the shared glossary repository, with scripts that accept everything."""
    wordlist = tmp_path / "words"
    wordlist.write_text("\n".join(f"word{n}" for n in range(1000)), encoding="utf-8")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(wordlist))
    monkeypatch.setattr(glossary, "wordlist_status", lambda: "ok")
    root = tmp_path / "shared"
    (root / "scripts").mkdir(parents=True)
    for name in ("check_glossaries.py", "build_index.py"):
        (root / "scripts" / name).write_text("", encoding="utf-8")
    return root


def test_a_glossary_is_previewed_sent_and_taken_by_the_job(fake, glossaries, shared_glossaries):
    glossaries(
        names=["Kaede Morisato"],
        hard_fixes={"Kayday": "Kaede"},
        _curated=True,
        verified=["Kaede Morisato"],
        note="/home/someone/private",
    )

    shown = contribute.preview_glossary(SHOW)

    assert shown["state"] == "ready", shown
    assert shown["rights"] == contribute.GLOSSARY_RIGHTS
    assert contribute.send(shown["token"], True)["state"] == "sent"
    body = fake.posts[0][2]
    assert body == shown["body"].encode("utf-8")
    assert b"/home" not in body and b"verified" not in body
    kind, payload = sc.parse(body)
    assert kind == "glossary"
    assert payload["show_file"] == f"{SHOW}.json"
    assert sc.apply_glossary(shared_glossaries, payload).changed
    assert {field["name"] for field in shown["fields"]} == leaves(json.loads(body))
    assert [item["name"] for item in shown["files"]] == [f"{SHOW}.json"]


@pytest.mark.parametrize(
    "doc",
    [
        {"names": ["/home/someone/x"]},
        {"phrases": ["ask someone@example.org"]},
        {"names": ["Kaede Morisato"], "initial_prompt": "the server 10.0.0.5"},
        {"names": ["Kaede Morisato"], "hard_fixes": {"sk-abcdefghijklmnopqrstuvwx": "Kaede"}},
        {},
    ],
)
def test_a_glossary_with_private_data_or_nothing_is_refused(fake, glossaries, doc):
    glossaries(**doc)

    assert contribute.preview_glossary(SHOW)["state"] == "refused"
    assert fake.posts == []


def test_a_wiki_address_on_this_network_is_not_part_of_the_submission(fake, glossaries):
    glossaries(names=["Kaede Morisato"], wiki="https://nas.local/wiki")

    assert "nas.local" not in contribute.preview_glossary(SHOW)["body"]


def test_an_unknown_show_is_refused(fake, glossaries):
    assert contribute.preview_glossary("../../etc/passwd")["state"] == "refused"


# --- routes -------------------------------------------------------------------------------------


def test_the_routes_are_admin_only():
    for method, path in (("GET", "/api/contribute"), ("POST", "/api/contribute/preview"), ("POST", "/api/contribute/send")):
        assert review_auth._required_role(method, path) == ("admin", True), path


def test_the_routes_answer(monkeypatch, fake, stem):
    monkeypatch.setattr(review_server, "_resolve", lambda value: stem if value == stem else None)
    handler = review_server.ADMIN_ROUTES

    assert handler[("GET", "/api/contribute")]({}) == (200, {"enabled": True})
    status, shown = handler[("POST", "/api/contribute/preview")]({"kind": "lines", "stem": stem})
    assert (status, shown["state"]) == (200, "ready")
    assert handler[("POST", "/api/contribute/preview")]({"kind": "lines", "stem": "/etc/passwd"})[1]["state"] == "refused"
    assert handler[("POST", "/api/contribute/preview")]({"kind": "review"})[0] == 400
    # A body from the browser is never sent: only the stored preview is.
    status, answer = handler[("POST", "/api/contribute/send")]({"token": shown["token"], "confirmed": True, "body": "x"})
    assert answer["state"] == "sent"
    assert fake.posts[0][2] == shown["body"].encode("utf-8")


@pytest.mark.parametrize("name", ["settings.json", "secrets.json"])
def test_secrets_that_cannot_be_read_refuse_instead_of_passing(fake, stem, config, name):
    (config / name).write_text("{ damaged")
    (config / name).chmod(0o600)

    answer = preview(stem)

    assert answer["state"] == "refused", answer
    assert fake.posts == [] and fake.gets == []
