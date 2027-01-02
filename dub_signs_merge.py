#!/usr/bin/env python3
"""ASSEMBLE stage of the gold dubtitle builder.

Take the Whisper dub-dialogue sidecar (``<stem>.eng.dubtitles.srt``, produced by
generate.py) and merge it with the **signs, songs and credits** from the video's
own embedded English subtitle tracks into ONE ``.ass`` — so a single subtitle
track shows English-dub dialogue at the bottom *and* the positioned signs / song
karaoke / staff credits, all at once.

The classification is per-EVENT (by ASS style + positioning), not per-stream title:
many releases (e.g. One Pace) ship one *full* track mixing dialogue+signs+songs
plus a credits track, with no stream literally titled "Signs and Songs".

  KEEP  : events with \\k (song karaoke) or \\pos/\\move (positioned sign), and
          styles matching sign/song/caption/title/credit/translation/lyric/romaji
          (including a song's Kanji/Japanese/English siblings under an
          "Opening-"/"ED<N>-" style prefix, whatever language each one is in)
  DROP  : dialogue styles (main/flashback/thought/secondary/monologue/narration),
          player-support "warning" notices, and — inside a detected song span only
          — the whisper-transcribed dub cards, in favour of the fansub's own
          lyrics/translation kept above (see _song_spans; a dub re-sung in English
          would previously have replaced them, but nothing does on a Japanese OP)

For every ``…eng.dubtitles.srt`` it:
  1. finds the matching video,
  2. extracts each English ASS subtitle stream, keeps only sign/song/credit events,
  3. appends the dub dialogue under a clean bottom "Dubtitles" style,
  4. writes ``…eng.dubtitles.ass`` and removes the redundant ``.srt``.

Idempotent. Env: MERGE_ROOTS (colon list), DUB_SUFFIX, MEDIA_UID/GID, SUB_LANGS
(comma list of accepted subtitle languages, default eng,und).
Requires ffmpeg/ffprobe + pysubs2.  Built with help of Claude (Anthropic).
"""

import bisect
import difflib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
from collections import Counter

import pysubs2

import glossary
from common import (
    MEDIA_GID,
    MEDIA_UID,
    find_video,
    log,
    media_path,
    out_for,
    out_path,
    output_mode,
    report_skipped,
    signs_sub_streams,
    walk_library,
    write_stage,
)
from common import extract_sub as extract

SAFE_FONTS = {
    "Arial",
    "Arial Black",
    "Verdana",
    "Tahoma",
    "Trebuchet MS",
    "Georgia",
    "Times New Roman",
    "Calibri",
    "Segoe UI",
    "Open Sans",
    "Roboto",
}
SAFE_FONTS_LOWER = {f.lower() for f in SAFE_FONTS}
DEFAULT_DUB_FONT = "Trebuchet MS"
# Reading attached fonts must never stall or break the merge on a huge or damaged file.
MAX_ATTACHMENT_BYTES = 64 * 1024 * 1024
MAX_ATTACHMENTS = 64
MAX_FONT_READ_BYTES = 4 * 1024 * 1024
# The carried fansub dialogue size is clamped to a readable range on the output canvas.
FANSUB_LOOK_MIN_FS_FRACTION = 0.02
FANSUB_LOOK_MAX_FS_FRACTION = 0.12

_STYLE_WORDS = {
    "regular",
    "bold",
    "italic",
    "oblique",
    "medium",
    "light",
    "semibold",
    "demibold",
    "black",
    "heavy",
    "thin",
}


def fansub_font_enabled():
    val = os.environ.get("DUB_FANSUB_FONT", "1").strip().lower()
    return val not in {"0", "no", "false", "off"}


def fansub_look_enabled():
    val = os.environ.get("DUB_FANSUB_LOOK", "1").strip().lower()
    return val not in {"0", "no", "false", "off"}


def _normalize_font_token(s):
    if not s:
        return ""
    s = s.lstrip("@")
    s = re.sub(r"\.(?:ttf|otf|ttc|woff2?|eot)$", "", s, flags=re.I)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s)
    s = s.lower()
    s = re.sub(r"[^\w]+|_", " ", s)
    words = [w for w in s.split() if w not in _STYLE_WORDS]
    return "".join(words)


def _list_attachment_entries(video):
    """Attachment metadata from mkvmerge (id/size) or ffprobe (stream index/name)."""
    if not video or not os.path.isfile(video):
        return []
    try:
        r = subprocess.run(
            ["mkvmerge", "-J", video],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        if r.returncode == 0:
            atts = json.loads(r.stdout).get("attachments", [])
            entries = [
                {"id": att.get("id"), "file_name": att.get("file_name", ""), "size": att.get("size")}
                for att in atts
                if isinstance(att, dict) and att.get("file_name")
            ]
            if entries:
                return entries
    except Exception:
        pass
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=index:stream_tags=filename",
                "-select_streams",
                "t",
                "-of",
                "json",
                video,
            ],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=30,
        )
        if r.returncode == 0:
            streams = json.loads(r.stdout).get("streams", [])
            return [
                {
                    "stream_index": st.get("index"),
                    "file_name": (st.get("tags") or {}).get("filename", ""),
                    "size": None,
                }
                for st in streams
                if (st.get("tags") or {}).get("filename")
            ]
    except Exception:
        pass
    return []


def list_attachment_filenames(video):
    """List attachment filenames carried by the video file via mkvmerge or ffprobe."""
    return [e["file_name"] for e in _list_attachment_entries(video) if e.get("file_name")]


