#!/usr/bin/env python3
"""The per-episode checked-lines record (#326): a pure format module with no caller yet.

Design: `.team/research/checked-lines-format.md` (its 2026-12-27 lead corrections override
the draft text). This module owns only the record itself:

- strict schema validation and bounded JSON parsing/printing;
- line IDs (random for a new record, derived for split parts, deterministic bootstrap for a
  legacy subtitle that predates the record);
- reconciliation when published cards change;
- declaring an episode reviewed (marking every line checked in the same write);
- pending proposals on checked lines, confirmed only by a second distinct install peer;
- the per-episode install peer token;
- derived manifest status (`reviewed`, `partially_reviewed`, `unreviewed`) and the guard
  that refuses a replacement which would lose checks or a declaration.

It is intentionally free of I/O, network calls, callers and local paths: export (#294),
download (#271) and the review page (#270) wire it in later. Spoken lines only; signs and
songs are roadmap (#328).

Waiting proposals (#360). A pending proposal never holds a line or the queue for ever:

- it is live for `PENDING_TTL` (30 days) from its first confirmation, then it neither
  blocks another proposal nor can be confirmed, and the next submission drops it;
  resubmitting it starts a new proposal, while a repeat before expiry keeps the old date;
- a proposal dated more than `PENDING_CLOCK_SKEW` ahead of the submission is treated as
  expired;
- one peer may have `MAX_PEER_PENDING` live proposals, `MAX_PEER_PENDING_BYTES` in total;
- proposals on an old base are kept until a change would overfill the record (`MAX_OPS`
  proposals, or `MAX_RECORD_BYTES` of serialized file), then dropped to make room.

`at` is the clock these ages are measured against, so the publisher must supply it from
its own clock, never from a contribution. `peer` tokens are cheap to mint, so the per-peer
limits stop accidents, not a determined sender.
"""

from __future__ import annotations

import base64
import copy
import datetime
import hashlib
import hmac
import json
import re
import secrets
import unicodedata
import urllib.parse

FORMAT = "dubtitlerr-review-lines"
VERSION = 1
REVIEW_SUFFIX = ".review.json"
STATUSES = ("reviewed", "partially_reviewed", "unreviewed")
MAX_RECORD_BYTES = 1024 * 1024
MAX_LINES = 10_000
MAX_OPS = 128
MAX_TEXT_CHARS = 4096
PENDING_TTL = datetime.timedelta(days=30)
PENDING_CLOCK_SKEW = datetime.timedelta(minutes=5)
MAX_PEER_PENDING = 16
MAX_PEER_PENDING_BYTES = 64 * 1024

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_LINE_ID = re.compile(r"[lb]_[A-Za-z0-9]{16,64}(?:\.(?:[1-9][0-9]*))*\Z")
_PENDING_ID = re.compile(r"p_[A-Za-z0-9]{16,64}\Z")
_PEER = re.compile(r"[A-Za-z0-9_-]{16,64}\Z")
_ASS_TAG = re.compile(r"\{[^}]*\}")
_BREAKS = re.compile(r"\\[Nnh]")
_SPACE_RUN = re.compile(r"\s+")
_ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z\Z")
_MAX_DEPTH_JSON = 64
_TOP_FIELDS = {
    "format",
    "version",
    "episode_key",
    "subtitle",
    "subtitle_fingerprint",
    "lines_digest",
    "lines",
    "declared_reviewed",
    "pending",
    "supersedes",
}
_SUBTITLE_FIELDS = {"ass_uncompressed_sha256", "srt_sha256"}
_LINE_FIELDS = {"id", "start_ms", "end_ms", "text_sha256", "checked"}
_DECLARATION_FIELDS = {"by", "at", "lines_digest", "subtitle_fingerprint"}
_PENDING_FIELDS = {"id", "change_sha256", "base", "line_ids", "ops", "confirmations"}
_BASE_FIELDS = {"lines_digest", "subtitle_fingerprint"}
_CONFIRMATION_FIELDS = {"peer", "at"}
_SUPERSEDES_FIELDS = {"record_sha256", "subtitle_fingerprint"}
_BASE_LINE_FIELDS = {"start_ms", "end_ms", "text_sha256"}
_AFTER_LINE_FIELDS = {"start_ms", "end_ms", "text"}
_POINTER_FIELDS = {"path", "sha256"}


class ReviewRecordError(ValueError):
    """Base refusal for an invalid, stale or unsafe review-record operation."""


class ValidationError(ReviewRecordError):
    """Malformed, oversized, unknown-field or unsafe input."""


class StaleBaseError(ReviewRecordError):
    """A proposal was built against a different record version, or its base no longer applies."""


class PendingConflictError(ReviewRecordError):
    """Another pending change already waits on the same checked line and base."""


class PendingLimitError(ReviewRecordError):
    """This peer's waiting proposals are at their count or size limit."""


class CheckLossError(ReviewRecordError):
    """A replacement would silently lose checked lines or a reviewed declaration."""


# --- primitives ------------------------------------------------------------------------


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash_json(value) -> str:
    return _sha256_bytes(_canonical_json(value).encode("utf-8"))


def canonical_text(text: str) -> str:
    """The visible text both `.srt` and `.ass` share for hashing.

    ASS override tags are dropped (`{...}`), `\\N`/`\\n`/`\\h` become spaces, runs of
    whitespace collapse to one space, and the ends are trimmed."""
    if not isinstance(text, str):
        raise ValidationError("line text must be a string")
    stripped = _ASS_TAG.sub("", text)
    stripped = _BREAKS.sub(" ", stripped)
    return _SPACE_RUN.sub(" ", stripped).strip()


def text_sha256(text: str) -> str:
    """SHA-256 of the canonical visible text."""
    return _sha256_bytes(canonical_text(text).encode("utf-8"))


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_hash(value) -> bool:
    return isinstance(value, str) and bool(_HEX64.fullmatch(value))


def _is_timestamp(value) -> bool:
    if not isinstance(value, str) or not _ISO_UTC.fullmatch(value):
        return False
    try:
        datetime.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return True


def _is_peer(value) -> bool:
    return isinstance(value, str) and bool(_PEER.fullmatch(value))


