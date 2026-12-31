#!/usr/bin/env python3
"""ADDITIVE glossary mining. For one show: load its existing dictionary (if any), mine the
NEW (not-yet-dubtitled) episodes' embedded English subtitles for recurring proper nouns
(character/place names — the official spellings), and ADD any new ones to the dictionary.
A run request passes --reuse: an unchanged episode is then taken from what the last
mine counted (GLOSSARY_DIR/.mined/<show>.jsonl) instead of being read again.
Never rebuilds from scratch: curated names, hard_fixes and a curated initial_prompt are
preserved; mining only appends. Runs BEFORE generate (in gen_loop) so the grown dictionary
applies to the very episodes being transcribed, and grows again whenever new episodes appear.

CPU only (ffmpeg + pysubs2). Env: GLOSSARY_DIR (default /config/glossaries),
MINE_MIN_COUNT (a name must recur >= this across the new episodes, default 3).
Built with help of Claude (Anthropic).
"""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Collection

import pysubs2

from common import (
    NON_DIALOGUE_STYLE,
    SIGNS_TITLE,
    STAMP_SUFFIX,
    has_subtitle_sidecar,
    is_our_track,
    load_extras,
    read_stamp,
    stop_requested,
    stream_title,
    write_json_atomic,
)
from glossary import clean_exact_only

EXTRA_DIRS = load_extras()  # data/extras.txt is the source (see common.load_extras)

GLOSS_DIR = os.environ.get("GLOSSARY_DIR", "/config/glossaries")
DELETED_NAMES = "deleted_names"  # tombstones a glossary-page delete writes; the miner never re-adds these
MIN_COUNT = int(os.environ.get("MINE_MIN_COUNT", "3"))
# Lowercase-share gate (see admit): ordinary words show up lowercase in the same text.
# Measured over five shows: real names sit at 0.0, the highest real word-name is Merry at 0.10;
# plain junk runs 0.62 (School) to 0.95 (Life). 0.6 does NOT clear every ordinary word: Triple .55,
# Door .56, Mayor .54, Editor .52, Pirates .51, Knight/Giant/Dose/Quick .50 stay admitted on purpose
# (Door is half of "Heaven's Door", Mayor may be a name). Series terms Stand/Fruit/Straw/Sword are
# dropped by design. Guard: at least 3 lowercase sightings.
MAX_LOWER_SHARE = 0.6
MIN_LOWER_EVIDENCE = 3
MIN_SHARE_FLOOR = 0.3  # a lower MINE_MAX_LOWER_SHARE would drop real names (Heaven .25): ignored
SKIP_FILE_RE = re.compile(r"\bNC(ED|OP|BD)\b|-\s*scene\b|creditless", re.I)
# words that are capitalized for position/grammar, not proper nouns — never mine these.
# V2 C8: sourced from data/common_proper_noun_deny.txt (one word per line, # comments
# allowed) so the deny-list can be tuned without a code change; falls back to this exact
# inline set if the file is missing/unreadable (backward-compatible).
_COMMON_FALLBACK = """the a an and or but of to in on at is was are were be been being have has had do does did
will would can could should shall may might must i you he she it we they me him her us them my your his
her its our their this that these those with from for not no nor yes all out up down here there then now
what who whom whose when where why how which while because if so as than too very just only even still
oh ah hey hmm well yeah yes okay ok hello goodbye please thank thanks sorry sir madam mister missus doctor
get got go going gone come came see saw seen know knew known think thought say said tell told want need
make made take took give gave find found let look looked good bad great little big small new old one two
three four five six seven eight nine ten first last next every some any many much more most right left
wait stop help yes mom dad mother father brother sister friend everyone someone something nothing
today tomorrow yesterday day night morning time year hand way thing people man woman boy girl
master lady lord king queen captain general doctor mister""".split()


def _load_common(path: str = "data/common_proper_noun_deny.txt") -> set:
    try:
        with open(path, encoding="utf-8") as f:
            words = {ln.strip().lower() for ln in f if ln.strip() and not ln.startswith("#")}
    except OSError:
        words = set()
    return words or set(_COMMON_FALLBACK)


COMMON = _load_common()


