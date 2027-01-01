#!/usr/bin/env python3
"""Refuse to deliver a dubtitle sidecar that is not one.

Ported from SaxxyToo's fork (Co-authored-by: SaxxyToo
<198826566+SaxxyToo@users.noreply.github.com>): their merge pass used to publish
whatever it assembled, and files with 100% unpunctuated cards or a truncated cue
list shipped while every stage recorded "ok". This gate runs on the assembled
dialogue before delivery and fails closed. It answers four questions that a human
reviewer asks in the first ten seconds:

  * does it cover the episode?          last cue end / video duration >= 90%
  * is it read as text?                 terminal punctuation, lowercase orphans
  * does it fit the screen?             <= 2 x 42 chars per card, <= 7.5 s per card
  * does it use the show's names?       no `hard_fixes` key from the show glossary

The thresholds below are the fork's values, measured on the fork's library (see
each PUBLISH_GATE_* help text in settings_registry.py): a starting point, not
tuned on ours.

Pure stdlib for parsing; the merge-pass seam passes the duration in (the stored words
sidecar in sidecar mode, mux.video_duration in mux mode), and the CLI falls back to ffprobe.
Dialogue cues only: sign/song styles are read past, and romaji lyric spans are excluded
(see _is_lyric_shaped).

Exit codes of main(): 0 pass, 1 below threshold, 2 cannot evaluate.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

import common
import glossary as _glossary
import qc

RECORD_SUFFIX = ".dubtitles.publish_gate.json"

MAX_CHARS = 88
MAX_LINE = 46
MAX_DUR = 7.5
# Subtitle times quantize to centiseconds; `end - start` on the parsed floats can land a
# few ulps over the budget for some start values (13.88 - 6.38 == 7.500000000000001).
# The duration check compares against MAX_DUR + DUR_EPS so a card AT the budget passes.
DUR_EPS = 0.0005
MIN_COVER = 0.90
MIN_CARDS_PER_MIN = 6.0
# A sentence split across two cues leaves the first without a TERMINAL mark, but it is
# still punctuated text: it ends at the clause it was cut on, and that is what separates a
# subtitle from a transcript. Counting only terminal marks mixed the two questions
# together -- a show whose cards are cut mid-sentence looked exactly like raw ASR.
MIN_PUNCT_ENDED = 0.50
MAX_ORPHAN = 0.15
MIN_NAME_LEN = 3
THRESHOLD_ENV_NAMES = (
    "PUBLISH_GATE_MAX_CHARS",
    "PUBLISH_GATE_MAX_LINE",
    "PUBLISH_GATE_MAX_DUR",
    "PUBLISH_GATE_MIN_COVER",
    "PUBLISH_GATE_MIN_CARDS_PER_MIN",
    "PUBLISH_GATE_MIN_PUNCT_ENDED",
    "PUBLISH_GATE_MAX_ORPHAN",
    "PUBLISH_GATE_MIN_NAME_LEN",
)

# Sentence-terminal marks: what the orphan rule and "does this card end a sentence" read.
END = (".", "!", "?", "\u2026", '"', "'", "\u201d", "\u2019")
# Any punctuation a card can legitimately end on, clause marks included -- a card cut at a
# comma is punctuated text continuing a sentence.
PUNCT = END + (",", ";", ":", "\u2013", "\u2014")


def _env_int(name, default):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        raise ValueError(f"{name}={raw!r} is not a whole number (default {default})") from None


def _env_float(name, default):
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        raise ValueError(f"{name}={raw!r} is not a number (default {default})") from None
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{name}={raw!r} is not a finite number (default {default})")
    return value


def mode(raw=None):
    """The gate mode: off, report or enforce (default report). Anything else is a
    configuration error, raised here so the loop stops instead of delivering blind."""
    text = raw if raw is not None else os.environ.get("PUBLISH_GATE", "report")
    text = (text or "report").strip().lower()
    if text not in ("off", "report", "enforce"):
        raise ValueError(f"PUBLISH_GATE={text!r} is not off, report or enforce (default report)")
    return text


def thresholds():
    """The eight threshold values, read and validated once; a bad value raises ValueError naming it."""
    return {
        "PUBLISH_GATE_MAX_CHARS": _env_int("PUBLISH_GATE_MAX_CHARS", MAX_CHARS),
        "PUBLISH_GATE_MAX_LINE": _env_int("PUBLISH_GATE_MAX_LINE", MAX_LINE),
        "PUBLISH_GATE_MAX_DUR": _env_float("PUBLISH_GATE_MAX_DUR", MAX_DUR),
        "PUBLISH_GATE_MIN_COVER": _env_float("PUBLISH_GATE_MIN_COVER", MIN_COVER),
        "PUBLISH_GATE_MIN_CARDS_PER_MIN": _env_float("PUBLISH_GATE_MIN_CARDS_PER_MIN", MIN_CARDS_PER_MIN),
        "PUBLISH_GATE_MIN_PUNCT_ENDED": _env_float("PUBLISH_GATE_MIN_PUNCT_ENDED", MIN_PUNCT_ENDED),
        "PUBLISH_GATE_MAX_ORPHAN": _env_float("PUBLISH_GATE_MAX_ORPHAN", MAX_ORPHAN),
        "PUBLISH_GATE_MIN_NAME_LEN": _env_int("PUBLISH_GATE_MIN_NAME_LEN", MIN_NAME_LEN),
    }


def threshold_config():
    """Parsed thresholds, or the raw env strings when one is invalid (so a gate-error record still keys on it)."""
    try:
        return thresholds()
    except ValueError:
        return {name: os.environ.get(name, "") for name in THRESHOLD_ENV_NAMES}


def validate_config():
    """Validate PUBLISH_GATE and every threshold once at pass start; ValueError names the bad setting."""
    gate_mode = mode()
    thresholds()
    return gate_mode


def validate_config_cli():
    """CLI helper for merge_pass.sh: prints a configuration error without a traceback and returns 2."""
    try:
        validate_config()
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    return 0


def _srt_time(s):
    h, m, rest = s.replace(",", ".").split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def _ass_time(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_srt(text):
    cues = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = block.splitlines()
        if len(lines) < 3 or "-->" not in lines[1]:
            continue
        a, b = lines[1].split("-->")
        body = "\n".join(re.sub(r"<[^>]+>|\{[^}]*\}", "", x).strip() for x in lines[2:] if x.strip())
        cues.append((_srt_time(a.strip()), _srt_time(b.strip()), body))
    return cues


def parse_ass(text, style=None):
    cues = []
    head, _, ev = text.partition("[Events]")
    fmt = next((ln for ln in ev.splitlines() if ln.startswith("Format:")), "")
    nf = max(1, len(fmt.split(",")))
    for line in ev.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        p = line.split(",", nf - 1)
        if len(p) < nf:
            continue
        if style and p[3].strip() != style:
            continue
        body = re.sub(r"\{[^}]*\}", "", p[-1]).replace("\\N", "\n").strip()
        cues.append((_ass_time(p[1]), _ass_time(p[2]), body))
    return cues


def artifact_names(stem):
    """Where the assembled subtitle lives: the pipeline's own names, then the delivered
    name (a custom OUTPUT_SUFFIX renames the delivery, so the audit finds that too).
    Checks under OUTPUT_ROOT first when a separate output root is configured."""
    suffix = common.output_suffix()
    raws = [stem + ".eng.dubtitles.srt", stem + ".eng.dubtitles.ass"]
    for ext in (".srt", ".ass"):
        candidate = stem + suffix + ext
        if candidate not in raws:
            raws.append(candidate)
    names = []
    for raw in raws:
        for path in (common.out_path(raw), raw):
            if path not in names:
                names.append(path)
    return names


def current_artifact(stem):
    """The artifact sub_source would pick: .ass first, then .srt, under OUTPUT_ROOT."""
    for suffix in (".eng.dubtitles.ass", ".eng.dubtitles.srt"):
        path = common.out_path(stem + suffix)
        if os.path.exists(path):
            return path
    return None


def artifact_sha256(path):
    """SHA-256 of the subtitle file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def refusal_record(stem, artifact=None, gate_mode=None):
    """The enforce refusal record for stem if it still applies to this subtitle and gate configuration."""
    try:
        with open(stem + RECORD_SUFFIX, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict) or doc.get("mode") != "enforce" or not doc.get("fails"):
        return None
    try:
        current_mode = mode(gate_mode)
    except ValueError:
        return None
    if current_mode != "enforce" or doc.get("thresholds") != threshold_config():
        return None
    path = artifact if artifact is not None else current_artifact(stem)
    if not path:
        return None
    try:
        if doc.get("artifact_sha256") != artifact_sha256(path):
            return None
    except OSError:
        return None
    return doc


