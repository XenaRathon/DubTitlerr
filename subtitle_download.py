#!/usr/bin/env python3
"""Download a ready-made subtitle from the public DubTitlerr subtitles repository.

The public repository (`XenaRathon/DubTitlerr-subtitles`, branch `master`) publishes a
per-show manifest and usually an `.ass.xz` + `.srt` pair per episode; an entry's
`files.ass` may be `null` for `.srt`-only entries. This module only offers an entry whose
show, season, episode code, release title, release tags and running time match the local
episode exactly; near matches wait for the retiming story (#222). A `null` `.ass` offers
only the published `.srt` and never derives an `.ass.xz` path from the title. When the
manifest names a release (`release_name` or `release`) it must match the local file's
trailing release tags; when it does not, two local encodes of one episode with different
release tags are refused rather than offered the same entry twice.

Security boundaries:

* The upstream host is fixed (`raw.githubusercontent.com` by default). Request URLs are
  built only from that base plus validated manifest paths; dot segments are refused both
  raw and percent-encoded, including double-encoded forms.
* Redirects off the fixed origin are refused before any request to the new target.
* Every request has a wall-clock timeout and a byte ceiling; `.ass.xz` also has a
  decompressed-size ceiling so a small compressed file cannot expand without bound.
* File hashes from the manifest are verified (compressed AND unpacked ASS, and SRT)
  before anything is written. A failed download writes nothing and removes any partial
  temp; an existing subtitle, stamp, embedded Dubtitles track or human-reviewed episode
  is refused without being overwritten.

The delivery is a sidecar beside the video with the normal `OUTPUT_SUFFIX` name plus a
`.dubtitles.done` stamp carrying `"origin": "shared"` and its provenance. The stamp is
valid for `common.stamp_valid`, so `generate.py` and `merge_pass.sh` skip the episode
instead of re-transcribing or re-muxing over it. The sidecar is never embedded by this
module, so `tools/export_subtitles.py` finds no Dubtitles track to republish; the
`origin` field is also recorded for the explicit export guard tracked separately.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import lzma
import math
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse

import common
import decisions
import unresolved
from tools.export_subtitles import probe_duration_seconds, published_title

REPO = "XenaRathon/DubTitlerr-subtitles"
REPO_REF = "master"
HOST = "raw.githubusercontent.com"
BASE_URL = f"https://{HOST}/{REPO}/{REPO_REF}/"

# The public manifests currently run to about half a megabyte (One Pace has 499 entries).
MAX_MANIFEST_BYTES = 8 * 1024 * 1024
MAX_COMPRESSED_BYTES = 16 * 1024 * 1024
MAX_SUBTITLE_BYTES = 32 * 1024 * 1024
MAX_SRT_BYTES = 16 * 1024 * 1024
HTTP_TIMEOUT_S = 15.0
DURATION_TOLERANCE_S = 0.5
STATUSES = ("reviewed", "partially_reviewed", "unreviewed")
_VIDEO_EXTS = (".mkv", ".mp4", ".m4v")
_SUBTITLE_EXTS = (".ass", ".srt", ".ssa", ".vtt", ".sub", ".idx", ".sup")
_SHA_RE = re.compile(r"[0-9a-f]{64}")
_EPISODE_CODE_RE = re.compile(r"(?<![A-Za-z0-9])S\d{1,3}E\d{1,4}(?![A-Za-z0-9])", re.IGNORECASE)
_LOCK = threading.Lock()


class SubtitleDownloadError(Exception):
    """A refusal or upstream failure with the HTTP status the review route should return."""

    status = 502

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.message = message
        if status is not None:
            self.status = status


def _contained(root: str, path: str, *, label: str = "library root") -> str:
    """Resolve `path` with realpath and require it to stay strictly inside `root`.

    Every local filesystem path in this module goes through here. Dot segments are refused
    lexically so traversal cannot even rewrite an in-tree spelling, then realpath resolves
    symlinks and the result must start with the realpath of the allowed root plus os.sep --
    the containment guard CodeQL's py/path-injection query recognises. Returns the resolved
    path so callers use the checked value, never the tainted original. `label` names the
    root in refusals ("library root" or "output root")."""
    if not isinstance(path, str) or not path:
        raise SubtitleDownloadError(f"refusing an empty local path under the {label}", status=400)
    if any(part in (".", "..") for part in path.replace("\\", "/").split("/")):
        raise SubtitleDownloadError(f"refusing a local path with dot segments under the {label}", status=400)
    try:
        real_root = os.path.realpath(root)
        real_path = os.path.realpath(path)
    except (OSError, ValueError, UnicodeError) as exc:
        raise SubtitleDownloadError(f"refusing an invalid local path under the {label}: {exc}", status=400) from exc
    if not real_path.startswith(real_root + os.sep):
        raise SubtitleDownloadError(f"refusing a local path outside the {label}", status=400)
    return real_path


def _contained_roots(roots, path: str, *, label: str = "library root") -> str:
    """`_contained` against the first configured root that contains `path`."""
    candidates = [roots] if isinstance(roots, (str, os.PathLike)) else list(roots)
    if not candidates:
        raise SubtitleDownloadError(f"refusing a local path outside the {label}", status=400)
    last_error = None
    for root in candidates:
        try:
            return _contained(root, path, label=label)
        except SubtitleDownloadError as exc:
            last_error = exc
            if not str(exc).startswith(f"refusing a local path outside the {label}"):
                raise
    raise (
        last_error if last_error is not None else SubtitleDownloadError(f"refusing a local path outside the {label}", status=400)
    )


def _library_roots(roots=None) -> list[str]:
    """The configured library roots review_server.py serves (ROOTS from MERGE_ROOTS)."""
    if roots is not None:
        raw = list(roots) if isinstance(roots, (list, tuple, set)) else [roots]
    else:
        env = os.environ.get("MERGE_ROOTS")
        if env is not None:
            raw = env.split(":")
        else:
            review_server = sys.modules.get("review_server")
            configured = getattr(review_server, "ROOTS", None) if review_server is not None else None
            raw = list(configured) if configured is not None else ["/data/Media/Anime Library"]
    return [os.fspath(root) for root in raw if isinstance(root, (str, os.PathLike)) and os.fspath(root)]


def _review_candidates(stem: str, roots: list[str], suffix: str) -> list[str]:
    """Validated review-sidecar paths: OUTPUT_ROOT mirror(s) first, then beside the media."""
    safe_stem = _contained_roots(roots, stem, label="library root")
    candidates: list[str] = []
    for root in roots:
        real_root = os.path.realpath(root)
        if not safe_stem.startswith(real_root + os.sep):
            continue
        relative = safe_stem[len(real_root) + 1 :]
        mirror_root = common.out_path(root)
        if common.OUTPUT_ROOT and os.path.normpath(mirror_root) != os.path.normpath(root):
            raw = os.path.join(mirror_root, relative + suffix)
            candidates.append(_contained(common.OUTPUT_ROOT, raw, label="output root"))
    library_candidate = _contained_roots(roots, safe_stem + suffix, label="library root")
    candidates.append(library_candidate)
    return list(dict.fromkeys(candidates))


def _read_review_json(stem: str, roots: list[str], suffix: str):
    """First existing review sidecar JSON/JSONL content, or None when absent/unreadable."""
    for path in _review_candidates(stem, roots, suffix):
        try:
            with open(path, encoding="utf-8") as handle:
                return handle.read()
        except FileNotFoundError:
            continue
        except OSError:
            return None
    return None


def _queue_has_resolved(stem: str, roots: list[str]) -> bool:
    raw = _read_review_json(stem, roots, unresolved.SUFFIX)
    if raw is None:
        return False
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and entry.get("resolved"):
            return True
    return False


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _norm(value) -> str:
    return unicodedata.normalize("NFC", value) if isinstance(value, str) else ""


def _safe_show(show: str) -> str:
    show = _norm(show)
    if (
        not show
        or show in (".", "..")
        or any(char in show for char in ("/", "\\", "\x00"))
        or any(ord(char) < 0x20 or ord(char) == 0x7F for char in show)
    ):
        raise SubtitleDownloadError("refusing an unsafe show folder name", status=400)
    return show


def _local_show(stem: str) -> str:
    return _norm(os.path.basename(os.path.dirname(os.path.dirname(stem))))


def _local_season(stem: str) -> str:
    return _norm(os.path.basename(os.path.dirname(stem)))


def _release_name(stem_or_basename: str) -> str:
    """The trailing release tags left after published_title() stripped the episode title."""
    base = os.path.basename(stem_or_basename)
    raw = _norm(base)
    title = _norm(published_title(base))
    if raw.startswith(title):
        return raw[len(title) :].strip()
    return ""


def _release_key(value: str | None) -> str:
    """Compare release tags without case, bracket punctuation or extra whitespace."""
    text = _norm(value or "").casefold()
    text = re.sub(r"[\[\]]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _local_release_keys(stem: str, title: str, roots: list[str]) -> set[str]:
    """Release-tag keys of every local video encode whose published title is this episode's."""
    safe_stem = _contained_roots(roots, stem, label="library root")
    parent = os.path.dirname(safe_stem)
    keys = set()
    try:
        names = os.listdir(parent)
    except OSError:
        names = []
    for name in names:
        base, ext = os.path.splitext(name)
        if ext.lower() not in _VIDEO_EXTS:
            continue
        if _norm(published_title(base)) != title:
            continue
        keys.add(_release_key(_release_name(base)))
    if not keys:
        keys.add(_release_key(_release_name(os.path.basename(safe_stem))))
    return keys


