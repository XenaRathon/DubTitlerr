"""The Contribute action (#223): show exactly what would be sent, then send that to the intake.

A preview builds the request body once and keeps its bytes here; a send names the preview and posts those bytes, so
the browser cannot change them. Before it is shown, an episode is checked the way the receiving job checks it
(`tools/submission_content.py`), against what the shared repository holds now. Nothing is sent without an intake
address (`CONTRIBUTE_URL`, no default) and a confirmation, and nothing is retried. A glossary is checked against the
shared format only, not against the published glossary, so the job may still answer that it adds nothing.

Building a preview reads the public shared subtitle repository on GitHub, which tells GitHub which show is looked at.
"""

from __future__ import annotations

import http.client
import ipaddress
import json
import os
import re
import secrets
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import common
import community_glossary
import contribution_checks
import feedback_prompt
import glossary
import review_glossary
import review_record
import settings_registry
import settings_store
from tools import export_subtitles, glossary_flags, submission_content, submission_remote

ADDRESS = "CONTRIBUTE_URL"
SUBTITLE_RIGHTS_VERSION = 1
SUBTITLE_RIGHTS = (
    "I may share these lines. They are what is said in the English dub, and DubTitlerr may check them, publish them in "
    "its public subtitle repository and pass them on. They stay public until they are taken down."
)
GLOSSARY_RIGHTS_VERSION = 1
GLOSSARY_RIGHTS = (
    "I may share these terms, and I dedicate them to the public domain under CC0 1.0. They are published in "
    "DubTitlerr's public glossary repository."
)
FLAG_RIGHTS_VERSION = 1
FLAG_RIGHTS = (
    "I think this shared glossary entry is wrong. DubTitlerr may keep this report and use it to remove the entry from "
    "its public glossary."
)
SHARED_REPO = "XenaRathon/DubTitlerr-subtitles"
SHARED_BRANCH = "master"
API = "https://api.github.com/repos"
RAW = "https://raw.githubusercontent.com"
USER_AGENT = "dubtitlerr-contribute"
MAX_REPLY = 4 * 1024 * 1024
_TIMEOUT = 30
PREVIEW_SECONDS = 30 * 60
MAX_PENDING = 20
SENT_FILE = "contributions.jsonl"
EXPORT_OPTIONS: dict = {}  # tests stand in for ffmpeg and ffprobe here

_COMMIT = re.compile(r"[0-9a-f]{40}\Z")
_ITEM = re.compile(r"[0-9a-f]{48}\Z")
_SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|(?:^|_)PAT(?:_|$)", re.IGNORECASE)
_FOLDER_NAME = re.compile(r"(?:DIR|ROOTS?|_PATH|_FILE|_REPO|_PREFIX|_FLAG|MAPPINGS)$")
_IPV6 = re.compile(r"(?<![\w:.])[0-9A-Fa-f:]*:[0-9A-Fa-f:]*:[0-9A-Fa-f:.]*")
# What must never leave this computer. The job's own checks refuse links and more in dialogue; a glossary may hold a
# wiki address, so links as such are not listed here.
_PRIVATE = (
    ("local_path", contribution_checks._LOCAL_PATH),
    ("local_path", re.compile(r"(?<![\w.:/])/(?:data|config|app|opt|srv|share|etc|usr|volume\d+)/")),
    ("local_path", re.compile(r"\b(?:file|ssh|sftp|smb|nfs)://", re.IGNORECASE)),
    ("key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY|(?<![A-Za-z0-9])(?:AKIA|ASIA)[0-9A-Z]{16}")),
    ("email_address", re.compile(r"[\w.+-]@[\w-]+\.[A-Za-z]{2}")),
    ("network_address", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")),
    ("network_address", re.compile(r"\blocalhost\b|[\w-]\.(?:local|lan|internal|home\.arpa|ts\.net)\b", re.IGNORECASE)),
    (
        "key",
        re.compile(r"(?<![A-Za-z0-9])(?:(?:sk|pk|ghp|gho|ghs|github_pat|xox[abp]|hf)[-_][A-Za-z0-9_-]{16,}|AIza[\w-]{30,})"),
    ),
)

_PENDING: dict = {}
_PENDING_LOCK = threading.Lock()


class _LookupFailed(Exception):
    pass


def http_call(method: str, url: str, headers: dict, data: bytes | None = None, cap: int = MAX_REPLY) -> tuple:
    """(status, at most `cap` bytes). Redirects are not followed; no answer raises OSError or HTTPException."""
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.build_opener(submission_remote._NoRedirect).open(request, timeout=_TIMEOUT) as response:
            body = response.read(cap)
            if len(body) < cap and response.length:
                raise OSError("the reply was cut short")
            return response.status, body
    except urllib.error.HTTPError as exc:
        exc.close()
        return exc.code, b""


