"""The submission job's run loop (tools/submission_job.py) and its clients (tools/submission_remote.py) against a fake
intake on 127.0.0.1, a fake GitHub over local bare repositories and a fake alert channel. Nothing leaves the machine."""

import http.server
import json
import re
import shutil
import socket
import subprocess
import threading
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from test_submission_content import CARDS, KEY, SHOW, SHOW_FILE, TITLE, body, changed, glossary_payload, payload

from tools import submission_job as job
from tools import submission_remote as remote

JOB_KEY = "made-up-job-key"
PR_URL = r"https://github\.com/[\w.-]+/[\w.-]+/pull/\d+"
FIXTURES = Path(__file__).parent / "fixtures" / "glossary_repo"


class Crash(BaseException):
    """The process dies: nothing below the test may catch it."""


def item_id(n: int) -> str:
    return f"{n:048x}"


def git(cwd, *args) -> str:
    base = ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "-c", "commit.gpgsign=false"]
    return subprocess.run([*base, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Server:
    """`handle(method, path, query, headers, body) -> (status, dict or bytes or None)` on 127.0.0.1."""

    def __init__(self, handle):
        outer = self
        self.requests = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def answer(self):
                url = urlsplit(self.path)
                data = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.requests.append((self.command, self.path, dict(self.headers), data))
                status, reply = handle(self.command, url.path, parse_qs(url.query), self.headers, data)
                out = b"" if reply is None else reply if isinstance(reply, bytes) else json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = answer

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class FakeIntake(Server):
    """The queue routes of the intake Worker, with its rules for repeats."""

    def __init__(self):
        self.items, self.takedowns, self.page = [], [], 2
        self.fail = {}  # (method, "stored"/"body") or (method, item id) -> the status to answer
        super().__init__(self.handle)

    def queue(self, n, data, ip="net-a"):
        self.items.append({"id": item_id(n), "ip_hash": ip, "body": data, "state": "queued", "result": None})

    def take_down(self, n, contact="someone@example.invalid"):
        self.takedowns.append(
            {"id": item_id(n), "received_at": n, "show": SHOW, "episode": "1", "reason": "@everyone", "contact": contact}
            | {"state": "open"}
        )

    def item(self, n):
        return next(i for i in self.items if i["id"] == item_id(n))

    def handle(self, method, path, query, headers, data):
        if headers.get("Authorization") != f"Bearer {JOB_KEY}":
            return 401, {"error": "Unauthorized"}
        parts = path.removeprefix("/v1/queue/").split("/")
        if (status := self.fail.get((method, parts[0]))) is not None:
            return status, {"error": "made-up failure"}
        if parts == ["stored"]:
            after = int(query.get("after", ["0"])[0])
            held = [(n, i) for n, i in enumerate(self.items, 1) if n > after and i["body"] is not None]
            if after and ("GET", "stored after the first page") in self.fail:
                return 503, {"error": "Paused"}
            page, more = held[: self.page], len(held) > self.page
            listed = [{"id": i["id"], "received_at": n} for n, i in page]
            return 200, {"submissions": listed, "more": more} | ({"next": str(page[-1][0])} if more else {})
        if parts == ["next"]:
            for i in self.items:
                if i["state"] == "queued" and i["body"] is not None:
                    return 200, {"id": i["id"], "received_at": 1, "ip_hash": i["ip_hash"], "kind": None}
            return 204, None
        if parts[0] == "takedowns":
            if method == "POST":
                next(t for t in self.takedowns if t["id"] == parts[1])["state"] = json.loads(data)["state"]
                return 200, {"ok": True}
            state, after = query.get("state", ["open"])[0], int(query.get("after", ["0.x"])[0].split(".")[0])
            found = [t for t in self.takedowns if t["state"] == state and t["received_at"] > after]
            page, more = found[: self.page], len(found) > self.page
            return 200, {"takedowns": page, "more": more} | ({"next": f"{page[-1]['received_at']}.x"} if more else {})
        i = next(i for i in self.items if i["id"] == parts[0])
        if parts[1] == "body":
            if method == "DELETE":
                i["body"] = None
                if i["state"] == "queued":
                    i["state"], i["result"] = "refused", {"state": "refused", "reasons": ["removed"]}
                return 200, {"ok": True}
            return (200, i["body"]) if i["body"] is not None else (404, {"error": "Not found"})
        result = json.loads(data)
        if len(data) > 64 * 1024:
            return 413, {"error": "Payload too large"}
        reasons = result.get("reasons")
        if result["state"] == "refused" and not (reasons and all(isinstance(r, str) and r for r in reasons)):
            return 400, {"error": "Invalid result"}
        if result["state"] == "published" and not re.fullmatch(PR_URL, result.get("pr_url", "")):
            return 400, {"error": "Invalid result"}
        if result.get("kind") not in (None, "lines", "review", "glossary"):
            return 400, {"error": "Invalid result"}
        if i["state"] == "queued" or (i["state"] == "waiting_second_install" and result["state"] in ("published", "refused")):
            i["state"], i["result"] = result["state"], result
            return 200, {"ok": True}
        return (200, {"ok": True}) if i["result"] == result else (409, {"error": "Already"})


class FakeForge:
    """GitHub's pull requests over the local bare repositories."""

    def __init__(self, origins: dict, tmp: Path):
        self.origins, self.tmp = origins, tmp
        self.pulls, self.crash_on, self.lose_merge_reply = [], None, False
        self.computing, self.rule = 0, False  # answers "not yet" this many times; a branch rule that forbids merging

    def _crash(self, step):
        if self.crash_on == step:
            self.crash_on = None
            raise Crash(step)

    def find_pr(self, repo, branch):
        found = [p for p in self.pulls if (p["repo"], p["branch"]) == (repo, branch)]
        found.sort(key=lambda p: (not p["merged"], not p["open"]))
        return dict(found[0]) if found else None

    def create_pr(self, repo, branch, base, title, text):
        self._crash("before_create")
        number = len(self.pulls) + 1
        pr = {"repo": repo, "branch": branch, "base": base, "number": number, "open": True, "merged": False}
        pr |= {"url": f"https://github.com/{repo}/pull/{number}", "title": title, "body": text}
        self.pulls.append(pr)
        self._crash("after_create")
        return dict(pr)

    def get_pr(self, repo, number):
        pr = self.pulls[number - 1]
        return {"merged": pr["merged"], "mergeable": None if self.computing else True}

    def merge_pr(self, repo, number, sha):
        pr = self.pulls[number - 1]
        if self.computing:
            self.computing -= 1
            return False
        if self.rule:
            return False
        work = self.tmp / f"merge-{number}"
        git(self.tmp, "clone", "-q", str(self.origins[repo]), str(work))
        try:
            assert git(work, "rev-parse", f"origin/{pr['branch']}").strip() == sha
            try:
                git(work, "merge", "-q", "--no-ff", "-m", f"merge {number}", f"origin/{pr['branch']}")
            except subprocess.CalledProcessError:
                return False
            git(work, "push", "-q", "origin", f"HEAD:{pr['base']}")
        finally:
            shutil.rmtree(work)
        pr.update(open=False, merged=True)
        self._crash("after_merge")
        if self.lose_merge_reply:
            raise remote.RemoteError("timed out")
        return True

    def close_pr(self, repo, number):
        self.pulls[number - 1]["open"] = False


class FakeAlert:
    def __init__(self):
        self.sent, self.fail = [], False

    def send(self, text, nonce):
        if self.fail:
            raise remote.RemoteError("down")
        self.sent.append((text, nonce))


SLUGS = {"subs": "owner/subtitles", "gloss": "owner/glossaries"}


def make_origin(tmp: Path, name: str, files: dict) -> tuple:
    """A bare origin with one commit on master, and a local clone of it."""
    origin, seed, clone = tmp / f"{name}.git", tmp / f"{name}-seed", tmp / name
    git(tmp, "init", "-q", "--bare", "-b", "master", str(origin))
    git(tmp, "init", "-q", "-b", "master", str(seed))
    for path, data in files.items():
        (seed / path).parent.mkdir(parents=True, exist_ok=True)
        (seed / path).write_bytes(data)
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", "seed")
    git(seed, "push", "-q", str(origin), "master")
    git(tmp, "clone", "-q", str(origin), str(clone))
    return origin, clone


class World:
    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.subs_origin, self.subs = make_origin(tmp, "subs", {"README.md": b"subs\n"})
        scripts = {f"scripts/{p.name}": p.read_bytes() for p in FIXTURES.glob("*.py")}
        self.gloss_origin, self.gloss = make_origin(tmp, "gloss", {**scripts, "index.json": b"seed"})
        self.intake = FakeIntake()
        self.forge = FakeForge({SLUGS["subs"]: self.subs_origin, SLUGS["gloss"]: self.gloss_origin}, tmp)
        self.alert = FakeAlert()

    def config(self, **over):
        values = {
            "intake": remote.Intake(self.intake.base, JOB_KEY),
            "forge": self.forge,
            "alert": self.alert,
            "subs": job.Repo(self.subs, SLUGS["subs"], "master"),
            "glossaries": job.Repo(self.gloss, SLUGS["gloss"], "master"),
            "state_dir": self.tmp / "state",
            "publish": True,
            "sleep": lambda seconds: None,
        }
        return job.Config(**(values | over))

    def run(self, **over):
        return job.run(self.config(**over))

    def published(self, path, origin=None) -> str | None:
        try:
            return git(origin or self.subs_origin, "show", f"master:{path}")
        except subprocess.CalledProcessError:
            return None

    def merges(self, origin=None) -> int:
        return len(git(origin or self.subs_origin, "log", "--merges", "--oneline", "master").splitlines())

    def refs(self, origin) -> str:
        return git(origin, "for-each-ref")


@pytest.fixture
def world(tmp_path, monkeypatch):
    words = tmp_path / "words"
    words.write_text("lantern\n")
    import glossary

    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(words))
    monkeypatch.setattr(glossary, "_ORDINARY", None)
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", None)
    value = World(tmp_path)
    yield value
    value.intake.close()


def outcome(world, n):
    item = world.intake.item(n)
    codes = [r.split(":")[0] for r in (item["result"] or {}).get("reasons", [])]
    return item["state"], codes


# --- one item -------------------------------------------------------------------------------


def test_an_accepted_submission_is_merged_reported_and_its_text_removed(world):
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 0
    item = world.intake.item(1)
    assert item["result"] == {"state": "published", "pr_url": "https://github.com/owner/subtitles/pull/1", "kind": "lines"}
    assert item["body"] is None
    assert "Bring the lantern." in world.published(f"subtitles/{KEY}.srt")
    assert SHOW not in world.forge.pulls[0]["title"] + world.forge.pulls[0]["body"]
    assert git(world.subs, "worktree", "list").count("\n") == 1  # no worktree left, and her checkout untouched
    assert git(world.subs, "status", "--porcelain") == ""


def test_a_refusal_publishes_nothing_and_reports_every_reason(world):
    world.intake.queue(1, body("lines", payload(changed(CARDS, l0="<b>x</b>", l1="see www.example.com"))))
    before = world.refs(world.subs_origin)
    assert world.run() == 0
    state, codes = outcome(world, 1)
    assert state == "refused" and {"markup", "link_or_email"} <= set(codes)
    assert world.refs(world.subs_origin) == before and world.forge.pulls == []


@pytest.mark.parametrize(
    "data",
    [b"nonsense", body("lines", payload(episode_key="../../x/y/z")), b" " * (1024 * 1024 + 1), body("review", {})],
    ids=["nonsense", "traversal", "oversize", "review"],
)
def test_hostile_or_oversize_input_is_refused_and_the_queue_moves_on(world, data):
    world.intake.queue(1, data)
    world.intake.queue(2, body("lines", payload()))
    assert world.run() == 0
    assert outcome(world, 1)[0] == "refused" and outcome(world, 2)[0] == "published"


def test_a_glossary_submission_goes_to_the_glossary_repository(world):
    world.intake.queue(1, body("glossary", glossary_payload(["Quorra"])))
    assert world.run() == 0
    assert world.intake.item(1)["result"]["kind"] == "glossary"
    assert "Quorra" in world.published(SHOW_FILE, world.gloss_origin)


def test_the_published_version_wins_a_tie(world):
    world.intake.queue(1, body("lines", payload()))
    world.run()
    base = json.loads(world.published(f"manifest/{SHOW}.json"))[0]["sha256"]
    world.intake.queue(2, body("lines", payload(changed(CARDS, l1="Corrected."), base_sha256=base)))
    world.run()
    base = json.loads(world.published(f"manifest/{SHOW}.json"))[0]["sha256"]
    world.intake.queue(3, body("lines", payload(changed(CARDS, l2="Another."), base_sha256=base)))
    world.run()
    assert outcome(world, 2)[0] == "published"
    assert outcome(world, 3) == ("refused", ["not_more_corrected"])
    assert "Corrected." in world.published(f"subtitles/{KEY}.srt")


def test_no_more_than_three_new_shows_a_day_from_one_network(world):
    for n in range(1, 6):
        key = f"Show {n}/Season 01/Show {n} - S01E01"
        world.intake.queue(n, body("lines", payload(episode_key=key)), ip="net-b" if n == 5 else "net-a")
    assert world.run() == 0
    assert [outcome(world, n)[0] for n in range(1, 6)] == ["published"] * 3 + ["refused", "published"]
    assert outcome(world, 4)[1] == ["too_many_new_shows"]


def test_the_job_publishes_on_top_of_what_the_remote_has_now(world, tmp_path):
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(world.subs_origin), str(other))
    (other / "README.md").write_text("changed elsewhere\n")
    git(other, "commit", "-qam", "elsewhere")
    git(other, "push", "-q", "origin", "master")
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 0
    assert world.published("README.md") == "changed elsewhere\n"