def _require_keys(value, expected: set[str], where: str) -> dict:
    if not isinstance(value, dict):
        raise ValidationError(f"{where} must be an object")
    keys = set(value)
    missing = sorted(expected - keys)
    extra = sorted(keys - expected)
    if missing:
        raise ValidationError(f"{where} missing field(s): {', '.join(missing)}")
    if extra:
        raise ValidationError(f"{where} has unknown field(s): {', '.join(extra)}")
    return value


def _timing(start_ms, end_ms, where: str) -> None:
    if not _is_int(start_ms) or start_ms < 0:
        raise ValidationError(f"{where}.start_ms must be a non-negative integer")
    if not _is_int(end_ms) or end_ms < start_ms:
        raise ValidationError(f"{where}.end_ms must be an integer at least start_ms")


def _line_id(value, where: str) -> str:
    if not isinstance(value, str) or len(value) > 128 or not _LINE_ID.fullmatch(value):
        raise ValidationError(f"{where} is not a valid line ID")
    return value


def _peer(value, where: str) -> str:
    if not _is_peer(value):
        raise ValidationError(f"{where} is not a valid peer token")
    return value


def _timestamp(value, where: str) -> str:
    if not _is_timestamp(value):
        raise ValidationError(f"{where} must be an ISO-8601 UTC timestamp")
    return value


def _canonical_op_text(text, where: str) -> str:
    if not isinstance(text, str):
        raise ValidationError(f"{where} must be a string")
    canonical = canonical_text(text)
    if not canonical:
        raise ValidationError(f"{where} must contain visible text")
    if len(canonical) > MAX_TEXT_CHARS:
        raise ValidationError(f"{where} exceeds {MAX_TEXT_CHARS} characters")
    return canonical


# --- line IDs and the per-episode peer token ------------------------------------------


def new_line_id() -> str:
    """One random 128-bit opaque line ID: `l_` + unpadded base32 (26 characters)."""
    return "l_" + base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")


def child_line_id(parent_id: str, index: int) -> str:
    """Deterministic child ID of a split part: `L.1`, `L.2`, ... (index >= 1)."""
    parent = _line_id(parent_id, "parent_id")
    if not _is_int(index) or index < 1:
        raise ValidationError("split part index must be a positive integer")
    return f"{parent}.{index}"


def bootstrap_line_id(episode_key: str, ordinal: int, start_ms: int, end_ms: int, text_sha: str) -> str:
    """Deterministic `b_` ID for a line of a legacy file with no record.

    Two installs opening the same legacy file derive the same IDs from the episode key,
    the 1-based ordinal and the line's timing/text fingerprint. Never invents checks."""
    _episode_key(episode_key)
    if not _is_int(ordinal) or ordinal < 1:
        raise ValidationError("ordinal must be a 1-based integer")
    _timing(start_ms, end_ms, "line")
    if not _is_hash(text_sha):
        raise ValidationError("text_sha256 must be 64 lowercase hex characters")
    payload = [episode_key, ordinal, start_ms, end_ms, text_sha]
    return "b_" + _hash_json(payload)[:26]


def new_install_secret() -> str:
    """Generate a fresh 256-bit install secret as 64 lowercase hex characters."""
    return secrets.token_hex(32)


def _install_secret_bytes(install_secret) -> bytes:
    if isinstance(install_secret, bytes):
        raw = install_secret
    elif isinstance(install_secret, str) and _HEX64.fullmatch(install_secret):
        raw = bytes.fromhex(install_secret)
    else:
        raise ValidationError("install_secret must be 32 bytes or 64 lowercase hex characters")
    if len(raw) != 32:
        raise ValidationError("install_secret must be 32 bytes")
    return raw


def derive_peer(install_secret, episode_key: str) -> str:
    """The per-episode opaque peer token: base32(HMAC-SHA256(secret, domain + episode))[:26].

    The secret never leaves this function; the same install has unrelated peers across
    episodes."""
    _episode_key(episode_key)
    secret = _install_secret_bytes(install_secret)
    message = b"dubtitlerr-peer-v1\x00" + episode_key.encode("utf-8")
    digest = hmac.new(secret, message, hashlib.sha256).digest()
    return base64.b32encode(digest).decode("ascii").rstrip("=")[:26]


# --- derived hashes --------------------------------------------------------------------


def _subtitle(subtitle) -> dict:
    _require_keys(subtitle, _SUBTITLE_FIELDS, "subtitle")
    ass = subtitle["ass_uncompressed_sha256"]
    srt = subtitle["srt_sha256"]
    if ass is not None and not _is_hash(ass):
        raise ValidationError("subtitle.ass_uncompressed_sha256 must be null or 64 lowercase hex")
    if srt is not None and not _is_hash(srt):
        raise ValidationError("subtitle.srt_sha256 must be null or 64 lowercase hex")
    if ass is None and srt is None:
        raise ValidationError("subtitle must name at least one present-file hash")
    return {"ass_uncompressed_sha256": ass, "srt_sha256": srt}


def subtitle_fingerprint(subtitle: dict) -> str:
    """SHA-256 of the canonical JSON of the subtitle hash object."""
    return _hash_json(_subtitle(subtitle))


def _line_fingerprint(line: dict) -> tuple:
    return (line["start_ms"], line["end_ms"], line["text_sha256"])


def _lines_digest_normalized(lines: list[dict]) -> str:
    tuples = [[line["id"], line["start_ms"], line["end_ms"], line["text_sha256"]] for line in lines]
    return _hash_json(tuples)


def lines_digest(lines: list[dict]) -> str:
    """SHA-256 over the ordered canonical tuples `(id, start_ms, end_ms, text_sha256)`."""
    if not isinstance(lines, list):
        raise ValidationError("lines must be a list")
    tuples = []
    for index, line in enumerate(lines):
        where = f"lines[{index}]"
        _require_keys(line, _LINE_FIELDS, where)
        _line_id(line["id"], f"{where}.id")
        _timing(line["start_ms"], line["end_ms"], where)
        if not _is_hash(line["text_sha256"]):
            raise ValidationError(f"{where}.text_sha256 must be 64 lowercase hex characters")
        if not isinstance(line["checked"], bool):
            raise ValidationError(f"{where}.checked must be a boolean")
        tuples.append([line["id"], line["start_ms"], line["end_ms"], line["text_sha256"]])
    return _hash_json(tuples)


# Characters that show nothing and are in no category that says so: joiners, fillers, variation
# selectors and the blank braille pattern.
BLANK_CHARS = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]")
# Controls, format characters, private use, and the line and paragraph separators.
_UNSAFE_PATH_CATEGORIES = ("Cc", "Cf", "Co", "Zl", "Zp")