def _extract_attachment(video, entry, dest):
    """Extract one attachment to dest, trying mkvextract then ffmpeg's attachment dump."""
    try:
        att_id = entry.get("id")
        if att_id is not None:
            r = subprocess.run(
                ["mkvextract", "attachments", video, f"{att_id}:{dest}"],
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=30,
            )
            if r.returncode == 0 and os.path.isfile(dest) and os.path.getsize(dest) > 0:
                return True
        idx = entry.get("stream_index")
        if idx is not None:
            try:
                os.remove(dest)
            except OSError:
                pass
            r = subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-nostdin",
                    "-y",
                    f"-dump_attachment:{idx}",
                    dest,
                    "-i",
                    video,
                    "-f",
                    "null",
                    "-",
                ],
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=30,
            )
            if r.returncode == 0 and os.path.isfile(dest) and os.path.getsize(dest) > 0:
                return True
    except Exception:
        pass
    return False


def _decode_font_name(platform_id, encoding_id, raw):
    try:
        if platform_id in (0, 3):
            value = raw.decode("utf-16-be", errors="ignore")
        elif platform_id == 1:
            if encoding_id == 0:
                value = raw.decode("mac_roman", errors="ignore")
            elif b"\x00" in raw and len(raw) % 2 == 0:
                value = raw.decode("utf-16-be", errors="ignore")
            else:
                value = raw.decode("latin-1", errors="ignore")
        elif len(raw) % 2 == 0 and b"\x00" in raw:
            value = raw.decode("utf-16-be", errors="ignore")
        else:
            value = raw.decode("utf-8", errors="ignore")
    except Exception:
        return ""
    return value.replace("\x00", "").strip()