def test_files_the_repository_ignores_are_still_published(world, tmp_path):
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(world.subs_origin), str(other))
    (other / ".gitignore").write_text("*.srt\n")
    git(other, "add", ".gitignore")
    git(other, "commit", "-qm", "ignore")
    git(other, "push", "-q", "origin", "master")
    world.intake.queue(1, body("lines", payload()))
    world.run()
    assert world.published(f"subtitles/{KEY}.srt") is not None


# --- failures and crashes -------------------------------------------------------------------


@pytest.mark.parametrize("step", ["before_create", "after_create", "after_merge", "result", "delete"])
def test_a_crash_between_steps_loses_nothing_and_publishes_once(world, monkeypatch, step):
    world.intake.queue(1, body("lines", payload()))
    world.intake.queue(2, body("glossary", glossary_payload(["Quorra"])))
    cfg = world.config()
    if step in ("result", "delete"):
        name = "result" if step == "result" else "delete_body"
        real = getattr(cfg.intake, name)

        def dies(*args):
            monkeypatch.setattr(cfg.intake, name, real)
            real(*args)
            raise Crash(step)

        monkeypatch.setattr(cfg.intake, name, dies)
    else:
        world.forge.crash_on = step
    with pytest.raises(Crash):
        job.run(cfg)
    assert world.run() == 0
    assert [outcome(world, n)[0] for n in (1, 2)] == ["published", "published"]
    assert [world.intake.item(n)["body"] for n in (1, 2)] == [None, None]
    assert world.merges() == 1 and world.merges(world.gloss_origin) == 1
    assert [p["open"] for p in world.forge.pulls if p["open"]] == []


