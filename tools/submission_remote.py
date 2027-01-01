#!/usr/bin/env python3
"""The three services the submission job talks to: the intake queue, GitHub and Discord (#223).

Every call that does not get the answer it expects raises `RemoteError`, so a failed lookup is never read as
"nothing there". Redirects are never followed: each request carries a credential.
"""

from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.parse
import urllib.request

_TIMEOUT = 60
_MAX_REPLY = 4 * 1024 * 1024
_ID = re.compile(r"[0-9a-f]{48}\Z")
_LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")


class RemoteError(Exception):
    """A service did not answer as expected. The message never holds a credential or a reply body."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _Client:
    def __init__(self, base: str, headers: dict):
        url = urllib.parse.urlsplit(base)
        if url.scheme != "https" and not (url.scheme == "http" and url.hostname in _LOCAL_HOSTS):
            raise ValueError("the address must be https (plain http is allowed only for this machine)")
        self.base, self.headers = base.rstrip("/"), headers
        self.opener = urllib.request.build_opener(_NoRedirect)

    def call(self, method: str, path: str, data=None, *, ok=(200,), cap: int = _MAX_REPLY) -> tuple:
        """(status, at most `cap` bytes). A status outside `ok` raises."""
        headers = dict(self.headers)
        if data is not None:
            data = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(request, timeout=_TIMEOUT) as response:
                status, body = response.status, response.read(cap)
                # A sized read returns what arrived when the connection drops: the rest is still expected.
                if len(body) < cap and response.length:
                    raise RemoteError(f"{method} {path.split('?')[0]}: the reply was cut short")
        except urllib.error.HTTPError as exc:
            status, body = exc.code, b""
            exc.close()
        except (OSError, http.client.HTTPException) as exc:
            raise RemoteError(f"{method} {path.split('?')[0]}: {type(exc).__name__}") from exc
        if status not in ok:
            raise RemoteError(f"{method} {path.split('?')[0]}: HTTP {status}")
        return status, body

    def json(self, method: str, path: str, data=None, *, ok=(200,), shape=dict):
        _status, body = self.call(method, path, data, ok=ok)
        try:
            value = json.loads(body)
        except (ValueError, RecursionError):
            value = None
        if not isinstance(value, shape):
            raise RemoteError(f"{method} {path.split('?')[0]}: the reply is not the expected JSON")
        return value


def _checked_id(value) -> str:
    """An id goes into a path, a branch name and a commit: only the intake's own form is used."""
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise RemoteError("the intake sent an id that is not 48 hexadecimal characters")
    return value


class Intake:
    """The job's routes of the intake Worker."""

    def __init__(self, base: str, job_key: str):
        self.client = _Client(base, {"Authorization": f"Bearer {job_key}", "User-Agent": "dubtitlerr-submission-job"})

    def next(self) -> dict | None:
        """The oldest queued item, or None when the queue is empty."""
        status, body = self.client.call("GET", "/v1/queue/next", ok=(200, 204))
        if status == 204:
            return None
        try:
            item = json.loads(body)
            return {"id": _checked_id(item["id"]), "ip_hash": str(item["ip_hash"])}
        except (ValueError, KeyError, TypeError) as exc:
            raise RemoteError("the intake's next item cannot be read") from exc

    def body(self, item_id: str, cap: int) -> bytes:
        """The text that was sent, cut off at `cap` bytes."""
        return self.client.call("GET", f"/v1/queue/{_checked_id(item_id)}/body", cap=cap)[1]

    def result(self, item_id: str, result: dict) -> bool:
        """False when the intake already holds another answer for this item, or no longer has it."""
        status, _body = self.client.call("POST", f"/v1/queue/{_checked_id(item_id)}/result", result, ok=(200, 404, 409))
        return status == 200

    def stored_body(self, item_id: str, cap: int) -> bytes | None:
        """As `body`, but None when the intake no longer holds the text."""
        status, body = self.client.call("GET", f"/v1/queue/{_checked_id(item_id)}/body", ok=(200, 404), cap=cap)
        return None if status == 404 else body

    def delete_body(self, item_id: str) -> None:
        self.client.call("DELETE", f"/v1/queue/{_checked_id(item_id)}/body", ok=(200, 404))

    def takedowns(self, state: str = "open") -> list:
        """Every takedown in `state`, all pages."""
        return self._pages("/v1/queue/takedowns", "takedowns", {"state": state})

    def stored(self) -> list:
        """Every submission whose text the intake still holds, all pages."""
        return self._pages("/v1/queue/stored", "submissions", {})

    def _pages(self, path: str, name: str, query: dict) -> list:
        """A list that does not come to its end raises: part of it is never returned as all of it."""
        found, after, seen = [], None, set()
        while True:
            asked = urllib.parse.urlencode(query | ({"after": after} if after else {}))
            page = self.client.json("GET", f"{path}?{asked}" if asked else path)
            items = page.get(name)
            if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
                raise RemoteError(f"the intake's list of {name} cannot be read")
            for item in items:
                _checked_id(item.get("id"))
            found += items
            if page.get("more") is False:
                return found
            after = page.get("next")
            if page.get("more") is not True or not isinstance(after, str) or after in seen:
                raise RemoteError(f"the intake's list of {name} does not end")
            seen.add(after)

    def mark_takedown(self, item_id: str, state: str) -> None:
        # 409: it is already past this state.
        self.client.call("POST", f"/v1/queue/takedowns/{_checked_id(item_id)}", {"state": state}, ok=(200, 409))