# A backstop against a wedged ffmpeg, not a budget. 120s was not enough: the miner walks
# every episode of a show back to back over a network mount, and a cold or contended pass is
# far slower than any single warm measurement suggests. Tunable like MINE_MIN_COUNT.
EXTRACT_TIMEOUT = 600.0


def _extract_timeout() -> float:
    """Read at CALL time so the env var can be set for one run without a restart."""
    try:
        return float(os.environ.get("MINE_EXTRACT_TIMEOUT", EXTRACT_TIMEOUT))
    except ValueError:
        return EXTRACT_TIMEOUT


# Videos the last eng_sub_text call could not read. "" alone also means "no fansub track", which is worth remembering.
_unread: set = set()


def eng_sub_text(video):
    """Return plaintext of the video's English (or und) ASS/SSA/SRT subtitle, or ''.

    Our own previously-muxed dubtitle (common.is_our_track) is excluded: this selector
    bypasses common.eng_sub_streams(), so it needs the same guard, otherwise a
    regeneration would re-mine last version's spellings out of its own output and
    reinforce its errors into the glossary. No fallback — a file whose only English sub
    is our dubtitle mines nothing."""
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "s",
                "-show_entries",
                "stream=index,codec_name:stream_tags=language,title",
                "-of",
                "json",
                # NO -nostdin. That is an ffmpeg option; ffprobe has no such flag and takes
                # the NEXT argument -- the video path -- as its value, then exits 1 with an
                # empty stdout. json.loads("") raised straight into the handler below, so
                # this returned "" for every file on every show, and the miner's summary
                # ("0 new ep(s), no new terms") read exactly like a normal no-op. Found
                # 2026-08-28 on Sword Art Online: two English fansub tracks per episode,
                # nothing mined, no glossary -- and with no glossary decisions.show_for
                # returns "", so the show gets no decision store and the review page refuses
                # every verdict. stdin=DEVNULL below is what actually keeps ffprobe off the
                # terminal; the flag was never doing that job.
                video,
            ],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        streams = json.loads(r.stdout).get("streams", [])
        if r.returncode != 0:
            _unread.add(video)
    except Exception as exc:
        # SAID, not swallowed. "" is the right answer for a release with no fansub track,
        # and that is common -- but a broken probe must not be indistinguishable from it.
        # Silence is how a wrong argument list ran against the whole library unnoticed.
        print(f"mine: could not read subtitle streams from {video}: {exc}")
        _unread.add(video)
        return ""
    cand = [
        s
        for s in streams
        if ((s.get("tags") or {}).get("language") or "").lower() in ("eng", "en", "und", "")
        and s.get("codec_name") in ("ass", "ssa", "subrip")
        and not is_our_track(stream_title(s))
        # A SIGNS/SONGS track is not a script, and the first English track is not
        # necessarily the dialogue one. Measured on Sword Art Online E01: track 2 is
        # "S&S English" -- 3,233 events, 2,142 of them Opening-Romaji karaoke, plus signs,
        # UI text and "Next Episode" cards, and almost no dialogue -- while the real script
        # is track 3. Mining the first one admitted 418 "names" including Above, Again,
        # Address and Episode, which then became words the Whisper prompt was told to spell
        # correctly. SIGNS_TITLE is mux's own test for this, reused so the two cannot
        # disagree; it matches "S&S" and "Forced" alike.
        and not SIGNS_TITLE.search(stream_title(s) or "")
    ]
    # No fallback to a signs track, for the same reason there is none to our own dubtitle:
    # junk in the glossary becomes junk in the prompt and junk in glossary.correct's name
    # list, applied to every future episode. Mining nothing is the better failure.
    if not cand:
        return ""
    idx = cand[0]["index"]
    with tempfile.TemporaryDirectory() as td:
        out = os.path.join(td, "s.ass")
        try:
            # NO `-c:s copy`, deliberately, and NOT common.extract_sub which tries that
            # first. Measured 2026-08-28 on one 352MB AV1 episode over the media mount:
            # `-c:s copy` took 51.7s and the plain path 0.8s, for a byte-identical 586,559
            # byte result. 60x, the wrong way round, on the shape of file this walks 25 of.
            r = subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-nostdin", "-i", video, "-map", f"0:{idx}", out],
                capture_output=True,
                timeout=_extract_timeout(),
                stdin=subprocess.DEVNULL,
            )
        except Exception as exc:
            # A per-episode failure is a per-episode loss. This call was outside any try, so
            # a TimeoutExpired propagated out of main() and killed the whole run -- throwing
            # away every term mined from the episodes before it (E11 of Sword Art Online,
            # 2026-08-28, taking the ten already mined with it). Reported for the same reason
            # the probe failure is: a show that mines nothing and a show that could not be
            # read must not look the same.
            print(f"mine: could not extract subtitles from {video}: {exc}")
            _unread.add(video)
            return ""
        if r.returncode != 0 or not os.path.exists(out):
            _unread.add(video)
        if not os.path.exists(out):
            return ""
        try:
            subs = pysubs2.load(out)
        except Exception:
            _unread.add(video)
            return ""
        # Skipping the furniture INSIDE the track, not just the wrong track. See
        # common.NON_DIALOGUE_STYLE for the measurement and for why this is a heuristic.
        return "\n".join(ev.plaintext for ev in subs if not ev.is_comment and not NON_DIALOGUE_STYLE.search(ev.style or ""))