def test_a_merge_whose_answer_was_lost_is_not_repeated(world):
    world.forge.lose_merge_reply = True
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 0
    assert outcome(world, 1)[0] == "published" and world.merges() == 1 and len(world.forge.pulls) == 1


def test_a_conflicting_merge_is_checked_again_on_the_new_head(world, monkeypatch, tmp_path):
    real = world.forge.merge_pr
    calls = []

    def conflicts_once(repo, number, sha):
        calls.append(number)
        return False if len(calls) == 1 else real(repo, number, sha)

    monkeypatch.setattr(world.forge, "merge_pr", conflicts_once)
    monkeypatch.setattr(world.forge, "get_pr", lambda repo, number: {"merged": False, "mergeable": False})
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 0
    assert calls == [1, 2] and world.merges() == 1
    assert [p["open"] for p in world.forge.pulls] == [False, False]


def test_a_merge_refused_while_github_is_still_computing_is_retried_on_the_same_pull_request(world):
    world.forge.computing = 2
    world.intake.queue(1, body("lines", payload()))
    waited = []
    assert world.run(sleep=waited.append) == 0
    assert outcome(world, 1)[0] == "published" and len(world.forge.pulls) == 1 and len(waited) == 2


def test_a_repository_rule_that_forbids_merging_stops_without_piling_up_pull_requests(world, capsys):
    world.forge.rule = True
    world.intake.queue(1, body("lines", payload()))
    assert [world.run(), world.run(), world.run()] == [1, 1, 1]
    assert len(world.forge.pulls) == 1 and world.intake.item(1)["state"] == "queued"
    assert "will not merge" in capsys.readouterr().out
    world.forge.rule = False
    assert world.run() == 0
    assert outcome(world, 1)[0] == "published" and len(world.forge.pulls) == 1