def _has_unsafe_path_char(text: str) -> bool:
    return bool(BLANK_CHARS.search(text)) or any(unicodedata.category(char) in _UNSAFE_PATH_CATEGORIES for char in text)


def _episode_key(episode_key) -> str:
    if not isinstance(episode_key, str) or not episode_key or len(episode_key) > 512:
        raise ValidationError("episode_key must be a non-empty string of at most 512 characters")
    if _has_unsafe_path_char(episode_key):
        raise ValidationError("episode_key contains control, invisible or private-use characters")
    if "\\" in episode_key or episode_key.startswith("/"):
        raise ValidationError("episode_key must be a public show/season/episode key")
    parts = episode_key.split("/")
    if len(parts) != 3 or any(part in ("", ".", "..") or not part.strip() for part in parts):
        raise ValidationError("episode_key must have exactly show/season/episode segments")
    if not is_safe_record_path(f"subtitles/{episode_key}{REVIEW_SUFFIX}"):
        raise ValidationError("episode_key is not a safe public path")
    return episode_key


# --- safe public path / manifest pointer ----------------------------------------------


def _unquote_all(text: str) -> str:
    for _ in range(4):
        decoded = urllib.parse.unquote(text)
        if decoded == text:
            return decoded
        text = decoded
    raise ValidationError("path has too many encoding layers")


def is_safe_record_path(path) -> bool:
    """True only for a relative `subtitles/.../<name>.review.json` repository path.

    `#` and `?` are ordinary characters of a name here (#520): the path is a repository path, and whoever puts it in a
    link percent-encodes each part."""
    if not isinstance(path, str) or not path or len(path) > 1024:
        return False
    if path.startswith("/") or any(char in path for char in ("\\", "\x00")):
        return False
    if _has_unsafe_path_char(path):
        return False
    if not path.startswith("subtitles/") or not path.endswith(REVIEW_SUFFIX):
        return False
    try:
        path.encode("utf-8")
        decoded = _unquote_all(path)
    except (UnicodeEncodeError, ValidationError):
        return False
    if not decoded.startswith("subtitles/") or not decoded.endswith(REVIEW_SUFFIX):
        return False
    if any(char in decoded for char in ("\\", "\x00")):
        return False
    if _has_unsafe_path_char(decoded):
        return False
    parts = decoded.split("/")
    if any(part in ("", ".", "..") or not part.strip() for part in parts):
        return False
    if parts[-1] == REVIEW_SUFFIX or not parts[-1][: -len(REVIEW_SUFFIX)].strip():
        return False
    return True


def record_path(episode_key: str) -> str:
    """The public repository path for an episode's record."""
    key = _episode_key(episode_key)
    path = f"subtitles/{key}{REVIEW_SUFFIX}"
    if not is_safe_record_path(path):
        raise ValidationError("episode_key does not form a safe record path")
    return path


def validate_review_pointer(pointer) -> dict:
    """Validate an optional manifest `review` pointer `{path, sha256}`."""
    _require_keys(pointer, _POINTER_FIELDS, "review pointer")
    if not is_safe_record_path(pointer["path"]):
        raise ValidationError("review pointer path is not a safe relative record path")
    if not _is_hash(pointer["sha256"]):
        raise ValidationError("review pointer sha256 must be 64 lowercase hex characters")
    return {"path": pointer["path"], "sha256": pointer["sha256"]}


# --- cards and record construction -----------------------------------------------------


def _cards(cards) -> list[dict]:
    if not isinstance(cards, list) or len(cards) > MAX_LINES:
        raise ValidationError(f"cards must be a list of at most {MAX_LINES} lines")
    out = []
    for index, card in enumerate(cards):
        where = f"cards[{index}]"
        _require_keys(card, {"start_ms", "end_ms", "text"}, where)
        _timing(card["start_ms"], card["end_ms"], where)
        text = _canonical_op_text(card["text"], f"{where}.text")
        out.append({"start_ms": card["start_ms"], "end_ms": card["end_ms"], "text": text})
    return out


def _new_line(card: dict, line_id: str, checked: bool = False) -> dict:
    return {
        "id": line_id,
        "start_ms": card["start_ms"],
        "end_ms": card["end_ms"],
        "text_sha256": _sha256_bytes(card["text"].encode("utf-8")),
        "checked": bool(checked),
    }


def _assemble(
    episode_key: str,
    subtitle: dict,
    lines: list[dict],
    *,
    declared_reviewed=None,
    pending=None,
    supersedes=None,
) -> dict:
    sub = _subtitle(subtitle)
    return {
        "format": FORMAT,
        "version": VERSION,
        "episode_key": _episode_key(episode_key),
        "subtitle": sub,
        "subtitle_fingerprint": subtitle_fingerprint(sub),
        "lines_digest": _lines_digest_normalized(lines),
        "lines": lines,
        "declared_reviewed": declared_reviewed,
        "pending": [] if pending is None else pending,
        "supersedes": supersedes,
    }


def _fresh_ids(count: int) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    while len(ids) < count:
        candidate = new_line_id()
        if candidate not in seen:
            seen.add(candidate)
            ids.append(candidate)
    return ids


def new_record(episode_key: str, subtitle: dict, cards: list[dict]) -> dict:
    """Build a brand-new record: random IDs, every line unchecked, no declaration."""
    key = _episode_key(episode_key)
    sub = _subtitle(subtitle)
    normalized = _cards(cards)
    lines = [_new_line(card, line_id) for card, line_id in zip(normalized, _fresh_ids(len(normalized)), strict=True)]
    return validate_record(_assemble(key, sub, lines))


def legacy_record(episode_key: str, subtitle: dict, cards: list[dict]) -> dict:
    """Bootstrap a record for an existing legacy file: deterministic `b_` IDs, unchecked."""
    key = _episode_key(episode_key)
    sub = _subtitle(subtitle)
    normalized = _cards(cards)
    lines = []
    for ordinal, card in enumerate(normalized, 1):
        text_sha = _sha256_bytes(card["text"].encode("utf-8"))
        line_id = bootstrap_line_id(key, ordinal, card["start_ms"], card["end_ms"], text_sha)
        lines.append(_new_line(card, line_id))
    return validate_record(_assemble(key, sub, lines))


