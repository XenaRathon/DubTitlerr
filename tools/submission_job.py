#!/usr/bin/env python3
"""Check queued submissions and publish the ones that pass (#223, #224). Setup: docs/submission-job.md.

Runs on the maintainer's own server, on a schedule. Without --publish it is a dry run: it reads the queue, says what
it would do with the oldest item, and writes nothing to the intake, the repositories or its own state.

Publishing one item: fetch, apply it to a temporary worktree of the fetched head, push a `contrib/<id>` branch, open
a pull request, merge it, report to the intake, remove the text. The branch name is written down before anything is
pushed, and every run first asks GitHub what became of it, so a run that dies anywhere neither loses an item nor
publishes it twice. Anything that is not the sender's fault stops the run and leaves the item queued.

Secrets are read from the environment by name and are never put in an argument, a log or a commit.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common import write_json_atomic
from tools import glossary_flags as flags
from tools import submission_content as content
from tools import submission_remote as remote

# Names, not values. Read through these so the settings scan does not list them: they belong to this job on the
# maintainer's server, not to the app's settings page.
JOB_KEY_ENV = "SUBMIT_JOB_KEY"
GITHUB_TOKEN_ENV = "SUBMIT_GITHUB_TOKEN"
DISCORD_TOKEN_ENV = "DISCORD_BOT_TOKEN"
DISCORD_USER_ENV = "DISCORD_USER_ID"

MAX_NEW_SHOWS = 3  # per network per day
MAX_ATTEMPTS = 3
MERGE_TRIES, MERGE_WAIT = 10, 3  # GitHub works out in the background whether a new pull request can be merged
MAX_RESULT_BYTES = 60_000  # the intake takes 64 KiB
DAY = 86400
_GIT_TIMEOUT = 600


class GitError(Exception):
    """git failed; the message names the command, never its output."""


class Busy(Exception):
    """Another run holds the lock."""


STOPS = (content.RepoError, remote.RemoteError, GitError, Busy, OSError)


@dataclass(frozen=True)
class Repo:
    path: Path  # the maintainer's local clone; only its object store and refs are touched
    slug: str  # owner/name on GitHub
    branch: str


@dataclass
class Config:
    intake: remote.Intake
    forge: remote.GitHub | None
    alert: remote.Discord | None
    subs: Repo
    glossaries: Repo
    state_dir: Path
    publish: bool = False
    pause_file: Path | None = None
    sleep: Callable = time.sleep
    wiki: Callable = lambda target: False  # whether the show's wiki disagrees with a flagged entry


def log(message: str) -> None:
    print(f"submissions: {message}", flush=True)


def _log_notes(prefix: str, notes) -> None:
    """A note is logged by its code only, as it can repeat a stranger's text. The dropped words are logged in full:
    each passed the term checks and is in the word list."""
    for note in notes:
        log(f"{prefix}: {note if note.startswith(content.ORDINARY_NOTE) else note.split(':')[0]}")


# --- git -----------------------------------------------------------------------------------


def _git(cwd, *args) -> str:
    # The helper reads the token from the environment when git asks, so it is in no argument and no config file.
    helper = f'!f() {{ echo username=x-access-token; echo "password=${GITHUB_TOKEN_ENV}"; }}; f'
    command = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false"]
    command += ["-c", "user.name=dubtitlerr", "-c", "user.email=dubtitlerr@localhost"]
    command += ["-c", "credential.helper=", "-c", f"credential.helper={helper}", *args]
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=os.environ | {"GIT_TERMINAL_PROMPT": "0"},
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_GIT_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise GitError(f"git {args[0]}: {type(exc).__name__}") from exc
    if result.returncode != 0:
        raise GitError(f"git {args[0]} failed in {cwd}")
    return result.stdout.strip()


@contextlib.contextmanager
def _worktree(repo: Repo):
    """A temporary worktree of what the remote has now. The clone's own checkout is never touched."""
    _git(repo.path, "fetch", "-q", "origin", f"refs/heads/{repo.branch}")
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-submit-") as tmp:
        tree = Path(tmp) / "tree"
        _git(repo.path, "worktree", "add", "-q", "--detach", str(tree), "FETCH_HEAD")
        try:
            yield tree
        finally:
            _git(repo.path, "worktree", "remove", "--force", str(tree))