def test_an_open_pull_request_is_rebuilt_when_the_repository_moved_on(world, tmp_path):
    world.forge.rule = True
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 1
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(world.subs_origin), str(other))
    (other / "blocklist.json").write_text(json.dumps([KEY]))
    git(other, "add", "blocklist.json")
    git(other, "commit", "-qm", "takedown")
    git(other, "push", "-q", "origin", "master")
    world.forge.rule = False
    assert world.run() == 0
    assert outcome(world, 1) == ("refused", ["removed"])
    assert world.merges() == 0 and [p["open"] for p in world.forge.pulls] == [False]


def test_a_long_refusal_still_reaches_the_intake(world):
    fixes = {f"{n}" + "\U0001f600" * 140: "x" for n in range(60)}
    world.intake.queue(1, body("glossary", glossary_payload(["Quorra"], hard_fixes=fixes)))
    world.intake.queue(2, body("lines", payload()))
    assert world.run() == 0
    assert outcome(world, 1)[0] == "refused" and outcome(world, 2)[0] == "published"


def test_an_unreadable_remote_stops_the_run_without_a_result(world):
    world.intake.queue(1, body("lines", payload()))
    shutil.rmtree(world.subs_origin)
    assert world.run() == 1
    assert world.intake.item(1)["state"] == "queued" and world.forge.pulls == []


def test_a_damaged_repository_stops_the_run_without_a_result(world, tmp_path):
    other = tmp_path / "other"
    git(tmp_path, "clone", "-q", str(world.subs_origin), str(other))
    (other / "blocklist.json").write_text("{")
    git(other, "add", "blocklist.json")
    git(other, "commit", "-qm", "damage")
    git(other, "push", "-q", "origin", "master")
    world.intake.queue(1, body("lines", payload()))
    assert world.run() == 1
    assert world.intake.item(1)["state"] == "queued"


def test_a_wrong_job_key_stops_the_run(world):
    world.intake.queue(1, body("lines", payload()))
    assert world.run(intake=remote.Intake(world.intake.base, "wrong")) == 1


def test_only_one_run_at_a_time(world):
    world.intake.queue(1, body("lines", payload()))
    with job.lock(world.tmp / "state" / "job.lock"):
        assert world.run() == 1
    assert world.intake.item(1)["state"] == "queued"


def test_the_pause_file_stops_everything(world):
    world.intake.queue(1, body("lines", payload()))
    pause = world.tmp / "pause"
    pause.write_text("")
    assert world.run(pause_file=pause) == 0
    assert world.intake.requests == []


# --- dry run --------------------------------------------------------------------------------


