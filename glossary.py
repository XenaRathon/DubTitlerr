#!/usr/bin/env python3
"""Per-show glossary loading + name correction, shared by generate.py and repair.py.

The deterministic correction is tiered for PRECISION (the old blanket fuzzy matcher
mis-capitalized ordinary words like pirates->Pirate, along->Arlong):

  1. phrase hard_fixes   (multi-word keys, word-boundary, case-insensitive)
  2. exact-token hard_fixes
  3. guarded fuzzy       (only NON-English tokens; length-scaled cutoff; never a
                          one-char insert/delete edit)

Recall for far mishears (spondum->Spandam) comes from curated hard_fixes; the rest is
left to the C3 LLM repair stage. ``name_suspect`` flags lines the LLM should look at.

A name listed in a glossary's ``exact_only`` is known and protected, but is never a fuzzy
or phonetic target: a bulk-added name list otherwise rewrites ordinary dialogue (#353).

Pure stdlib + a wordlist file — unit-testable without CUDA/LLM. See
specs/c1-glossary-precision/spec.md.  Built with help of Claude (Anthropic).
"""

from __future__ import annotations

import difflib
import json
import os
import re
import unicodedata

try:  # V2 A4: tier-4 phonetic match. Optional dep -- degrade to the
    import jellyfish  # existing 3-tier behavior if it isn't installed (see Dockerfile.builder).
except ImportError:
    jellyfish = None

# Guarded-fuzzy thresholds: short words demand near-identical matches.
MIN_FUZZY_LEN = 4
# Metaphone codes shorter than this collide too often ('soba' and 'Sabo' are both 'SB').
MIN_PHONETIC_CODE_LEN = 3
_OVERRIDE_ESCAPES = re.compile(r"\\+[Nnh]")


def strip_override_syntax(text: str) -> str:
    """Normalize dialogue text: drop brace-delimited markup (nested too) and stray braces, and turn line-break
    and hard-space escapes into a space. Real newlines are kept."""
    out: list[str] = []
    starts: list[int] = []  # where each still-open brace began; an unclosed one loses only the brace
    for ch in text or "":
        if ch == "{":
            starts.append(len(out))
        elif ch == "}":
            if starts:
                del out[starts.pop() :]
        else:
            out.append(ch)
    return _OVERRIDE_ESCAPES.sub(" ", "".join(out))  # after the braces, so removal cannot leave a new escape


def has_override_syntax(text: str) -> bool:
    """Whether ``text`` holds a brace or a line-break or hard-space code. Any other backslash is ordinary text."""
    text = text or ""
    return "{" in text or "}" in text or _OVERRIDE_ESCAPES.search(text) is not None


def fuzzy_cutoff(n: int) -> float:
    return 0.95 if n <= 5 else (0.90 if n <= 7 else 0.84)


# Wordlist for the English-word gate: the apt `wamerican` dict in the image, plus a
# bundled fallback shipped next to this module (also what the tests use).
WORDLIST_PATH = os.environ.get("WORDLIST_PATH", "/usr/share/dict/american-english")
_BUNDLED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "common_words.txt")
_WORDS: set[str] | None = None


def _read_words(path: str) -> set[str]:
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return {ln.strip().lower() for ln in f if ln.strip() and "'" not in ln}
    except OSError:
        return set()


def _load_words() -> set[str]:
    global _WORDS
    if _WORDS is None:
        _WORDS = _read_words(_BUNDLED) | _read_words(WORDLIST_PATH)
    return _WORDS


_ORDINARY: set[str] | None = None


_ORDINARY_STATUS: str | None = None  # "ok" | "missing" once ordinary_words() has run