def refusal_holds(stem, artifact=None, gate_mode=None):
    """True while an enforce refusal is keyed to the same subtitle bytes, mode and threshold values."""
    return refusal_record(stem, artifact, gate_mode) is not None


def load_cues(stem):
    """The assembled artifact for this stem, dialogue style only.

    A styled sidecar also carries signs, lyrics and title cards. Those are not
    dialogue: they run long, they have no sentence punctuation, and counting them
    fails a perfectly good file.
    """
    for path in artifact_names(stem):
        if not os.path.exists(path):
            continue
        text = open(path, encoding="utf-8-sig", errors="replace").read()  # noqa: SIM115
        if path.endswith(".ass"):
            styles = set(re.findall(r"^Style:\s*([^,]+)", text, re.M))
            return path, parse_ass(text, style="Dubtitles" if "Dubtitles" in styles else None)
        return path, parse_srt(text)
    return None, []


def video_duration(stem):
    path = common.find_video(stem)
    if path is None:
        return None
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", path],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def glossary_mishears(path):
    """Wrong *words* this show has already decided on.

    A fix that only changes case (`ikari` -> `Ikari`) is a normalisation, not a mishear:
    the token is already the right name and the fixer will case it. Only keys whose
    replacement is a different word (`oscar` -> `Asuka`) are evidence of an ASR error.
    """
    try:
        doc = json.load(open(path))  # noqa: SIM115
    except (OSError, ValueError):
        return []
    pairs = list((doc.get("hard_fixes") or {}).items())
    try:
        g = _glossary.load(path) or {}
        pairs += list((g.get("token_fixes") or {}).items())
        pairs += list((g.get("phrase_fixes") or {}).items())
    except Exception:  # noqa: BLE001 - a glossary import failure must not crash the gate
        pass
    return sorted(
        {
            k
            for k, v in pairs
            if len(k) >= _env_int("PUBLISH_GATE_MIN_NAME_LEN", MIN_NAME_LEN)
            and k.strip().casefold() != str(v).strip().casefold()
            # an expansion (asuka langley -> Asuka Langley Soryu) is not a mishear
            and k.strip().casefold() not in str(v).strip().casefold()
        }
    )