def snapshot(path: Path) -> dict:
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("data", [body("lines", payload()), body("lines", payload(changed(CARDS, l0="<i>"))), b"junk"])
def test_dry_run_writes_nothing(world, capsys, data):
    world.intake.queue(1, data)
    world.intake.take_down(2)
    before = [snapshot(p) for p in (world.subs, world.gloss, world.subs_origin, world.gloss_origin)]
    assert world.run(publish=False) == 0
    assert [snapshot(p) for p in (world.subs, world.gloss, world.subs_origin, world.gloss_origin)] == before
    assert not (world.tmp / "state").exists()
    assert {method for method, *_ in world.intake.requests} == {"GET"}
    assert world.forge.pulls == [] and world.alert.sent == []
    assert "DRY RUN" in capsys.readouterr().out


# --- takedowns ------------------------------------------------------------------------------


def test_every_open_takedown_is_alerted_once_without_contact_details(world):
    for n in range(1, 6):
        world.intake.take_down(n)
    assert world.run() == 0
    assert world.run() == 0
    assert len(world.alert.sent) == 5
    assert all("example.invalid" not in text for text, _nonce in world.alert.sent)
    assert {t["state"] for t in world.intake.takedowns} == {"notified"}


def test_a_failed_alert_stays_open_and_submissions_still_go_through(world):
    world.intake.take_down(1)
    world.intake.queue(2, body("lines", payload()))
    world.alert.fail = True
    assert world.run() == 1
    assert world.intake.takedowns[0]["state"] == "open" and outcome(world, 2)[0] == "published"


def test_an_alert_is_not_sent_again_when_marking_it_failed(world, monkeypatch):
    world.intake.take_down(1)
    cfg = world.config()

    def fails(*args):
        raise remote.RemoteError("timed out")

    monkeypatch.setattr(cfg.intake, "mark_takedown", fails)
    assert job.run(cfg) == 1
    assert world.run() == 0
    assert len(world.alert.sent) == 1 and world.intake.takedowns[0]["state"] == "notified"


def test_remove_takes_the_episode_down_and_closes_the_request(world):
    world.intake.queue(1, body("lines", payload()))
    world.intake.take_down(2)
    world.run()
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert world.published(f"subtitles/{KEY}.srt") is None
    assert json.loads(world.published("blocklist.json")) == [KEY]
    assert world.intake.takedowns[0]["state"] == "closed"
    merges = world.merges()
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert world.merges() == merges
    world.intake.queue(3, body("lines", payload()))
    world.run()
    assert outcome(world, 3) == ("refused", ["removed"])


def test_a_mistyped_key_removes_nothing_and_leaves_the_request_open(world, capsys):
    world.intake.queue(1, body("lines", payload()))
    world.intake.take_down(2)
    world.run()
    head = world.refs(world.subs_origin)
    assert job.remove(world.config(), KEY + " typo", item_id(2)) == 1
    assert world.refs(world.subs_origin) == head and world.intake.takedowns[0]["state"] == "notified"
    assert "nothing is published" in capsys.readouterr().out


def test_a_request_that_cannot_be_closed_is_not_reported_as_not_removed(world, monkeypatch, capsys):
    world.intake.queue(1, body("lines", payload()))
    world.run()
    cfg = world.config()

    def fails(*args):
        raise remote.RemoteError("timed out")

    monkeypatch.setattr(cfg.intake, "mark_takedown", fails)
    assert job.remove(cfg, KEY, item_id(2)) == 1
    out = capsys.readouterr().out
    assert world.published(f"subtitles/{KEY}.srt") is None
    assert "could not be closed" in out and "not removed" not in out


def test_a_removal_that_died_leaves_no_pull_request_open(world):
    world.intake.queue(1, body("lines", payload()))
    world.run()
    world.forge.crash_on = "after_create"
    with pytest.raises(Crash):
        job.remove(world.config(), KEY)
    assert job.remove(world.config(), KEY) == 0
    assert [p["open"] for p in world.forge.pulls if p["open"]] == []
    assert world.published(f"subtitles/{KEY}.srt") is None


def test_remove_is_a_dry_run_unless_publishing(world, capsys):
    world.intake.queue(1, body("lines", payload()))
    world.intake.take_down(2)
    world.run()
    assert job.remove(world.config(publish=False), KEY, item_id(2)) == 0
    assert world.published(f"subtitles/{KEY}.srt") is not None
    assert world.intake.takedowns[0]["state"] == "notified"
    assert TITLE in capsys.readouterr().out


# --- takedowns: the stored submissions ------------------------------------------------------


def stored(key=KEY, **over) -> bytes:
    return json.dumps({"kind": "lines", "payload": {"episode_key": key}} | over).encode()


def held(world) -> list:
    """The numbers of the items whose text the intake still holds."""
    return [int(i["id"], 16) for i in world.intake.items if i["body"] is not None]


def deletes(world) -> list:
    return [int(path.split("/")[3], 16) for method, path, *_ in world.intake.requests if method == "DELETE"]


@pytest.fixture
def published(world):
    """The episode is published, its own submission's text is gone, and there is a takedown request for it."""
    world.intake.queue(1, body("lines", payload()))
    world.intake.take_down(2)
    assert world.run() == 0
    world.intake.requests.clear()
    return world