def _address() -> str | None:
    """The intake's address, or None when there is none usable: then nothing is offered and nothing is sent."""
    url = os.environ.get(ADDRESS, "").strip()
    if not url or settings_registry.url_problem(url) or settings_registry.url_port(url)[1]:
        return None
    return url.rstrip("/") if urllib.parse.urlsplit(url).scheme == "https" else None


def enabled() -> bool:
    return _address() is not None


def _refused(*reasons: str) -> dict:
    return {"state": "refused", "reasons": list(reasons)}


# --- what must not be sent ----------------------------------------------------------------


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(key)
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _own_values() -> set:
    """This install's secrets and folder names, as the settings registry and the environment know them."""
    state = settings_store.load()
    if state.error or state.secrets_error:
        raise submission_content.Refused(
            "settings_unreadable: this install's settings or secrets cannot be read, so private data cannot be ruled out"
        )
    registry = settings_registry.REGISTRY
    values = {*state.secret_values.values(), *state.conn_keys.values()}
    values |= {
        value for name, value in os.environ.items() if _SECRET_NAME.search(name) or registry.get(name, {}).get("type") == "secret"
    }
    out = {value for value in values if len(value) >= 8}
    for name, entry in registry.items():
        folder = entry["type"] == "path_list" or _FOLDER_NAME.search(name) or str(entry["default"]).startswith("/")
        if folder:
            parts = (part.rstrip("/") for part in re.split(r"[:=,;]", os.environ.get(name, "")))
            out |= {part for part in parts if len(part) > 3 and "/" in part}
    return out


def _has_ipv6(text: str) -> bool:
    for found in _IPV6.finditer(text):
        address = found.group().rstrip(".")
        if address.endswith(":") and not address.endswith("::"):
            address = address[:-1]
        if address.strip(":"):  # a bare "::" is punctuation
            try:
                ipaddress.IPv6Address(address)
            except ValueError:
                continue
            return True
    return False


def _private(payload: dict) -> list:
    """Reasons to keep `payload` here. They never quote what was found."""
    own = _own_values()
    found = set()
    for text in _strings(payload):
        found |= {code for code, pattern in _PRIVATE if pattern.search(text)}
        if _has_ipv6(text):
            found.add("network_address")
        if any(value in text for value in own):
            found.add("own_secret_or_folder")
    return [f"{code}: something in it looks private, so nothing can be sent until it is removed" for code in sorted(found)]


# --- the preview ---------------------------------------------------------------------------


def _fields(value, name: str, out: dict) -> dict:
    """{field path: the values sent under it}."""
    if isinstance(value, dict) and value:
        for key, item in value.items():
            _fields(item, f"{name}.{key}" if name else key, out)
    elif isinstance(value, list) and value:
        for item in value:
            _fields(item, f"{name}[]", out)
    else:
        out.setdefault(name, []).append(value)
    return out


def _shown(values: list) -> str:
    first = json.dumps(values[0], ensure_ascii=False)
    first = first if len(first) <= 120 else first[:119] + "…"
    return first if len(values) == 1 else f"{len(values)} values, the first {first}"


def _prepare(kind: str, rights: str, rights_version: int, payload: dict, files: list) -> dict:
    address = _address()
    version = feedback_prompt.app_version()
    if address is None or version is None:
        return _refused("not_available: no intake address is set, or this install's version cannot be read")
    envelope = {
        "schema": 1,
        "kind": kind,
        "app_version": version,
        "rights_text_version": rights_version,
        "payload": payload,
    }
    try:
        body = json.dumps(envelope, ensure_ascii=False, indent=1, allow_nan=False).encode("utf-8")
    except ValueError:
        return _refused("bad_text: some text cannot be written as UTF-8")
    if len(body) > submission_content.MAX_BODY_BYTES:
        return _refused("too_large: the submission is over 1 MiB")
    token = secrets.token_urlsafe(24)
    with _PENDING_LOCK:
        for old in [key for key, item in _PENDING.items() if time.monotonic() - item["made"] > PREVIEW_SECONDS]:
            del _PENDING[old]
        while len(_PENDING) >= MAX_PENDING:
            del _PENDING[next(iter(_PENDING))]
        _PENDING[token] = {
            "body": body,
            "kind": kind,
            "address": address,
            "made": time.monotonic(),
            "lock": threading.Lock(),
            "result": None,
        }
    return {
        "state": "ready",
        "token": token,
        "address": address,
        "rights": rights,
        "files": files,
        "fields": [{"name": name, "value": _shown(values)} for name, values in _fields(envelope, "", {}).items()],
        "body": body.decode("utf-8"),
    }