def _find_video(stem: str, roots: list[str]) -> str | None:
    for ext in _VIDEO_EXTS:
        path = _contained_roots(roots, stem + ext, label="library root")
        if os.path.isfile(path):
            return path
    return None


def _episode_code(title: str) -> str | None:
    matches = _EPISODE_CODE_RE.findall(title or "")
    return matches[0].upper() if len(matches) == 1 else None


def _unquote_all(value: str, rounds: int = 4) -> str:
    out = value
    for _ in range(rounds):
        decoded = urllib.parse.unquote(out)
        if decoded == out:
            break
        out = decoded
    return out


def _unsafe_path_text(path: str) -> bool:
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        return True
    return any(part in (".", "..") for part in path.replace("\\", "/").split("/"))


def is_safe_relative_repo_path(path) -> bool:
    """True only for a manifest path this module is willing to request.

    It must be a relative `subtitles/...` path ending in `.ass.xz` or `.srt`, with no
    backslash, query, fragment, NUL/control, or `.`/`..` segment at any decoding depth."""
    if not isinstance(path, str) or not path or path.startswith("/"):
        return False
    try:
        path.encode("utf-8")
    except UnicodeEncodeError:
        return False
    if any(char in path for char in ("\\", "?", "#", "\x00")):
        return False
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        return False
    if not path.startswith("subtitles/"):
        return False
    if not (path.endswith(".ass.xz") or path.endswith(".srt")):
        return False
    decoded = _unquote_all(path)
    if _unsafe_path_text(decoded) or not decoded.startswith("subtitles/"):
        return False
    parts = decoded.split("/")
    if any(not part for part in parts):
        return False
    if not (decoded.endswith(".ass.xz") or decoded.endswith(".srt")):
        return False
    return True