def test_a_takedown_deletes_every_stored_submission_for_the_episode(published):
    world = published
    other = f"{SHOW}/Season 01/{SHOW} - S01E02"
    world.intake.queue(10, stored())
    world.intake.queue(11, stored(other))
    world.intake.queue(12, stored(KEY.upper()))
    world.intake.queue(13, body("glossary", glossary_payload(["Quorra"])))
    world.intake.queue(14, b"\xef\xbb\xbf" + stored(unicodedata.normalize("NFD", KEY), schema=99, extra=True))
    world.intake.queue(15, stored(other))
    world.intake.queue(16, stored(kind="glossary"))
    world.intake.item(16)["state"] = "waiting_second_install"
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert held(world) == [11, 13, 15]
    assert deletes(world) == [10, 12, 14, 16]
    assert world.intake.takedowns[0]["state"] == "closed"


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_a_failed_read_or_delete_leaves_the_takedown_open(published, capsys, method):
    world = published
    for n in (10, 11, 12):
        world.intake.queue(n, stored())
    world.intake.fail[(method, item_id(10))] = 503
    assert job.remove(world.config(), KEY, item_id(2)) == 1
    assert held(world) == [10] and world.intake.takedowns[0]["state"] == "notified"
    assert item_id(10) in capsys.readouterr().out
    world.intake.fail.clear()
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert held(world) == [] and world.intake.takedowns[0]["state"] == "closed"


def test_a_text_that_is_already_gone_does_not_hold_the_takedown_open(published):
    world = published
    world.intake.queue(10, stored())
    world.intake.fail[("GET", item_id(10))] = 404
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert world.intake.takedowns[0]["state"] == "closed"


@pytest.mark.parametrize("failing", ["stored", "stored after the first page"])
def test_a_list_that_cannot_be_read_to_its_end_leaves_the_takedown_open(published, capsys, failing):
    world = published
    for n in (10, 11, 12):
        world.intake.queue(n, stored())
    world.intake.fail[("GET", failing)] = 503
    assert job.remove(world.config(), KEY, item_id(2)) == 1
    assert world.intake.takedowns[0]["state"] == "notified"
    out = capsys.readouterr().out
    assert "stays open" in out and "not removed" not in out
    assert world.published(f"subtitles/{KEY}.srt") is None


@pytest.mark.parametrize(
    "data",
    [
        b"nonsense",
        b"[1]",
        b'{"payload": {"episode_key": "a/b/c", "episode_key": "d/e/f"}}',
        b'{"payload": {"episode_key": 7}}',
        b'{"payload": "text"}',
        b'{"kind": "glossary", "payload": {}}',
        pytest.param(stored("another/Season 01/one") + b" " * (1024 * 1024), id="oversize"),
    ],
)
def test_a_text_that_cannot_be_ruled_out_is_reported_and_leaves_the_takedown_open(published, capsys, data):
    world = published
    world.intake.queue(10, data)
    world.intake.queue(11, stored())
    assert job.remove(world.config(), KEY, item_id(2)) == 1
    assert held(world) == [10] and world.intake.takedowns[0]["state"] == "notified"
    out = capsys.readouterr().out
    assert item_id(10) in out and "nonsense" not in out


def test_an_episode_that_is_only_queued_can_be_taken_down(world):
    world.intake.queue(1, stored())
    world.intake.take_down(2)
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert held(world) == [] and json.loads(world.published("blocklist.json")) == [KEY]
    assert world.intake.takedowns[0]["state"] == "closed"
    reads = [path for method, path, *_ in world.intake.requests if method == "GET" and path.endswith("/body")]
    assert reads == [f"/v1/queue/{item_id(1)}/body"]  # looked up before the removal, not downloaded again after it


def test_a_key_that_only_cannot_be_looked_up_removes_nothing(world):
    world.intake.queue(1, stored())
    world.intake.fail[("GET", "stored")] = 503
    before = world.refs(world.subs_origin)
    assert job.remove(world.config(), KEY) == 1
    assert world.refs(world.subs_origin) == before and held(world) == [1]


def test_a_pull_request_left_open_for_a_deleted_submission_is_closed(published):
    world = published
    world.forge.rule = True
    world.intake.queue(10, body("lines", payload(episode_key=f"{SHOW}/Season 01/{SHOW} - S01E02")))
    assert world.run() == 1
    assert [p["open"] for p in world.forge.pulls][-1] is True
    world.forge.rule = False
    assert job.remove(world.config(), f"{SHOW}/Season 01/{SHOW} - S01E02") == 0
    assert held(world) == [] and [p["open"] for p in world.forge.pulls if p["open"]] == []