def _declaration_matches(declaration, lines_digest_value: str, subtitle_fp: str, lines: list[dict]) -> bool:
    if not isinstance(declaration, dict):
        return False
    if set(declaration) != _DECLARATION_FIELDS:
        return False
    if not _is_peer(declaration.get("by")) or not _is_timestamp(declaration.get("at")):
        return False
    if declaration.get("lines_digest") != lines_digest_value:
        return False
    if declaration.get("subtitle_fingerprint") != subtitle_fp:
        return False
    return bool(lines) and all(line["checked"] is True for line in lines)


def reconcile(record: dict, subtitle: dict, cards: list[dict]) -> dict:
    """Reconcile a prior record against the subtitle's current cards.

    A line whose `(start_ms, end_ms, text_sha256)` fingerprint is unchanged keeps its ID
    and checked state (even if its position moved); a changed or new line gets a fresh `l_`
    ID and starts unchecked. Any digest/fingerprint change drops `declared_reviewed`. Pending
    proposals keep their old base and can no longer apply once the base is stale. Use
    `guard_replacement` before publishing a replacement when the prior record has checks."""
    prior = validate_record(record)
    key = prior["episode_key"]
    sub = _subtitle(subtitle)
    normalized = _cards(cards)

    available: dict[tuple, list[tuple[str, bool]]] = {}
    for line in prior["lines"]:
        available.setdefault(_line_fingerprint(line), []).append((line["id"], line["checked"]))

    lines = []
    for card in normalized:
        text_sha = _sha256_bytes(card["text"].encode("utf-8"))
        fingerprint = (card["start_ms"], card["end_ms"], text_sha)
        bucket = available.get(fingerprint)
        if bucket:
            line_id, checked = bucket.pop(0)
            lines.append(
                {
                    "id": line_id,
                    "start_ms": card["start_ms"],
                    "end_ms": card["end_ms"],
                    "text_sha256": text_sha,
                    "checked": checked,
                }
            )
        else:
            lines.append(_new_line(card, new_line_id()))
    if len({line["id"] for line in lines}) != len(lines):
        raise ValidationError("reconciliation produced a duplicate line ID")

    new = _assemble(key, sub, lines, pending=copy.deepcopy(prior["pending"]))
    changed = new["lines_digest"] != prior["lines_digest"] or new["subtitle_fingerprint"] != prior["subtitle_fingerprint"]

    prior_decl = prior["declared_reviewed"]
    if (
        not changed
        and prior_decl is not None
        and new["lines_digest"] == prior["lines_digest"]
        and new["subtitle_fingerprint"] == prior["subtitle_fingerprint"]
        and all(line["checked"] for line in new["lines"])
    ):
        new["declared_reviewed"] = copy.deepcopy(prior_decl)
    else:
        new["declared_reviewed"] = None

    if changed:
        new["supersedes"] = {
            "record_sha256": record_sha256(prior),
            "subtitle_fingerprint": prior["subtitle_fingerprint"],
        }
    else:
        new["supersedes"] = copy.deepcopy(prior["supersedes"])
    return _validate_making_room(new)


# --- strict record validation ----------------------------------------------------------


def _validate_ops(ops) -> list[dict]:
    if not isinstance(ops, list) or not ops or len(ops) > MAX_OPS:
        raise ValidationError(f"ops must be a non-empty list of at most {MAX_OPS} operations")
    out = []
    for index, op in enumerate(ops):
        where = f"ops[{index}]"
        if not isinstance(op, dict):
            raise ValidationError(f"{where} must be an object")
        kind = op.get("op")
        if kind == "edit":
            _require_keys(op, {"op", "line_id", "from", "to"}, where)
            _line_id(op["line_id"], f"{where}.line_id")
            _validate_before(op["from"], f"{where}.from")
            out.append(
                {
                    "op": "edit",
                    "line_id": op["line_id"],
                    "from": _base_line_copy(op["from"]),
                    "to": _validate_after(op["to"], f"{where}.to"),
                }
            )
        elif kind == "split":
            _require_keys(op, {"op", "line_id", "from", "parts"}, where)
            parent = _line_id(op["line_id"], f"{where}.line_id")
            _validate_before(op["from"], f"{where}.from")
            parts = op["parts"]
            if not isinstance(parts, list) or len(parts) < 2 or len(parts) > MAX_LINES:
                raise ValidationError(f"{where}.parts must contain at least two derived parts")
            normalized_parts = []
            for part_index, part in enumerate(parts, 1):
                part_where = f"{where}.parts[{part_index - 1}]"
                _require_keys(part, {"id", "start_ms", "end_ms", "text"}, part_where)
                if part["id"] != child_line_id(parent, part_index):
                    raise ValidationError(f"{part_where}.id must be the deterministic child ID {parent}.{part_index}")
                _timing(part["start_ms"], part["end_ms"], part_where)
                text = _canonical_op_text(part["text"], f"{part_where}.text")
                normalized_parts.append({"id": part["id"], "start_ms": part["start_ms"], "end_ms": part["end_ms"], "text": text})
            out.append(
                {
                    "op": "split",
                    "line_id": parent,
                    "from": _base_line_copy(op["from"]),
                    "parts": normalized_parts,
                }
            )
        elif kind == "move_words":
            _require_keys(op, {"op", "from_line_id", "to_line_id", "words", "from", "to"}, where)
            source = _line_id(op["from_line_id"], f"{where}.from_line_id")
            target = _line_id(op["to_line_id"], f"{where}.to_line_id")
            if source == target:
                raise ValidationError(f"{where} must move words between two different lines")
            words = _canonical_op_text(op["words"], f"{where}.words")
            source_after = _validate_move_side(op["from"], f"{where}.from")
            target_after = _validate_move_side(op["to"], f"{where}.to")
            out.append(
                {
                    "op": "move_words",
                    "from_line_id": source,
                    "to_line_id": target,
                    "words": words,
                    "from": source_after,
                    "to": target_after,
                }
            )
        elif kind == "add":
            _require_keys(op, {"op", "id", "after_line_id", "line"}, where)
            line_id = _line_id(op["id"], f"{where}.id")
            if not line_id.startswith("l_") or "." in line_id:
                raise ValidationError(f"{where}.id must be a fresh `l_` line ID without split children")
            after = op["after_line_id"]
            if after is not None:
                _line_id(after, f"{where}.after_line_id")
            _require_keys(op["line"], _AFTER_LINE_FIELDS, f"{where}.line")
            _timing(op["line"]["start_ms"], op["line"]["end_ms"], f"{where}.line")
            text = _canonical_op_text(op["line"]["text"], f"{where}.line.text")
            out.append(
                {
                    "op": "add",
                    "id": line_id,
                    "after_line_id": after,
                    "line": {"start_ms": op["line"]["start_ms"], "end_ms": op["line"]["end_ms"], "text": text},
                }
            )
        elif kind == "remove":
            _require_keys(op, {"op", "line_id", "from"}, where)
            _line_id(op["line_id"], f"{where}.line_id")
            _validate_before(op["from"], f"{where}.from")
            out.append({"op": "remove", "line_id": op["line_id"], "from": _base_line_copy(op["from"])})
        else:
            raise ValidationError(f"{where}.op is not one of edit, split, move_words, add, remove")
    return out