def _origin(url: str) -> tuple[str, str, int]:
    split = urllib.parse.urlsplit(url)
    if split.username or split.password:
        raise SubtitleDownloadError("refusing an upstream URL with credentials", status=502)
    if split.scheme not in ("https", "http") or not split.hostname:
        raise SubtitleDownloadError("refusing an unsupported upstream URL", status=502)
    try:
        port = split.port or (443 if split.scheme == "https" else 80)
    except ValueError as exc:
        raise SubtitleDownloadError("refusing an upstream URL with an invalid port", status=502) from exc
    return (split.scheme, split.hostname.lower(), port)


def _same_origin(url: str, origin: tuple[str, str, int]) -> bool:
    try:
        return _origin(url) == origin
    except SubtitleDownloadError:
        return False


def _base_url(base_url: str | None) -> str:
    value = BASE_URL if base_url is None else base_url
    if not isinstance(value, str) or not value.endswith("/"):
        raise SubtitleDownloadError("the subtitles repository base URL is invalid", status=502)
    _origin(value)  # validation only
    return value


def _repo_url(base_url: str | None, relative: str) -> str:
    base = _base_url(base_url)
    if _unsafe_path_text(relative) or _unsafe_path_text(_unquote_all(relative)):
        raise SubtitleDownloadError("refusing a repository path with dot segments", status=502)
    if relative.startswith("/") or "\\" in relative or "?" in relative or "#" in relative:
        raise SubtitleDownloadError("refusing an unsafe repository path", status=502)
    try:
        encoded = "/".join(urllib.parse.quote(part, safe="") for part in relative.split("/"))
    except UnicodeEncodeError as exc:
        raise SubtitleDownloadError("refusing an unsafe repository path", status=502) from exc
    return base + encoded


def _manifest_url(show: str, base_url: str | None) -> str:
    return _repo_url(base_url, f"manifest/{_safe_show(show)}.json")


_REDIRECT_STATUSES = (301, 302, 303, 307, 308)
_MAX_REDIRECTS = 10


def _redirect_target(current_url: str, location: str, origin, base_path: str) -> str:
    target = urllib.parse.urljoin(current_url, location)
    if not _same_origin(target, origin):
        raise SubtitleDownloadError("redirect off the fixed host refused", status=502)
    target_path = urllib.parse.urlsplit(target).path
    location_path = urllib.parse.urlsplit(location).path
    for path in (target_path, location_path):
        if _unsafe_path_text(path) or _unsafe_path_text(_unquote_all(path)):
            raise SubtitleDownloadError("redirect to a dot-segment path refused", status=502)
    if not target_path.startswith(base_path) or not _unquote_all(target_path).startswith(base_path):
        raise SubtitleDownloadError("redirect outside the fixed subtitles repository refused", status=502)
    return target