def _read_lowercase_entries(path: str) -> set[str] | None:
    """The lowercase entries of a word list, or None when it cannot be read (distinct from an empty list)."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return {w for w in (ln.strip() for ln in f) if w and "'" not in w and w == w.lower()}
    except OSError:
        return None


def wordlist_status() -> str:
    """'ok' or 'missing' (the configured word list could not be read, so the guard runs on the bundled list alone)."""
    ordinary_words()
    return _ORDINARY_STATUS or "ok"


def ordinary_words() -> set[str]:
    """The word list's entries that are spelled in LOWERCASE -- ordinary words, as opposed to proper names.

    is_english() lowercases the whole list, which is right for the fuzzy path (a name the dictionary also knows must not be
    rewritten) but loses the one signal that separates 'castle' from 'Hancock': the production list (wamerican) spells proper
    names capitalised and ordinary words lowercase. This keeps the original case and returns only the lowercase entries
    (bundled list included; entries with an apostrophe dropped, as in _read_words)."""
    global _ORDINARY, _ORDINARY_STATUS
    if _ORDINARY is None:
        bundled, listed = _read_lowercase_entries(_BUNDLED), _read_lowercase_entries(WORDLIST_PATH)
        _ORDINARY = (bundled or set()) | (listed or set())
        _ORDINARY_STATUS = "ok" if listed is not None else "missing"
        if listed is None:
            # Loud once, because the guard degrades quietly otherwise: on the 228-word bundled list it blocks 6 of 119 wrong
            # writes instead of 99, and the report would look healthy.
            print(
                f"word list {WORDLIST_PATH} unreadable: the common-word guard uses the {len(_ORDINARY)}-word bundled list "
                "(install wamerican or set WORDLIST_PATH)",
                flush=True,
            )
    return _ORDINARY


def is_ordinary_word(token: str) -> bool:
    """True if the list spells ``token`` (any case) as a lowercase word: 'castle', 'Castle' yes; 'Hancock' no."""
    core = token or ""
    lo, hi = 0, len(core)
    while lo < hi and not core[lo].isalpha():
        lo += 1  # 'castle!', '(castle)', curly quotes: leading and trailing non-letters are not part of the word
    while hi > lo and not core[hi - 1].isalpha():
        hi -= 1
    core = core[lo:hi]
    return bool(core) and core.lower() in ordinary_words()


def is_english(token: str) -> bool:
    """True if the bare token is a real English word (so the fuzzy must not rewrite it)."""
    return token.lower() in _load_words()


def exact_only_names(value, show: str = "") -> list[str]:
    """The string entries of an ``exact_only`` value. Absent or null is empty; anything else that is not a list of
    strings is reported, because a mark that is silently dropped turns fuzzy rewriting back on."""
    if value is None:
        return []
    kept = [n for n in value if isinstance(n, str)] if isinstance(value, list) else []
    if not isinstance(value, list) or len(kept) != len(value):
        print(f"glossary {show!r}: exact_only must be a list of strings, ignoring the rest of {value!r:.200}", flush=True)
    return kept


def clean_exact_only(doc: dict) -> None:
    """Call before writing a glossary: leaves ``exact_only`` a list of strings, and an absent one absent."""
    if doc.get("exact_only") is not None:
        doc["exact_only"] = exact_only_names(doc["exact_only"], doc.get("show", ""))


def load_dict(cfg: dict) -> dict:
    """Normalize a raw glossary dict into {names, phrases, exact_only, token_fixes, phrase_fixes,
    initial_prompt, show}: split hard_fixes into phrase (has space) vs token maps."""
    token_fixes, phrase_fixes = {}, {}
    for k, v in (cfg.get("hard_fixes") or {}).items():
        key = str(k).lower()
        (phrase_fixes if " " in key else token_fixes)[key] = v
    return {
        "show": cfg.get("show", ""),
        "names": list(cfg.get("names") or []),
        "phrases": list(cfg.get("phrases") or []),
        "exact_only": exact_only_names(cfg.get("exact_only"), cfg.get("show", "")),
        "token_fixes": token_fixes,
        "phrase_fixes": phrase_fixes,
        "initial_prompt": cfg.get("initial_prompt") or "",
        # A2: whether this show's copies lack a fansub reference track, so repair may
        # run unanchored. Normalised here because load_dict drops every key it does not
        # name, so a field absent from this dict never reaches repair.skips_unanchored.
        "unanchored_repair": bool(cfg.get("unanchored_repair")),
        # Bug fix, S-16: this dict used to have no arc_tags/episode_tags key at all, so
        # repair.py's gloss = glossary_for(video) -> glossary.load(path) -> load_dict(...)
        # chain could never deliver a populated arc_tags to _glossary_terms, regardless
        # of what the glossary JSON file on disk held -- every existing arc-tag test
        # hand-built its gloss dict with arc_tags set directly, bypassing load_dict, so
        # this was never caught.
        "arc_tags": dict(cfg.get("arc_tags") or {}),
        "episode_tags": dict(cfg.get("episode_tags") or {}),
    }


FLAG_DIR = ".flagged"
FLAG_FIELDS = ("names", "phrases", "hard_fixes")


def flags_path(path: str) -> str:
    """Where this install records the entries its user flagged (#231): beside the glossary, not in it, so that
    replacing the glossary with a newer shared copy does not bring them back. Raises ValueError when the record would
    resolve outside the glossary's own folder."""
    root = os.path.realpath(os.path.dirname(path))
    target = os.path.realpath(os.path.join(root, FLAG_DIR, os.path.basename(path)))
    if not target.startswith(os.path.join(root, "")):
        raise ValueError("the flag record resolves outside the glossary folder")
    return target


def flag_key(field: str, entry, value=None) -> tuple:
    """One entry, however it is capitalised or composed. A hard_fix is its spelling and what it writes."""
    fold = [unicodedata.normalize("NFC", str(text).strip()).casefold() for text in (entry, value or "")]
    return (field, fold[0], fold[1] if field == "hard_fixes" else "")


def read_flags(path: str) -> list:
    """The flagged entries of the glossary at ``path``. Only a missing record means none: anything else raises."""
    try:
        with open(flags_path(path), encoding="utf-8") as f:
            records = json.load(f)["entries"]
    except FileNotFoundError:
        return []
    except (KeyError, TypeError) as exc:
        raise ValueError("the flag record does not have the expected shape") from exc
    if not isinstance(records, list) or not all(
        isinstance(r, dict) and r.get("field") in FLAG_FIELDS and isinstance(r.get("entry"), str) for r in records
    ):
        raise ValueError("the flag record does not have the expected shape")
    return records


def drop_flagged(cfg: dict, records: list) -> dict:
    """A copy of the raw glossary ``cfg`` without the flagged entries, in its lists and in its transcription prompt."""
    if not records:
        return cfg
    flagged = {flag_key(r["field"], r["entry"], r.get("value")) for r in records}
    out = dict(cfg)
    for field in ("names", "phrases"):
        if isinstance(out.get(field), list):
            out[field] = [item for item in out[field] if flag_key(field, item) not in flagged]
    if isinstance(out.get("hard_fixes"), dict):
        out["hard_fixes"] = {k: v for k, v in out["hard_fixes"].items() if flag_key("hard_fixes", k, v) not in flagged}
    if out.get("initial_prompt"):
        gone = {flag_key("names", r["entry"])[1] for r in records if r["field"] != "hard_fixes"}
        gone -= {flag_key("names", item)[1] for field in ("names", "phrases") for item in out.get(field) or []}
        out["initial_prompt"] = _without(str(out["initial_prompt"]), gone)
    return out


def _without(prompt: str, gone: set) -> str:
    """``prompt`` without the items of its name lists that are in ``gone`` (folded). Only whole list items are dropped:
    what stands between a label's colon or a comma and the next comma or sentence end. A prompt without a ``label:`` is
    one list. Prose is never edited."""
    if not gone:
        return prompt
    label = re.search(r":\s", prompt)
    start = label.start() if label else 0
    terms = "|".join(map(re.escape, sorted(gone, key=len, reverse=True)))
    item = re.compile(rf"(?<![^:,])\s*(?<!\w)(?:{terms})\s*(?=,|$|[.;](?:\s|$))", re.I)
    text = item.sub(lambda m: "" if m.start() >= start else m.group(), prompt)
    if text == prompt:
        return prompt
    text = re.sub(r"\s*,(?:\s*,)+", ",", text)  # two commas left side by side
    text = re.sub(r":\s*,", ":", text)
    text = re.sub(r"\s*,\s*(?=[.;]|$)", "", text)
    return re.sub(r":\s*\.(?=\s|$)", ":", text).strip()


def load(path: str) -> dict:
    """Load a glossary JSON file via load_dict, without the entries flagged here. Missing/blank -> empty (no-op)
    glossary, and so does a flag record that cannot be read: what it hides must not be used."""
    if path and os.path.exists(path):
        try:
            return load_dict(drop_flagged(json.load(open(path)), read_flags(path)))
        except Exception as e:
            print("glossary load failed:", path, e, flush=True)
    return load_dict({})


def tag_names_by_arc(gloss: dict, arc: str, arc_titles: set) -> int:
    """Tag this glossary's names with an arc they belong to. Returns how many were tagged.

    S-11. The tag is a SET of arcs, not one season, and it comes from wiki MEMBERSHIP
    rather than from which season's transcript happened to produce the name. Recording a
    single "the season that acquired it" contradicts the cross-arc case the spec already
    documents: Caesar Clown is a Punk Hazard antagonist who appears in Dressrosa, so a
    single-valued tag would demote him in one of the two arcs he is genuinely in.

    Matching is on the REDUCED form, so the glossary's short name matches the wiki's full
    title -- `Doflamingo` against `Donquixote Doflamingo`, `Luffy` against
    `Monkey D. Luffy`. A name the arc does not contain is left UNTAGGED rather than tagged
    falsely: untagged defaults IN at the consumer, whereas a wrong tag actively demotes a
    name in the arcs where it belongs.

    An empty ``arc_titles`` changes nothing. That is the [S-7] path -- an arc that would
    not resolve must not be able to clear tags that other arcs established."""
    if not arc_titles:
        return 0
    # Index the whole title AND each of its words, so a glossary short name matches a
    # fuller wiki title from either end: `Caesar` -> `Caesar Clown`, `Doflamingo` ->
    # `Donquixote Doflamingo`, `Luffy` -> `Monkey D. Luffy`. Words shorter than
    # MIN_FUZZY_LEN are skipped for the same reason the fuzzy tier skips them -- `D.` in
    # `Monkey D. Luffy` would match anything.
    reduced = set()
    for t in arc_titles:
        reduced.add(re.sub(r"[^a-z0-9]", "", t.lower()))
        for word in t.split():
            w = re.sub(r"[^a-z0-9]", "", word.lower())
            if len(w) >= MIN_FUZZY_LEN:
                reduced.add(w)
    tags = gloss.setdefault("arc_tags", {})
    tagged = 0
    for name in gloss.get("names") or []:
        key = re.sub(r"[^a-z0-9]", "", name.lower())
        if not key or key not in reduced:
            continue
        arcs = tags.setdefault(name.lower(), [])
        if arc not in arcs:
            arcs.append(arc)
            arcs.sort()
        tagged += 1
    return tagged


def add_episode_tag(gloss: dict, term: str, episode_keys) -> None:
    """Record which episode(s) an ACQUIRED term's canonical came from [S-9]. Unlike
    tag_names_by_arc, this does not discover membership -- the caller already knows
    exactly which episodes produced this proposal. Keyed on the term AS PASSED:
    callers must pass the canonical spelling, since that is what
    repair._glossary_terms iterates via token_fixes/phrase_fixes' values, not the
    harvested variant."""
    if not episode_keys:
        return
    tags = gloss.setdefault("episode_tags", {})
    existing = set(tags.get(term.lower(), []))
    tags[term.lower()] = sorted(existing | set(episode_keys))


_SOURCE_EPISODES_RE = re.compile(r"Covers anime episode\(s\):\s*([^\n<]+)")


def source_episodes(nfo_path: str) -> list[int]:
    """Absolute source-episode numbers from a re-cut show's per-episode .nfo, e.g.
    "Covers anime episode(s): 628 - 631" -> [628, 629, 630, 631]. Handles the range,
    comma and single forms, and mixes of them.

    Regex-only, no XML parser and a size-capped read -- .nfo files are untrusted
    third-party input, matching arc_for's precedent below. [] on any absence or
    malformed line; never raises."""
    try:
        with open(nfo_path, encoding="utf-8", errors="replace") as f:
            text = f.read(64 * 1024)
    except OSError:
        return []
    m = _SOURCE_EPISODES_RE.search(text)
    if not m:
        return []
    out: list[int] = []
    for part in m.group(1).split(","):
        part = part.strip()
        if not part:
            continue
        rng = re.match(r"^(\d+)\s*-\s*(\d+)$", part)
        if rng:
            lo, hi = int(rng.group(1)), int(rng.group(2))
            if lo <= hi:
                out.extend(range(lo, hi + 1))
            continue
        if part.isdigit():
            out.append(int(part))
    return out


def arc_for(video_path: str) -> str | None:
    """The arc name for an episode, from its season's ``season.nfo`` ``<title>``.

    Plex, Jellyfin and Sonarr already write this file, so the mapping costs nothing to
    obtain: verified 2026-08-26 across all 35 One Pace seasons, where Season 31 reads
    ``<title>Dressrosa</title>``.

    Returns None for anything it cannot answer -- no file, no title, unparseable content.
    Most of the library has no ``season.nfo`` at all, so absence is the COMMON case and not
    an error; the caller falls back to unweighted terms. A metadata file this pipeline does
    not own must never be able to fail an episode, which is why every failure returns None
    rather than raising.

    Read with a regex rather than an XML parser ON PURPOSE. `.nfo` files ship inside
    downloaded releases, so this is untrusted third-party input, and `xml.etree` is an XXE
    and entity-expansion surface (the security gate blocks it outright). The file has one
    fixed shape and one field is wanted from it, so a parser buys nothing and costs an
    attack surface plus a dependency. Size-capped for the same reason: a crafted `.nfo`
    must not be able to read a gigabyte into memory."""
    nfo = os.path.join(os.path.dirname(os.path.abspath(video_path)), "season.nfo")
    try:
        with open(nfo, encoding="utf-8", errors="ignore") as f:
            head = f.read(64 * 1024)
    except OSError:
        return None
    m = re.search(r"<title>(.*?)</title>", head, re.S | re.I)
    return (m.group(1).strip() or None) if m else None


def prompt_for(gloss: dict, show: str = "") -> str:
    """The exact ``initial_prompt`` this glossary and show hand whisper.

    ONE derivation, used both by generate.load_glossary() when transcribing and by
    stale_tier() when deciding whether a stored transcript is still current. Two copies
    would drift, and the drift would read as "the prompt changed" on every episode of
    every show -- a permanent, silent GPU queue.

    ``show`` (generate's SHOW_NAME) wins over the glossary's own ``show`` key, matching
    load_glossary()'s precedence."""
    show = show or gloss.get("show", "")
    return gloss.get("initial_prompt") or (
        f"This is {show}, a Japanese anime (English dub). Transcribe the spoken English accurately, with natural punctuation."
        if show
        else "Japanese anime, English dub. Transcribe the spoken English accurately, with natural punctuation."
    )


def stale_tier(stored_prompt: str | None, gloss: dict, show: str = "") -> str | None:
    """``"transcribe"`` if this glossary would now hand whisper a DIFFERENT prompt than
    the one that produced the stored transcript, else ``None``.

    The glossary reaches the decoder by exactly one route -- ``initial_prompt`` -- so
    that string is the whole test. Everything else a glossary drives (``names``,
    ``hard_fixes`` -> token/phrase fixes) is consumed by correct() at card level, long
    after the words exist, and is therefore CPU work on the text tier.

    This is why the comparison is on the prompt STRING and not on a hash of the glossary
    file: mine_glossary.py appends hard_fixes on every sweep of a watched show, so a file
    hash would mark every episode of that show transcription-stale for work that changed
    nothing about audio -> words -- re-queueing a whole series for the GPU.

    No stored prompt means no evidence the transcript matches this glossary, so it counts
    as stale: unknown provenance is not evidence of freshness."""
    if not stored_prompt:
        return "transcribe"
    return "transcribe" if stored_prompt != prompt_for(gloss, show) else None


def _one_indel(a: str, b: str) -> bool:
    """True if a and b differ by exactly one inserted/deleted char (e.g. along/arlong,
    frank/franky). Such edits are too risky to auto-apply — left for the LLM."""
    if abs(len(a) - len(b)) != 1:
        return False
    short, lng = (a, b) if len(a) < len(b) else (b, a)
    return any(lng[:i] + lng[i + 1 :] == short for i in range(len(lng)))


_TOKEN_RE = re.compile(r"^([^\w']*)([\w'][\w'-]*?)([^\w']*)$")
# A token hard_fix must also match the name when ASR attached a possessive suffix, because the
# apostrophe makes it part of the same token ("Freeran's"). Keep this narrow: only the four
# singular/plural possessive forms (straight or curly apostrophe), never a bare plural, and
# keep the suffix byte-for-byte. A separate pattern is used because U+2019 is not \w, so
# widening _TOKEN_RE would also hand every curly contraction to name_suspect().
_POSSESSIVE_RE = re.compile(r"^([^\w'\u2019]*)([^\W\d_][\w-]*)(['\u2019]s|s['\u2019])([^\w'\u2019]*)$")


def _fix_possessive(tok: str, token_fixes: dict) -> str | None:
    """Return the possessive token with its stem fixed, or None if it is not a mapped possessive."""
    m = _POSSESSIVE_RE.match(tok)
    if not m:
        return None
    pre, stem, suffix, post = m.groups()
    fixed = token_fixes.get(stem.lower())
    return None if fixed is None else pre + fixed + suffix + post


def _phonetic_match(token: str, names: list[str]) -> str | None:
    """Tier 4 (V2 A4): match ``token`` to a glossary name by Metaphone code when the
    guarded-fuzzy tier (edit-distance based) misses -- e.g. "spondum" -> "Spandam",
    where the letters diverge enough to fail the fuzzy cutoff but the phonetics don't
    (both -> Metaphone "SPNTM"). Recall for far mishears without a curated hard_fix.

    Callers are expected to have already applied the English-word gate (``is_english``)
    to ``token`` -- this function does not re-check it, so it must never be called on a
    known English word (see ``_fix_token``, which gates before reaching any tier).

    Returns None (no-op) if ``jellyfish`` isn't installed -- the try/except ImportError
    at module load degrades this whole tier away gracefully."""
    if jellyfish is None or not names:
        return None
    code = jellyfish.metaphone(token)
    if len(code) < MIN_PHONETIC_CODE_LEN:
        return None
    for nm in names:
        if jellyfish.metaphone(nm) == code:
            return nm
    return None


def _near_targets(names: list[str], gloss: dict) -> list[str]:
    """The names the fuzzy and phonetic tiers may correct towards: all but the ``exact_only`` ones."""
    exact = {n.lower() for n in gloss.get("exact_only") or ()}
    return [n for n in names if n.lower() not in exact]


def _fix_token(tok: str, names: list[str], near: list[str], token_fixes: dict) -> tuple[str, int]:
    m = _TOKEN_RE.match(tok)
    if m:
        pre, core, post = m.groups()
        low = core.lower()
        # Exact-token wins first, so an existing map keyed on the whole token is untouched.
        if low in token_fixes:
            return pre + token_fixes[low] + post, 1
    else:
        pre, core, post = "", "", ""
        low = ""
    possessive = _fix_possessive(tok, token_fixes)
    if possessive is not None:
        return possessive, 1
    if not m:
        return tok, 0
    if any(low == nm.lower() for nm in names):  # already a correct name -> leave
        return tok, 0
    if len(core) < MIN_FUZZY_LEN or "'" in core or is_english(low):
        return tok, 0
    cand = difflib.get_close_matches(core.title(), near, n=1, cutoff=fuzzy_cutoff(len(core)))
    if cand and cand[0].lower() != low and not _one_indel(low, cand[0].lower()):
        return pre + cand[0] + post, 1
    phon = _phonetic_match(low, near)
    if phon and phon.lower() != low and not _one_indel(low, phon.lower()):
        # Same one-char-indel exclusion as the fuzzy tier just above: a one-char
        # insert/delete mishear (e.g. "spandm"/"Spandam") also Metaphones identically,
        # but is exactly the risky-edit case the fuzzy tier already defers to the LLM --
        # tier 4 must not undercut that guard just because it arrived via a different path.
        return pre + phon + post, 1
    return tok, 0


def _clean_fix_map(fixes) -> dict:
    if not isinstance(fixes, dict):
        return {}
    cleaned = {
        key: strip_override_syntax(value).strip()
        for key, value in fixes.items()
        if isinstance(key, str) and isinstance(value, str) and not has_override_syntax(key)
    }
    return {key: value for key, value in cleaned.items() if value}


def correct(text: str, gloss: dict) -> tuple[str, int]:
    """Apply the tiered correction to one line; return (corrected, n_changes)."""
    names = [
        name
        for name in (gloss.get("names") if isinstance(gloss.get("names"), list) else [])
        if isinstance(name, str) and not has_override_syntax(name)
    ]
    phrase_fixes = _clean_fix_map(gloss.get("phrase_fixes"))
    token_fixes = _clean_fix_map(gloss.get("token_fixes"))
    n = 0
    for key in sorted(phrase_fixes, key=len, reverse=True):  # phrases first
        # A function replacement, not the value itself: a str is a re template, so a backslash or \g<0> in a
        # hard_fixes value (hand-edited or from the web editor) would raise or silently change the replacement.
        text, c = re.compile(r"\b" + re.escape(key) + r"\b", re.I).subn(lambda _m, v=phrase_fixes[key]: v, text)
        n += c
    out = []
    near = _near_targets(names, gloss)
    for tok in text.split():
        new, ch = _fix_token(tok, names, near, token_fixes)
        out.append(new)
        n += ch
    return " ".join(out), n


def _is_english_contraction_or_possessive(core: str, names_lower: set[str]) -> bool:
    """True for an English contraction or a possessive of an English word or glossary name."""
    low = core.lower()
    if low.endswith("'s"):
        stem = low[:-2]
        return stem in names_lower or is_english(stem)
    for suffix in ("'re", "'ve", "'ll", "'d", "'m"):
        if low.endswith(suffix):
            return is_english(low[: -len(suffix)])
    if low.endswith("n't"):
        stem = low[:-3]
        return is_english(stem) or low in {"won't", "can't"}
    return False


def name_suspect(text: str, gloss: dict) -> bool:
    """True if the line likely contains a mis-spelled name (near a glossary name but not
    exact) or an unknown capitalized proper-noun-like token — a candidate for LLM repair."""
    names = gloss["names"]
    names_lower = {n.lower() for n in names}
    near = _near_targets(names, gloss)
    for tok in text.split():
        m = _TOKEN_RE.match(tok)
        if not m:
            continue
        core = m.group(2)
        low = core.lower()
        if len(core) < MIN_FUZZY_LEN or low in names_lower or is_english(low):
            continue
        if "'" in core and _is_english_contraction_or_possessive(core, names_lower):
            continue
        if core[0].isupper():  # unknown proper noun
            return True
        if near and difflib.get_close_matches(core.title(), near, n=1, cutoff=0.78):
            return True  # lowercase near-name mishear
    return False