def _validate_before(value, where: str) -> dict:
    _require_keys(value, _BASE_LINE_FIELDS, where)
    _timing(value["start_ms"], value["end_ms"], where)
    if not _is_hash(value["text_sha256"]):
        raise ValidationError(f"{where}.text_sha256 must be 64 lowercase hex characters")
    return value


def _base_line_copy(value: dict) -> dict:
    return {"start_ms": value["start_ms"], "end_ms": value["end_ms"], "text_sha256": value["text_sha256"]}


def _validate_after(value, where: str) -> dict:
    _require_keys(value, _AFTER_LINE_FIELDS, where)
    _timing(value["start_ms"], value["end_ms"], where)
    text = _canonical_op_text(value["text"], f"{where}.text")
    return {"start_ms": value["start_ms"], "end_ms": value["end_ms"], "text": text}


def _validate_move_side(value, where: str) -> dict:
    _require_keys(value, {"before", "after"}, where)
    _validate_before(value["before"], f"{where}.before")
    return {"before": _base_line_copy(value["before"]), "after": _validate_after(value["after"], f"{where}.after")}


def _op_line_ids(ops: list[dict]) -> list[str]:
    ids: set[str] = set()
    for op in ops:
        if op["op"] == "edit":
            ids.add(op["line_id"])
        elif op["op"] == "split":
            ids.add(op["line_id"])
            ids.update(part["id"] for part in op["parts"])
        elif op["op"] == "move_words":
            ids.update((op["from_line_id"], op["to_line_id"]))
        elif op["op"] == "add":
            ids.add(op["id"])
            if op["after_line_id"] is not None:
                ids.add(op["after_line_id"])
        elif op["op"] == "remove":
            ids.add(op["line_id"])
    return sorted(ids)


def _validate_base(value, where: str) -> dict:
    _require_keys(value, _BASE_FIELDS, where)
    if not _is_hash(value["lines_digest"]) or not _is_hash(value["subtitle_fingerprint"]):
        raise ValidationError(f"{where} hashes must be 64 lowercase hex characters")
    return {"lines_digest": value["lines_digest"], "subtitle_fingerprint": value["subtitle_fingerprint"]}


def proposal_change_sha256(base: dict, ops: list[dict]) -> str:
    """Canonical hash of a proposal: its ops plus the base digests it was built against."""
    normalized_base = _validate_base(base, "base")
    normalized_ops = _validate_ops(ops)
    return _hash_json({"base": normalized_base, "ops": normalized_ops})


def _referenced_existing_ids(ops: list[dict], lines: list[dict]) -> set[str]:
    ids: set[str] = set()
    last_id = lines[-1]["id"] if lines else None
    for op in ops:
        if op["op"] in ("edit", "split", "remove"):
            ids.add(op["line_id"])
        elif op["op"] == "move_words":
            ids.update((op["from_line_id"], op["to_line_id"]))
        elif op["op"] == "add":
            # An add touches its anchor: the explicit line it follows, or the last line.
            anchor = op["after_line_id"] if op["after_line_id"] is not None else last_id
            if anchor is not None:
                ids.add(anchor)
    return ids