@contextlib.contextmanager
def _throwaway_clone(repo: Repo):
    """For a dry run: a copy outside the clone, so not even a ref in it changes."""
    url = _git(repo.path, "remote", "get-url", "origin")
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-dry-run-") as tmp:
        tree = Path(tmp) / "tree"
        _git(tmp, "clone", "-q", "--depth=1", "--branch", repo.branch, url, str(tree))
        yield tree


def _remote_head(repo: Repo) -> str:
    listed = _git(repo.path, "ls-remote", "origin", f"refs/heads/{repo.branch}")
    if not listed:
        raise GitError(f"the remote has no branch {repo.branch}")
    return listed.split()[0]


def _remote_branches(repo: Repo, name: str) -> set:
    listed = _git(repo.path, "ls-remote", "origin", f"refs/heads/{name}", f"refs/heads/{name}-*")
    return {line.split("\trefs/heads/", 1)[1] for line in listed.splitlines() if "\trefs/heads/" in line}


# --- state ---------------------------------------------------------------------------------


@contextlib.contextmanager
def lock(path: Path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Busy(f"another run holds {path}") from exc
        yield


class State:
    """What a later run needs after this one dies: results not yet delivered, branch names, alerts already sent, the new
    shows counted per network and the glossary flags waiting for a second signal. Read and written only under the lock."""

    def __init__(self, directory: Path):
        self.path = Path(directory) / "state.json"
        self.outbox, self.branches, self.alerted, self.new_shows, self.flags = {}, {}, [], [], {}
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.outbox, self.branches = dict(data["outbox"]), dict(data["branches"])
            self.alerted, self.new_shows = list(data["alerted"]), list(data["new_shows"])
            self.flags = dict(data.get("flags", {}))  # not in a state file written before flags
        except (ValueError, KeyError, TypeError) as exc:
            raise content.RepoError(f"{self.path} is damaged; look at it before running again: {exc}") from exc

    def save(self) -> None:
        data = {"outbox": self.outbox, "branches": self.branches, "alerted": self.alerted, "new_shows": self.new_shows}
        data["flags"] = self.flags
        write_json_atomic(str(self.path), data, mode=0o600)

    def count_new_show(self, item_id: str, network: str, now: float) -> None:
        """Refuse a network's fourth new show within a day. Counted once per item, however often it is retried."""
        self.new_shows = [row for row in self.new_shows if row[2] > now - DAY]
        if any(row[0] == item_id for row in self.new_shows):
            return
        if sum(row[1] == network for row in self.new_shows) >= MAX_NEW_SHOWS:
            raise content.Refused(f"too_many_new_shows: at most {MAX_NEW_SHOWS} new shows a day from one network")
        self.new_shows.append([item_id, network, now])
        self.save()


# --- publishing ----------------------------------------------------------------------------


def _merge(cfg: Config, repo: Repo, number: int, sha: str) -> bool:
    """True when merged, False on a conflict. Anything else that keeps GitHub from merging stops the run."""
    for _try in range(MERGE_TRIES):
        try:
            if cfg.forge.merge_pr(repo.slug, number, sha):
                return True
        except remote.RemoteError:
            if cfg.forge.get_pr(repo.slug, number)["merged"]:  # it worked and only its answer was lost
                return True
            raise
        pr = cfg.forge.get_pr(repo.slug, number)
        if pr["merged"]:
            return True
        if pr["mergeable"] is False:
            return False
        cfg.sleep(MERGE_WAIT)
    raise remote.RemoteError(
        f"GitHub will not merge pull request #{number} of {repo.slug}: look for a required check or review on {repo.branch}"
    )


def _settle(cfg: Config, repo: Repo, state: State, name: str) -> str | None:
    """What became of earlier attempts under `name`: the merged pull request's address, or None. One that is still
    open is merged if the repository has not moved since it was built, so that a rule which forbids merging leaves one
    pull request and not one a run; otherwise it is closed and the item is checked again."""
    known = state.branches.get(name, {})
    for branch in sorted(set(known) | _remote_branches(repo, name)):
        pr = cfg.forge.find_pr(repo.slug, branch)
        if pr and not pr["merged"] and pr["open"]:
            built = known.get(branch)
            if built and built["base"] == _remote_head(repo) and _merge(cfg, repo, pr["number"], built["head"]):
                return pr["url"]
            cfg.forge.close_pr(repo.slug, pr["number"])
            pr = cfg.forge.find_pr(repo.slug, branch)
            if pr is None or (pr["open"] and not pr["merged"]):
                raise remote.RemoteError("an earlier pull request could not be closed")
        if pr and pr["merged"]:
            return pr["url"]
    return None


def _publish(cfg: Config, repo: Repo, state: State, name: str, apply) -> str | None:
    """Apply a change to the remote's head and merge it; None when there was nothing to change."""
    for _attempt in range(MAX_ATTEMPTS):
        with _worktree(repo) as tree:
            if not apply(tree).changed:
                return None
            taken = set(state.branches.get(name, {})) | _remote_branches(repo, name)
            branch, number = name, 1
            while branch in taken:
                number += 1
                branch = f"{name}-{number}"
            base = _git(tree, "rev-parse", "HEAD")
            _git(tree, "add", "-A", "-f")
            _git(tree, "commit", "-q", "-m", name)
            sha = _git(tree, "rev-parse", "HEAD")
            state.branches.setdefault(name, {})[branch] = {"base": base, "head": sha}
            state.save()
            _git(tree, "push", "-q", "origin", f"HEAD:refs/heads/{branch}")
        pr = cfg.forge.create_pr(repo.slug, branch, repo.branch, name, "Checked and published by the submission job.")
        if _merge(cfg, repo, pr["number"], sha):
            return pr["url"]
        cfg.forge.close_pr(repo.slug, pr["number"])
        if cfg.forge.get_pr(repo.slug, pr["number"])["merged"]:
            return pr["url"]
    raise remote.RemoteError(f"{name} could not be merged in {MAX_ATTEMPTS} attempts")


def _deliver(cfg: Config, state: State, item_id: str) -> None:
    """Send a stored result. Both calls can be repeated."""
    result = state.outbox[item_id]
    if not cfg.intake.result(item_id, result):
        log(f"{item_id}: the intake already has another answer or no longer has the item")
    if result["state"] == "published":
        cfg.intake.delete_body(item_id)
    del state.outbox[item_id]
    state.branches.pop(f"contrib/{item_id}", None)
    state.save()


def _another_network(cfg: Config, waiting: list, network: str) -> bool:
    """Whether an earlier report of the entry came from another network and still stands. A report without a network
    hash proves nothing, and one whose text the maintainer deleted at the intake is withdrawn."""
    unknown = ("", "None")
    if network in unknown:
        return False
    return any(
        row["ip_hash"] not in (*unknown, network) and cfg.intake.stored_body(row["id"], content.MAX_BODY_BYTES + 1) is not None
        for row in waiting
    )


def _decide_flag(cfg: Config, state: State, item: dict, payload: dict) -> dict:
    """The result of one flag (#232). The first report only waits. A report from a second network, or the show's wiki
    disagreeing, removes the entry. What happens to the entry answers the earlier reports too; they go into the outbox
    here and are saved with this item's result."""
    item_id, name, repo = item["id"], f"contrib/{item['id']}", cfg.glossaries
    target = flags.parse_flag(payload)
    waiting = [row for row in state.flags.get(target.key, []) if row["id"] != item_id]
    try:
        # Before any check: once merged, the entry is gone and checking again would refuse it.
        url = _settle(cfg, repo, state, name)
        if url is None:
            with _worktree(repo) as tree:
                flags.check_flag(tree, target)
            if _another_network(cfg, waiting, item["ip_hash"]):
                reason = "second_install"
            elif cfg.wiki(target):
                reason = "wiki"
            else:
                state.flags[target.key] = [*waiting, {"id": item_id, "ip_hash": item["ip_hash"]}]
                return {"state": "waiting_second_install"}
            reports = [row["id"] for row in waiting] + [item_id]
            url = _publish(cfg, repo, state, name, lambda tree: flags.apply_removal(tree, target, reason, reports))
    except content.Refused as exc:
        answer = {"state": "refused", "reasons": list(exc.reasons)}
    else:
        answer = {"state": "published", "pr_url": url}
    for row in waiting:
        state.outbox[row["id"]] = answer
    state.flags.pop(target.key, None)
    return answer


def _decide(cfg: Config, state: State, item: dict) -> dict:
    """The intake result for one queued item, publishing it on the way when it passes."""
    item_id, name = item["id"], f"contrib/{item['id']}"
    kind = None
    try:
        kind, payload = content.parse(cfg.intake.body(item_id, content.MAX_BODY_BYTES + 1))
        if kind == "flag":
            kind = None  # the intake's results do not know this kind
            return _decide_flag(cfg, state, item, payload)
        repo, apply_item = (cfg.subs, content.apply_lines) if kind == "lines" else (cfg.glossaries, content.apply_glossary)

        def apply(tree):
            change = apply_item(tree, payload)
            _log_notes(item_id, change.notes)  # before the new-show limit, which can refuse the item
            if change.new_show:
                state.count_new_show(item_id, item["ip_hash"], time.time())
            return change

        # Before any check: once merged, checking again would call a published item stale.
        url = _settle(cfg, repo, state, name) or _publish(cfg, repo, state, name, apply)
    except content.Refused as exc:
        _log_notes(item_id, exc.notes)
        result = {"state": "refused", "reasons": list(exc.reasons)} | ({"kind": kind} if kind else {})
        # Encoded, a character can take twelve bytes: a result the intake turns away would be resent for ever.
        while len(json.dumps(result)) > MAX_RESULT_BYTES and len(result["reasons"]) > 1:
            result["reasons"].pop()
        return result
    return {"state": "published", "pr_url": url, "kind": kind}


def _process(cfg: Config, state: State) -> None:
    done = set()
    while item := cfg.intake.next():
        item_id = item["id"]
        if item_id in done:
            raise remote.RemoteError("the intake handed out an item that already has its result")
        done.add(item_id)
        result = _decide(cfg, state, item)
        codes = ", ".join(reason.split(":")[0] for reason in result.get("reasons", []))
        log(f"{item_id}: {result['state']}{f' ({codes})' if codes else ''}")
        state.outbox[item_id] = result
        state.save()
        for answered in list(state.outbox):  # a flag also answers the earlier reports of its entry
            _deliver(cfg, state, answered)


# --- takedowns -----------------------------------------------------------------------------


def _alert_takedowns(cfg: Config, state: State) -> bool:
    """Tell the maintainer about every new takedown request. Nothing is removed by itself. False when one failed."""
    try:
        for takedown in cfg.intake.takedowns("open"):
            item_id = takedown["id"]
            if item_id not in state.alerted:
                what = json.dumps({name: str(takedown.get(name, ""))[:300] for name in ("show", "episode", "reason")})
                cfg.alert.send(f"DubTitlerr takedown request {item_id}\n{what}", item_id)
                state.alerted.append(item_id)
                state.save()
            cfg.intake.mark_takedown(item_id, "notified")
            state.alerted.remove(item_id)
            state.save()
    except remote.RemoteError as exc:
        log(f"takedown alerts failed: {exc}")
        return False
    return True


def _is_for(body: bytes, key: str) -> bool | None:
    """Whether a stored text is a submission for the episode; None when it cannot be ruled out. A wrong envelope is
    still stored text, so `content.parse` is not used."""
    if len(body) > content.MAX_BODY_BYTES:
        return None
    try:
        data = json.loads(
            body.decode("utf-8-sig"), object_pairs_hook=content._no_duplicates, parse_constant=content._no_constants
        )
    except (ValueError, RecursionError):
        return None
    payload = data.get("payload") if isinstance(data, dict) else None
    if not isinstance(payload, dict):
        return None
    if isinstance(payload.get("episode_key"), str):
        return content._fold(payload["episode_key"]) == content._fold(key)
    if data.get("kind") in ("glossary", "flag") and isinstance(payload.get("show_file"), str):
        return False  # a glossary and a flag on one belong to no episode
    return None


def _close_open(cfg: Config, repo: Repo, state: State, name: str) -> None:
    """Close every pull request left open under `name`. Unlike `_settle` it never merges one."""
    for branch in sorted(set(state.branches.get(name, {})) | _remote_branches(repo, name)):
        pr = cfg.forge.find_pr(repo.slug, branch)
        if pr and pr["open"] and not pr["merged"]:
            cfg.forge.close_pr(repo.slug, pr["number"])
            pr = cfg.forge.find_pr(repo.slug, branch)
            if pr is None or pr["open"] or pr["merged"]:
                raise remote.RemoteError("an earlier pull request could not be closed")


def _stored_for(cfg: Config, key: str, seen: dict) -> tuple:
    """(ids of the stored submissions for the episode, whether every stored text could be read and ruled in or out).
    `seen` keeps each answer by id: a stored text never changes, so it is downloaded once."""
    found, complete = [], True
    try:
        listed = cfg.intake.stored()
    except remote.RemoteError as exc:
        log(f"the stored submissions cannot be listed: {exc}")
        return found, False
    for row in listed:
        item_id = row["id"]
        match = seen.get(item_id)
        if match is None:
            try:
                body = cfg.intake.stored_body(item_id, content.MAX_BODY_BYTES + 1)
            except remote.RemoteError as exc:
                log(f"{item_id}: cannot be read: {exc}")
                complete = False
                continue
            match = seen[item_id] = False if body is None else _is_for(body, key)
        if match is None:
            log(f"{item_id}: is not a readable submission, so it is not ruled out; look at it in the intake")
            complete = False
        elif match:
            found.append(item_id)
    return found, complete


def _purge(cfg: Config, state: State, key: str, seen: dict) -> bool:
    """Delete every stored submission for the episode. False unless all of them are certainly gone."""
    found, complete = _stored_for(cfg, key, seen)
    for item_id in found:
        name = f"contrib/{item_id}"
        try:
            # Once its text is gone the item is never handed out again, so what a run left open is closed now.
            _close_open(cfg, cfg.subs, state, name)
            state.branches.pop(name, None)
            state.save()
            cfg.intake.delete_body(item_id)
            log(f"{item_id}: stored submission deleted")
        except STOPS as exc:
            log(f"{item_id}: not deleted: {exc}")
            complete = False
    return complete


def remove(cfg: Config, key: str, takedown_id: str | None = None) -> int:
    """The maintainer's takedown of one episode: what is published, then what is still waiting at the intake."""
    seen = {}

    def apply(tree):
        change = content.apply_takedown(tree, key)
        # A mistyped key must not pass for a takedown; an episode that is only queued is not one.
        if change.changed and not change.found and not _stored_for(cfg, key, seen)[0]:
            raise content.Refused("not_found: nothing is published or queued under this key")
        return change

    try:
        if not cfg.publish:
            with _throwaway_clone(cfg.subs) as tree:
                apply(tree)
                _git(tree, "add", "-A", "-f")
                log(f"DRY RUN: would commit\n{_git(tree, 'status', '--short') or 'nothing'}")
            found, complete = _stored_for(cfg, key, seen)
            for item_id in found:
                log(f"DRY RUN: would delete the stored submission {item_id}")
            return 0 if complete else 1
        with lock(cfg.state_dir / "job.lock"):
            state = State(cfg.state_dir)
            name = f"contrib/takedown-{hashlib.sha256(key.encode('utf-8')).hexdigest()[:24]}"
            earlier = _settle(cfg, cfg.subs, state, name)  # finishes or closes what a run that died left open
            url = _publish(cfg, cfg.subs, state, name, apply) or earlier
            state.branches.pop(name, None)
            state.save()
            log(f"removed by {url}" if url else "it is already removed and blocked")
            # Only now: what arrives during the purge is stopped by the blocklist just published.
            purged = _purge(cfg, state, key, seen)
    except (content.Refused, *STOPS) as exc:
        log(f"not removed: {exc}")
        return 1
    if not purged:
        log("stored submissions may remain, so the takedown stays open: run the same command again")
        return 1
    if takedown_id:
        try:
            cfg.intake.mark_takedown(takedown_id, "closed")
        except remote.RemoteError as exc:
            log(f"the request {takedown_id} could not be closed, run the same command again: {exc}")
            return 1
    return 0


def restore(cfg: Config, target: flags.Target) -> int:
    """The maintainer's undo of one applied flag."""

    def apply(tree):
        return flags.apply_restore(tree, target)

    try:
        if not cfg.publish:
            with _throwaway_clone(cfg.glossaries) as tree:
                changed = apply(tree).changed
                log(f"DRY RUN: would {'put the entry back' if changed else 'change nothing, it is already back'}")
            return 0
        with lock(cfg.state_dir / "job.lock"):
            state = State(cfg.state_dir)
            name = f"contrib/restore-{hashlib.sha256(target.key.encode('utf-8')).hexdigest()[:24]}"
            earlier = _settle(cfg, cfg.glossaries, state, name)  # finishes or closes what a run that died left open
            url = _publish(cfg, cfg.glossaries, state, name, apply) or earlier
            state.branches.pop(name, None)
            state.save()
            log(f"put back by {url}" if url else "it is already back")
    except (content.Refused, *STOPS) as exc:
        log(f"not restored: {exc}")
        return 1
    return 0


def list_takedowns(cfg: Config) -> int:
    """Open and notified requests with their contact details, on the maintainer's screen only."""
    try:
        for state in ("open", "notified"):
            for takedown in cfg.intake.takedowns(state):
                print(json.dumps(takedown))  # JSON keeps a sender's control characters out of the terminal
    except remote.RemoteError as exc:
        log(str(exc))
        return 1
    return 0


# --- the run -------------------------------------------------------------------------------


def _dry_run(cfg: Config) -> None:
    log(f"DRY RUN: {len(cfg.intake.takedowns('open'))} takedown request(s) would be alerted")
    item = cfg.intake.next()
    if item is None:
        log("DRY RUN: the queue is empty")
        return
    try:
        kind, payload = content.parse(cfg.intake.body(item["id"], content.MAX_BODY_BYTES + 1))
        repo, apply_item = (cfg.subs, content.apply_lines) if kind == "lines" else (cfg.glossaries, content.apply_glossary)
        if kind == "flag":
            repo, apply_item = cfg.glossaries, lambda tree, flag: flags.check_flag(tree, flags.parse_flag(flag))
        with _throwaway_clone(repo) as tree:
            change = apply_item(tree, payload)  # None for a flag
            _log_notes(f"DRY RUN: {item['id']}", getattr(change, "notes", ()))
    except content.Refused as exc:
        _log_notes(f"DRY RUN: {item['id']}", exc.notes)
        log(f"DRY RUN: {item['id']} would be refused ({', '.join(r.split(':')[0] for r in exc.reasons)})")
        return
    outcome = "wait for a second signal or be applied" if kind == "flag" else "be published"
    log(f"DRY RUN: {item['id']} would {outcome} ({repo.slug})")


def run(cfg: Config) -> int:
    """One pass over the takedowns and the queue. 0 when everything was handled, 1 when something stopped it."""
    if cfg.pause_file and os.path.lexists(cfg.pause_file):
        log(f"paused: {cfg.pause_file} exists")
        return 0
    try:
        if not cfg.publish:
            _dry_run(cfg)
            return 0
        with lock(cfg.state_dir / "job.lock"):
            state = State(cfg.state_dir)
            for item_id in list(state.outbox):
                _deliver(cfg, state, item_id)
            alerted = _alert_takedowns(cfg, state)
            _process(cfg, state)
    except STOPS as exc:
        log(f"stopped: {exc}")
        return 1
    return 0 if alerted else 1


def _arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", nargs="?", choices=("run", "takedowns", "remove", "restore"), default="run")
    parser.add_argument("--intake-url", required=True)
    parser.add_argument("--subs-repo", required=True, type=Path, help="local clone of the shared subtitle repository")
    parser.add_argument("--glossary-repo", required=True, type=Path, help="local clone of the shared glossary repository")
    parser.add_argument("--subs-slug", default="XenaRathon/DubTitlerr-subtitles")
    parser.add_argument("--glossary-slug", default="XenaRathon/DubTitlerr-glossaries")
    parser.add_argument("--subs-branch", default="master")
    parser.add_argument("--glossary-branch", default="master")
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--pause-file", type=Path, help="nothing runs while this file exists")
    parser.add_argument("--publish", action="store_true", help="really publish; without it nothing is written")
    parser.add_argument("--key", help="remove: show/season/episode")
    parser.add_argument("--takedown-id", help="remove: the request to close")
    parser.add_argument("--show-file", help="restore: the glossary's file name")
    parser.add_argument("--field", choices=flags.FIELDS, help="restore: where the entry was")
    parser.add_argument("--entry", help="restore: the removed entry")
    parser.add_argument("--value", help="restore: what a removed hard_fix wrote")
    args = parser.parse_args(argv)
    if args.command == "remove" and not args.key:
        parser.error("remove needs --key")
    if args.command == "restore" and not (args.show_file and args.field and args.entry):
        parser.error("restore needs --show-file, --field and --entry")
    return args


def main(argv=None) -> int:
    args = _arguments(argv)
    publishing = args.publish and args.command != "takedowns"
    needed = [JOB_KEY_ENV] + ([GITHUB_TOKEN_ENV, DISCORD_TOKEN_ENV, DISCORD_USER_ENV] if publishing else [])
    missing = [name for name in needed if not os.environ.get(name)]
    if missing:
        print(f"submissions: not set in the environment: {', '.join(missing)}", file=sys.stderr)
        return 2
    try:
        intake = remote.Intake(args.intake_url, os.environ.get(JOB_KEY_ENV))
    except ValueError as exc:
        print(f"submissions: --intake-url: {exc}", file=sys.stderr)
        return 2
    cfg = Config(
        intake=intake,
        forge=remote.GitHub(os.environ.get(GITHUB_TOKEN_ENV)) if publishing else None,
        alert=remote.Discord(os.environ.get(DISCORD_TOKEN_ENV), os.environ.get(DISCORD_USER_ENV)) if publishing else None,
        subs=Repo(args.subs_repo.resolve(), args.subs_slug, args.subs_branch),
        glossaries=Repo(args.glossary_repo.resolve(), args.glossary_slug, args.glossary_branch),
        state_dir=args.state_dir,
        publish=args.publish,
        pause_file=args.pause_file,
        wiki=flags.wiki_check(Path(__file__).resolve().parents[1] / "glossaries", log),
    )
    if args.command == "restore":
        given = {"show_file": args.show_file, "field": args.field, "entry": args.entry}
        try:
            target = flags.parse_flag(given | ({} if args.value is None else {"value": args.value}))
        except content.Refused as exc:
            print(f"submissions: {exc}", file=sys.stderr)
            return 2
        return restore(cfg, target)
    if args.command == "takedowns":
        return list_takedowns(cfg)
    if args.command == "remove":
        return remove(cfg, args.key, args.takedown_id)
    return run(cfg)


if __name__ == "__main__":
    raise SystemExit(main())