def _fetch(url: str, *, base_url: str | None, max_bytes: int, timeout: float | None = None) -> bytes:
    base = _base_url(base_url)
    origin = _origin(base)
    base_path = urllib.parse.urlsplit(base).path
    if not _same_origin(url, origin):
        raise SubtitleDownloadError("refusing a URL outside the fixed subtitles host", status=502)
    split = urllib.parse.urlsplit(url)
    if _unsafe_path_text(split.path) or _unsafe_path_text(_unquote_all(split.path)):
        raise SubtitleDownloadError("refusing a URL with dot segments", status=502)
    limit_s = HTTP_TIMEOUT_S if timeout is None else timeout
    deadline = time.monotonic() + limit_s
    current_url = url
    expired = threading.Event()
    try:
        for redirects in range(_MAX_REDIRECTS + 1):
            split = urllib.parse.urlsplit(current_url)
            if not _same_origin(current_url, origin):
                raise SubtitleDownloadError("refusing a URL outside the fixed subtitles host", status=502)
            if _unsafe_path_text(split.path) or _unsafe_path_text(_unquote_all(split.path)):
                raise SubtitleDownloadError("refusing a URL with dot segments", status=502)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise SubtitleDownloadError("the subtitles repository request timed out", status=502)
            port = split.port or (443 if split.scheme == "https" else 80)
            conn_cls = http.client.HTTPSConnection if split.scheme == "https" else http.client.HTTPConnection
            conn = conn_cls(split.hostname, port, timeout=max(0.001, remaining))
            response = None
            timer = None
            sock = None
            target = urllib.parse.quote(split.path or "/", safe="/%:@!$&'()*+,;=-._~")
            if split.query:
                target += "?" + urllib.parse.quote(split.query, safe="=&%:@!$'()*+,;/?-._~")
            try:
                conn.connect()
                sock = conn.sock
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SubtitleDownloadError("the subtitles repository request timed out", status=502)
                expired.clear()
                if sock is not None:
                    try:
                        sock.settimeout(max(0.001, remaining))
                    except OSError:
                        pass

                    def expire(bound=sock):
                        expired.set()
                        try:
                            bound.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass

                    timer = threading.Timer(remaining, expire)
                    timer.daemon = True
                    timer.start()
                headers = {"User-Agent": "DubTitlerr-subtitle-download", "Accept": "*/*", "Connection": "close"}
                conn.request("GET", target, headers=headers)
                response = conn.getresponse()
                status = response.status
                if status in _REDIRECT_STATUSES:
                    location = response.getheader("Location")
                    if not isinstance(location, str) or not location.strip():
                        raise SubtitleDownloadError("redirect without a Location target refused", status=502)
                    current_url = _redirect_target(current_url, location.strip(), origin, base_path)
                    if redirects >= _MAX_REDIRECTS:
                        raise SubtitleDownloadError("too many redirects from the subtitles repository", status=502)
                    continue
                if status == 404:
                    raise SubtitleDownloadError("the published subtitle file was not found (404)", status=404)
                if status != 200:
                    raise SubtitleDownloadError(f"the subtitles repository answered HTTP {status}", status=502)
                declared = response.getheader("Content-Length")
                if declared is not None:
                    try:
                        declared_n = int(declared)
                    except (TypeError, ValueError):
                        declared_n = None
                    if declared_n is not None and declared_n > max_bytes:
                        raise SubtitleDownloadError(
                            f"upstream response is too large ({declared_n} bytes; limit {max_bytes})", status=502
                        )
                data = bytearray()
                read = getattr(response, "read1", response.read)
                while True:
                    remaining = deadline - time.monotonic()
                    if expired.is_set() or remaining <= 0:
                        raise SubtitleDownloadError("the subtitles repository request timed out", status=502)
                    if sock is not None:
                        try:
                            sock.settimeout(max(0.001, remaining))
                        except OSError:
                            pass
                    chunk = read(4096)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > max_bytes:
                        raise SubtitleDownloadError(f"upstream response is too large (limit {max_bytes} bytes)", status=502)
                if expired.is_set() or time.monotonic() > deadline:
                    raise SubtitleDownloadError("the subtitles repository request timed out", status=502)
                return bytes(data)
            finally:
                if timer is not None:
                    timer.cancel()
                if response is not None:
                    try:
                        response.close()
                    except Exception:
                        pass
                try:
                    conn.close()
                except Exception:
                    pass
    except SubtitleDownloadError:
        raise
    except (TimeoutError, http.client.HTTPException, OSError) as exc:
        lowered = str(exc).lower()
        if expired.is_set() or isinstance(exc, TimeoutError) or "timed out" in lowered or "timeout" in lowered:
            raise SubtitleDownloadError("the subtitles repository request timed out", status=502) from exc
        if isinstance(exc, http.client.HTTPException):
            raise SubtitleDownloadError("the subtitles repository sent an invalid HTTP response", status=502) from exc
        raise SubtitleDownloadError("could not reach the subtitles repository", status=502) from exc
    raise SubtitleDownloadError("too many redirects from the subtitles repository", status=502)


def _decompress_xz(raw: bytes, max_bytes: int) -> bytes:
    decompressor = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
    try:
        out = decompressor.decompress(raw, max_length=max_bytes + 1)
    except lzma.LZMAError as exc:
        raise SubtitleDownloadError("the compressed subtitle is corrupt or not XZ", status=502) from exc
    if len(out) > max_bytes:
        raise SubtitleDownloadError(f"the subtitle is too large after decompression (limit {max_bytes} bytes)", status=502)
    if not decompressor.eof:
        raise SubtitleDownloadError("the compressed subtitle is truncated or has trailing data", status=502)
    if decompressor.unused_data:
        raise SubtitleDownloadError("the compressed subtitle has unexpected trailing bytes", status=502)
    return out


def _json_constant(token: str):
    raise ValueError(f"invalid JSON constant {token}")


def _hashes(value) -> bool:
    return isinstance(value, str) and bool(_SHA_RE.fullmatch(value))


def _validate_file_record(value, *, kind: str) -> dict | None:
    if not isinstance(value, dict):
        return None
    path = value.get("path")
    if not is_safe_relative_repo_path(path):
        return None
    if kind == "ass" and not path.endswith(".ass.xz"):
        return None
    if kind == "srt" and not path.endswith(".srt"):
        return None
    sha = value.get("sha256")
    if not _hashes(sha):
        return None
    out = {"format": kind, "path": path, "sha256": sha}
    if kind == "ass":
        uncompressed = value.get("uncompressed_sha256")
        if not _hashes(uncompressed):
            return None
        out["compressed_sha256"] = sha
        out["uncompressed_sha256"] = uncompressed
        out["label"] = "ASS with signs and songs"
    else:
        out["label"] = "SRT dialogue only"
    return out