def _validate_record_structurally(record: dict) -> dict:
    _require_keys(record, _TOP_FIELDS, "record")
    if record["format"] != FORMAT:
        raise ValidationError(f"format must be {FORMAT!r}")
    if not _is_int(record["version"]) or record["version"] != VERSION:
        raise ValidationError(f"version must be the integer {VERSION}")
    episode_key = _episode_key(record["episode_key"])
    subtitle = _subtitle(record["subtitle"])
    if not _is_hash(record["subtitle_fingerprint"]):
        raise ValidationError("subtitle_fingerprint must be 64 lowercase hex characters")
    if record["subtitle_fingerprint"] != subtitle_fingerprint(subtitle):
        raise ValidationError("subtitle_fingerprint does not match subtitle")
    if not _is_hash(record["lines_digest"]):
        raise ValidationError("lines_digest must be 64 lowercase hex characters")

    lines = record["lines"]
    if not isinstance(lines, list) or len(lines) > MAX_LINES:
        raise ValidationError(f"lines must be a list of at most {MAX_LINES} lines")
    normalized_lines = []
    seen_ids: set[str] = set()
    for index, line in enumerate(lines):
        where = f"lines[{index}]"
        _require_keys(line, _LINE_FIELDS, where)
        line_id = _line_id(line["id"], f"{where}.id")
        if line_id in seen_ids:
            raise ValidationError(f"duplicate line id {line_id}")
        seen_ids.add(line_id)
        _timing(line["start_ms"], line["end_ms"], where)
        if not _is_hash(line["text_sha256"]):
            raise ValidationError(f"{where}.text_sha256 must be 64 lowercase hex characters")
        if not isinstance(line["checked"], bool):
            raise ValidationError(f"{where}.checked must be a boolean")
        normalized_lines.append(
            {
                "id": line_id,
                "start_ms": line["start_ms"],
                "end_ms": line["end_ms"],
                "text_sha256": line["text_sha256"],
                "checked": line["checked"],
            }
        )
    digest = _hash_json([[line["id"], line["start_ms"], line["end_ms"], line["text_sha256"]] for line in normalized_lines])
    if digest != record["lines_digest"]:
        raise ValidationError("lines_digest does not match lines")

    declaration = record["declared_reviewed"]
    if declaration is not None:
        _require_keys(declaration, _DECLARATION_FIELDS, "declared_reviewed")
        _peer(declaration["by"], "declared_reviewed.by")
        _timestamp(declaration["at"], "declared_reviewed.at")
        if not _is_hash(declaration["lines_digest"]) or not _is_hash(declaration["subtitle_fingerprint"]):
            raise ValidationError("declared_reviewed hashes must be 64 lowercase hex characters")

    pending_raw = record["pending"]
    if not isinstance(pending_raw, list) or len(pending_raw) > MAX_OPS:
        raise ValidationError(f"pending must be a list of at most {MAX_OPS} proposals")
    normalized_pending = []
    pending_ids: set[str] = set()
    base = {"lines_digest": record["lines_digest"], "subtitle_fingerprint": record["subtitle_fingerprint"]}
    for index, entry in enumerate(pending_raw):
        where = f"pending[{index}]"
        _require_keys(entry, _PENDING_FIELDS, where)
        if not isinstance(entry["id"], str) or not _PENDING_ID.fullmatch(entry["id"]):
            raise ValidationError(f"{where}.id is not a valid pending proposal ID")
        if entry["id"] in pending_ids:
            raise ValidationError(f"duplicate pending proposal id {entry['id']}")
        pending_ids.add(entry["id"])
        entry_base = _validate_base(entry["base"], f"{where}.base")
        ops = _validate_ops(entry["ops"])
        expected_change = _hash_json({"base": entry_base, "ops": ops})
        if not _is_hash(entry["change_sha256"]) or entry["change_sha256"] != expected_change:
            raise ValidationError(f"{where}.change_sha256 does not match its base and ops")
        expected_ids = _op_line_ids(ops)
        if entry["line_ids"] != expected_ids:
            raise ValidationError(f"{where}.line_ids must name every touched line in sorted order")
        confirmations = entry["confirmations"]
        if not isinstance(confirmations, list) or len(confirmations) != 1:
            raise ValidationError(f"{where}.confirmations must contain exactly one confirmation")
        first = confirmations[0]
        _require_keys(first, _CONFIRMATION_FIELDS, f"{where}.confirmations[0]")
        _peer(first["peer"], f"{where}.confirmations[0].peer")
        _timestamp(first["at"], f"{where}.confirmations[0].at")
        if entry_base == base:
            try:
                _apply_ops(normalized_lines, ops)
            except StaleBaseError as exc:
                raise ValidationError(f"{where} does not apply to the current lines: {exc}") from exc
        normalized_pending.append(
            {
                "id": entry["id"],
                "change_sha256": expected_change,
                "base": entry_base,
                "line_ids": expected_ids,
                "ops": ops,
                "confirmations": [{"peer": first["peer"], "at": first["at"]}],
            }
        )

    supersedes = record["supersedes"]
    if supersedes is not None:
        _require_keys(supersedes, _SUPERSEDES_FIELDS, "supersedes")
        if not _is_hash(supersedes["record_sha256"]) or not _is_hash(supersedes["subtitle_fingerprint"]):
            raise ValidationError("supersedes hashes must be 64 lowercase hex characters")

    normalized = {
        "format": FORMAT,
        "version": VERSION,
        "episode_key": episode_key,
        "subtitle": subtitle,
        "subtitle_fingerprint": record["subtitle_fingerprint"],
        "lines_digest": record["lines_digest"],
        "lines": normalized_lines,
        "declared_reviewed": None,
        "pending": normalized_pending,
        "supersedes": None
        if supersedes is None
        else {
            "record_sha256": supersedes["record_sha256"],
            "subtitle_fingerprint": supersedes["subtitle_fingerprint"],
        },
    }
    if declaration is not None and _declaration_matches(
        declaration, record["lines_digest"], record["subtitle_fingerprint"], normalized_lines
    ):
        normalized["declared_reviewed"] = {
            "by": declaration["by"],
            "at": declaration["at"],
            "lines_digest": declaration["lines_digest"],
            "subtitle_fingerprint": declaration["subtitle_fingerprint"],
        }
    return normalized


def _file_text(record: dict) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def _record_size(record: dict) -> int:
    """Bytes of the record as written to its file, which `MAX_RECORD_BYTES` limits."""
    return len(_file_text(record).encode("utf-8"))


def validate_record(record: dict) -> dict:
    """Validate strictly and return a normalized copy.

    Unknown/missing fields, wrong types, mismatched derived hashes, unsafe keys and
    oversized input raise `ValidationError`. A `declared_reviewed` whose binding no longer
    matches or that is not backed by every line checked is dropped to `null` (ignored), per
    the format's rule, rather than trusting a stale claim."""
    normalized = _validate_record_structurally(record)
    if _record_size(normalized) > MAX_RECORD_BYTES:
        raise ValidationError(f"record exceeds {MAX_RECORD_BYTES} bytes")
    return normalized


def _json_depth(value, depth=0) -> int:
    if depth > _MAX_DEPTH_JSON:
        raise ValidationError("JSON nesting is too deep")
    if isinstance(value, dict):
        for item in value.values():
            _json_depth(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _json_depth(item, depth + 1)
    return depth


def _no_duplicates(pairs):
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ValidationError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def _reject_constant(value: str):
    raise ValidationError(f"non-finite JSON number {value}")


def load_record(data) -> dict:
    """Parse bounded, strict UTF-8 JSON bytes/str and validate the record."""
    if isinstance(data, str):
        try:
            raw = data.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise ValidationError("record is not valid UTF-8") from exc
    elif isinstance(data, (bytes, bytearray)):
        raw = bytes(data)
    else:
        raise ValidationError("record input must be bytes or str")
    if len(raw) > MAX_RECORD_BYTES:
        raise ValidationError(f"record exceeds {MAX_RECORD_BYTES} bytes")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValidationError("record is not valid UTF-8") from exc
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_no_duplicates,
            parse_constant=_reject_constant,
        )
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ValidationError(f"malformed JSON: {exc}") from exc
    _json_depth(parsed)
    return validate_record(parsed)


def dumps_record(record: dict) -> str:
    """Validate and serialize a record as stable pretty JSON with a trailing newline."""
    return _file_text(validate_record(record))


def record_sha256(record: dict) -> str:
    """SHA-256 of the record's serialized file bytes (`dumps_record`)."""
    return _sha256_bytes(dumps_record(record).encode("utf-8"))


# --- operations ------------------------------------------------------------------------