REVIEW_REASON = "possessive_floor_crossing"
# A trailing possessive: ASCII apostrophe or U+2019, then "s". chr(0x2019) is BUILT, never
# typed as a literal -- a curly apostrophe pasted into this repo's source has been silently
# normalised to ASCII before, which disables the guard while leaving a passing-looking test.
_POSS_RE = re.compile("['" + chr(0x2019) + "]s$")


def _fold(w):
    """Strip a trailing possessive 's / U+2019s. Every other word comes back unchanged,
    including internal-apostrophe names (Kin'emon, D'Arby) and a bare trailing quote."""
    return _POSS_RE.sub("", w)


_announced = set()  # overrides already printed this process: one line each, never per word


def _env_num(name, default, cast, low, high):
    """Read at CALL time so the env var can be set for one run without a restart. A value that
    does not parse, is not finite, or falls outside [low, high] gives the default. The first
    time a non-default value is in effect, one line says so (a typo'd override that silently
    changes what is admitted is otherwise invisible in the logs)."""
    try:
        v = cast(os.environ.get(name, default))
        ok = math.isfinite(v) and low <= v <= high
    except (ValueError, TypeError, ArithmeticError):  # ArithmeticError: OverflowError on a huge int
        return default
    if not ok:
        return default
    if v != default and (name, v) not in _announced:
        _announced.add((name, v))
        print(f"mine: {name}={v} (default {default})")
    return v


def mine_text(text, bare, poss, midsentence, forms=None, lower=None):
    """Count capitalized proper-noun candidates into TWO lanes and track which appear
    MID-sentence (not just sentence-initial, where any word is capitalized).

    `bare` counts the plain form, `poss` the possessive one. Before D5 the ^[A-Z][a-z]{3,}$
    test ran against a core that still carried its `'s`, so `Brownbeard's`/`Vegapunk's` matched
    nothing and were counted as NEITHER form -- the evidence was split and then discarded.

    Possessives are never merged into `bare` and never added to `midsentence`. Both gates on
    the auto-append lane (the count floor and the mid-sentence requirement) therefore see
    exactly what they saw before this change, which is what makes the fold safe without an
    English-dictionary gate: possessive evidence can REINFORCE a candidate but can never
    ORIGINATE one. admit() reads the second lane.

    `forms` (optional) collects the SURFACE spellings behind each folded key --
    {folded: {surface: count}} -- so a consumer can show a reviewer the evidence a term
    was escalated on rather than a bare number. Purely observational: no admission rule
    reads it, and it exists here rather than in the caller so there is exactly one
    tokeniser and one fold in the repo (D3a needs the forms; task 13).

    `lower` (optional) counts the all-lowercase tokens the candidate regex would accept in
    capitalised form ({"like": n}) -- the evidence admit() uses to tell an ordinary word
    ("Like") from a name ("Zoro", which the text never writes lowercase). Observational
    only, and off by default."""
    for sent in re.split(r"[.!?…]+|\n", text):
        words = re.findall(r"[A-Za-z][A-Za-z'’\-]{2,}", sent)
        for i, w in enumerate(words):
            core = w.strip("'’-")
            folded = _fold(core)
            if not re.match(r"^[A-Z][a-z]{3,}$", folded):
                if lower is not None and re.match(r"^[a-z]{4,}$", folded):  # "school's" counts for "school"
                    lower[folded] = lower.get(folded, 0) + 1
                continue
            if forms is not None:
                seen = forms.setdefault(folded, {})
                seen[core] = seen.get(core, 0) + 1
            if folded != core:  # possessive: reinforces, never originates
                poss[folded] = poss.get(folded, 0) + 1
                continue
            bare[core] = bare.get(core, 0) + 1
            if i > 0:  # not the first word of the sentence
                midsentence.add(core)