def _validate_entry(entry) -> dict | None:
    if not isinstance(entry, dict):
        return None
    show, season, title = entry.get("show"), entry.get("season"), entry.get("episode_title")
    if not all(isinstance(part, str) and part.strip() for part in (show, season, title)):
        return None
    if any(any(char in part for char in ("/", "\\", "\x00")) for part in (show, season, title)):
        return None
    duration = entry.get("duration_seconds")
    if isinstance(duration, bool) or not isinstance(duration, (int, float)):
        return None
    duration = float(duration)
    if not math.isfinite(duration) or duration <= 0:
        return None
    status = entry.get("status")
    if status not in STATUSES:
        return None
    files = entry.get("files")
    if not isinstance(files, dict):
        return None
    ass = None if files.get("ass") is None else _validate_file_record(files.get("ass"), kind="ass")
    srt = None if files.get("srt") is None else _validate_file_record(files.get("srt"), kind="srt")
    if files.get("ass") is not None and ass is None:
        return None
    if files.get("srt") is not None and srt is None:
        return None
    formats = [record for record in (ass, srt) if record is not None]
    if not formats:
        return None
    release_name = _entry_release(entry)
    if release_name is False:
        return None
    source = entry.get("source")
    return {
        "show": _norm(show),
        "season": _norm(season),
        "episode_title": _norm(title),
        "release_name": release_name,
        "duration_seconds": duration,
        "status": status,
        "sha256": entry.get("sha256") if isinstance(entry.get("sha256"), str) else "",
        "source_stamp": source if isinstance(source, str) else None,
        "formats": formats,
    }


def _entry_release(entry: dict) -> str | bool | None:
    """The manifest entry's release name, None when absent, False when malformed."""
    for key in ("release_name", "release", "release_title"):
        if key not in entry or entry[key] is None:
            continue
        value = entry[key]
        if not isinstance(value, str) or not value.strip():
            return False
        return _norm(value).strip()
    return None


def _load_manifest(raw: bytes, *, show: str) -> list[dict]:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SubtitleDownloadError("the published manifest is not valid UTF-8", status=502) from exc
    try:
        doc = json.loads(text, parse_constant=_json_constant)
    except (ValueError, RecursionError) as exc:
        raise SubtitleDownloadError("the published manifest is not valid JSON", status=502) from exc
    if not isinstance(doc, list):
        raise SubtitleDownloadError("the published manifest is not a list of episodes", status=502)
    manifest_show = _safe_show(show)
    out = []
    for entry in doc:
        clean = _validate_entry(entry)
        if clean is not None and clean["show"] == manifest_show:
            out.append(clean)
    return out


def _existing_subtitle(stem: str, roots: list[str]) -> str | None:
    safe_stem = _contained_roots(roots, stem, label="library root")
    parent = os.path.dirname(safe_stem)
    base = os.path.basename(safe_stem)
    try:
        names = sorted(os.listdir(parent))
    except OSError:
        return None
    for name in names:
        if name.casefold() == "subs":
            full = _contained_roots(roots, os.path.join(parent, name), label="library root")
            if os.path.isdir(full):
                return full
            continue
        if not name.startswith(base + "."):
            continue
        if os.path.splitext(name)[1].lower() in _SUBTITLE_EXTS:
            return _contained_roots(roots, os.path.join(parent, name), label="library root")
    return None


def _dubtitles_track_index(video: str):
    from tools.export_subtitles import dubtitles_stream_index

    return dubtitles_stream_index(video)


def _human_review_reason(stem: str, show: str, roots: list[str]) -> str:
    safe_stem = _contained_roots(roots, stem, label="library root")
    if _queue_has_resolved(safe_stem, roots):
        return "A human review is recorded for this episode; refusing to overwrite it."
    raw_show = os.path.basename(os.path.dirname(os.path.dirname(safe_stem)))
    stores = []
    names = [
        raw_show,
        _norm(raw_show),
        unicodedata.normalize("NFD", raw_show),
        show,
        unicodedata.normalize("NFD", show),
    ]
    for candidate in dict.fromkeys(names):
        if candidate:
            stores.append(decisions.load(candidate, decisions.DECISIONS_DIR))
    if any(decisions.removals_for(store, safe_stem) for store in stores):
        return "A human review is recorded for this episode; refusing to overwrite it."
    raw_conf = _read_review_json(safe_stem, roots, ".dubtitles.conf.json")
    try:
        cards = json.loads(raw_conf) if raw_conf is not None else []
    except ValueError:
        cards = []
    if isinstance(cards, list):
        for card in cards:
            if not isinstance(card, dict):
                continue
            text = card.get("text", "")
            if isinstance(text, str) and text and any(decisions.for_orig(store, text) for store in stores):
                return "A human review is recorded for this episode; refusing to overwrite it."
    return ""