def _validate_making_room(record: dict) -> dict:
    """Validate a changed record, first dropping old-base proposals if it would not fit."""
    if len(record["pending"]) > MAX_OPS or _record_size(record) > MAX_RECORD_BYTES:
        current = _current_base(record)
        record = dict(record, pending=[e for e in record["pending"] if e["base"] == current])
    return validate_record(record)


def _line_index(lines: list[dict], line_id: str) -> int:
    for index, line in enumerate(lines):
        if line["id"] == line_id:
            return index
    raise ValidationError(f"line {line_id} is not present")


def _expect_line(line: dict, before: dict, where: str) -> None:
    current = _line_fingerprint(line)
    expected = (before["start_ms"], before["end_ms"], before["text_sha256"])
    if current != expected:
        raise StaleBaseError(f"{where} does not match the current content of line {line['id']}")


def _after_line(line_id: str, after: dict, checked: bool) -> dict:
    return {
        "id": line_id,
        "start_ms": after["start_ms"],
        "end_ms": after["end_ms"],
        "text_sha256": text_sha256(after["text"]),
        "checked": checked,
    }


def _apply_ops(lines: list[dict], ops: list[dict]) -> list[dict]:
    work = copy.deepcopy(lines)
    for index, op in enumerate(ops):
        where = f"ops[{index}]"
        kind = op["op"]
        if kind == "edit":
            at = _line_index(work, op["line_id"])
            _expect_line(work[at], op["from"], where)
            work[at] = _after_line(work[at]["id"], op["to"], work[at]["checked"])
        elif kind == "split":
            at = _line_index(work, op["line_id"])
            parent = work[at]
            _expect_line(parent, op["from"], where)
            parts = [_after_line(part["id"], part, parent["checked"]) for part in op["parts"]]
            work[at : at + 1] = parts
        elif kind == "move_words":
            source_at = _line_index(work, op["from_line_id"])
            target_at = _line_index(work, op["to_line_id"])
            source = work[source_at]
            target = work[target_at]
            _expect_line(source, op["from"]["before"], f"{where}.from")
            _expect_line(target, op["to"]["before"], f"{where}.to")
            work[source_at] = _after_line(source["id"], op["from"]["after"], source["checked"])
            work[target_at] = _after_line(target["id"], op["to"]["after"], target["checked"])
        elif kind == "add":
            if any(line["id"] == op["id"] for line in work):
                raise ValidationError(f"{where}.id already exists")
            new_line = _after_line(op["id"], op["line"], False)
            if op["after_line_id"] is None:
                work.append(new_line)
            else:
                at = _line_index(work, op["after_line_id"])
                work.insert(at + 1, new_line)
        elif kind == "remove":
            at = _line_index(work, op["line_id"])
            _expect_line(work[at], op["from"], where)
            del work[at]
        else:
            raise ValidationError(f"{where} has an unsupported operation")
        ids = [line["id"] for line in work]
        if len(set(ids)) != len(ids):
            raise ValidationError(f"{where} left duplicate line IDs")
    return work


def _current_base(record: dict) -> dict:
    return {"lines_digest": record["lines_digest"], "subtitle_fingerprint": record["subtitle_fingerprint"]}


def _apply_to_record(record: dict, ops: list[dict], *, drop_declaration: bool) -> dict:
    lines = _apply_ops(record["lines"], ops)
    new = _assemble(
        record["episode_key"],
        record["subtitle"],
        lines,
        declared_reviewed=None if drop_declaration else copy.deepcopy(record["declared_reviewed"]),
        pending=copy.deepcopy(record["pending"]),
        supersedes={
            "record_sha256": record_sha256(record),
            "subtitle_fingerprint": record["subtitle_fingerprint"],
        },
    )
    return new


def _moment(timestamp: str) -> datetime.datetime:
    return datetime.datetime.fromisoformat(timestamp[:-1] + "+00:00")


def _unexpired(entries: list[dict], at: str) -> list[dict]:
    now = _moment(at)
    return [e for e in entries if -PENDING_CLOCK_SKEW <= now - _moment(e["confirmations"][0]["at"]) <= PENDING_TTL]


def submit_proposal(record: dict, ops: list[dict], peer: str, at: str, *, base: dict | None = None) -> dict:
    """Submit a change; apply it immediately when no checked line is touched.

    - An unchecked line's change publishes immediately (dropping any declaration, though a
      valid declaration means every line is checked, so that path only occurs on partial
      records).
    - A change touching any checked line is held in `pending` with one confirmation; the
      checked line is untouched until a second, distinct peer submits the identical
      `change_sha256` against the same base, then the whole proposal applies atomically
      (line IDs preserved, split children inherit checked state, declaration dropped). An
      add touches its anchor line, so an add after a checked line (or anywhere on a
      reviewed episode) is held too.
    - The same peer twice does not confirm.
    - A different change on the same checked line/base raises `PendingConflictError`.
    - A proposal built on a stale base raises `StaleBaseError` and never partially applies;
      a stored stale pending entry never blocks a fresh submission on the current base
      (use `prune_stale_pending()` to drop stale entries).
    - Expired proposals are dropped, and a peer over its limit raises `PendingLimitError`
      (see the module docstring).
    """
    rec = validate_record(record)
    _peer(peer, "peer")
    _timestamp(at, "at")
    normalized_ops = _validate_ops(ops)
    current_base = _current_base(rec)
    if base is None:
        submit_base = current_base
    else:
        submit_base = _validate_base(base, "base")
        if submit_base != current_base:
            raise StaleBaseError("proposal base does not match the current record")
    change = _hash_json({"base": submit_base, "ops": normalized_ops})

    pending = _unexpired(rec["pending"], at)

    # Per-op from-hashes must match the current record even for a first submission.
    _apply_ops(rec["lines"], normalized_ops)

    existing = next(
        (entry for entry in pending if entry["change_sha256"] == change and entry["base"] == current_base),
        None,
    )
    if existing is not None:
        if existing["base"] != current_base:
            raise StaleBaseError("pending proposal base is stale")
        if existing["confirmations"][0]["peer"] == peer:
            return validate_record(dict(rec, pending=pending))
        applied_lines = _apply_ops(rec["lines"], existing["ops"])
        new = _assemble(
            rec["episode_key"],
            rec["subtitle"],
            applied_lines,
            declared_reviewed=None,
            pending=[copy.deepcopy(entry) for entry in pending if entry is not existing],
            supersedes={
                "record_sha256": record_sha256(rec),
                "subtitle_fingerprint": rec["subtitle_fingerprint"],
            },
        )
        return validate_record(new)

    touched = _referenced_existing_ids(normalized_ops, rec["lines"])
    checked_ids = {line["id"] for line in rec["lines"] if line["checked"]}
    checked_touched = touched & checked_ids
    if not checked_touched:
        new = _apply_to_record(rec, normalized_ops, drop_declaration=True)
        return _validate_making_room(dict(new, pending=pending))

    for entry in pending:
        if entry["base"] != current_base:
            continue
        # Stored line_ids only include explicit anchors. Resolve an append's implicit
        # last-line anchor against the same base as the incoming proposal.
        waiting = _referenced_existing_ids(entry["ops"], rec["lines"])
        waiting.update(entry["line_ids"])
        if waiting & touched:
            raise PendingConflictError("another pending proposal already waits on the same checked line and base")

    pending_id = "p_" + base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")
    while pending_id in {entry["id"] for entry in pending}:
        pending_id = "p_" + base64.b32encode(secrets.token_bytes(16)).decode("ascii").rstrip("=")
    entry = {
        "id": pending_id,
        "change_sha256": change,
        "base": submit_base,
        "line_ids": _op_line_ids(normalized_ops),
        "ops": normalized_ops,
        "confirmations": [{"peer": peer, "at": at}],
    }
    own = [e for e in pending if e["base"] == current_base and e["confirmations"][0]["peer"] == peer]
    if len(own) >= MAX_PEER_PENDING:
        raise PendingLimitError(f"this peer already has {MAX_PEER_PENDING} proposals waiting")
    if sum(len(_canonical_json(e).encode("utf-8")) for e in [*own, entry]) > MAX_PEER_PENDING_BYTES:
        raise PendingLimitError(f"this peer's waiting proposals would exceed {MAX_PEER_PENDING_BYTES} bytes")

    return _validate_making_room(dict(rec, pending=[*pending, entry]))