def leave_open_pull_request(world, n):
    """An open pull request for submission `n`, built on the head the repository has now, as a dead run records it."""
    name = f"contrib/{item_id(n)}"
    work = world.tmp / "leftover"
    git(world.tmp, "clone", "-q", str(world.subs_origin), str(work))
    base = git(work, "rev-parse", "HEAD").strip()
    (work / "subtitles" / f"{KEY}.srt").parent.mkdir(parents=True, exist_ok=True)
    (work / "subtitles" / f"{KEY}.srt").write_text("taken down\n")
    git(work, "add", "-A")
    git(work, "commit", "-qm", name)
    git(work, "push", "-q", "origin", f"HEAD:refs/heads/{name}")
    head = git(work, "rev-parse", "HEAD").strip()
    state = job.State(world.tmp / "state")
    state.branches[name] = {name: {"base": base, "head": head}}
    state.save()
    world.forge.create_pr(SLUGS["subs"], name, "master", name, "")


def test_a_leftover_pull_request_is_never_merged_by_a_takedown(published):
    world = published
    assert job.remove(world.config(), KEY) == 0
    leave_open_pull_request(world, 10)  # the repository does not move between this and the next removal
    world.intake.queue(10, stored())
    head = world.refs(world.subs_origin).split("refs/heads/master")[0].split()[-2]
    assert job.remove(world.config(), KEY, item_id(2)) == 0
    assert git(world.subs_origin, "rev-parse", "master").strip() == head
    assert world.published(f"subtitles/{KEY}.srt") is None
    assert (world.forge.pulls[-1]["open"], world.forge.pulls[-1]["merged"]) == (False, False)
    assert held(world) == []


@pytest.mark.parametrize("became", [{"open": True, "merged": False}, {"open": False, "merged": True}])
def test_a_leftover_pull_request_that_does_not_close_keeps_the_text_and_the_takedown(published, monkeypatch, became):
    world = published
    assert job.remove(world.config(), KEY) == 0
    leave_open_pull_request(world, 10)
    world.intake.queue(10, stored())
    monkeypatch.setattr(world.forge, "close_pr", lambda repo, number: world.forge.pulls[number - 1].update(became))
    assert job.remove(world.config(), KEY, item_id(2)) == 1
    assert held(world) == [10] and world.intake.takedowns[0]["state"] == "notified"


def test_a_dry_run_takedown_deletes_nothing(published, capsys):
    world = published
    for n in (10, 11, 12):
        world.intake.queue(n, stored())
    head = world.refs(world.subs_origin)
    assert job.remove(world.config(publish=False), KEY, item_id(2)) == 0
    assert held(world) == [10, 11, 12] and world.refs(world.subs_origin) == head
    assert {method for method, *_ in world.intake.requests} == {"GET"}
    out = capsys.readouterr().out
    assert all(item_id(n) in out for n in (10, 11, 12))


# --- the command line -----------------------------------------------------------------------


def arguments(world):
    return [
        "--intake-url",
        world.intake.base,
        "--subs-repo",
        str(world.subs),
        "--glossary-repo",
        str(world.gloss),
        "--state-dir",
        str(world.tmp / "state"),
    ]


def test_the_command_is_a_dry_run_by_default_and_needs_only_the_job_key(world, monkeypatch, capsys):
    monkeypatch.setenv("SUBMIT_JOB_KEY", JOB_KEY)
    for name in ("SUBMIT_GITHUB_TOKEN", "DISCORD_BOT_TOKEN", "DISCORD_USER_ID"):
        monkeypatch.delenv(name, raising=False)
    world.intake.queue(1, body("lines", payload()))
    assert job.main(arguments(world)) == 0
    assert "DRY RUN" in capsys.readouterr().out and world.intake.item(1)["state"] == "queued"


@pytest.mark.parametrize("missing", ["SUBMIT_JOB_KEY", "SUBMIT_GITHUB_TOKEN", "DISCORD_BOT_TOKEN", "DISCORD_USER_ID"])
def test_publishing_without_a_secret_refuses_to_start(world, monkeypatch, capsys, missing):
    for name in ("SUBMIT_JOB_KEY", "SUBMIT_GITHUB_TOKEN", "DISCORD_BOT_TOKEN", "DISCORD_USER_ID"):
        monkeypatch.setenv(name, "made-up")
    monkeypatch.delenv(missing)
    assert job.main([*arguments(world), "--publish"]) == 2
    assert missing in capsys.readouterr().err and world.intake.requests == []


@pytest.mark.parametrize("url", ["http://intake.example.invalid", "file:///etc/passwd", "ftp://x"])
def test_the_intake_key_only_travels_over_https(url):
    with pytest.raises(ValueError):
        remote.Intake(url, JOB_KEY)


# --- the clients ----------------------------------------------------------------------------


@pytest.fixture
def api():
    replies = {}

    def handle(method, path, query, headers, data):
        return replies.get((method, path), (404, {}))

    server = Server(handle)
    server.replies = replies
    yield server
    server.close()