def _blocked_reason(stem: str, show: str, video: str | None, roots: list[str]) -> str:
    existing = _existing_subtitle(stem, roots)
    if existing is not None:
        return f"An existing subtitle ({os.path.basename(existing)}) is already beside this video; refusing to overwrite it."
    stamp_path = _contained_roots(roots, stem + common.STAMP_SUFFIX, label="library root")
    if os.path.exists(stamp_path):
        return "An existing subtitle stamp is already recorded for this video; refusing to overwrite it."
    if video is not None:
        video = _contained_roots(roots, video, label="library root")
        if _dubtitles_track_index(video) is not None:
            return "The video already carries an embedded Dubtitles track; refusing to overwrite it."
    return _human_review_reason(stem, show, roots)


def _no_match(
    stem: str, show: str, season: str, title: str, local_duration, reason: str, match=None, release_name: str = ""
) -> dict:
    return {
        "found": False,
        "stem": stem,
        "show": show,
        "season": season,
        "local": {"episode_title": title, "release_name": release_name or None, "duration_seconds": local_duration},
        "reason": reason,
        "match": match,
        "downloadable": False,
        "blocked_reason": "",
    }


def lookup(stem: str, *, base_url: str | None = None, probe=None, roots=None) -> dict:
    """Look up an exact shared subtitle match for one local episode stem."""
    requested_stem = str(stem)
    roots = _library_roots(roots)
    stem = _contained_roots(roots, requested_stem, label="library root")
    show = _local_show(stem)
    season = _local_season(stem)
    base_name = os.path.basename(stem)
    title = _norm(published_title(base_name))
    local_release = _release_name(base_name)
    video = _find_video(stem, roots)
    probe_fn = probe_duration_seconds if probe is None else probe
    local_duration = probe_fn(video) if video is not None else None
    if video is None:
        return _no_match(
            requested_stem,
            show,
            season,
            title,
            local_duration,
            "The video file for this episode was not found.",
            release_name=local_release,
        )
    if local_duration is None:
        return _no_match(
            requested_stem,
            show,
            season,
            title,
            local_duration,
            "The episode's running time could not be read, so it cannot be matched.",
            release_name=local_release,
        )
    if not show:
        return _no_match(
            requested_stem,
            show,
            season,
            title,
            local_duration,
            "The show folder could not be determined.",
            release_name=local_release,
        )
    url = _manifest_url(show, base_url)
    try:
        raw = _fetch(url, base_url=base_url, max_bytes=MAX_MANIFEST_BYTES)
    except SubtitleDownloadError as exc:
        if exc.status == 404:
            return _no_match(
                requested_stem,
                show,
                season,
                title,
                local_duration,
                f"No published manifest was found for {show}.",
                release_name=local_release,
            )
        raise
    entries = _load_manifest(raw, show=show)
    local_code = _episode_code(title)
    local_release_key = _release_key(local_release)
    local_release_keys = _local_release_keys(stem, title, roots)
    exact = []
    near_reason = ""
    for entry in entries:
        entry_code = _episode_code(entry["episode_title"])
        if entry["show"] != show:
            near_reason = near_reason or f"The published manifest entry is for another show ({entry['show']})."
            continue
        if entry["season"] != season:
            near_reason = near_reason or f"The season does not match ({entry['season']} vs {season})."
            continue
        if not local_code or not entry_code or local_code != entry_code:
            near_reason = near_reason or "The episode number does not match."
            continue
        if entry["episode_title"] != title:
            near_reason = near_reason or "The release title does not match."
            continue
        if entry["release_name"] is not None:
            if _release_key(entry["release_name"]) != local_release_key:
                near_reason = near_reason or (
                    f"The release name does not match (published entry is for {entry['release_name']!r}, "
                    f"your file is {local_release or 'untagged'!r})."
                )
                continue
        elif len(local_release_keys) > 1:
            tags = ", ".join(sorted(key or "untagged" for key in local_release_keys))
            near_reason = near_reason or (
                f"The manifest entry does not name a release and this episode has {len(local_release_keys)} local encodes "
                f"with different release tags ({tags}); refusing to guess."
            )
            continue
        delta = abs(float(entry["duration_seconds"]) - float(local_duration))
        if delta > DURATION_TOLERANCE_S + 1e-9:
            near_reason = (
                f"The running time differs by {delta:.1f} s (the published subtitle is {entry['duration_seconds']:.1f} s);"
                " near matches wait for retiming."
            )
            continue
        exact.append((entry, delta))
    if not exact:
        reason = near_reason or "The published manifest has no exact match for this episode."
        return _no_match(requested_stem, show, season, title, local_duration, reason, release_name=local_release)
    if len(exact) > 1:
        return _no_match(
            requested_stem,
            show,
            season,
            title,
            local_duration,
            "More than one published manifest entry matches this episode exactly; refusing an ambiguous match.",
            release_name=local_release,
        )
    entry, delta = exact[0]
    blocked = _blocked_reason(stem, show, video, roots)
    manifest_sha = _sha256(raw)
    manifest_rel = f"manifest/{show}.json"
    formats = [dict(record) for record in entry["formats"]]
    match = {
        "show": entry["show"],
        "season": entry["season"],
        "episode_title": entry["episode_title"],
        "release_name": entry["release_name"],
        "duration_seconds": entry["duration_seconds"],
        "duration_delta_seconds": round(delta, 6),
        "status": entry["status"],
        "sha256": entry["sha256"],
        "source": {
            "repo": REPO,
            "ref": REPO_REF,
            "manifest": manifest_rel,
            "manifest_sha256": manifest_sha,
            "source_stamp": entry["source_stamp"],
        },
        "formats": formats,
    }
    return {
        "found": True,
        "stem": requested_stem,
        "show": show,
        "season": season,
        "local": {"episode_title": title, "release_name": local_release or None, "duration_seconds": local_duration},
        "match": match,
        "downloadable": not blocked,
        "blocked_reason": blocked,
    }