# --- subtitles -----------------------------------------------------------------------------


def _spoken_lines(stem: str, store: dict) -> tuple:
    """(episode key, duration, lines) as the publisher would export this episode: the `.ass` where there is one."""
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-contribute-") as tmp:
        entry = export_subtitles.export_episode(stem, tmp, store=store, **EXPORT_OPTIONS)
        if entry is None:
            raise submission_content.Refused(
                "not_shareable: this episode has no subtitle of this install's own that could be published "
                "(the server log says why)"
            )
        parts = (entry["show"], entry["season"], entry["episode_title"])
        base = Path(tmp, parts[0], parts[1])
        ass = srt = None
        if entry["files"]["ass"]:
            ass = export_subtitles.decompress_ass((base / (parts[2] + export_subtitles.ASS_SUFFIX)).read_bytes())
        if entry["files"]["srt"]:
            srt = (base / (parts[2] + export_subtitles.SRT_SUFFIX)).read_bytes()
    cards = contribution_checks._cards(*(None if d is None else contribution_checks._text_of(d) for d in (ass, srt)))
    lines = [
        {"start_ms": c["start_ms"], "end_ms": c["end_ms"], "text": review_record.canonical_text(c["text"])}
        for c in sorted(cards, key=lambda c: (c["start_ms"], c["end_ms"]))
    ]
    return export_subtitles.entry_key(*parts), entry["duration_seconds"], lines


def _get(url: str) -> bytes:
    try:
        status, body = http_call("GET", url, {"User-Agent": USER_AGENT}, cap=MAX_REPLY + 1)
    except (OSError, http.client.HTTPException) as exc:
        raise _LookupFailed(type(exc).__name__) from exc
    if status != 200 or len(body) > MAX_REPLY:
        raise _LookupFailed(f"HTTP {status}" if status != 200 else "the file is too large")
    return body


def _get_json(url: str) -> dict:
    try:
        value = json.loads(_get(url))
    except (ValueError, RecursionError):
        value = None
    if not isinstance(value, dict):
        raise _LookupFailed("the reply is not the expected JSON")
    return value


def _listing(sha: str) -> dict:
    """{name: sha} of one directory, complete or not at all."""
    data = _get_json(f"{API}/{SHARED_REPO}/git/trees/{urllib.parse.quote(sha, safe='')}")
    try:
        names = {row["path"]: row["sha"] for row in data["tree"]}
        whole = data["truncated"] is False and names and all(isinstance(v, str) for pair in names.items() for v in pair)
    except (KeyError, TypeError):
        whole = False
    if not whole:
        raise _LookupFailed("a directory listing is incomplete")
    return names


def _mirror_names(root: Path, top: dict, show: str, season: str) -> None:
    """Empty stand-ins for what `subtitles/` holds around this episode: the job refuses a new key by those names."""
    if "subtitles" not in top:
        return
    shows = _listing(top["subtitles"])
    for name in shows:
        submission_content._path(root, "subtitles", name).mkdir(parents=True, exist_ok=True)
    if show not in shows:
        return
    seasons = _listing(shows[show])
    for name in seasons:
        submission_content._path(root, "subtitles", show, name).mkdir(exist_ok=True)
    if season in seasons:
        for name in _listing(seasons[season]):
            submission_content._path(root, "subtitles", show, season, name).touch()