def _parse_name_table(raw):
    """Family names (nameID 1) and typographic family names (nameID 16)."""
    if len(raw) < 6:
        return []
    _format, count, string_offset = struct.unpack_from(">HHH", raw, 0)
    available = max(0, (len(raw) - 6) // 12)
    count = min(count, available, 4096)
    families = []
    for i in range(count):
        platform_id, encoding_id, _language, name_id, length, offset = struct.unpack_from(">HHHHHH", raw, 6 + 12 * i)
        if name_id not in (1, 16):
            continue
        start = string_offset + offset
        if start < 0 or start >= len(raw) or length <= 0:
            continue
        name = _decode_font_name(platform_id, encoding_id, raw[start : start + length])
        if name:
            families.append(name)
    return families


def read_font_families(path, max_bytes=MAX_FONT_READ_BYTES):
    """Read the OpenType/TrueType name table's family names (including TTC faces), capped bytes read."""
    families = []

    def read_sfnt_face(read_at, base):
        header = read_at(base, 12)
        if len(header) < 12 or header[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"typ1"):
            return []
        num_tables = int.from_bytes(header[4:6], "big")
        if num_tables <= 0 or num_tables > 1024:
            return []
        directory = read_at(base + 12, num_tables * 16)
        if len(directory) < num_tables * 16:
            return []
        for i in range(num_tables):
            record = directory[i * 16 : (i + 1) * 16]
            if record[:4] != b"name":
                continue
            offset = int.from_bytes(record[8:12], "big")
            length = int.from_bytes(record[12:16], "big")
            if length <= 0:
                return []
            return _parse_name_table(read_at(offset, length))
        return []

    try:
        with open(path, "rb") as fh:
            remaining = [max(0, int(max_bytes))]

            def read_at(offset, length):
                length = min(int(length), remaining[0])
                if length <= 0 or offset < 0:
                    return b""
                try:
                    fh.seek(offset)
                except (OSError, ValueError):
                    return b""
                data = fh.read(length)
                remaining[0] -= len(data)
                return data or b""

            head = read_at(0, 12)
            if len(head) < 12:
                return []
            if head[:4] == b"ttcf":
                num_fonts = min(int.from_bytes(head[8:12], "big"), 256)
                offsets_raw = read_at(12, 4 * num_fonts)
                for i in range(len(offsets_raw) // 4):
                    offset = int.from_bytes(offsets_raw[i * 4 : (i + 1) * 4], "big")
                    families.extend(read_sfnt_face(read_at, offset))
            else:
                families.extend(read_sfnt_face(read_at, 0))
    except (OSError, ValueError, OverflowError):
        return []
    return list(dict.fromkeys(f for f in families if f))


def read_attachment_families(video):
    """Extract attached fonts into a temp dir and return their real family names."""
    families = []
    try:
        entries = _list_attachment_entries(video)[:MAX_ATTACHMENTS]
    except Exception:
        return families
    if not entries:
        return families
    try:
        with tempfile.TemporaryDirectory(prefix="dubtitlerr-fonts-") as td:
            for i, entry in enumerate(entries):
                dest = os.path.join(td, f"attachment-{i}")
                try:
                    size = entry.get("size")
                    if isinstance(size, (int, float)) and size > MAX_ATTACHMENT_BYTES:
                        continue
                    if not _extract_attachment(video, entry, dest):
                        continue
                    try:
                        if os.path.getsize(dest) > MAX_ATTACHMENT_BYTES:
                            continue
                    except OSError:
                        continue
                    families.extend(read_font_families(dest))
                except Exception:
                    continue
                finally:
                    try:
                        os.remove(dest)
                    except OSError:
                        pass
    except Exception:
        pass
    return families


def _track_dialogue_style(track):
    dialogue_events = [
        ev
        for ev in track["src_events"]
        if not keep_event(ev) and not ev.is_comment and ev.plaintext.strip() and not STRONG_DROP_STYLE.search(ev.style or "")
    ]
    if not dialogue_events:
        return None
    counts = Counter(ev.style for ev in dialogue_events if ev.style and ev.style in track["subs"].styles)
    if not counts:
        return None
    top_style = counts.most_common(1)[0][0]
    return track["subs"].styles.get(top_style)


def _track_dialogue_font_and_style(track):
    sty = _track_dialogue_style(track)
    if not sty:
        return None, None
    raw_font = sty.fontname or ""
    clean_font = raw_font.lstrip("@").strip()
    if not clean_font:
        return None, None
    return clean_font, sty


def _track_dialogue_font(track):
    return _track_dialogue_font_and_style(track)[0]


def _scaled_fansub_fontsize(source_size, source_play_y, target_play_y):
    try:
        size = float(source_size)
    except (TypeError, ValueError):
        return None
    if size <= 0:
        return None
    source_y = source_play_y if source_play_y > 0 else 288
    target_y = target_play_y if target_play_y > 0 else 288
    scaled = size * target_y / source_y
    low = max(8.0, target_y * FANSUB_LOOK_MIN_FS_FRACTION)
    high = max(low, target_y * FANSUB_LOOK_MAX_FS_FRACTION)
    return round(max(low, min(high, scaled)), 1)


def _resolve_dialogue_font_choice(video, loaded_tracks, primary_track):
    """Return (font, reason, source_style, source_play_y) and log one reason line."""
    if not fansub_font_enabled():
        log(f"  font: '{DEFAULT_DUB_FONT}' (fallback) — fansub font reuse is off")
        return DEFAULT_DUB_FONT, "fallback", None, 0

    candidate_font = None
    source_style = None
    source_track = None
    if primary_track:
        candidate_font, source_style = _track_dialogue_font_and_style(primary_track)
        if candidate_font:
            source_track = primary_track
    if not candidate_font:
        for t in loaded_tracks:
            if t is not primary_track:
                candidate_font, source_style = _track_dialogue_font_and_style(t)
                if candidate_font:
                    source_track = t
                    break
    if not candidate_font:
        log(f"  font: '{DEFAULT_DUB_FONT}' (fallback) — no fansub dialogue style — falling back to {DEFAULT_DUB_FONT}")
        return DEFAULT_DUB_FONT, "fallback", None, 0

    source_play_y = _parse_playres(source_track["subs"].info.get("PlayResY"), 288) if source_track else 288

    # A sidecar is read from beside the video by whichever player opens it. mux ships the video's attached fonts with the track
    # it embeds; a sidecar ships none, so "this font is attached to the mkv" says nothing about what the viewer's player can
    # draw. In sidecar mode only a font every player has is kept. Signs and songs keep their source's styles either way.
    sidecar = output_mode() == "sidecar"
    if not sidecar:
        attachments = list_attachment_filenames(video)
        norm_font = _normalize_font_token(candidate_font)
        if norm_font:
            for att in attachments:
                norm_att = _normalize_font_token(att)
                if norm_att and norm_font in norm_att:
                    log(f"  font: '{candidate_font}' (attached-by-filename)")
                    return candidate_font, "attached-by-filename", source_style, source_play_y
            if attachments:
                families = read_attachment_families(video)
                if any(_normalize_font_token(family) == norm_font for family in families if _normalize_font_token(family)):
                    log(f"  font: '{candidate_font}' (attached-by-family)")
                    return candidate_font, "attached-by-family", source_style, source_play_y

    if candidate_font.lower() in SAFE_FONTS_LOWER:
        log(f"  font: '{candidate_font}' (safe set)")
        return candidate_font, "safe set", source_style, source_play_y

    if sidecar:
        log(
            f"  font: '{DEFAULT_DUB_FONT}' (fallback) — sidecar output: font '{candidate_font}' not in safe set — "
            f"falling back to {DEFAULT_DUB_FONT}"
        )
    else:
        log(
            f"  font: '{DEFAULT_DUB_FONT}' (fallback) — font '{candidate_font}' not attached and not in safe set — "
            f"falling back to {DEFAULT_DUB_FONT}"
        )
    return DEFAULT_DUB_FONT, "fallback", None, 0


def resolve_dialogue_font(video, loaded_tracks, primary_track):
    return _resolve_dialogue_font_choice(video, loaded_tracks, primary_track)[0]


ROOTS = os.environ.get("MERGE_ROOTS", "/data/Media/Anime Library").split(":")
SUFFIX = os.environ.get("DUB_SUFFIX", ".eng.dubtitles.srt")
SUB_LANGS = set(os.environ.get("SUB_LANGS", "eng,en,und,").split(","))

KARAOKE = re.compile(r"\\[kK][fo]?\d")
DRAWING_TAG = re.compile(r"\\p[1-9]")
CLIP_TAG = re.compile(r"\\i?clip\(")
HAS_DRAWING = DRAWING_TAG
ANIMATED = re.compile(r"\\t\(|\\fade?\(|\\move\(")
POSITIONED = re.compile(r"\\(?:pos|move)\(|\\an[134567 89]")
# KEEP the Japanese romaji karaoke (top) + signs/credits + the fansub's own English song
# TRANSLATION. Reversed 2026-09-02 (.procoder/todo/20260830-drop-transcribed-song-lyrics-
# restore-fansub-translation.md): the translation used to be dropped on the assumption that
# whisper's transcribed English-dub lyrics would replace it, which only holds if the dub
# re-sings the song in English. Measured on SAO S01E02 (opening sung in Japanese): whisper
# mangles the Japanese into pseudo-romaji and then invents English outright (avg_logprob
# -1.7 to -4.1 against -0.3/-0.7 for ordinary dialogue) -- nothing replaces the translation
# that was thrown away, and hallucination lands in its place. See _song_spans() below,
# which now drops those whisper cards from the dub track instead.
KEEP_STYLE = re.compile(r"karaoke|sign|song|caption|title|credit|note|lyric|romaji|kashi|insert", re.I)
# A song's per-language sibling styles don't all carry a common keyword -- SAO's own wiki
# names them "Opening-Romaji-L1", "Opening-Kanji-L1", "ED1-Romaji", "ED1-Japanese",
# "ED1-English": the Romaji one matches KEEP_STYLE's "romaji" already, but Kanji/Japanese/
# English siblings match nothing there and fell through to "assume dialogue, drop" -- half
# of each song's on-screen text was silently missing. The "Opening-"/"ED<N>-" prefix
# convention covers the whole family regardless of which language suffix a given release
# uses, without needing to enumerate every language name.
SONG_FAMILY_STYLE = re.compile(r"^(?:opening|ending)[\s_-]|^(?:op|ed)\d+[\s_-]", re.I)
# STRONG_DROP_STYLE: an unambiguous role, independent of the release's own style-naming
# quirks -- a "Warning" style is a player-support notice, never actual signs content, and
# wins even over a keep-signal tag.
STRONG_DROP_STYLE = re.compile(r"warning", re.I)
# WEAK_DROP_STYLE: a GUESS that a style name means plain dialogue. Real releases reuse
# "Default" for both a dialogue track AND a signs/songs track depending on the group's
# own convention (MARRIAGETOXIN S01E01: the signs/songs track's own style is "Default"),
# so this guess must yield to an unambiguous tag signal (\pos/\move/\k/\p) rather than
# overriding it -- see keep_event().
WEAK_DROP_STYLE = re.compile(r"main|dialog|default|flashback|thought|secondary|monolog|narrat|italics|^alt", re.I)


def keep_event(ev):
    """True if this is a sign / song-romaji / caption / credit (not dialogue, and not the
    fansub English song translation — that's replaced by the transcribed Dubtitles)."""
    if ev.is_comment:
        return False
    if not ev.plaintext.strip():
        return False
    style = ev.style or ""
    if STRONG_DROP_STYLE.search(style):
        return False
    if SONG_FAMILY_STYLE.search(style):  # Opening-/ED<N>- sibling, any language -> keep
        return True
    t = ev.text
    tagged = bool(KARAOKE.search(t) or DRAWING_TAG.search(t) or CLIP_TAG.search(t) or POSITIONED.search(t) or ANIMATED.search(t))
    if WEAK_DROP_STYLE.search(style) and not tagged:  # a style-name GUESS, only when nothing else says otherwise
        return False
    if KARAOKE.search(t):  # Japanese romaji karaoke (top) -> keep
        return True
    if DRAWING_TAG.search(t) or CLIP_TAG.search(t):  # vector-drawn sign or clipped sign -> keep
        return True
    if POSITIONED.search(t) or ANIMATED.search(t):  # positioned/animated sign -> keep
        return True  # (ANIMATED's \move overlaps POSITIONED; merged into one check)
    if KEEP_STYLE.search(style):
        return True
    return False  # unknown plain event, no tag, no keep-style -> assume dialogue, Whisper has it


# Song events inside one OP/ED are timed syllable-by-syllable (SAO E02: 2,142 separate
# events for one opening) but still fall inside the one span that matters. Adjacent events
# this close together merge into the same span; the OP and ED themselves are minutes apart
# and stay separate spans, so ordinary dialogue between them is untouched.
SONG_SPAN_MERGE_GAP_MS = 2000


def _song_spans(kept_events):
    """Merged (start, end) ms intervals covered by song-family-styled kept events -- the
    OP/ED's own timespan(s), independent of how many per-syllable events make one up.

    Empty on a track whose signs stream carries no song-family styles, which is what makes
    the drop below a no-op there without a separate guard.

    MEASURED 2026-09-02, correcting this docstring's original claim that One Pace had "no
    chapters, no OP/ED at all": most One Pace seasons do produce no spans, but S17 and S27
    do. S27's signs track yields three spans covering 18.6-145.2s and drops 25-26 dub cards
    per episode; S17 yields two spans and drops 2-4. The dropped cards were inspected and
    are whisper's song output -- raw Japanese lyrics, bilingual mush ("So決めたこと悔いはない
    Oh I know what I'm supposed to do"), and invented English ("Let's start with the new
    world") -- so the drop is doing its job there. But "no-op on One Pace" was never true,
    and the library's largest show was carrying this behaviour unmeasured."""
    spans = sorted((ev.start, ev.end) for ev in kept_events if SONG_FAMILY_STYLE.search(ev.style or ""))
    merged: list = []
    for start, end in spans:
        if merged and start <= merged[-1][1] + SONG_SPAN_MERGE_GAP_MS:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged


def _songalt_duplicates(kept, dub):
    """SongAlt (#292) carries lyrics, but may share its time with spoken dialogue.

    Don't extend _song_spans: it bridges gaps and also excuses missing lines in the
    export checks. Require a real lyric over at least half the transcribed card.
    """
    lyrics = [
        (ev.start, ev.end, _plain_words(ev.text)) for ev in kept if (ev.style or "").casefold() == "songalt" and not ev.is_drawing
    ]
    if not lyrics:
        return set()

    import publish_gate

    duplicates, candidates = set(), set()
    for i, ev in enumerate(dub):
        words = _plain_words(ev.text)
        if ev.end <= ev.start or len(words) < 2:
            continue
        matches = [
            lyric
            for start, end, lyric in lyrics
            if lyric and start < ev.end and ev.start < end and 2 * (min(ev.end, end) - max(ev.start, start)) >= ev.end - ev.start
        ]
        if words in matches:
            duplicates.add(i)
        elif matches and publish_gate.is_lyric_shaped(ev.plaintext):
            # The release may translate rather than transcribe the song. Keep
            # ambiguous calls, names and interjections ("Yumi Sato", "Uh huh").
            if re.search(r"[!?]|[A-Z]", ev.plaintext[1:]) or len(set(words)) < 2:
                continue
            if words[-1] not in {"san", "kun", "chan", "sama", "sensei"} and all(word[-1] in "aeioun" for word in words):
                candidates.add(i)

    # Only overlapping candidates can establish a song. Leave the other cards
    # in the count for the gate's episode-share limit, never drop them by span.
    cues = [(ev.start / 1000, ev.end / 1000, ev.plaintext if i in candidates else "") for i, ev in enumerate(dub)]
    return duplicates | (candidates & publish_gate.song_indexes(cues))


def _overlaps_any(start, end, spans):
    return any(start < s_end and end > s_start for s_start, s_end in spans)


def cross_track_dedup_enabled():
    val = os.environ.get("SIGNS_CROSS_TRACK_DEDUP", "1").strip().lower()
    return val not in {"0", "no", "false", "off"}


def _song_family(style):
    if not style:
        return None
    s = style.strip()
    if re.match(r"^(?:opening|op\d*)(?:[\s_-]|$)", s, re.I):
        return "op"
    if re.match(r"^(?:ending|ed\d*)(?:[\s_-]|$)", s, re.I):
        return "ed"
    return None


def _is_cjk_or_hangul(text):
    for ch in text:
        cp = ord(ch)
        if (
            0x3040 <= cp <= 0x309F
            or 0x30A0 <= cp <= 0x30FF
            or 0x4E00 <= cp <= 0x9FFF
            or 0x3400 <= cp <= 0x4DBF
            or 0xAC00 <= cp <= 0xD7AF
            or 0x1100 <= cp <= 0x11FF
        ):
            return True
    return False


def _is_latin(text):
    for ch in text:
        if "a" <= ch.lower() <= "z":
            return True
    return False


def _song_lang_hint(style):
    if not style:
        return None
    s = style.lower()
    if re.search(r"romaji|romanized|roma", s):
        return "romaji"
    if re.search(r"english|translation|trans|eng", s):
        return "english"
    if re.search(r"kanji|japanese|jap|nihongo", s):
        return "kanji"
    return None


def _normalize_sign_plaintext(text):
    t = re.sub(r"\{[^}]*\}", "", text or "")
    t = re.sub(r"\\[Nnh]", "", t)
    return "".join(ch for ch in t.lower() if ch.isalnum())


def _plain_words(text):
    t = re.sub(r"\{[^}]*\}", "", text or "")
    return re.findall(r"[^\W_]+", re.sub(r"\\[Nnh]", " ", t).lower())


def _drawing_path(text):
    """The m/l/b path of a \\p drawing, whitespace-normalised, for comparing drawings that carry no \\pos."""
    return " ".join(re.sub(r"\{[^}]*\}", "", text or "").split())


LONG_EVENT_MS = 10_000


def _parse_playres(value, default):
    """An ASS PlayRes header as a positive int; ``default`` for anything else. Real files write "1920.0" or pad it."""
    try:
        n = int(float(str(value).strip()))
    except (TypeError, ValueError, OverflowError):
        return default
    return n if n > 0 else default


def _get_pos(text):
    m = re.search(r"\\pos\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)", text or "")
    if m:
        return float(m.group(1)), float(m.group(2))
    return None


# debt: cross-track dedup matches by time overlap and normalized text/type without comparing
# spatial coordinates (\pos(x, y) / clip rects). If two distinct identical signs appear at the
# same time in different positions (e.g. two simultaneous character nametags reading "Staff"),
# or two concurrent independent vector drawings share a time window, the secondary track's
# event will be dropped as a duplicate of the primary's. Distinguishing co-occurring identical
# signs/drawings requires coordinate-space bounding-box comparison (deferred to V3 coordinate
# transform work).
def _events_match(p, s, play_res=None):
    dur_p = max(0, p.end - p.start)
    dur_s = max(0, s.end - s.start)
    min_dur = min(dur_p, dur_s)
    if min_dur <= 0:
        if p.start != s.start:
            return False
    else:
        overlap = max(0, min(p.end, s.end) - max(p.start, s.start))
        if overlap < 0.5 * min_dur:
            return False

    fam_p = _song_family(p.style)
    fam_s = _song_family(s.style)
    is_song_p = bool(KARAOKE.search(p.text)) or (fam_p is not None)
    is_song_s = bool(KARAOKE.search(s.text)) or (fam_s is not None)
    if is_song_p or is_song_s:
        if not (is_song_p and is_song_s):
            return False
        if fam_p and fam_s and fam_p != fam_s:
            return False
        hint_p = _song_lang_hint(p.style)
        hint_s = _song_lang_hint(s.style)
        if hint_p and hint_s and hint_p != hint_s:
            return False
        norm_p = _normalize_sign_plaintext(p.text)
        norm_s = _normalize_sign_plaintext(s.text)
        if not norm_p and not norm_s:
            return True
        if not norm_p or not norm_s:
            return False
        cjk_p = _is_cjk_or_hangul(norm_p)
        cjk_s = _is_cjk_or_hangul(norm_s)
        lat_p = _is_latin(norm_p)
        lat_s = _is_latin(norm_s)
        if (cjk_p and lat_s) or (lat_p and cjk_s):
            return False
        if difflib.SequenceMatcher(None, norm_p, norm_s).ratio() < 0.85:
            return False
        # One whole word swapped in a repeated chorus line scores ~0.93 as a string: same word count, a
        # word that is not merely a misspelling of its counterpart means a different line.
        words_p, words_s = _plain_words(p.text), _plain_words(s.text)
        if len(words_p) == len(words_s) >= 2:
            return all(difflib.SequenceMatcher(None, a, b).ratio() >= 0.5 for a, b in zip(words_p, words_s, strict=True))
        return True

    draw_p = bool(DRAWING_TAG.search(p.text or ""))
    draw_s = bool(DRAWING_TAG.search(s.text or ""))
    if draw_p or draw_s:
        if not (draw_p and draw_s):
            return False
        pos_p = _get_pos(p.text)
        pos_s = _get_pos(s.text)
        if pos_p and pos_s:
            pw, ph = play_res if play_res else (1280, 720)
            dx = abs(pos_p[0] - pos_s[0])
            dy = abs(pos_p[1] - pos_s[1])
            return (dx <= 0.10 * pw) and (dy <= 0.10 * ph)
        if not pos_p and not pos_s:
            return _drawing_path(p.text) == _drawing_path(s.text)
        return True

    norm_p = _normalize_sign_plaintext(p.text)
    norm_s = _normalize_sign_plaintext(s.text)
    return norm_p == norm_s


def build(video, dub_srt, out_ass):
    loaded_tracks = []
    resolutions = []
    failed_streams = 0
    try:
        stream_indices = signs_sub_streams(video, SUB_LANGS)
    except Exception as e:
        log("  probe fail", e)
        return ("probe-failed", 0, 0)
    for idx in stream_indices:
        with tempfile.TemporaryDirectory() as td:
            ex = os.path.join(td, "s.ass")
            try:
                extracted = extract(video, idx, ex)
            except Exception as e:
                log("  extract fail", idx, e)
                extracted = False
            if not extracted:
                failed_streams += 1
                continue
            try:
                subs = pysubs2.load(ex)
            except Exception as e:
                log("  load fail", idx, e)
                failed_streams += 1
                continue
        src_events = list(subs.events)
        resolutions.append((subs.info.get("PlayResX"), subs.info.get("PlayResY")))
        seen_intra = set()
        kept_events = []
        for ev in src_events:
            if not keep_event(ev):
                continue
            key = (int(ev.start), int(ev.end), ev.style, ev.layer, ev.text)
            if key in seen_intra:
                continue
            seen_intra.add(key)
            kept_events.append(ev)
        loaded_tracks.append(
            {
                "idx": idx,
                "subs": subs,
                "src_events": src_events,
                "kept_events": kept_events,
                "ws": subs.info.get("WrapStyle"),
            }
        )

    if failed_streams:
        return ("extract-failed", 0, 0)
    if not loaded_tracks:
        return ("no-signs", 0, 0)

    if len(set(resolutions)) > 1:
        log("WARNING: resolution mismatch between subtitle tracks — signs may be mispositioned")

    if not cross_track_dedup_enabled():
        primary_track = loaded_tracks[0]
        base = loaded_tracks[0]["subs"]
        base.events = []
        base.info["ScaledBorderAndShadow"] = "yes"
        base_ws = loaded_tracks[0]["ws"]
        seen = set()
        kept = []
        for t in loaded_tracks:
            if t is not loaded_tracks[0]:
                if t["ws"] != base_ws:
                    log(f"WrapStyle differs: base={base_ws} track={t['ws']} — using base")
                for sname, sty in t["subs"].styles.items():
                    if sname in base.styles:
                        existing = base.styles[sname]
                        if existing.fontname != sty.fontname or existing.fontsize != sty.fontsize:
                            log(f"  style conflict: '{sname}' — font/size differ, using first definition")
                    else:
                        base.styles[sname] = sty
            for ev in t["kept_events"]:
                key = (int(ev.start), int(ev.end), ev.style, ev.layer, ev.text)
                if key in seen:
                    continue
                seen.add(key)
                base.events.append(ev)
                kept.append(ev)
    else:
        primary_track = max(loaded_tracks, key=lambda t: len(t["kept_events"]))
        base = primary_track["subs"]
        base.events = []
        base.info["ScaledBorderAndShadow"] = "yes"
        base_ws = primary_track["ws"]
        base.events.extend(primary_track["kept_events"])
        kept = list(primary_track["kept_events"])

        # Events longer than LONG_EVENT_MS are scanned for every secondary event; the rest are bisected
        # with their OWN max duration, so one episode-long logo cannot widen every other event's window.
        sorted_primary = sorted(primary_track["kept_events"], key=lambda e: e.start)
        long_primary = [e for e in sorted_primary if e.end - e.start > LONG_EVENT_MS]
        sorted_rest = [e for e in sorted_primary if e.end - e.start <= LONG_EVENT_MS]
        primary_starts = [e.start for e in sorted_rest]
        max_primary_dur = max((e.end - e.start for e in sorted_rest), default=0)
        max_primary_dur = max(0, max_primary_dur)
        play_w = _parse_playres(base.info.get("PlayResX"), 1280)
        play_h = _parse_playres(base.info.get("PlayResY"), 720)
        play_res = (play_w, play_h)

        for track in loaded_tracks:
            if track is primary_track:
                continue
            if track["ws"] != base_ws:
                log(f"WrapStyle differs: base={base_ws} track={track['ws']} — using base")
            dropped_count = 0
            surviving_events = []
            for ev in track["kept_events"]:
                left_idx = bisect.bisect_left(primary_starts, ev.start - max_primary_dur)
                right_idx = bisect.bisect_right(primary_starts, ev.end)
                candidates = long_primary + sorted_rest[left_idx:right_idx]
                if any(_events_match(p_ev, ev, play_res) for p_ev in candidates):
                    dropped_count += 1
                else:
                    surviving_events.append(ev)
            log(f"  cross-track dedup: dropped {dropped_count} duplicate event(s) from stream {track['idx']}")
            base.events.extend(surviving_events)
            kept.extend(surviving_events)
            surviving_styles = {ev.style for ev in surviving_events if ev.style}
            for sname in surviving_styles:
                if sname in track["subs"].styles:
                    sty = track["subs"].styles[sname]
                    if sname in base.styles:
                        existing = base.styles[sname]
                        if existing.fontname != sty.fontname or existing.fontsize != sty.fontsize:
                            log(f"  style conflict: '{sname}' — font/size differ, using first definition")
                    else:
                        base.styles[sname] = sty
    if not kept:
        # Every loaded track kept nothing: the ordinary signs-free episode (a mixed JA+EN dialogue track whose spoken lines
        # keep_event() rejects). Writing an .ass now would deliver a script holding only the Dubtitles, which as a sidecar
        # forces a burn-in transcode on clients that would direct-play the .srt, and as a mux embeds a dialogue-only track
        # under the signs name. Report it like "no stream loaded", and let process_one keep the .srt.
        log("  no sign events kept — leaving the dialogue-only .srt")
        return "no-signs", 0, 0
    # bottom dub dialogue style
    #
    # PlayResY is NOT a font scalar: it is the coordinate space every value in the script is
    # expressed in, including the \pos() of the signs kept above. The merged script inherits
    # that space from `base` (pysubs2 carries `info` through untouched), so a source signs
    # track that declares no PlayRes produced an output declaring none either, and renderers
    # fall back to VSFilter's historical 384x288.
    #
    # The bug was not the fallback, it was sizing the dialogue against an invented 720 the
    # file never declared: libass scaled the whole script by PlayResY/288 = 3.75x on a 1080p
    # source. Measured on I Parry Everything S01E01, where a two-line card filled a third of
    # the screen -- while One Pace, whose signs track DOES declare 1440x1080, rendered
    # correctly from this same code. Declaring 384x288 explicitly makes the assumption and
    # the output agree; it is the space the inherited events are already in, so no sign moves.
    #
    # Declaring the video's PROBED resolution would be more correct, but only together with a
    # transform of every inherited sign coordinate into the new space -- the transform D5
    # above still defers to V3. Until that lands, the assumed space is the honest one.
    play_y = _parse_playres(base.info.get("PlayResY"), 0)
    if not play_y:
        base.info["PlayResX"], base.info["PlayResY"] = "384", "288"
        play_y = 288
    # Every constant below is in PlayRes units, so it is a different ON-SCREEN size per
    # canvas. Express them against the 720 they were chosen for, or the floors inflate a
    # smaller canvas: max(32, ...) alone forces fontsize 32 into a 288 script, which is 120px
    # on a 1080p screen -- the very blow-up this block exists to stop. At play_y 720 and 1080
    # every value below is unchanged, so shows that already declare a canvas are untouched.
    ref = play_y / 720
    fs = max(round(32 * ref), round(play_y / 17))
    st = pysubs2.SSAStyle()
    chosen_font, font_reason, source_style, source_play_y = _resolve_dialogue_font_choice(video, loaded_tracks, primary_track)
    st.fontname = chosen_font
    st.fontsize = fs
    st.bold = True
    if font_reason != "fallback" and fansub_look_enabled() and source_style is not None:
        st.bold = bool(source_style.bold)
        st.italic = bool(source_style.italic)
        scaled_size = _scaled_fansub_fontsize(source_style.fontsize, source_play_y, play_y)
        if scaled_size is not None:
            st.fontsize = scaled_size
    st.primarycolor = pysubs2.Color(255, 255, 255)
    st.outlinecolor = pysubs2.Color(0, 0, 0)
    st.outline = max(1.5 * ref, fs / 22)
    # NOT scaled by ref: at 720 and 1080 that would change shadow on shows already
    # rendering correctly, and this is a hotfix. A 288 canvas therefore carries a
    # proportionally heavier shadow than a 720 one -- cosmetic, and it belongs with the
    # coordinate-transform work, not here.
    st.shadow = 1.0
    st.alignment = pysubs2.Alignment.BOTTOM_CENTER
    st.marginv = max(round(10 * ref), round(play_y / 22))
    base.styles["Dubtitles"] = st
    dub = pysubs2.load(dub_srt)
    song_spans = _song_spans(kept)
    songalt = _songalt_duplicates(kept, dub)
    added = dropped_song = 0
    for i, ev in enumerate(dub):
        if ev.is_comment:
            continue
        # load() turned the SRT's line breaks into \N: undo that around the cleanup so they survive it
        ev.text = glossary.strip_override_syntax(ev.text.replace(r"\N", "\n")).replace("\n", r"\N")
        if not ev.text.strip():
            continue
        # debt: a card of real spoken dialogue over an opening/ending is dropped along with
        # the lyrics, since the whole song span is cut regardless of what's actually sung
        # under it. This HAS now fired on real content -- One Pace S17/S27, measured
        # 2026-09-02 -- correcting the original note here, which claimed SAO S01E02 was the
        # only measured case and that it had silence under the intro. Every dropped card
        # inspected so far is genuine whisper song output, but two were ambiguous ("If
        # you're in it, I'll protect you from the moment", S17E03 63.5s; "I'll see you /
        # next time.", S27E04 112.6s) and nothing distinguishes them from dialogue except
        # reading them. Revisit by gating on avg_logprob, which already separates sung
        # hallucination (-1.7 to -4.1) from ordinary dialogue (-0.3/-0.7), instead of
        # cutting a blanket span.
        if i in songalt or _overlaps_any(ev.start, ev.end, song_spans):
            dropped_song += 1
            continue
        ev.style = "Dubtitles"
        base.events.append(ev)
        added += 1
    if dropped_song:
        log(f"  song-span dropped {dropped_song} whisper dub card(s) (fansub translation kept instead)")
    # Dubtitles dialogue on the floor (layer 0); every sign/song event bumped one
    # layer up so it renders on top. Shift (not zero) keeps the relative z-order
    # among multi-layer sign compositions.
    for ev in base.events:
        if ev.style == "Dubtitles":
            ev.layer = 0
        else:
            ev.layer = ev.layer + 1
    base.sort()
    base.save(out_ass, format_="ass")  # out_ass may be a ".part" path: no extension to infer from
    ok = os.path.exists(out_ass) and os.path.getsize(out_ass) > 0
    return ("ok" if ok else "save-fail"), len(kept), added


def process_one(srt):
    stem = media_path(srt)[: -len(SUFFIX)]
    written = out_path(stem + SUFFIX)
    srt = written if os.path.exists(written) else srt
    if not os.path.exists(srt) and os.path.exists(stem + SUFFIX):
        srt = stem + SUFFIX  # pre-OUTPUT_ROOT build left beside the video
    out_ass = out_for(stem + ".eng.dubtitles.ass")
    video = find_video(stem)
    if not video:
        write_stage(stem, "signs", "no-video")
        return "no-video"
    # Build beside the target and install only on success: an .ass left behind by a failed
    # build would be trusted by merge_pass.sh's "an .ass exists" check and preferred by mux,
    # and a failed re-build must not destroy a good .ass from an earlier run either.
    part = out_ass + ".part"

    def _drop_part():
        try:
            os.remove(part)
        except OSError:
            pass

    try:
        res, signs, dub = build(video, srt, part)
    except Exception as e:
        log("build error:", srt, e)
        _drop_part()
        write_stage(stem, "signs", "build-error", str(e))
        return "build-error"
    if res == "no-signs":
        _drop_part()
        # genuinely signs-free episode -- not a failure, mux proceeds on the
        # dialogue-only .srt normally
        write_stage(stem, "signs", "ok", "no-signs")
        return "no-signs"
    if res != "ok" or dub == 0:
        # build() reported a non-"ok"/non-"no-signs" result, or landed zero dub
        # lines -- both are suspicious enough to fail closed rather than silently
        # promote a demoted/empty output to "this episode is done"
        _drop_part()
        detail = res if res != "ok" else "empty-dub-track"
        write_stage(stem, "signs", "build-error", detail)
        return res if res != "ok" else "empty"
    try:
        os.replace(part, out_ass)
    except OSError as e:
        log(f"could not install {out_ass}: {e}")
        _drop_part()
        write_stage(stem, "signs", "build-error", "install-failed")
        return "build-error"
    try:
        os.chown(out_ass, MEDIA_UID, MEDIA_GID)
    except OSError as e:
        log(f"chown failed for {out_ass}: {e}")
    try:
        os.remove(srt)
    except OSError:
        pass
    log(f"  signs/songs/credits kept={signs}  dub lines={dub}")
    write_stage(stem, "signs", "ok")
    return "merged"


def main():
    args = sys.argv[1:]
    srts = list(args) if args else []  # explicit .srt paths, else walk roots
    if not srts:
        for root in ROOTS:
            for walk_root in dict.fromkeys((root, out_path(root))):
                if not os.path.isdir(walk_root):
                    continue
                for dp, _, files in walk_library(walk_root, on_skip=report_skipped):
                    for f in files:
                        if f.endswith(SUFFIX):
                            # Map every found path back to its media spelling so a pre-OUTPUT_ROOT copy and its
                            # OUTPUT_ROOT mirror are one episode, not two runs of the same signs build.
                            srts.append(media_path(os.path.join(dp, f)))
        srts = sorted(set(srts))
    counts = {}
    for s in sorted(srts):
        res = process_one(s)
        counts[res] = counts.get(res, 0) + 1
        log(f"{res}: {os.path.basename(s)}")
    log("SUMMARY", counts)


if __name__ == "__main__":
    main()