def admit(
    bare,
    poss,
    midsentence,
    min_count=None,
    common=None,
    existing: Collection = frozenset(),
    lower=None,
    dropped=None,
    deleted: Collection = frozenset(),
):
    """Two-lane admission -> (new_names, review_queue).

        bare >= min_count                              -> auto-append (unchanged behaviour)
        bare <  min_count and bare + poss >= min_count  -> review queue, REVIEW_REASON

    Possessive evidence may raise a candidate into VISIBILITY; it may never raise one into
    the glossary unattended. Deliberately NO English-dictionary gate on this path: 13 of this
    show's 81 glossary names are dictionary words (Brook, Robin and Chopper are Straw Hats),
    so a gate would make 16% of the cast permanently unmineable -- trading a false positive
    for a systematic false negative on the names that matter most.

    The mid-sentence requirement gates BOTH lanes, as it always has: without it every
    sentence-initial word would queue for review.

    `lower` (from mine_text) adds the lowercase-share gate on BOTH lanes: a candidate whose
    lowercase form is lower / (lower + bare + possessive) >= MINE_MAX_LOWER_SHARE, with at least
    MINE_MIN_LOWER_EVIDENCE lowercase sightings, is an ordinary word and is skipped (and
    appended to `dropped` when given). This is evidence from the text, not a dictionary:
    Brook is kept as long as the text only ever writes it capitalised."""
    min_count = MIN_COUNT if min_count is None else min_count
    common = COMMON if common is None else common
    new, queue = [], {}
    # #385: a name deleted on the glossary page stays out; a malformed non-list value is ignored, not split into chars
    deleted = {str(t).lower() for t in deleted} if isinstance(deleted, (list, tuple, set, frozenset)) else set()
    max_share = _env_num("MINE_MAX_LOWER_SHARE", MAX_LOWER_SHARE, float, MIN_SHARE_FLOOR, 1)
    min_evidence = _env_num("MINE_MIN_LOWER_EVIDENCE", MIN_LOWER_EVIDENCE, int, 1, math.inf)
    for t in sorted(midsentence):
        if t.lower() in common or t.lower() in existing or t.lower() in deleted:
            continue
        b, p = bare.get(t, 0), poss.get(t, 0)
        if b + p < min_count:
            continue
        lo = lower.get(t.lower(), 0) if lower else 0
        if lo >= min_evidence and lo / (lo + b + p) >= max_share:
            if dropped is not None:
                dropped.append(t)
            continue
        if b >= min_count:
            new.append(t)
        else:
            queue[t] = {"reason": REVIEW_REASON, "bare": b, "possessive": p}
    return new, queue


def mine(text, min_count=None, common=None, existing: Collection = frozenset()):
    """mine_text + admit over one block of text -> (new_names, review_queue)."""
    bare, poss, mid = {}, {}, set()
    lower = {}
    mine_text(text, bare, poss, mid, lower=lower)
    return admit(bare, poss, mid, min_count, common, existing, lower)


# Bump when eng_sub_text or mine_text changes what an episode yields, so a request never reuses counts made the old way.
CACHE_VERSION = 1
CACHE_DIR = ".mined"  # a dot-directory: nothing that lists GLOSSARY_DIR's *.json sees it