# --- lyric spans are not English dialogue -------------------------------------------
# Ported from the fork's song_spans.py (same credit): a dub re-uses the Japanese
# OP/ED, and the dub ASR renders the sung audio as pseudo-romaji with the odd English
# adaptation line. Those cards carry no English to check, so they are left out of the
# punctuation, layout and mishear checks rather than counted as failures. Nothing is
# deleted and no word is changed -- the signs/lyrics path owns the span.

# The English words that make a card dialogue: function words and the most common verbs
# and adverbs, plus the contraction fragments a `[A-Za-z]+` tokenizer produces. A romaji
# lyric line contains none of them.
_ENGLISH = frozenset(
    """
a about above after again against all almost alone along already also although always am
an and another any anyone anything are aren around as ask asked askin at away back be
became because become been before began begin behind being believe below best better
between big both bring brought but buy by came can cannot cant care carry come comes
coming could couldn did didn do does doesn doing don done dont down during each either
else enough even ever every everyone everything exactly far feel few find fine first five
for found four from gets getting give given go goes going gone good got gotten great
grow had hadn has hasn have haven having he hear heard her here hers herself hey hi him
himself his hold home how however i if in instead into is isn it its itself just keep kind
know knew last later least leave left less let like listen little live long look looking
lot made make makes making many may maybe me mean might mine more most much must my myself
need never new next nice night no nobody none nor not nothing now of off often oh okay ok
old on once one only open or other our ours ourselves out over own part people perhaps
place please put quite rather really right said same saw say says see seem seemed seen
self she should shouldn since so some someone something sometimes soon still stop such
sure take talk tell than thank thanks that the their theirs them themselves then there
these they thing things think this those though three through time to today
together told too took toward two under until up upon us use used very wait want was
way we went were weren what whatever when where whether which while who whole whom
why will with within without won word work would wouldn yeah yes yet you your yours
yourself
""".split()
)