def prune_stale_pending(record: dict, at: str | None = None) -> dict:
    """Return a validated record keeping only pending proposals built on the current base
    and, when `at` is given, not expired at that time."""
    rec = validate_record(record)
    current = _current_base(rec)
    pending = rec["pending"]
    if at is not None:
        pending = _unexpired(pending, _timestamp(at, "at"))
    return validate_record(dict(rec, pending=[entry for entry in pending if entry["base"] == current]))


def declare_reviewed(record: dict, peer: str, at: str) -> dict:
    """Confirm a review: marks every line checked and writes the declaration in the same write.

    Per the 2026-12-27 lead correction, a declaration is never refused because lines were
    unchecked beforehand; it is the confirmation that checks them. An empty record has no
    lines to review and cannot be declared reviewed."""
    rec = validate_record(record)
    _peer(peer, "peer")
    _timestamp(at, "at")
    if not rec["lines"]:
        raise ValidationError("an empty record has no lines to declare reviewed")
    lines = [dict(line, checked=True) for line in rec["lines"]]
    declaration = {
        "by": peer,
        "at": at,
        "lines_digest": rec["lines_digest"],
        "subtitle_fingerprint": rec["subtitle_fingerprint"],
    }
    new = dict(rec, lines=lines, declared_reviewed=declaration)
    return _validate_making_room(new)


def set_checked(record: dict, line_ids, *, checked: bool = True) -> dict:
    """Set `checked` on named lines, validating the result.

    Dropping a check invalidates an existing declaration, so validation drops it to null;
    checking lines without a declaration never invents one. A new declaration is still made
    only by `declare_reviewed()`."""
    rec = validate_record(record)
    if isinstance(line_ids, str):
        line_ids = [line_ids]
    wanted = set(line_ids)
    known = {line["id"] for line in rec["lines"]}
    missing = sorted(wanted - known)
    if missing:
        raise ValidationError(f"line {missing[0]} is not present")
    lines = [dict(line, checked=bool(checked)) if line["id"] in wanted else dict(line) for line in rec["lines"]]
    return validate_record(dict(rec, lines=lines))


# --- derived status and replacement guard ---------------------------------------------


def manifest_status(record: dict) -> str:
    """Derive the existing manifest status from the record and nothing else.

    `reviewed` only with a valid declaration and every line checked;
    `partially_reviewed` when at least one line is checked; `unreviewed` otherwise."""
    rec = validate_record(record)
    if rec["lines"] and rec["declared_reviewed"] is not None and all(line["checked"] for line in rec["lines"]):
        return "reviewed"
    if any(line["checked"] for line in rec["lines"]):
        return "partially_reviewed"
    return "unreviewed"


def check_loss(prior: dict, new: dict) -> list[str]:
    """Every reason `new` would silently lose the prior record's checks or declaration."""
    old = validate_record(prior)
    fresh = validate_record(new)
    losses: list[str] = []
    new_by_id = {line["id"]: line for line in fresh["lines"]}
    for line in old["lines"]:
        if not line["checked"]:
            continue
        replacement = new_by_id.get(line["id"])
        if replacement is None:
            losses.append(f"checked line {line['id']} is gone")
        elif not replacement["checked"]:
            losses.append(f"checked line {line['id']} is unchecked")
        elif _line_fingerprint(replacement) != _line_fingerprint(line):
            losses.append(f"checked line {line['id']} changed content")
    if old["declared_reviewed"] is not None and fresh["declared_reviewed"] is None:
        losses.append("the reviewed declaration is gone")
    if (old["declared_reviewed"] is not None or any(line["checked"] for line in old["lines"])) and manifest_status(
        fresh
    ) == "unreviewed":
        losses.append("an unreviewed record would replace a checked or reviewed one")
    return losses


def guard_replacement(prior: dict | None, new: dict, *, confirmed_change: bool = False) -> dict:
    """Refuse a replacement that would lose checks or a declaration.

    Publishers call this before replacing a published record. A genuinely confirmed change
    to a checked line (the second-install path) may drop the declaration and legitimately
    lose a confirmed checked line; only callers that actually applied such a change pass
    `confirmed_change=True`."""
    fresh = validate_record(new)
    if prior is None:
        return fresh
    losses = check_loss(prior, fresh)
    if losses and not confirmed_change:
        raise CheckLossError("; ".join(losses))
    return fresh