def _load_cache(path):
    """{video path inside the show: record} from the last mines; anything unusable is left out and read again."""
    records, damaged = {}, 0
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                    if rec["v"] == CACHE_VERSION:
                        records[rec["video"]] = rec
                except (ValueError, KeyError, TypeError):
                    damaged += 1
    except FileNotFoundError:
        pass
    except (OSError, UnicodeError) as e:
        print(f"mine: cannot read the mine cache {path}; reading the videos: {e}")
    if damaged:
        print(f"mine: {damaged} damaged line(s) in the mine cache {path}; reading those videos")
    return records


class _Cache:
    """What each episode yielded, saved as each is read. A cache that cannot be written is said once and never stops mining."""

    def __init__(self, path):
        self.path, self.old, self.seen, self.broken = path, _load_cache(path), {}, False

    def _failed(self, e):
        if not self.broken:
            print(f"mine: cannot save the mine cache {self.path}: {e}")
        self.broken = True

    def get(self, video, stat):
        """The record of an unchanged video, or None. A record found is kept, so a failed re-read does not lose it."""
        rec = self.old.get(video)
        if rec and rec.get("size") == stat.st_size and rec.get("mtime_ns") == stat.st_mtime_ns:
            self.seen[video] = rec
            return rec
        return None

    def put(self, rec):
        self.seen[rec["video"]] = rec
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("\n" + json.dumps(rec))  # leading newline: a line torn by a crash never swallows the next
        except OSError as e:
            self._failed(e)

    def compact(self):
        """After a whole walk: keep one line for each episode still counted, drop the rest. A walk that found none (the
        storage did not list them) leaves the file as it is."""
        if not self.seen:
            return
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.writelines(json.dumps(rec) + "\n" for rec in self.seen.values())
            os.replace(tmp, self.path)
        except OSError as e:
            self._failed(e)


def _episode(video, rel, stat):
    """Read one video -> its record: the counts mine_text makes, or none at all for a video with no fansub text."""
    _unread.discard(video)
    text = eng_sub_text(video)
    bare, poss, mid, lower = {}, {}, set(), {}
    if text:
        mine_text(text, bare, poss, mid, lower=lower)
    return {
        "v": CACHE_VERSION,
        "video": rel,
        "size": stat.st_size if stat else None,
        "mtime_ns": stat.st_mtime_ns if stat else None,
        "text": bool(text),
        "bare": bare,
        "poss": poss,
        "mid": sorted(mid),
        "lower": lower,
    }


def queue_for_review(cfg, queue):
    """Record the crossing lane in the glossary's `flagged` review queue -> newly-added terms.

    Never overwrites an entry another producer (glossary_verify, glossary_acquire, or a human
    decision) wrote for the same term: the crossing lane is the weakest evidence in the file
    and must not displace a stronger reason already in front of a reviewer. Its own entries
    are refreshed, since each sweep re-counts only the not-yet-dubtitled episodes."""
    flagged = cfg.get("flagged") or {}
    added = []
    for term, meta in queue.items():
        cur = flagged.get(term)
        if isinstance(cur, str):
            cur = {"reason": cur}
        if cur and cur.get("reason") != REVIEW_REASON:
            continue
        if cur is None:
            added.append(term)
        flagged[term] = meta
    if flagged:
        cfg["flagged"] = flagged
    return sorted(added)


def main():
    args = [a for a in sys.argv[1:] if a != "--reuse"]
    reuse = len(args) < len(sys.argv) - 1
    if not args:
        print("usage: mine_glossary.py [--reuse] <show_dir>")
        return
    show_dir = args[0].rstrip("/")
    show = os.path.basename(show_dir)
    gpath = os.path.join(GLOSS_DIR, show + ".json")
    import glossary_lock

    with glossary_lock.locked(gpath, "mine") as ok:  # the whole read-count-write: a busy glossary skips this sweep's mining
        if ok:
            _mine(show_dir, show, gpath, reuse)