_TOKEN = re.compile(r"[A-Za-z]+")
_CONSONANT = frozenset("bcdfghjklmnpqrstvwxz")  # y is a vowel in romaji (yo, kya)
# Romaji's whole syllable system is consonant+vowel: a consonant run longer than one
# letter is only legal as a digraph it spells (sh, ch, ts), a doubled consonant or the
# moraic n.
_ROMAJI_DIGRAPHS = frozenset({"sh", "ch", "ts"})

SONG_GAP = 8.0
MIN_LYRIC_CUES = 2
MAX_SONG_SPAN = 180.0
# A song is a small fraction of an episode. A region that holds a quarter of the file is
# a broken transcript (blocks of foreign-looking gibberish), not an OP/ED, and excluding
# it from the dialogue checks would hand the file a free pass.
MAX_SONG_SHARE = 0.25
MIN_LYRIC_TOKENS = 2


def _lyric_tokens(text):
    """The card's word tokens, casefolded: punctuation, newlines and music marks dropped."""
    return [t.lower() for t in _TOKEN.findall(text.replace("\\N", " "))]


def _romaji_shaped(token):
    """True when the token's consonant runs are all writable in romaji."""
    run = []
    for ch in token.lower():
        if ch in _CONSONANT:
            run.append(ch)
            continue
        if len(run) > 1 and not _is_legal_run(run):
            return False
        run = []
    return len(run) <= 1 or _is_legal_run(run)


def _is_legal_run(run):
    return "".join(run) in _ROMAJI_DIGRAPHS or len(set(run)) == 1


def is_lyric_shaped(text):
    """True when this card reads as a sung romaji lyric rather than English dialogue.

    Two tests, both required: no recognised English word in the card at all, and every
    token's consonant runs writable in romaji. A card with fewer than two word tokens
    is never lyric-shaped: one word is not enough evidence.
    """
    toks = _lyric_tokens(text)
    if len(toks) < MIN_LYRIC_TOKENS or any(t in _ENGLISH for t in toks):
        return False
    return all(_romaji_shaped(t) for t in toks)


def song_spans(cues):
    """The song spans in a cue list, as ``[(start, end), ...]`` in file order.

    Lyric-shaped cards group when one starts within SONG_GAP seconds of the previous
    lyric card's end; a group of MIN_LYRIC_CUES or more becomes one span. A group longer
    than MAX_SONG_SPAN, or covering more than MAX_SONG_SHARE of the file's cards, is
    not a song and is ignored.
    """
    groups = []
    for start, end, text in cues:
        if not is_lyric_shaped(text):
            continue
        if groups and start - groups[-1][-1][1] <= SONG_GAP:
            groups[-1].append((start, end))
        else:
            groups.append([(start, end)])
    out = []
    budget = MAX_SONG_SHARE * len(cues)
    for group in groups:
        if len(group) < MIN_LYRIC_CUES:
            continue
        start, end = group[0][0], group[-1][1]
        if end - start > MAX_SONG_SPAN:
            continue
        covered = sum(1 for s, e, _ in cues if start < e and end > s)
        if covered > budget:
            continue
        out.append((start, end))
    return out