def _owner_for(path: str) -> tuple[int, int]:
    try:
        st = os.stat(path)
    except OSError:
        return (common.MEDIA_UID, common.MEDIA_GID)
    return (st.st_uid or common.MEDIA_UID, st.st_gid or common.MEDIA_GID)


def _remove_temp(roots: list[str], raw_tmp: str | None) -> None:
    if raw_tmp is None:
        return
    try:
        cleanup = _contained_roots(roots, raw_tmp, label="library root")
        os.unlink(cleanup)
    except (OSError, SubtitleDownloadError):
        pass


def _stage_no_overwrite(dest: str, data: bytes, *, mode: int | None = None, owner=None, roots=None) -> str:
    roots = _library_roots(roots)
    dest = _contained_roots(roots, dest, label="library root")
    directory = os.path.dirname(dest)
    raw_tmp = None
    fd = -1
    try:
        os.makedirs(directory, exist_ok=True)
        fd, raw_tmp = tempfile.mkstemp(dir=directory, prefix=f".{os.path.basename(dest)}.", suffix=".tmp")
        tmp = _contained_roots(roots, raw_tmp, label="library root")
        handle = os.fdopen(fd, "wb")
        fd = -1
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            try:
                os.chmod(tmp, mode)
            except OSError as exc:
                raise SubtitleDownloadError(f"could not set permissions on the downloaded subtitle: {exc}", status=500) from exc
        if owner is not None:
            try:
                os.chown(tmp, owner[0], owner[1])
            except OSError:
                pass
        return tmp
    except SubtitleDownloadError:
        if fd != -1:
            os.close(fd)
        _remove_temp(roots, raw_tmp)
        raise
    except OSError as exc:
        if fd != -1:
            os.close(fd)
        _remove_temp(roots, raw_tmp)
        raise SubtitleDownloadError(f"could not write the downloaded subtitle: {exc}", status=500) from exc


def _publish_staged_no_overwrite(tmp: str, dest: str, *, roots=None) -> None:
    roots = _library_roots(roots)
    tmp = _contained_roots(roots, tmp, label="library root")
    dest = _contained_roots(roots, dest, label="library root")
    try:
        os.link(tmp, dest)
    except FileExistsError as exc:
        raise SubtitleDownloadError(
            "An existing subtitle or stamp is already beside this video; refusing to overwrite it.", status=409
        ) from exc
    except OSError as exc:
        raise SubtitleDownloadError(f"could not publish the downloaded subtitle: {exc}", status=500) from exc


def _write_no_overwrite(dest: str, data: bytes, *, mode: int | None = None, roots=None, owner=None) -> None:
    roots = _library_roots(roots)
    dest = _contained_roots(roots, dest, label="library root")
    tmp = None
    try:
        tmp = _stage_no_overwrite(dest, data, mode=mode, owner=owner, roots=roots)
        _publish_staged_no_overwrite(tmp, dest, roots=roots)
    finally:
        _remove_temp(roots, tmp)


def _write_stamp_exclusive(
    stem: str,
    video: str,
    dest: str,
    provenance: dict,
    roots: list[str],
    sidecar_stat: tuple[int, float] | None = None,
) -> None:
    stem = _contained_roots(roots, stem, label="library root")
    video = _contained_roots(roots, video, label="library root")
    dest = _contained_roots(roots, dest, label="library root")
    directory = os.path.dirname(stem)
    tmp_stamp = _contained_roots(
        roots,
        os.path.join(directory, f".{os.path.basename(stem)}.shared-stamp.{os.getpid()}.{secrets.token_hex(4)}.tmp"),
        label="library root",
    )
    try:
        common.write_stamp(tmp_stamp, video, mode="sidecar", sidecar=os.path.basename(dest))
        with open(tmp_stamp, encoding="utf-8") as handle:
            doc = json.load(handle)
        if sidecar_stat is not None:
            doc["sidecar_size"] = sidecar_stat[0]
            doc["sidecar_mtime"] = sidecar_stat[1]
        doc["origin"] = "shared"
        doc["shared"] = {
            "repo": REPO,
            "ref": REPO_REF,
            "manifest": provenance["manifest"],
            "manifest_sha256": provenance["manifest_sha256"],
            "entry": provenance["entry"],
            "format": provenance["format"],
            "path": provenance["path"],
            "sha256": provenance["sha256"],
            "uncompressed_sha256": provenance.get("uncompressed_sha256"),
            "source_stamp": provenance.get("source_stamp"),
            "offset_s": 0,
            "verified_at": time.time(),
        }
        raw = json.dumps(doc, indent=2).encode("utf-8") + b"\n"
        _write_no_overwrite(
            stem + common.STAMP_SUFFIX,
            raw,
            mode=common.SIDECAR_MODE,
            roots=roots,
            owner=_owner_for(video),
        )
    finally:
        try:
            os.unlink(tmp_stamp)
        except OSError:
            pass