def _mine(show_dir, show, gpath, reuse=False):
    cfg = {"show": show, "initial_prompt": "", "names": [], "hard_fixes": {}}
    try:
        with open(gpath, encoding="utf-8") as f:
            loaded = json.load(f)
        if not isinstance(loaded, dict):
            raise ValueError(f"expected a JSON object, got {type(loaded).__name__}")
        cfg.update(loaded)
    except FileNotFoundError:
        pass  # no glossary yet: start a new one
    except Exception as e:
        print(f"mine: cannot load glossary {gpath}; leaving it untouched and skipping this show: {e}")
        return
    existing = {n.lower() for n in cfg.get("names", [])}

    counter, poss, mid, lower = {}, {}, set(), {}
    mined_eps = 0
    read_eps = 0
    reused_eps = 0
    cache = _Cache(os.path.join(GLOSS_DIR, CACHE_DIR, show + ".jsonl"))
    for dp, dns, fs in os.walk(show_dir):
        dns[:] = [d for d in dns if d.lower() not in EXTRA_DIRS]
        for fn in fs:
            if not fn.lower().endswith((".mkv", ".mp4")) or SKIP_FILE_RE.search(fn):
                continue
            stem = os.path.splitext(os.path.join(dp, fn))[0]
            # only NEW episodes (no dubtitle yet) -> each episode mined exactly once, additively.
            # "Already subtitled" is the built sidecar under OUTPUT_ROOT OR the delivered sidecar beside the video.
            if has_subtitle_sidecar(stem, read_stamp(stem + STAMP_SUFFIX)):
                continue
            # Soft stop (SIGTERM at window close). Between episodes is the safe point: nothing
            # is persisted until the whole walk is counted, so leave WITHOUT writing -- a
            # glossary admitted from half the episodes would apply MIN_COUNT to a partial
            # tally. The unmined episodes still have no dubtitle, so the next sweep re-reads them.
            if stop_requested():
                print(f"stop requested: leaving mine after {read_eps} episodes")
                return
            video = os.path.join(dp, fn)
            # a hashed key: a file name that is not valid UTF-8 cannot be written to the cache as text
            rel = hashlib.sha256(os.fsencode(os.path.relpath(video, show_dir))).hexdigest()
            try:
                stat = os.stat(video)
            except OSError:
                stat = None  # still read it; nothing to remember it by
            known = cache.get(rel, stat) if stat else None
            rec = known if reuse else None
            if rec:
                reused_eps += 1
            else:
                read_eps += 1
                rec = _episode(video, rel, stat)
                if stat and video not in _unread:  # a failed read is tried again next time
                    cache.put(rec)
            for total, part in ((counter, rec["bare"]), (poss, rec["poss"]), (lower, rec["lower"])):
                for word, n in part.items():
                    total[word] = total.get(word, 0) + n
            mid.update(rec["mid"])
            mined_eps += rec["text"]

    cache.compact()
    if reused_eps:
        print(f"mine[{show}]: {reused_eps} unchanged ep(s) taken from the last mine, {read_eps} read")

    dropped = []
    deleted = cfg.get(DELETED_NAMES) or []
    new, queue = admit(counter, poss, mid, MIN_COUNT, COMMON, existing, lower, dropped, deleted=deleted)
    if dropped:
        print(f"mine[{show}]: lowercase gate dropped {len(dropped)} ordinary word(s) -> {dropped[:15]}")
    queued = queue_for_review(cfg, queue)  # D5: the crossing lane goes to a human, never auto-appended
    if not new and not queued:
        print(f"mine[{show}]: {mined_eps} new ep(s), no new terms (dict has {len(existing)})")
        return
    cfg["names"] = cfg.get("names", []) + new
    # build a prompt from the top names only if there is no curated one
    if not cfg.get("initial_prompt"):
        top = sorted(cfg["names"], key=lambda n: -counter.get(n, 0))[:30]
        title = re.sub(r"\s*\{tvdb-\d+\}|\s*\(\d{4}\)", "", show)
        cfg["initial_prompt"] = f"This is {title}, a Japanese anime (English dub). Spell names correctly: " + ", ".join(top) + "."
    os.makedirs(GLOSS_DIR, exist_ok=True)
    clean_exact_only(cfg)
    # POSIX line at the end (trailing_newline): prettier flags a glossary without it. The lock this runs under is unchanged.
    write_json_atomic(gpath, cfg, trailing_newline=True, indent=2, ensure_ascii=False)
    review = f" | {len(queued)} queued for review: {queued[:5]}" if queued else ""
    print(f"mine[{show}]: +{len(new)} terms from {mined_eps} new ep(s) -> {new[:15]}{review}")


if __name__ == "__main__":
    main()