def song_indexes(cues):
    """The indexes of the cards inside any song span."""
    found = song_spans(cues)
    return {i for i, (start, end, _) in enumerate(cues) if any(start < s_end and end > s_start for s_start, s_end in found)}


def describe_songs(cues):
    """A compact, JSON-safe summary of the spans found, for the audit record."""
    return [
        {"start": round(start, 2), "end": round(end, 2), "cards": sum(1 for s, e, _ in cues if start <= s < end)}
        for start, end in song_spans(cues)
    ]


def evaluate(cues, duration=None, mishears=(), max_chars=None, max_line=None):
    """Return the list of reasons this sidecar must not be published (empty = pass)."""
    values = thresholds()
    max_chars = values["PUBLISH_GATE_MAX_CHARS"] if max_chars is None else max_chars
    max_line = values["PUBLISH_GATE_MAX_LINE"] if max_line is None else max_line
    max_dur = values["PUBLISH_GATE_MAX_DUR"]
    min_cover = values["PUBLISH_GATE_MIN_COVER"]
    min_cards_per_min = values["PUBLISH_GATE_MIN_CARDS_PER_MIN"]
    min_punct_ended = values["PUBLISH_GATE_MIN_PUNCT_ENDED"]
    max_orphan = values["PUBLISH_GATE_MAX_ORPHAN"]
    fails = []
    if not cues:
        return ["no cues"]
    if duration:
        cover = cues[-1][1] / duration
        if cover < min_cover:
            fails.append(f"coverage {cover * 100:.0f}% (last cue {cues[-1][1]:.1f}s of {duration:.1f}s)")
        per_min = len(cues) / (duration / 60.0)
        if per_min < min_cards_per_min:
            fails.append(f"{per_min:.1f} cards per minute")
    song = song_indexes(cues)
    dialogue = [c for i, c in enumerate(cues) if i not in song]
    if not dialogue:
        return fails + ["no dialogue cards (the whole file reads as a song)"]
    lines = [t.split("\n") for _, _, t in dialogue]
    longest_line = max((len(x) for ls in lines for x in ls), default=0)
    if longest_line > max_line:
        fails.append(f"line of {longest_line} chars (max {max_line})")
    over = sum(1 for _, _, t in dialogue if len(t.replace("\n", " ")) > max_chars)
    if over:
        fails.append(f"{over} card(s) over {max_chars} chars")
    longdur = [b - a for a, b, _ in dialogue if b - a > max_dur + DUR_EPS]
    if longdur:
        fails.append(f"{len(longdur)} card(s) over {max_dur:.1f}s (max {max(longdur):.1f}s)")
    # Only SENTENCE-FINAL cards owe a terminal mark. A card whose next card starts
    # lowercase is a sentence split across two cues -- normal subtitling, and the same
    # signal the lowercase-orphan check below reads -- so an unpunctuated split must not
    # count against the share.
    finals = [i for i in range(len(dialogue)) if i + 1 == len(dialogue) or not dialogue[i + 1][2][:1].islower()]
    ended = sum(1 for i in finals if dialogue[i][2].rstrip().endswith(PUNCT))
    if finals and ended / len(finals) < min_punct_ended:
        fails.append(f"{100 * ended / len(finals):.0f}% of cards end with punctuation (sentence-final cards only)")
    # Lowercase start AFTER a sentence ended = cold-start ASR cut. A lowercase start after an
    # unpunctuated card is a sentence split across two cues, which is normal subtitling.
    if dialogue[0][0] > 290:
        fails.append(f"first cue at {dialogue[0][0]:.0f}s (cold open missing?)")
    orphan = sum(
        1
        for i in range(1, len(dialogue))
        if dialogue[i][2][:1].islower() and dialogue[i - 1][2].rstrip().endswith((".", "!", "?", "\u2026"))
    )
    if orphan / len(dialogue) > max_orphan:
        fails.append(f"{100 * orphan / len(dialogue):.0f}% lowercase orphan cards")
    text = " ".join(t.replace("\n", " ") for _, _, t in dialogue)
    hits = [w for w in mishears if re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I)]
    if hits:
        fails.append(f"known mishear(s): {', '.join(sorted(set(hits))[:6])}")
    return fails