class GitHub:
    """Pull requests (https://docs.github.com/en/rest/pulls/pulls)."""

    def __init__(self, token: str, base: str = "https://api.github.com"):
        self.client = _Client(
            base,
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "dubtitlerr-submission-job",
            },
        )

    def find_pr(self, repo: str, branch: str) -> dict | None:
        """The pull request from `branch`, a merged one first; None only when GitHub says there is none."""
        owner = repo.split("/")[0]
        query = urllib.parse.urlencode({"head": f"{owner}:{branch}", "state": "all", "per_page": 100})
        pulls = self.client.json("GET", f"/repos/{repo}/pulls?{query}", shape=list)
        if len(pulls) >= 100:
            raise RemoteError("too many pull requests for one branch to be sure of them all")
        try:
            found = [
                {
                    "number": int(pr["number"]),
                    "url": str(pr["html_url"]),
                    "merged": bool(pr["merged_at"]),
                    "open": pr["state"] == "open",
                }
                for pr in pulls
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise RemoteError("GitHub's pull request list cannot be read") from exc
        found.sort(key=lambda pr: (not pr["merged"], not pr["open"]))
        return found[0] if found else None

    def create_pr(self, repo: str, branch: str, base: str, title: str, text: str) -> dict:
        data = {"head": branch, "base": base, "title": title, "body": text}
        pr = self.client.json("POST", f"/repos/{repo}/pulls", data, ok=(201,))
        try:
            return {"number": int(pr["number"]), "url": str(pr["html_url"])}
        except (KeyError, TypeError, ValueError) as exc:
            raise RemoteError("GitHub's new pull request cannot be read") from exc

    def get_pr(self, repo: str, number: int) -> dict:
        """Whether it is merged, and `mergeable`: None while GitHub is still working it out."""
        pr = self.client.json("GET", f"/repos/{repo}/pulls/{number}")
        if "merged" not in pr or "mergeable" not in pr:
            raise RemoteError("GitHub's pull request cannot be read")
        return {"merged": bool(pr["merged"]), "mergeable": pr["mergeable"]}

    def merge_pr(self, repo: str, number: int, sha: str) -> bool:
        """False when GitHub does not merge it now (405) or the head moved (409); `get_pr` says more."""
        data = {"sha": sha, "merge_method": "merge"}
        status, _body = self.client.call("PUT", f"/repos/{repo}/pulls/{number}/merge", data, ok=(200, 405, 409))
        return status == 200

    def close_pr(self, repo: str, number: int) -> None:
        # 422: it can no longer be closed (it was merged meanwhile); the caller looks again.
        self.client.call("PATCH", f"/repos/{repo}/pulls/{number}", {"state": "closed"}, ok=(200, 422))


class Discord:
    """One direct message to the maintainer from their bot (https://discord.com/developers/docs)."""

    def __init__(self, token: str, user_id: str, base: str = "https://discord.com/api/v10"):
        self.user_id = user_id
        self.client = _Client(
            base,
            {"Authorization": f"Bot {token}", "User-Agent": "DiscordBot (https://github.com/XenaRathon/DubTitlerr, 1)"},
        )

    def send(self, text: str, nonce: str) -> None:
        """`nonce` makes Discord answer a repeat of the same message with the first one instead of sending again."""
        channel = self.client.json("POST", "/users/@me/channels", {"recipient_id": self.user_id}).get("id")
        if not isinstance(channel, str) or not channel.isdigit():
            raise RemoteError("Discord gave no channel")
        message = {"content": text[:2000], "nonce": nonce[:25], "enforce_nonce": True, "allowed_mentions": {"parse": []}}
        self.client.json("POST", f"/channels/{channel}/messages", message)