def _fetch_published(root: Path, key: str) -> str | None:
    """Copy into `root` what the job would look at for this episode. The published version's hash, or None only when
    the repository was read and holds nothing under this key."""
    show, season, title = submission_content.episode_parts(key)
    try:
        commit = _get_json(f"{API}/{SHARED_REPO}/git/ref/heads/{SHARED_BRANCH}")["object"]["sha"]
    except (KeyError, TypeError) as exc:
        raise _LookupFailed("the branch cannot be read") from exc
    if not isinstance(commit, str) or not _COMMIT.fullmatch(commit):
        raise _LookupFailed("the branch cannot be read")

    def copy(*parts: str) -> None:
        url = f"{RAW}/{SHARED_REPO}/{commit}/" + "/".join(urllib.parse.quote(part, safe="") for part in parts)
        data = _get(url)
        target = root.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    top = _listing(commit)
    if submission_content.BLOCKLIST in top:
        copy(submission_content.BLOCKLIST)
    manifests = _listing(top["manifest"]) if "manifest" in top else {}
    submission_content._refuse_near(show, [name.removesuffix(".json") for name in manifests])
    _mirror_names(root, top, show, season)
    if f"{show}.json" not in manifests:
        return None
    copy("manifest", f"{show}.json")
    fold = submission_content._fold
    for entry in submission_content._entries(root, show):
        if (fold(entry["season"]), fold(entry["episode_title"])) != (fold(season), fold(title)):
            continue
        if (entry["season"], entry["episode_title"]) != (season, title):
            return None  # the job's run over `root` refuses the other spelling
        files = entry.get("files") if isinstance(entry.get("files"), dict) else {}
        listed = (
            (export_subtitles.ASS_SUFFIX, files.get("ass")),
            (export_subtitles.SRT_SUFFIX, files.get("srt")),
            (review_record.REVIEW_SUFFIX, entry.get("review")),
        )
        for suffix, present in listed:
            if present:
                copy("subtitles", show, season, title + suffix)
        if not isinstance(entry.get("sha256"), str):
            raise _LookupFailed("the published entry has no hash")
        return entry["sha256"]
    return None


def preview_lines(stem: str, store: dict) -> dict:
    """The submission of one episode's spoken lines."""
    if not enabled():
        return _refused("not_available: no intake address is set")
    try:
        key, duration, lines = _spoken_lines(stem, store)
        payload = {
            "episode_key": key,
            "rights_confirmed": True,
            "duration_seconds": duration,
            "base_sha256": None,
            "lines": lines,
        }
        private = _private(payload)
        if private:
            return _refused(*private)
        with tempfile.TemporaryDirectory(prefix="dubtitlerr-contribute-") as tmp:
            payload["base_sha256"] = _fetch_published(Path(tmp), key)
            # The job's own run over a copy of what is published, so what it would refuse is said before sending.
            submission_content.apply_lines(Path(tmp), dict(payload))
    except submission_content.Refused as exc:
        return _refused(*exc.reasons)
    except (_LookupFailed, submission_content.RepoError) as exc:
        common.log(f"contribute: the shared repository could not be read: {exc}")
        return _refused("lookup_failed: what is published could not be read, so nothing can be sent now; try again later")
    except Exception as exc:  # noqa: BLE001 - an unforeseen episode is refused, never sent
        common.log(f"contribute: {os.path.basename(stem)}: {type(exc).__name__}: {exc}")
        return _refused("check_failed: the episode could not be prepared (the server log says why)")
    files = [{"name": os.path.basename(export_subtitles.find_video(stem) or stem), "use": "its spoken lines and their times"}]
    return _prepare("lines", SUBTITLE_RIGHTS, SUBTITLE_RIGHTS_VERSION, payload, files)


# --- glossaries ----------------------------------------------------------------------------


def preview_glossary(show) -> dict:
    """The submission of one show's shareable glossary terms."""
    if not enabled():
        return _refused("not_available: no intake address is set")
    try:
        _raw, local = review_glossary._load(review_glossary._check_show(show))
        local = glossary.drop_flagged(local, review_glossary._flags(show))
        shared, _dropped = community_glossary.share_copy(local)
        if not any(shared.get(field) for field in submission_content._TERM_FIELDS):
            return _refused("nothing_to_share: this glossary has no terms that can be shared")
        name = submission_content._glossary_filename(f"{show}.json")
        payload = {"rights_confirmed": True, "show_file": name, "glossary": shared}
        private = _private(payload)
        if private:
            return _refused(*private)
        _clean, rejected = community_glossary.validate_shared(json.dumps(shared, ensure_ascii=False).encode("utf-8"))
        if rejected:
            return _refused(*(f"bad_glossary: {item['field']}: {item['reason']}" for item in rejected))
    except submission_content.Refused as exc:
        return _refused(*exc.reasons)
    except review_glossary._Refused:
        return _refused("unknown_show: there is no readable glossary for this show")
    except (OSError, ValueError, RecursionError) as exc:
        common.log(f"contribute: glossary: {type(exc).__name__}: {exc}")
        return _refused("bad_glossary: the glossary could not be prepared (the server log says why)")
    files = [{"name": name, "use": "its shareable terms; verified marks and other local keys stay here"}]
    return _prepare("glossary", GLOSSARY_RIGHTS, GLOSSARY_RIGHTS_VERSION, payload, files)


# --- flags ---------------------------------------------------------------------------------