# --- "worse than it was", not "not perfect" ---------------------------------------
# A re-pass stage keeps its work when the file it was handed already failed: the refusal
# is the input's, and the stage downstream repairs it. `evaluate()`'s messages are the
# vocabulary; this table is how they are compared.
# No production caller yet: this cluster, up to regressions(), is kept for that re-pass stage
# to use; only the tests call it (#409).
#   direction +1: a larger number is better (more coverage, more punctuation)
#   direction -1: a smaller number is better (shorter lines, fewer over-long cards)
#   direction  0: presence alone is the failure; already present is not a regression.
_FAIL_RULES = (
    (re.compile(r"coverage ([0-9.]+)%"), "coverage", +1),
    (re.compile(r"([0-9.]+) cards per minute"), "cards per minute", +1),
    (re.compile(r"line of (\d+) chars"), "line length", -1),
    (re.compile(r"(\d+) card\(s\) over \d+ chars"), "card chars", -1),
    (re.compile(r"(\d+) card\(s\) over [0-9.]+s"), "card duration", -1),
    (re.compile(r"(\d+)% of cards end with punctuation"), "punctuation", +1),
    (re.compile(r"first cue at ([0-9.]+)s"), "first cue", -1),
    (re.compile(r"(\d+)% lowercase orphan cards"), "lowercase orphans", -1),
    (re.compile(r"known mishear"), "known mishear", -1),
    (re.compile(r"^no cues$|^no dialogue cards"), "no dialogue", 0),
)


def _finding(msg):
    """``(category, value, direction)`` for one :func:`evaluate` message."""
    for rx, category, direction in _FAIL_RULES:
        m = rx.search(msg)
        if not m:
            continue
        if category == "known mishear":
            return category, float(msg.count(",") + 1), direction  # 'a, b' = two hits
        return category, float(m.group(1)) if m.groups() else 0.0, direction
    return f"unclassified: {msg}", 0.0, 0


def fail_findings(fails):
    """``{category: (value, direction)}`` for a list of :func:`evaluate` refusals.

    A message with no rule is kept verbatim and treated as direction 0, so an
    unrecognised refusal can never be silently tolerated: it counts as already present
    only when the exact same message was there before.
    """
    out = {}
    for msg in fails:
        category, value, direction = _finding(msg)
        out[category] = (value, direction)
    return out


def regressions(before_fails, after_fails):
    """The refusals in ``after_fails`` that are NEW or WORSE than ``before_fails``.

    Empty means the rebuild did not make the gate worse -- possibly still failing, but no
    failure it did not already inherit. That is the only condition under which a future
    re-pass stage may overwrite the bytes it was given.
    """
    was = fail_findings(before_fails)
    worse = []
    for msg in after_fails:
        category, value, direction = _finding(msg)
        if category not in was:
            worse.append(msg)
            continue
        was_value, _ = was[category]
        if (direction > 0 and value < was_value) or (direction < 0 and value > was_value):
            worse.append(msg)
    return worse