def test_github_client_finds_creates_merges_and_closes(api):
    hub = remote.GitHub("made-up-token", api.base)
    pulls = "/repos/owner/subtitles/pulls"
    url = "https://github.com/owner/subtitles/pull/4"
    api.replies[("GET", pulls)] = (
        200,
        [
            {"number": 3, "html_url": url, "state": "closed", "merged_at": None},
            {"number": 4, "html_url": url, "state": "closed", "merged_at": "2026-12-30T00:00:00Z"},
        ],
    )
    api.replies[("POST", pulls)] = (201, {"number": 4, "html_url": url})
    api.replies[("PUT", f"{pulls}/4/merge")] = (200, {"merged": True})
    api.replies[("PATCH", f"{pulls}/4")] = (200, {})
    assert hub.find_pr("owner/subtitles", "contrib/x") == {"number": 4, "url": url, "merged": True, "open": False}
    assert hub.create_pr("owner/subtitles", "contrib/x", "master", "t", "b") == {"number": 4, "url": url}
    assert hub.merge_pr("owner/subtitles", 4, "a" * 40) is True
    hub.close_pr("owner/subtitles", 4)
    method, path, headers, _data = api.requests[0]
    assert parse_qs(urlsplit(path).query) == {"head": ["owner:contrib/x"], "state": ["all"], "per_page": ["100"]}
    assert headers["Authorization"] == "Bearer made-up-token"
    assert json.loads(api.requests[2][3]) == {"sha": "a" * 40, "merge_method": "merge"}


def test_github_client_reads_whether_a_pull_request_can_be_merged(api):
    api.replies[("GET", "/repos/o/r/pulls/4")] = (200, {"merged": False, "mergeable": None})
    assert remote.GitHub("t", api.base).get_pr("o/r", 4) == {"merged": False, "mergeable": None}


def test_a_reply_cut_short_is_an_error_and_not_a_shorter_answer():
    def handle(connection):
        connection.recv(65536)
        connection.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 500\r\n\r\n{"schema": 1')
        connection.close()

    listener = socket.create_server(("127.0.0.1", 0))
    thread = threading.Thread(target=lambda: handle(listener.accept()[0]), daemon=True)
    thread.start()
    client = remote.Intake(f"http://127.0.0.1:{listener.getsockname()[1]}", JOB_KEY)
    try:
        with pytest.raises(remote.RemoteError):
            client.body(item_id(1), 1000)
    finally:
        thread.join(5)
        listener.close()


@pytest.mark.parametrize("status", [405, 409])
def test_github_client_reports_a_refused_merge(api, status):
    api.replies[("PUT", "/repos/o/r/pulls/1/merge")] = (status, {})
    assert remote.GitHub("t", api.base).merge_pr("o/r", 1, "a" * 40) is False


@pytest.mark.parametrize("reply", [(500, {}), (200, {"not": "a list"}), (200, b"junk"), (302, {})])
def test_a_failed_lookup_is_an_error_and_never_no_pull_request(api, reply):
    api.replies[("GET", "/repos/o/r/pulls")] = reply
    with pytest.raises(remote.RemoteError):
        remote.GitHub("t", api.base).find_pr("o/r", "b")


def test_discord_client_sends_a_dm_that_mentions_nobody(api):
    api.replies[("POST", "/users/@me/channels")] = (200, {"id": "77"})
    api.replies[("POST", "/channels/77/messages")] = (200, {"id": "1"})
    remote.Discord("made-up-token", "42", api.base).send("@everyone " + "x" * 3000, "n" * 48)
    assert json.loads(api.requests[0][3]) == {"recipient_id": "42"}
    message = json.loads(api.requests[1][3])
    assert len(message["content"]) <= 2000 and message["allowed_mentions"] == {"parse": []}
    assert message["enforce_nonce"] is True and len(message["nonce"]) == 25
    assert api.requests[1][2]["Authorization"] == "Bot made-up-token"


def test_an_intake_reply_with_a_bad_id_is_not_used(api):
    api.replies[("GET", "/v1/queue/next")] = (200, {"id": "../../x", "ip_hash": "a"})
    with pytest.raises(remote.RemoteError):
        remote.Intake(api.base, JOB_KEY).next()


@pytest.mark.parametrize(
    "reply",
    [
        {"submissions": "none", "more": False},
        {"submissions": [{"id": "../../x"}], "more": False},
        {"submissions": [], "more": True},
        {"submissions": [], "more": True, "next": "again"},
        {"submissions": []},
    ],
)
def test_a_stored_list_that_cannot_be_trusted_is_an_error(api, reply):
    api.replies[("GET", "/v1/queue/stored")] = (200, reply)
    with pytest.raises(remote.RemoteError):
        remote.Intake(api.base, JOB_KEY).stored()


# --- ordinary words in a contributed glossary (#230) -----------------------------------------


@pytest.mark.parametrize("publish", [True, False], ids=["run", "dry run"])
@pytest.mark.parametrize("names", [["Quorra", "lantern"], ["lantern"]], ids=["some dropped", "all dropped"])
def test_the_log_says_which_ordinary_words_were_left_out_and_why(world, capsys, publish, names):
    world.intake.queue(1, body("glossary", glossary_payload(names)))
    assert world.run(publish=publish) == 0
    (line,) = [line for line in capsys.readouterr().out.splitlines() if "ordinary words not added:" in line]
    assert item_id(1) in line and "lantern" in line and "word list" in line and "verified" in line
    assert ("DRY RUN" in line) is not publish
    assert "lantern" not in (world.published(SHOW_FILE, world.gloss_origin) or "")