def preview_flag(show, field, entry, value=None) -> dict:
    """The report that one shared-glossary entry is wrong (#231), built from what was flagged here, never from the
    request. The payload is the job's flag form and holds nothing else."""
    if not enabled():
        return _refused("not_available: no intake address is set")
    try:
        records = review_glossary._flags(review_glossary._check_show(show))
        wanted = glossary.flag_key(field, entry, value)
        record = next((r for r in records if glossary.flag_key(r["field"], r["entry"], r.get("value")) == wanted), None)
        if record is None:
            return _refused("not_flagged: flag this entry first")
        name = submission_content._glossary_filename(f"{show}.json")
        payload = {"show_file": name, "field": record["field"], "entry": record["entry"]}
        if record["field"] == "hard_fixes":
            payload["value"] = record.get("value")
        private = _private(payload)
        if private:
            return _refused(*private)
        glossary_flags.parse_flag(payload)
    except submission_content.Refused as exc:
        return _refused(*exc.reasons)
    except review_glossary._Refused:
        return _refused("unknown_show: there is no readable glossary or flag record for this show")
    except (OSError, ValueError) as exc:
        common.log(f"contribute: flag: {type(exc).__name__}: {exc}")
        return _refused("bad_flag: the flag could not be prepared (the server log says why)")
    files = [{"name": name, "use": "the one entry you flagged; nothing else from your glossary"}]
    return _prepare("flag", FLAG_RIGHTS, FLAG_RIGHTS_VERSION, payload, files)


# --- sending -------------------------------------------------------------------------------


def _failed(message: str) -> dict:
    return {"state": "failed", "message": message}


_UNCERTAIN = {
    "state": "uncertain",
    "message": "No readable answer came back, so it may have arrived. Sending again sends the very same submission.",
}
_ANSWERS = {
    429: "Too many submissions for now. Try again later.",
    503: "The intake is paused or not ready. Try again later.",
    507: "The intake is full. Try again later.",
}


def _receipt(reply: bytes, address: str) -> dict | None:
    """The "sent" answer, or None unless the link is the intake's own page for this submission."""
    try:
        data = json.loads(reply)
        item, url = data["id"], data["status_url"]
        link, home = urllib.parse.urlsplit(url), urllib.parse.urlsplit(address)
        ours = (
            _ITEM.fullmatch(item)
            and settings_registry.url_problem(url) == ""
            and link.scheme == "https"
            and (link.hostname, link.port or 443) == (home.hostname, home.port or 443)
            and link.path == f"{home.path}/v1/submissions/{item}"
        )
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return None
    return {"state": "sent", "id": item, "status_url": url} if ours else None


def _keep(kind: str, sent: dict) -> None:
    """The link is the only way back to a submission, so it is written down at once."""
    row = {"at": int(time.time()), "kind": kind, "id": sent["id"], "status_url": sent["status_url"]}
    path = os.path.join(settings_store.config_dir(), SENT_FILE)
    try:
        with os.fdopen(
            os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600), "a", encoding="utf-8"
        ) as handle:
            handle.write(json.dumps(row) + "\n")
    except OSError as exc:
        common.log(f"contribute: sent, but the link could not be saved ({type(exc).__name__}): {sent['status_url']}")


def _post(item: dict) -> dict:
    address = _address()
    if address is None or address != item["address"]:
        return _failed("The intake address changed. Preview again.")
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    try:
        status, reply = http_call("POST", address + "/v1/submissions", headers, item["body"], cap=4096)
    except (OSError, http.client.HTTPException) as exc:
        common.log(f"contribute: no answer from the intake ({type(exc).__name__})")
        return dict(_UNCERTAIN)
    if status == 202:
        sent = _receipt(reply, address)
        if sent is None:
            return dict(_UNCERTAIN)
        _keep(item["kind"], sent)
        item["result"] = sent
        return sent
    common.log(f"contribute: the intake answered HTTP {status}")
    if status in _ANSWERS:
        return _failed(_ANSWERS[status])
    if 300 <= status < 400:
        return _failed("The intake address answers with a redirect, which is not followed. Check the address.")
    if 400 <= status < 500:
        return _failed(f"The intake did not take it (HTTP {status}).")
    return dict(_UNCERTAIN)


def send(token, confirmed) -> dict:
    """Post a previewed submission, once. Only a literal true confirms."""
    if confirmed is not True:
        return _failed("Confirm the statement first.")
    item = _PENDING.get(token) if isinstance(token, str) else None
    if item is None:
        return _failed("This preview is no longer held. Preview again.")
    with item["lock"]:
        if item["result"] is not None:
            return item["result"]
        if time.monotonic() - item["made"] > PREVIEW_SECONDS:
            return _failed("This preview is too old. Preview again.")
        return _post(item)