def glossary_for(stem, gloss_dir=None):
    """The show glossary for an episode: first ancestor dir whose name has a <Show>.json."""
    gloss_dir = gloss_dir or os.environ.get("GLOSSARY_DIR", "/config/glossaries")
    d = os.path.dirname(os.path.abspath(stem))
    while d and d != os.path.dirname(d):
        gp = os.path.join(gloss_dir, os.path.basename(d) + ".json")
        if os.path.exists(gp):
            return gp
        d = os.path.dirname(d)
    return None


def evaluate_path(src, stem, duration=None):
    """Parse ``src`` and evaluate it, gathering this show's mishears.

    Returns ``(fails, info)`` where info carries the cue count, the duration and the
    song-span summary for the audit record.
    """
    text = open(src, encoding="utf-8-sig", errors="replace").read()  # noqa: SIM115
    if src.endswith(".ass"):
        styles = set(re.findall(r"^Style:\s*([^,]+)", text, re.M))
        cues = parse_ass(text, style="Dubtitles" if "Dubtitles" in styles else None)
    else:
        cues = parse_srt(text)
    gloss_path = glossary_for(stem)
    mishears = glossary_mishears(gloss_path) if gloss_path else []
    fails = evaluate(cues, duration, mishears)
    return fails, {"cues": len(cues), "duration": duration, "song_spans": describe_songs(cues)}


def audit(stem, gate_mode, fails, info, write_record, artifact=None):
    """Log the findings, and record them beside the episode for the QC/census to read.

    The record is a small JSON sidecar written with qc.write (atomic, never raises);
    a MISSING record is not a clean episode, it is an episode the gate never saw.
    """
    if fails:
        common.log(f"  publish gate: FAIL {os.path.basename(stem)} — {'; '.join(fails)}")
    else:
        songs = sum(s["cards"] for s in info.get("song_spans", []))
        sung = f", {songs} song card(s) excluded" if songs else ""
        common.log(f"  publish gate: ok {os.path.basename(stem)} ({info.get('cues', 0)} cues{sung})")
    if not write_record:
        return None
    path = stem + RECORD_SUFFIX
    doc = {"mode": gate_mode, "fails": list(fails), **info, "at": time.time(), "thresholds": threshold_config()}
    if artifact is None:
        artifact = current_artifact(stem)
    if artifact is not None:
        try:
            doc["artifact_sha256"] = artifact_sha256(artifact)
        except OSError:
            pass
    if not qc.write(path, doc):
        common.log(f"  WARNING: publish gate could not write {os.path.basename(path)}")
        return None
    return path


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("stem", nargs="?", help="path stem without .eng.dubtitles.<ext>")
    ap.add_argument("--validate-config", action="store_true", help="validate PUBLISH_GATE and the thresholds, then exit")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--glossary", default=None)
    ap.add_argument("--glossary-dir", default=None)
    ap.add_argument("--max-line", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.validate_config:
        return validate_config_cli()
    if not a.stem:
        ap.error("a stem is required (or use --validate-config)")

    path, cues = load_cues(a.stem)
    if not path:
        print(f"gate: no .eng.dubtitles.srt/.ass for {a.stem}")
        return 2
    duration = a.duration or video_duration(a.stem)
    gloss_path = a.glossary or glossary_for(a.stem, a.glossary_dir)
    mishears = glossary_mishears(gloss_path) if gloss_path else []
    fails = evaluate(cues, duration, mishears, max_line=a.max_line)
    songs = describe_songs(cues)
    if a.json:
        print(
            json.dumps({"artifact": path, "cues": len(cues), "duration": duration, "song_spans": songs, "fails": fails}, indent=1)
        )
    elif fails:
        print(f"gate: FAIL {os.path.basename(path)} — {'; '.join(fails)}")
    else:
        covered = f", {100 * cues[-1][1] / duration:.0f}% covered" if duration else ""
        sung = f", {sum(s['cards'] for s in songs)} song card(s) excluded" if songs else ""
        print(f"gate: ok {os.path.basename(path)} ({len(cues)} cues{covered}{sung})")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