def download(stem: str, fmt: str = "", *, base_url: str | None = None, probe=None, roots=None) -> dict:
    """Download, verify and deliver one exact-match shared subtitle beside the video."""
    requested_stem = str(stem)
    roots = _library_roots(roots)
    stem = _contained_roots(roots, requested_stem, label="library root")
    wanted = (fmt or "").strip().lower() if isinstance(fmt, str) else ""
    if wanted not in ("", "ass", "srt"):
        raise SubtitleDownloadError("format must be empty, ass or srt", status=400)
    with _LOCK:
        found = lookup(requested_stem, base_url=base_url, probe=probe, roots=roots)
        if not found["found"]:
            raise SubtitleDownloadError(found["reason"], status=404)
        if found["blocked_reason"]:
            raise SubtitleDownloadError(found["blocked_reason"], status=409)
        match = found["match"]
        formats = {record["format"]: record for record in match["formats"]}
        chosen = wanted or ("ass" if "ass" in formats else "srt")
        if chosen not in formats:
            raise SubtitleDownloadError(f"the published entry has no {chosen} file", status=404)
        record = formats[chosen]
        url = _repo_url(base_url, record["path"])
        if chosen == "ass":
            raw = _fetch(url, base_url=base_url, max_bytes=MAX_COMPRESSED_BYTES)
            compressed_sha = _sha256(raw)
            if compressed_sha != record["compressed_sha256"]:
                raise SubtitleDownloadError(
                    "the downloaded .ass.xz sha256 does not match the manifest; refusing the file", status=502
                )
            data = _decompress_xz(raw, MAX_SUBTITLE_BYTES)
            uncompressed_sha = _sha256(data)
            if uncompressed_sha != record["uncompressed_sha256"]:
                raise SubtitleDownloadError("the unpacked .ass sha256 does not match the manifest; refusing the file", status=502)
            ext = ".ass"
            written_sha = compressed_sha
        else:
            data = _fetch(url, base_url=base_url, max_bytes=MAX_SRT_BYTES)
            written_sha = _sha256(data)
            if written_sha != record["sha256"]:
                raise SubtitleDownloadError(
                    "the downloaded .srt sha256 does not match the manifest; refusing the file", status=502
                )
            uncompressed_sha = None
            ext = ".srt"
        try:
            suffix = common.output_suffix()
        except ValueError as exc:
            raise SubtitleDownloadError(str(exc), status=400) from exc
        dest = _contained_roots(roots, stem + suffix + ext, label="library root")
        video = _find_video(stem, roots)
        if video is None:
            raise SubtitleDownloadError("The video file for this episode was not found.", status=404)
        blocked = _blocked_reason(stem, found["show"], video, roots)
        if blocked:
            raise SubtitleDownloadError(blocked, status=409)
        provenance = {
            "manifest": match["source"]["manifest"],
            "manifest_sha256": match["source"]["manifest_sha256"],
            "entry": f"{match['show']}/{match['season']}/{match['episode_title']}",
            "format": chosen,
            "path": record["path"],
            "sha256": written_sha,
            "uncompressed_sha256": uncompressed_sha,
            "source_stamp": match["source"].get("source_stamp"),
        }
        owner = _owner_for(video)
        staged = None
        stamp_path = _contained_roots(roots, stem + common.STAMP_SUFFIX, label="library root")
        try:
            staged = _stage_no_overwrite(dest, data, mode=common.SIDECAR_MODE, owner=owner, roots=roots)
            try:
                st = os.stat(staged)
            except OSError as exc:
                raise SubtitleDownloadError(f"could not read the staged downloaded subtitle: {exc}", status=500) from exc
            try:
                _write_stamp_exclusive(stem, video, dest, provenance, roots, sidecar_stat=(st.st_size, st.st_mtime))
            except Exception as exc:
                if isinstance(exc, SubtitleDownloadError):
                    raise
                raise SubtitleDownloadError(
                    "could not record the shared subtitle stamp; the downloaded subtitle was rolled back", status=500
                ) from exc
            try:
                _publish_staged_no_overwrite(staged, dest, roots=roots)
            except Exception:
                try:
                    os.unlink(stamp_path)
                except OSError:
                    pass
                raise
        finally:
            _remove_temp(roots, staged)
        common.log(
            f"subtitle download: {os.path.basename(stem)} <- {REPO}@{REPO_REF} {record['path']} "
            f"(format={chosen}, status={match['status']}, sha256={written_sha[:12]})"
        )
        return {
            "ok": True,
            "stem": requested_stem,
            "format": chosen,
            "filename": os.path.basename(dest),
            "sha256": written_sha,
            "uncompressed_sha256": uncompressed_sha,
            "bytes": len(data),
            "origin": "shared",
            "source": match["source"],
            "status": match["status"],
            "duration_seconds": match["duration_seconds"],
            "duration_delta_seconds": match["duration_delta_seconds"],
            "verified": [
                "sha256 of the downloaded file matches the manifest",
                "unpacked .ass sha256 matches the manifest" if chosen == "ass" else "srt sha256 matches the manifest",
                "running time is within 0.5 s",
            ],
        }
