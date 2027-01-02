#!/usr/bin/env python3
"""Glossary wiki-verifier — make any glossary's proper-noun spellings as accurate as the
hand-tuned One Pace one, automatically.

Hybrid approach: fetch the show's wiki main-namespace page index (Fandom MediaWiki API),
pre-match each glossary term to the top-K similar titles (deterministic), then a local LLM
(qwen3:8b) picks the canonical entity and prefers the DUB spelling. High-confidence matches
are applied to the glossary; low-confidence / no-match terms are kept and flagged for review.
Incremental (a ``verified`` set skips re-checks) and cached (page index per show). Resilient:
any wiki/LLM failure is a no-op, never stalls the pipeline.

What adjudicates is VERIFY_BACKEND (llamacpp | ollama | openai | decision; see the comment above resolve_backend): the local
qwen3:8b by default, a hosted OpenAI-compatible text model, or a decision model through glossary_decision. The hosted two are
opt-in; a misconfigured or unresolvable backend refuses the run (`note: refused: ...`) instead of marking terms "no match".

Reusable module + CLI — called by the mining hook in gen_loop, a standalone command, and
future community-repo front-ends. Source of truth = wiki/publisher (dub-preferred). See
specs/glossary-wiki-verify/spec.md.  Built with help of Claude (Anthropic).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import difflib
import http.client
import ipaddress
import json
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
from functools import lru_cache

import adjudication_journal
import common
from common import llm_chat, stop_requested


def log(*a):
    print(*a, flush=True)


TOPK = 6  # fuzzy candidate titles per term handed to the LLM
WHOLE_WORD_SLOTS = 4  # whole-word/alias matches are offered in slots of their own; they never displace a fuzzy hit
CAND_CUTOFF = 0.62  # min similarity for a candidate (0.5 let junk like blarghxyzqq->Largo in)
WHOLE_WORD_CUTOFF = 0.3  # a whole-word match must still be a plausible variant of the term
VERIFY_MODEL = os.environ.get("VERIFY_MODEL", "qwen3:8b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/generate")
# VERIFY_BACKEND (llamacpp|ollama|openai|decision) picks what adjudicates, for verify AND acquire's LLM calls:
#   llamacpp / ollama  the local server (the default; VERIFY_LLAMACPP_URL / OLLAMA_URL, VERIFY_MODEL for ollama);
#   openai             a hosted OpenAI-compatible text model: VERIFY_OPENAI_URL, VERIFY_OPENAI_KEY_ENV (the NAME of the env
#                      var holding the key), VERIFY_MODEL (required), VERIFY_OPENAI_EXTRA_BODY (optional JSON object);
#   decision           a decision model through decision_client (see glossary_decision for its VERIFY_DECISION_* variables).
# Unset, it follows REPAIR_BACKEND so the whole pipeline can sit on one local model on a shared 8 GB GPU, but ONLY for the two
# legacy values: REPAIR_BACKEND=openai describes repair's chat-completions client, and inheriting it here used to send glossary
# prompts in Ollama's request shape. Any other REPAIR_BACKEND with VERIFY_BACKEND unset is refused (resolve_backend).
LEGACY_BACKENDS = common.LEGACY_BACKENDS
VERIFY_BACKENDS = (*LEGACY_BACKENDS, "openai", "decision")


def resolve_backend(env=None):
    """(backend, problem): the glossary stages' backend from the environment, or ("", why it is refused).

    VERIFY_BACKEND, when set and non-empty, must be one of VERIFY_BACKENDS. Unset, REPAIR_BACKEND is inherited only when it
    is llamacpp or ollama (unset too: ollama, the long-standing default); anything else must be answered explicitly."""
    env = os.environ if env is None else env
    explicit = (env.get("VERIFY_BACKEND") or "").strip()
    if explicit:
        if explicit in VERIFY_BACKENDS:
            return explicit, ""
        return "", f"VERIFY_BACKEND={explicit!r} is not one of {', '.join(VERIFY_BACKENDS)}"
    return common.inherit_repair_backend(
        env.get("REPAIR_BACKEND"), "the glossary stages", f"set VERIFY_BACKEND to one of {', '.join(VERIFY_BACKENDS)}"
    )


VERIFY_BACKEND, BACKEND_PROBLEM = resolve_backend()
VERIFY_LLAMACPP_URL = os.environ.get(
    "VERIFY_LLAMACPP_URL", os.environ.get("REPAIR_LLAMACPP_URL", "http://127.0.0.1:8080/v1/chat/completions")
)
# Adjudication returns a JSON object, not a subtitle line: it needs a real token budget and
# must not be truncated to its first line.
VERIFY_MAX_TOKENS = int(os.environ.get("VERIFY_MAX_TOKENS", "512"))
CACHE_DIR = os.environ.get("WIKI_CACHE_DIR", "/config/wiki_cache")
HTTP_TIMEOUT = int(os.environ.get("WIKI_HTTP_TIMEOUT", "20"))
WIKI_TTL = int(os.environ.get("WIKI_CACHE_TTL", str(30 * 24 * 3600)))  # refresh index monthly
VERIFY_WORKERS = int(os.environ.get("VERIFY_WORKERS", "4"))  # V2 C2: concurrent adjudicate() calls


class BackendConfigError(RuntimeError):
    """The glossary stages' backend is unresolved or misconfigured: nothing may be adjudicated (see backend_problem)."""


def backend_problem(backend=None):
    """Why a glossary stage must not run on ``backend`` (default: VERIFY_BACKEND), or "" when it is usable. Checked once before
    any work by verify() and acquire(), so a misconfiguration refuses the run instead of turning every term into a "no match".
    The env vars of the openai backend are read here, at call time, and only their NAMES appear in the message."""
    if backend is None:
        if VERIFY_BACKEND not in VERIFY_BACKENDS:
            return BACKEND_PROBLEM or f"VERIFY_BACKEND={VERIFY_BACKEND!r} is not one of {', '.join(VERIFY_BACKENDS)}"
        backend = VERIFY_BACKEND
    if backend == "decision":
        import glossary_decision

        why = glossary_decision.problem()
        if why:
            return why
        if glossary_decision.settings().fallback == "local":
            local = os.environ.get("VERIFY_DECISION_LOCAL_BACKEND", "").strip()
            if local and local not in LEGACY_BACKENDS:
                return f"VERIFY_DECISION_LOCAL_BACKEND must be one of {', '.join(LEGACY_BACKENDS)}"
    if backend == "openai":
        import repair

        url = os.environ.get("VERIFY_OPENAI_URL", "").strip()
        key_env = os.environ.get("VERIFY_OPENAI_KEY_ENV", "").strip()
        if not url:
            return "VERIFY_BACKEND=openai needs VERIFY_OPENAI_URL"
        why = common.openai_endpoint_problem(url)
        if why:
            return f"VERIFY_OPENAI_URL is refused: {why}"
        if not key_env:
            return "VERIFY_BACKEND=openai needs VERIFY_OPENAI_KEY_ENV (the NAME of the env var holding the key)"
        if not os.environ.get(key_env, "").strip():
            return f"the env var {key_env} named by VERIFY_OPENAI_KEY_ENV is not set"
        if repair.clean_api_key(os.environ[key_env]) is None:
            return f"the key in env var {key_env} contains spaces or control characters"
        if not os.environ.get("VERIFY_MODEL", "").strip():
            return "VERIFY_BACKEND=openai needs VERIFY_MODEL (the default belongs to the local Ollama)"
        try:
            repair._parse_extra_body(os.environ.get("VERIFY_OPENAI_EXTRA_BODY", ""))
        except ValueError:
            return "VERIFY_OPENAI_EXTRA_BODY is not a valid JSON object"
    return ""


def local_backend():
    """The local backend the decision backend falls back to (VERIFY_DECISION_FALLBACK=local): VERIFY_DECISION_LOCAL_BACKEND,
    else REPAIR_BACKEND when it is llamacpp or ollama, else ollama."""
    chosen = os.environ.get("VERIFY_DECISION_LOCAL_BACKEND", "").strip()
    if chosen in LEGACY_BACKENDS:
        return chosen
    inherited = os.environ.get("REPAIR_BACKEND", "").strip()
    return inherited if inherited in LEGACY_BACKENDS else "ollama"


def acquire_backend():
    """The backend acquire's LLM calls (tier B's term pick, tier C's pair merge) use. ACQUIRE_BACKEND, when set, wins
    (llamacpp, ollama, openai or decision). Unset, acquire follows VERIFY_BACKEND, except that VERIFY_BACKEND=decision means the
    LOCAL backend (local_backend(), as the decision fallback resolves it): on the blind acquire pairs the decision model scored
    47% against the local model's 72%, so acquire opts in to it explicitly. Read per call."""
    explicit = (os.environ.get("ACQUIRE_BACKEND") or "").strip()
    if explicit:
        return explicit
    return local_backend() if VERIFY_BACKEND == "decision" else VERIFY_BACKEND


def acquire_problem():
    """Why acquire must not run, or "" : an unknown ACQUIRE_BACKEND, else the same refusal rules verify applies to the backend
    acquire would use (a hosted choice needs its URL, key and model). A broken VERIFY_BACKEND does not refuse an acquire that does
    not use it."""
    explicit = (os.environ.get("ACQUIRE_BACKEND") or "").strip()
    if explicit and explicit not in VERIFY_BACKENDS:
        return f"ACQUIRE_BACKEND={explicit!r} is not one of {', '.join(VERIFY_BACKENDS)}"
    chosen = acquire_backend()
    if chosen == VERIFY_BACKEND:
        return backend_problem()  # no split from verify: exactly verify's own check
    return backend_problem(chosen)


def announce(stage, backend=None):
    """At the start of a run on a hosted backend (openai, decision), say which fields go to which host. Local backends say
    nothing: nothing leaves the machine."""
    backend = backend or VERIFY_BACKEND
    if backend == "decision":
        import glossary_decision

        glossary_decision.announce(stage)
    elif backend == "openai":
        host = urllib.parse.urlsplit(os.environ.get("VERIFY_OPENAI_URL", "")).hostname
        what = (
            "the show name, both spellings of each pair and up to a few transcript lines quoting each"
            if stage == "acquire"
            else "the show name, the term and its candidate wiki page titles"
        )
        log(
            f"glossary {stage}: sending {what} to {host} (model {os.environ.get('VERIFY_MODEL', '')}); "
            "nothing else leaves the machine"
        )


def begin_run(stage, backend=None):
    """Start of a verify / acquire run on ``backend`` (default VERIFY_BACKEND): announce a hosted backend and zero the decision
    counters."""
    backend = backend or VERIFY_BACKEND
    if backend in ("openai", "decision"):
        announce(stage, backend)
    if backend == "decision":
        import glossary_decision

        glossary_decision.reset()


def end_run(rep, backend=None):
    """End of a run: on the decision backend print the one summary line and add the counters to the report as `decision`.
    Any other backend: the report is returned untouched and nothing is printed."""
    if (backend or VERIFY_BACKEND) == "decision":
        import glossary_decision

        log(glossary_decision.summary_line())
        rep = {**rep, "decision": glossary_decision.counters()}
    return rep


def refusal_exit(rep):
    """VERIFY_REFUSE_EXIT=1 (default off): a run refused for its backend ends with a final 'REFUSED' line and exit status 2, so a
    wrapper that only looks at the status notices it. Unset, a refusal exits 0 like every other no-op of this stage."""
    note = rep.get("note", "") if isinstance(rep, dict) else ""
    if os.environ.get("VERIFY_REFUSE_EXIT") == "1" and note.startswith("refused:"):
        log(f"REFUSED: {note[len('refused:') :].strip()}")
        sys.exit(2)


def tag_failure_exit(rep):
    """--tag-arcs exits 0 whatever happened (the `note` field in the logged JSON is the signal), unless VERIFY_REFUSE_EXIT=1:
    then a load failure, an unresolved wiki or a failed write ends with a final 'TAG-ARCS FAILED' line and status 2. An empty
    or partial arc, a show with no arcs and a soft stop are not failures."""
    note = rep.get("note", "") if isinstance(rep, dict) else ""
    if os.environ.get("VERIFY_REFUSE_EXIT") == "1" and note.startswith(("load-failed", "wiki unresolved", "write-failed")):
        log(f"TAG-ARCS FAILED: {note}")
        sys.exit(2)


def worker_count():
    """Concurrent adjudications in verify(): VERIFY_WORKERS for the local backends (as always); VERIFY_DECISION_WORKERS
    (default 1) for the decision backend, whose provider meters requests and rate-limits per key."""
    if VERIFY_BACKEND == "decision":
        import glossary_decision

        return glossary_decision.settings().workers
    return VERIFY_WORKERS


def llm_settings(backend=None):
    """The keyword arguments adjudication passes to common.llm_chat for ``backend`` (default: the configured one). For a legacy
    backend they are exactly the six the stages have always passed; the openai backend adds its three."""
    backend = backend or VERIFY_BACKEND
    kw = {
        "backend": backend,
        "ollama_url": OLLAMA,
        "llamacpp_url": VERIFY_LLAMACPP_URL,
        "model": VERIFY_MODEL,
        "max_tokens": VERIFY_MAX_TOKENS,
        "first_line": False,
    }
    if backend == "openai":
        kw.update(
            model=os.environ.get("VERIFY_MODEL", "").strip(),
            openai_url=os.environ.get("VERIFY_OPENAI_URL", "").strip(),
            openai_key_env=os.environ.get("VERIFY_OPENAI_KEY_ENV", "").strip(),
            openai_extra_body=os.environ.get("VERIFY_OPENAI_EXTRA_BODY", ""),
        )
    return kw


_WORDS_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
# Titles that name several things ('Luffy, Law' is an animated short, not the character): no whole-word lift.
_NAMES_SEPARATORS_RE = re.compile(r"[,;/]|\s+and\s+|\s*&\s+|\s+vs\.?\s*", re.IGNORECASE)
_NON_ENTITY_CATEGORY_WORDS = frozenset(
    {
        "disambiguation",
        "redirect",
        "redirects",
        "subpage",
        "subpages",
        "gallery",
        "galleries",
        "episode",
        "episodes",
        "featurette",
        "featurettes",
        "special",
        "specials",
        "film",
        "films",
        "movie",
        "movies",
        "chapter",
        "chapters",
        "volume",
        "volumes",
        "song",
        "songs",
        "music",
        "soundtrack",
        "soundtracks",
        "game",
        "games",
        "merchandise",
        "omake",
        "recap",
        "recaps",
        "ending",
        "endings",
        "media",
        "list",
        "lists",
        "ship",
        "ships",
    }
)
_CHARACTER_CATEGORY_WORDS = frozenset(
    {
        "character",
        "characters",
        "human",
        "humans",
        "people",
        "fish-man",
        "fish-men",
        "merfolk",
        "lunarians",
        "skypieans",
        "mink",
        "minks",
        "giant",
        "giants",
        "deities",
    }
)
_ORGANIZATION_CATEGORY_WORDS = frozenset(
    {
        "organization",
        "organizations",
        "organisation",
        "organisations",
        "group",
        "groups",
        "crew",
        "crews",
        "team",
        "teams",
        "faction",
        "factions",
        "army",
        "armies",
        "forces",
        "alliance",
        "alliances",
        "family",
        "families",
        "tribe",
        "tribes",
        "military",
        "government",
        "revolutionaries",
    }
)
_PLACE_CATEGORY_WORDS = frozenset(
    {
        "island",
        "islands",
        "location",
        "locations",
        "place",
        "places",
        "kingdom",
        "kingdoms",
        "country",
        "countries",
        "city",
        "cities",
        "town",
        "towns",
        "village",
        "villages",
        "region",
        "regions",
        "sea",
        "seas",
        "ocean",
        "oceans",
        "prison",
        "prisons",
        "district",
        "districts",
    }
)


@lru_cache(maxsize=1 << 15)
def _title_words(text: str) -> tuple[str, ...]:
    """The words of a title or a term, casefolded: 'Monkey D. Luffy' -> ('monkey', 'd', 'luffy').

    Punctuation separates ('Miss All-Sunday' -> miss, all, sunday), while a possessive or elision stays one word
    ('Luffy's' -> luffy's, so it is not a whole-word match for 'Luffy')."""
    return tuple(_WORDS_RE.findall(text.casefold()))


def _has_word_run(words: tuple[str, ...], term_words: tuple[str, ...]) -> bool:
    """True when `term_words` occur in `words` as a contiguous whole-word run: 'sunday' in
    ('miss', 'all', 'sunday'), but not 'vex' in ('vexation',)."""
    n = len(term_words)
    return bool(n) and len(words) >= n and any(words[i : i + n] == term_words for i in range(len(words) - n + 1))


def _at_title_edge(words: tuple[str, ...], term_words: tuple[str, ...]) -> bool:
    """True when the whole-word run is the title's first or last run ('Sky Knight', 'Monkey D. Luffy')."""
    n = len(term_words)
    return bool(n) and len(words) >= n and (words[:n] == term_words or words[-n:] == term_words)


def _ratio(a: str, b: str) -> float:
    return round(difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio(), 4)


def page_type(categories: list[str]) -> str:
    """'character', 'place', 'organization' or 'other', from a page's MediaWiki categories.

    Categories are what the allpages index does not carry but the wiki's pages do; they separate an entity page
    ('Monkey D. Luffy' -> Male Characters, 'Black Cat Pirates' -> Antagonist Groups) from an animated short
    ('Luffy, Law' -> One Piece Featurettes) or a disambiguation. Unknown shapes fall to 'other', never to an entity."""
    names = [str(c).split(":", 1)[-1].casefold() for c in categories or []]
    tokens = [set(re.findall(r"[a-z]+(?:-[a-z]+)*", name)) for name in names]
    if any(not words.isdisjoint(_NON_ENTITY_CATEGORY_WORDS) for words in tokens):
        return "other"
    if any("character" in name for name in names) or any(not words.isdisjoint(_CHARACTER_CATEGORY_WORDS) for words in tokens):
        return "character"
    if any(not words.isdisjoint(_ORGANIZATION_CATEGORY_WORDS) for words in tokens):
        return "organization"
    if any(not words.isdisjoint(_PLACE_CATEGORY_WORDS) for words in tokens):
        return "place"
    return "other"


def _exact_score(page_kind: str | None) -> float:
    """The page for the name itself ranks first, unless its type says it is not an entity (e.g. a disambiguation)."""
    return CAND_CUTOFF if page_kind == "other" else 1.0


def _whole_word_score(term: str, match: str, page_kind: str | None, alias_match: bool) -> float:
    """Score for a whole-word match: entity pages beat unknown types, which beat non-entities; an edge match beats
    a match in the middle, and a direct title match beats an alias that resolves to the same page."""
    if _NAMES_SEPARATORS_RE.search(match):
        return CAND_CUTOFF
    if page_kind == "other":
        return CAND_CUTOFF
    edge = _at_title_edge(_title_words(match), _title_words(term))
    if page_kind in ("character", "place", "organization"):
        value = 0.90 if edge else 0.87
    else:
        value = 0.80 if edge else 0.77
    if alias_match:
        value -= 0.01
    return round(value, 4)


def candidate_score(term: str, title: str, aliases: dict | None = None, page_types: dict | None = None) -> float:
    """The deterministic rank score `candidates` orders by, and the score the bake-off records for a candidate.

    A page for the name itself (title or exact alias) scores 1.0 unless its type is non-entity; a whole-word match
    in a multi-word title or alias scores in the entity band (0.86-0.90), the unknown band (0.76-0.80) when page
    types are unavailable, or CAND_CUTOFF when the page is not a character/place/organisation; anything else keeps
    difflib's ratio. Pure/deterministic."""
    ww = _title_words(term)
    tw = _title_words(title)
    page_kind = page_types.get(title) if isinstance(page_types, dict) else None
    scores: list[float] = []
    if ww:
        if tw == ww:
            scores.append(_exact_score(page_kind))
        elif _has_word_run(tw, ww) and not _NAMES_SEPARATORS_RE.search(title) and _ratio(title, term) >= WHOLE_WORD_CUTOFF:
            scores.append(_whole_word_score(term, title, page_kind, alias_match=False))
        if isinstance(aliases, dict):
            for alias, target in aliases.items():
                if target != title or not isinstance(alias, str):
                    continue
                aw = _title_words(alias)
                if aw == ww:
                    scores.append(_exact_score(page_kind))
                elif (
                    _has_word_run(aw, ww) and not _NAMES_SEPARATORS_RE.search(alias) and _ratio(alias, term) >= WHOLE_WORD_CUTOFF
                ):
                    scores.append(_whole_word_score(term, alias, page_kind, alias_match=True))
    if scores:
        return max(scores)
    return _ratio(title, term)


def candidates(
    term: str,
    titles: list[str],
    k: int = TOPK,
    aliases: dict | None = None,
    page_types: dict | None = None,
) -> list[str]:
    """Wiki titles offered to adjudication for `term`, best first. Pure/deterministic.

    The fuzzy look-alikes at or above CAND_CUTOFF are kept exactly as before, and up to WHOLE_WORD_SLOTS titles
    that carry the term as a whole word -- directly or through a redirect alias -- are ADDED in slots of their
    own, so the fuzzy hits a misheard name relies on are never displaced (#166). Titles are scored by
    candidate_score: an entity page (from the wiki's categories) ranks above a disambiguation, episode or
    animated short, and the name's own page ranks first (#167)."""
    lower_map: dict[str, str] = {}
    for t in titles:
        if isinstance(t, str):
            lower_map.setdefault(t.lower(), t)
    fuzzy_keys = difflib.get_close_matches(term.lower(), list(lower_map), n=k, cutoff=CAND_CUTOFF)
    fuzzy = [lower_map[h] for h in fuzzy_keys]
    ww = _title_words(term)
    term_cf = term.casefold()
    exact: list[str] = []
    match_scores: dict[str, float] = {}
    if ww:
        for t in lower_map.values():
            seen_words = _title_words(t)
            page_kind = page_types.get(t) if isinstance(page_types, dict) else None
            if t.casefold() == term_cf:
                exact.append(t)
                match_scores[t] = max(match_scores.get(t, 0.0), _exact_score(page_kind))
            elif _has_word_run(seen_words, ww) and not _NAMES_SEPARATORS_RE.search(t) and _ratio(t, term) >= WHOLE_WORD_CUTOFF:
                score = _whole_word_score(term, t, page_kind, alias_match=False)
                match_scores[t] = max(match_scores.get(t, 0.0), score)
        if isinstance(aliases, dict):
            for alias, target in aliases.items():
                if not isinstance(alias, str) or not isinstance(target, str):
                    continue
                alias_words = _title_words(alias)
                page_kind = page_types.get(target) if isinstance(page_types, dict) else None
                if alias.casefold() == term_cf:
                    if target not in exact:
                        exact.append(target)
                    match_scores[target] = max(match_scores.get(target, 0.0), _exact_score(page_kind))
                elif (
                    _has_word_run(alias_words, ww)
                    and not _NAMES_SEPARATORS_RE.search(alias)
                    and _ratio(alias, term) >= WHOLE_WORD_CUTOFF
                ):
                    score = _whole_word_score(term, alias, page_kind, alias_match=True)
                    match_scores[target] = max(match_scores.get(target, 0.0), score)
    fuzzy_set = set(fuzzy)
    exact_set = set(exact)
    extras = [
        (t, score)
        for t, score in match_scores.items()
        if t not in fuzzy_set and t not in exact_set and not (isinstance(page_types, dict) and page_types.get(t) == "other")
    ]
    extras.sort(key=lambda pair: (-pair[1], pair[0].casefold()))
    picked = [t for t, _score in extras[:WHOLE_WORD_SLOTS]]
    selected: list[str] = []
    seen: set[str] = set()
    for t in [*fuzzy, *exact, *picked]:
        if t not in seen:
            seen.add(t)
            selected.append(t)

    def score_of(t: str) -> float:
        return match_scores[t] if t in match_scores else _ratio(t, term)

    selected.sort(key=lambda t: (-score_of(t), t.casefold()))
    return selected


def pending_terms(gloss: dict) -> list[str]:
    """Names + phrases not yet in `verified` (incremental: skip already-verified terms)."""
    verified = set(gloss.get("verified", []))
    seen, out = set(), []
    for t in list(gloss.get("names", [])) + list(gloss.get("phrases", [])):
        if t not in verified and t not in seen:
            seen.add(t)
            out.append(t)
    return out


def build_adjudication_prompt(term: str, cands: list[str], show: str) -> str:
    """Prompt asking the LLM to pick the canonical (dub-preferred) spelling among candidates."""
    cl = "\n".join(f"- {c}" for c in cands) or "- (none)"
    return (
        f"You verify the canonical spelling of a proper noun from the anime/manga {show}.\n"
        f'Term as transcribed/mined: "{term}"\n'
        f"Candidate official wiki page titles:\n{cl}\n\n"
        "Pick the ONE candidate that is the SAME entity as the term and give its canonical "
        "spelling. If the English DUB spells it differently from the wiki/manga, PREFER the dub "
        "spelling and say so in dub_note.\n"
        "Use confidence 'high' ONLY when you are certain a candidate is the same named entity as "
        "the term (a clear misspelling/variant of it). If the term is garbled beyond recognition, "
        "or no candidate is clearly the same entity, return confidence 'none' and empty canonical. "
        "Do NOT guess.\n"
        'Reply ONLY as JSON: {"canonical": "<spelling or empty>", '
        '"confidence": "high|low|none", "dub_note": "<short or empty>"}'
    )


def parse_adjudication_checked(text: str) -> tuple[dict, bool]:
    """(adjudication, decoded): the parsed reply, and whether a JSON object could actually be found AND decoded in it.

    When ``decoded`` is False (no braces, or braces around something that is not JSON) the adjudication has the plain no-match
    shape and the flag is False; the caller marks it "unavailable", leaves the term pending, and keeps it out of the journal.

    The decoded ``canonical`` and ``confidence`` are passed through with their JSON types: a list or number there is malformed
    data, and clean_adjudication (which every consumer runs, and which counts the repair) turns it into a no-match. Coercing it
    with str() here used to hand clean_adjudication a plausible-looking string such as "['Zoro', 'Bogus']"."""
    none = {"canonical": "", "confidence": "none", "dub_note": ""}
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return none, False
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return none, False
    conf = d.get("confidence", "none")
    if isinstance(conf, str):
        conf = conf.lower()
        if conf not in ("high", "low", "none"):
            conf = "low"
    return {"canonical": d.get("canonical", "") or "", "confidence": conf, "dub_note": str(d.get("dub_note", "") or "")}, True


# ---- the journal (adjudication_journal.py): what an answer depended on, and the call that remembers it
# -----------------------------

# Bump on a DELIBERATE change to what a stored answer would mean; the digest of the rendered templates below also
# changes by itself
# when a prompt is edited, so an edit cannot be forgotten.
PROMPT_VERSION = "1"


def prompt_version(kind: str) -> str:
    """PROMPT_VERSION plus a digest of the prompt template for ``kind`` ('pick' here; acquire adds 'pair')."""
    if kind == "pair":
        import glossary_acquire

        sample = glossary_acquire.build_merge_prompt("VARIANT", "CANONICAL", ["CTX-V"], ["CTX-C"], "SHOW")
    else:
        sample = build_adjudication_prompt("TERM", ["CAND"], "SHOW")
    return f"{PROMPT_VERSION}:{adjudication_journal.digest(sample)[:8]}"


def backend_identity(backend: str | None, kind: str) -> dict:
    """The part of an answer's provenance that names WHO answered: backend, model and (for the decision model) its threshold."""
    b = backend or VERIFY_BACKEND
    ident: dict = {"backend": b}
    if b == "decision":
        import glossary_decision

        s = glossary_decision.settings()
        ident.update(
            model=s.model,
            tau=s.acquire_tau if kind == "pair" else s.tau,
            client=glossary_decision.DECISION_CLIENT_VERSION,  # bumped whenever its prompts or scoring change
            url=adjudication_journal.digest(s.url or s.provider),
        )
    else:
        kw = llm_settings(b)
        ident["model"] = kw.get("model", "")
        # WHICH server answered: llama.cpp ignores the model name (one GGUF is loaded), so the URL is what names it. Hashed with
        # the rest; never a key. max_tokens is deliberately not keyed (an operational dial: a truncated reply is "unavailable").
        url = kw.get("openai_url") if b == "openai" else kw.get("llamacpp_url") if b == "llamacpp" else kw.get("ollama_url")
        ident["url"] = adjudication_journal.digest(url or "")
        if b == "openai":
            ident["extra_body"] = adjudication_journal.digest(kw.get("openai_extra_body") or "")
    return ident


def journal_enabled(stage: str) -> bool:
    flag = "VERIFY_NO_JOURNAL" if stage == "verify" else "ACQUIRE_NO_CACHE"
    return not os.environ.get(flag)


def open_verify_journal(show: str, read: bool = True):
    """The verify stage's journal for ``show`` (under WIKI_CACHE_DIR), or None with VERIFY_NO_JOURNAL=1. ``read=False`` (--force)
    never serves a stored answer but still writes the fresh ones."""
    if not journal_enabled("verify"):
        return None
    name = re.sub(r"[^A-Za-z0-9]+", "_", show) + ".verify.journal.jsonl"
    return adjudication_journal.Journal(os.path.join(CACHE_DIR, name), "verify", read=read)


def adjudicate_journaled(term: str, cands: list[str], show: str, journal, backend: str | None = None) -> dict | None:
    """adjudicate(), but a completed answer is read from / written to ``journal`` (None = no journal). A term with no
    candidates is
    never asked, so never journaled. The call is made exactly as before (``backend`` only when it differs from VERIFY_BACKEND)."""

    def ask():
        if backend in (None, VERIFY_BACKEND):
            return adjudicate(term, cands, show)
        return adjudicate(term, cands, show, backend=backend)

    if journal is None or not cands:
        return ask()
    key = adjudication_journal.pick_key(term)
    prov = {
        "stage": "pick",
        "show": show,
        "term": term,
        "cands": adjudication_journal.digest(cands),
        "prompt": prompt_version("pick"),
        **backend_identity(backend, "pick"),
    }
    hit = journal.lookup(key, prov)
    if hit is not None:
        return hit
    adj = ask()
    journal.record(key, prov, adj)  # refuses None, "unavailable" and a local fallback's answer
    return adj


def adjudicate(term: str, cands: list[str], show: str, backend: str | None = None) -> dict | None:
    """LLM pick -> {'canonical': str, 'confidence': 'high'|'low'|'none', 'dub_note': str}. ``backend`` defaults to VERIFY_BACKEND;
    acquire passes acquire_backend().

    Raises BackendConfigError when the backend is unusable. Only the decision backend with
    VERIFY_DECISION_FALLBACK=none can return None: the call failed and the term must stay pending, not become a "no match"."""
    if not cands:
        return {"canonical": "", "confidence": "none", "dub_note": ""}
    problem = backend_problem() if backend in (None, VERIFY_BACKEND) else backend_problem(backend)
    if problem:
        raise BackendConfigError(problem)
    backend = backend or VERIFY_BACKEND
    if backend == "decision":
        import glossary_decision

        # The local fallback's answer is marked: it must never be remembered as if the decision model had given it.
        return glossary_decision.adjudicate_verify(
            term, cands, show, local=lambda: {**_adjudicate_llm(term, cands, show, local_backend()), "fallback": True}
        )  # None = left pending (a failed call with VERIFY_DECISION_FALLBACK=none)
    return _adjudicate_llm(term, cands, show, backend)


def _adjudicate_llm(term: str, cands: list[str], show: str, backend: str) -> dict:
    out = llm_chat(build_adjudication_prompt(term, cands, show), **llm_settings(backend))
    # "unavailable" = no real answer (the backend returned nothing, or nothing a JSON object could be found in). _verify
    # leaves the term pending instead of passing it to apply_results, and the journal refuses it so the next run retries.
    if not out:
        return {"canonical": "", "confidence": "none", "dub_note": "", "unavailable": True}
    parsed, decoded = parse_adjudication_checked(out)
    if not decoded:  # nothing a JSON object could be decoded from: _verify leaves it pending, never journaled
        parsed["unavailable"] = True
    return parsed


def _shape_list(names: list, phrases: list, term: str) -> list:
    """Which list a term belongs in BY SHAPE. `names` feeds glossary.correct()'s per-token
    tiers (`_TOKEN_RE` matches one token), so a multi-word string there can never match; the
    multi-word path is `phrases`, which feeds repair's term list."""
    return phrases if " " in term.strip() else names


def _whole_word(term: str, canon: str) -> bool:
    """The term's words occur in the canonical as a contiguous, whole-word run (token-wise, casefolded)."""
    if len(re.findall(r"[^\W\d_]", term)) < 2:
        return False  # a one-letter or letterless term ('D', '3') is a whole word of almost any title
    t, c = re.findall(r"\w+", term.casefold()), re.findall(r"\w+", canon.casefold())
    return bool(t) and any(c[i : i + len(t)] == t for i in range(len(c) - len(t) + 1))


def _canonical_title(title: str) -> str:
    """Strip a wiki disambiguator or subpage from a canonical spelling, reusing acquire's normalise_title."""
    from glossary_acquire import normalize_title  # call time: glossary_acquire imports this module at module scope

    return normalize_title(title)


def auto_writes(term: str, canon: str) -> bool:
    """Whether a high-confidence ``canon`` for ``term`` is WRITTEN (True) or flagged for review (False).

    By default that is glossary_acquire.is_expansion alone. is_expansion is a substring rule, so it also writes
    near-respellings: 'Usop' -> 'Usopp', 'Burn' -> 'Coburn'. VERIFY_WRITE_WHOLE_WORD (default ON; =0 restores the substring
    rule) additionally requires the term to be a whole word (token-wise, casefolded) of the canonical, which is how the
    bake-off's expansion gold is defined; anything else is flagged 'respelling-needs-review' like any non-expansion. A term
    with fewer than two letters ('D', '3', 'G-5') never passes under this guard: it is flagged for review, never lost (the
    term itself stays in the glossary and the reviewer can accept the write). 'Dr. K' has three letters and is not held
    back. Read per call."""
    # Imported at call time, NOT at module scope: glossary_acquire imports this module (a hard cycle otherwise).
    from glossary_acquire import is_expansion

    if not is_expansion(term, canon):
        return False
    return os.environ.get("VERIFY_WRITE_WHOLE_WORD", "1") == "0" or _whole_word(term, canon)


_gate_noop_logged = False


def arc_universe(gloss: dict):
    """The titles of every arc the glossary knows (casefolded), or None when the gate does not apply.

    VERIFY_ARC_GATE=1 (default off) turns the gate on; it is a NO-OP, said once in the log, for a glossary without arc titles
    (never tagged, or a show whose seasons carry no arc). The titles are stored in the glossary by tag_arcs, so applying
    results needs no network.

    The gate turns on only when the stored evidence is whole: every stored arc has a coverage record (older glossaries do not:
    run --tag-arcs again), no arc's redirect step is unfinished, and no arc of the show is missing. Missing includes an arc below
    ARC_MIN_TITLES titles (default 10) and an arc the wiki has no "<arc> Arc" page for. For One Pace that means the gate CANNOT
    turn on as things stand: `Gaimon`, `The Adventures of Buggy's Crew`, `The Adventures of the Straw Hats` and `The Trials of
    Koby-Meppo` are not arcs, and `Water Seven` is the page "Water 7 Arc". A human closes the gap per glossary, never in code:
    `arc_aliases` ({"Water Seven": "Water 7"}) names the wiki page to fetch for a season's arc, and `arc_waived` (["Gaimon"])
    lists seasons that are accepted as covered by the other arcs. Measured offline, the gate on top of nothing blocks 45 of 119
    wrong audited writes and 8 of 42 correct ones, less than the common-word guard: weigh it on top of that guard.

    Not gated: acquire's own writes (ACQUIRE_APPLY) never consult this universe; the gate covers verify's auto-writes only.

    debt: this is the 'first' use of the tags (a hard gate on auto-WRITES). The 'second' -- tag-derived confidence for
    episodes with no fansub anchor -- would also read this universe; it is deliberately not built (revisit when unanchored
    repair has a measured need for it)."""
    global _gate_noop_logged
    if os.environ.get("VERIFY_ARC_GATE") != "1":
        return None
    stored = gloss.get("arc_titles") or {}
    coverage = gloss.get("arc_coverage")
    # An arc whose season is gone is marked stale by tag_arcs and left out; a stored arc with no record at all was tagged by an
    # older version.
    stale = {a for a, c in (coverage or {}).items() if isinstance(c, dict) and c.get("stale")}
    # A whole-wiki scope holds every page verify could propose, so as evidence it would pass everything: kept out of the universe.
    whole = {a for a, c in (coverage or {}).items() if isinstance(c, dict) and c.get("rung") == "whole_wiki"}
    titles = {t.casefold() for a, ts in stored.items() if a not in stale and a not in whole for t in ts}
    coverage_ok = isinstance(coverage, dict) and all(a in coverage for a in stored)
    if titles and not coverage_ok:
        # Tagged by an older version (phase 8 recorded no coverage; its titles may come from a partial or raw-link fetch).
        if not _gate_noop_logged:
            _gate_noop_logged = True
            log("VERIFY_ARC_GATE is on but this glossary was tagged by an older version: run glossary_verify --tag-arcs again")
        return None
    unfinished = sorted(a for a, c in (coverage or {}).items() if isinstance(c, dict) and c.get("redirects") is False)
    if titles and unfinished:
        # Without the redirect targets a correct canonical (Ace -> Portgas D. Ace) is outside the universe: not trustworthy yet.
        if not _gate_noop_logged:
            _gate_noop_logged = True
            log(f"VERIFY_ARC_GATE is on but the redirect step is unfinished for: {', '.join(unfinished)}: the gate does nothing")
        return None
    floor = arc_min_titles()
    tiny = sorted(
        a
        for a, c in (coverage or {}).items()
        if isinstance(c, dict)
        and not c.get("waived")
        and not c.get("stale")
        and c.get("rung") != "whole_wiki"
        and isinstance(c.get("titles"), int)
        and c["titles"] < floor
    )
    if titles and tiny:
        # ARC_MIN_TITLES is rechecked here, against the stored counts, so changing it needs no new --tag-arcs.
        if not _gate_noop_logged:
            _gate_noop_logged = True
            log(f"VERIFY_ARC_GATE is on but these arcs have fewer than {floor} titles (ARC_MIN_TITLES): {', '.join(tiny)}")
        return None
    missing = gloss.get("arc_titles_missing") or []
    if titles and missing:
        # Partial evidence blocks names that belong only to the arcs without titles: the gate stays a no-op until every arc
        # of the show has stored titles (tag_arcs records the ones that do not in `arc_titles_missing`).
        if not _gate_noop_logged:
            _gate_noop_logged = True
            log(f"VERIFY_ARC_GATE is on but these arcs have no stored titles: {', '.join(missing)}: the gate does nothing")
        return None
    if not titles:
        if not _gate_noop_logged:
            _gate_noop_logged = True
            if whole & set(stored):
                log(
                    "VERIFY_ARC_GATE is on but this glossary has only a whole-wiki scope "
                    "(it would pass everything): the gate does nothing"
                )
            else:
                log(
                    "VERIFY_ARC_GATE is on but this glossary has no arc titles "
                    "(run glossary_verify --tag-arcs): the gate does nothing"
                )
        return None
    return titles


def _common_word_block(blocked: int) -> dict:
    """The report's common_word block: the count, plus wordlist='missing' when the configured word list could not be read."""
    import glossary

    block = {"blocked": blocked}
    if glossary.wordlist_status() == "missing":
        block["wordlist"] = "missing"
    return block


def skip_common_words() -> bool:
    """VERIFY_SKIP_COMMON_WORDS (default ON, '0' turns the common-word guard off). Read per call."""
    return os.environ.get("VERIFY_SKIP_COMMON_WORDS", "1") != "0"


def write_decision(term: str, canon: str, universe, candidates=None) -> str:
    """'write', 'respelling', 'common-word', 'not-in-arc-pages', or 'not-a-wiki-candidate'. ONE place for apply_results
    and the report's counts.

    Check order:
      1. When `candidates` (the wiki titles offered to adjudication for this term) is given, a canonical that is not
         one of them after normalisation -> 'not-a-wiki-candidate', flagged, never auto-written. This comes before
         the respelling check so a non-candidate respelling is not mislabelled as a spelling fix to review.
      2. Not an expansion (is_expansion / whole-word guard) -> 'respelling'.
      3. skip_common_words() (VERIFY_SKIP_COMMON_WORDS, default ON) AND the term is a single token AND the word list spells it
         in LOWERCASE
         (glossary.is_ordinary_word: 'castle', 'government' yes; 'Hancock', 'Rayleigh', which wamerican spells capitalised,
         no) -> 'common-word', flagged for review, nothing deleted (a reviewer's 'y' in glossary_acquire --review writes it).
         The one exception is VERIFY_COMMON_WORD_ARC_RESCUE=1 (default off, and it needs VERIFY_ARC_GATE=1: the universe
         exists only with the gate) with the canonical in the arc universe: the arc page wins and the write goes on.
         Off by default because it is measured to let back 58 of the 99 wrong writes the guard blocks.
      4. VERIFY_ARC_GATE=1 AND canonical not in the arc universe -> 'not-in-arc-pages'.
      5. Otherwise -> 'write'."""
    canon = _canonical_title(canon)
    if candidates is not None:
        allowed = {_canonical_title(c) for c in candidates if isinstance(c, str)}
        if canon not in allowed:
            return "not-a-wiki-candidate"
    if not auto_writes(term, canon):
        return "respelling"
    # Common-word guard (default on, VERIFY_SKIP_COMMON_WORDS=0 turns it off).
    if skip_common_words() and " " not in term.strip():
        import glossary

        if glossary.is_ordinary_word(term):
            rescued = (
                os.environ.get("VERIFY_COMMON_WORD_ARC_RESCUE") == "1" and universe is not None and canon.casefold() in universe
            )
            if not rescued:
                return "common-word"
    if universe is not None and canon.casefold() not in universe:
        return "not-in-arc-pages"
    return "write"


BLOCKED_EXPANSION_KINDS = ("common-word", "not-in-arc-pages", "expansion-guarded")


def queue_blocked_expansions() -> bool:
    """VERIFY_QUEUE_BLOCKED_EXPANSIONS (default '1', the legacy behaviour): whether an EXPANSION that a write guard
    blocked is put in the review queue. '0' leaves it out: it is still recorded in `verified` and counted in the report
    (`blocked_expansions`, by reason), because expansions are additive (the short form always stays), so skipping a
    correct one costs almost nothing, and measured on audited writes ~75% of what the guards send to review is wrong. A
    real RESPELLING (a canonical that is not an expansion of the term, the kind that can corrupt a name) is always
    queued. Read per call."""
    return os.environ.get("VERIFY_QUEUE_BLOCKED_EXPANSIONS", "1") != "0"


def blocked_kind(term: str, canon: str, decision: str) -> str:
    """What a non-write decision is, for VERIFY_QUEUE_BLOCKED_EXPANSIONS=0: 'common-word', 'not-in-arc-pages' or
    'expansion-guarded' (is_expansion says yes but the whole-word guard refused: 'D' -> 'Monkey D. Luffy'; flagged under the
    legacy reason respelling-needs-review while the queue is on) are DROPPABLE only when the canonical has MORE tokens than the
    term, i.e. a name part was added and the short form stays. A canonical with the same number of tokens ('Usop' -> 'Usopp',
    'Burn' -> 'Coburn') is a spelling fix whatever is_expansion says: it is 'respelling' and always queued, because dropping it
    means the correct spelling is never offered. Only the droppable kinds are returned as themselves."""
    longer = len(canon.split()) > len(term.split())
    if decision == "respelling":
        from glossary_acquire import is_expansion

        return "expansion-guarded" if longer and is_expansion(term, canon) else "respelling"
    return decision if longer else "respelling"


def queue_no_match() -> bool:
    """VERIFY_QUEUE_NO_MATCH (default '0'; '1' is the legacy behaviour): whether a term the model found NO candidate for is put in
    the review queue (`flagged`). '0' (the default) leaves it out: it is still recorded in `verified` and counted in the report
    (`no_match`), but a human has no candidate to accept or reject, so queueing it only buries the entries that carry a
    decision (measured on a One Pace rebuild: 578 of 687 flags). Entries already stored stay as they are. Read per call."""
    return os.environ.get("VERIFY_QUEUE_NO_MATCH", "0") == "1"


def is_no_match(adj) -> bool:
    """The adjudication apply_results would flag 'no-match' (not a high confidence answer, and not low-with-a-candidate)."""
    adj, _bad = clean_adjudication(adj)
    conf, canon = adj["confidence"], _canonical_title(adj["canonical"])
    return (conf != "high" or not canon) and not (conf == "low" and canon)


def _blocked_report(changed, results, universe, candidates=None) -> dict:
    """The report's blocked_expansions fields: only while VERIFY_QUEUE_BLOCKED_EXPANSIONS=0 (the default report is unchanged)."""
    if queue_blocked_expansions():
        return {}
    kinds = [
        blocked_kind(t, _canonical_title(results[t]["canonical"]), d)
        for t in changed
        if (d := write_decision(t, results[t]["canonical"], universe, None if candidates is None else candidates.get(t, [])))
        != "write"
    ]
    by_reason = {k: kinds.count(k) for k in BLOCKED_EXPANSION_KINDS if kinds.count(k)}
    return {"blocked_expansions": sum(by_reason.values()), "blocked_expansions_by_reason": by_reason}


def clean_adjudication(adj) -> tuple[dict, bool]:
    """(a well-formed {'canonical': str, 'confidence': 'high'|'low'|'none'}, whether anything had to be repaired).

    A backend, a monkeypatch or a future parser can hand apply_results a list, a string, None, or a dict whose canonical is not
    a string. None of that may write a name or crash the run: it becomes a no-match (and is counted). An unknown confidence word
    becomes 'low', as parse_adjudication_checked does. dub_note and other fields are dropped; nothing downstream reads them."""
    if not isinstance(adj, dict):
        return {"canonical": "", "confidence": "none"}, adj is not None
    canon, conf = adj.get("canonical", ""), adj.get("confidence", "none")
    bad = False
    if canon is None:
        canon = ""
    elif not isinstance(canon, str):
        canon, bad = "", True
    if isinstance(conf, str):
        conf = conf.strip().lower()
        if conf not in ("high", "low", "none"):
            conf, bad = "low", True
    else:
        conf, bad = "none", True
    if bad and not canon:
        conf = "none"
    return {"canonical": canon, "confidence": conf}, bad


def apply_results(gloss: dict, results: dict, candidates=None) -> dict:
    """Apply per-term adjudications. Pure; preserves unknown fields (curated hard_fixes,
    initial_prompt, wiki, …) by deep-copying the input.

    NEVER REPLACES A TERM IN PLACE. Until 2026-08-21 a high-confidence canonical was written
    over the existing entry (`lst[i] = canon`). That deleted 17 names and 6 phrases from the
    live One Pace glossary -- `Doflamingo`, `Hancock`, `Lucci`, `Rayleigh`, `Kaido`,
    `Trafalgar` and more -- leaving them only in `verified`, which nothing reads at runtime.
    The short form is what the fuzzy and Metaphone tiers match a mishear against; the long
    canonical is what the repair LLM needs. They are not alternatives.

    So the original term ALWAYS survives, and the canonical is handled by kind:

      EXPANSION  (`Doflamingo` -> `Donquixote Doflamingo`): the same entity written longer.
                 Added alongside, routed by shape. Additive and safe -- worst case is one
                 unused phrase, never a lost correction.
      RESPELLING (`Raftel` -> `Ratel`, `Jabra` -> `Jabari`): different letters for what may
                 be a different entity. This is the class that goes wrong, so it is never
                 auto-applied -- it is flagged for `glossary_acquire.py --review`.

    That split is measured, not assumed. Over the 12 canonicals the 2026-08-21 verify run
    produced for One Pace, judged against the dub: every one of the four WRONG respellings
    (`Arabasta`, `Ratel`, `Jabari`, and `Kaidou`'s wiki-over-dub form) is a respelling, and
    six of six correct expansions are expansions. Auto-applying respellings had a measured
    error rate above half.

    A corpus-corroboration guard was designed and REJECTED for this: scored against the real
    463-episode transcript corpus it lands 2 of 8, and it fails toward APPLYing wrong names
    (`Arabasta` outnumbers `Alabasta` 108 to 35 in the transcripts). The corpus is Whisper's
    own output, so it votes for its own mishearing. See
    docs/superpowers/specs/2026-08-21-glossary-integrity-design.md.

    #384: every canonical is normalised (a raw wiki disambiguator or subpage is stripped), and when `candidates` (the
    offered wiki titles per term, as _verify passes) is given, a high-confidence canonical that is not one of them is
    flagged 'not-a-wiki-candidate' rather than written."""
    g = json.loads(json.dumps(gloss))
    names, phrases = g.setdefault("names", []), g.setdefault("phrases", [])
    verified = set(g.get("verified", []))
    flagged = dict(g.get("flagged", {}))
    universe = arc_universe(gloss)
    for term, adj in results.items():
        verified.add(term)
        adj, _bad = clean_adjudication(adj)
        canon = _canonical_title(adj["canonical"])
        conf = adj["confidence"]
        # NOTE (Sol F13, kept on purpose): a high-confidence answer that AFFIRMS the term (canon == term) takes neither branch
        # below, so an earlier flag for it (copied from `flagged` above) stays in the review queue. Clearing it would let a fresh
        # model answer erase evidence another stage or an earlier run put there; see the CHANGELOG note.
        if conf == "high" and canon and canon != term:
            term_candidates = None if candidates is None else candidates.get(term, [])
            decision = write_decision(term, canon, universe, term_candidates)
            if decision == "write":
                dest = _shape_list(names, phrases, canon)
                if canon not in dest:
                    dest.append(canon)  # ADD -- the term itself is left in place
            elif blocked_kind(term, canon, decision) in BLOCKED_EXPANSION_KINDS and not queue_blocked_expansions():
                pass  # VERIFY_QUEUE_BLOCKED_EXPANSIONS=0: verified and counted, not queued (the short form stays either way)
            else:
                flagged[term] = {
                    "reason": "respelling-needs-review" if decision == "respelling" else decision,
                    "canonical": canon,
                }
        elif conf != "high" or not canon:
            if conf == "low" and canon:
                # A candidate to accept or reject: a decision, so it keeps the candidate (older files hold the bare string).
                flagged[term] = {"reason": "low-confidence", "canonical": canon}
            elif queue_no_match():
                flagged[term] = "no-match"
            # else VERIFY_QUEUE_NO_MATCH=0: the term is verified and counted, but there is nothing to accept or reject
    g["verified"] = sorted(verified)
    if flagged:
        g["flagged"] = flagged
    return g


def _clean_title(title: str) -> str:
    return re.sub(r"\s*\(\d{4}\)|\s*\{[^}]*\}", "", title).strip()


def wiki_candidates(title: str) -> list[str]:
    """Candidate Fandom api.php URLs derived from a (messy) show title, best first."""
    t = _clean_title(title).lower()
    slug = re.sub(r"[^a-z0-9]", "", t)
    hyph = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    first = (t.split() or [slug])[0]
    out: list[str] = []
    for s in (slug, hyph, first):
        api = f"https://{s}.fandom.com/api.php"
        if s and api not in out:
            out.append(api)
    return out


DEFAULT_WIKI_HOST_ALLOW = (".fandom.com", "fandom.com", "bulbapedia.bulbagarden.net")


def _wiki_host_policy() -> tuple[bool, list[str]]:
    """(wildcard, allowed_suffixes) from WIKI_HOST_ALLOW, read per call.

    Unset/empty keeps origin/main's allowlist (fandom.com, bulbapedia.bulbagarden.net); other comma-separated entries are
    added the same way origin/main added them. A `*` entry opts into any public https MediaWiki host (wildcard), which the
    fetch layer resolves and vets and pins the connection to the checked address."""
    raw = os.environ.get("WIKI_HOST_ALLOW", "")
    entries = [e.strip().lower() for e in raw.split(",") if e.strip()]
    if "*" in entries:
        return True, []
    return False, [*DEFAULT_WIKI_HOST_ALLOW, *entries]


def _host_allowed(host: str, allowed: list[str]) -> bool:
    for a in allowed:
        if host == a or host.endswith(a if a.startswith(".") else "." + a):
            return True
    return False


_IPV4_LEGACY_RE = re.compile(r"(0x[0-9a-f]*|[0-9]+)(\.(0x[0-9a-f]*|[0-9]+))*")


def _is_ip_literal(host: str) -> bool:
    h = host.strip("[]").rstrip(".").lower()
    try:
        ipaddress.ip_address(h)
        return True
    except ValueError:
        pass
    return bool(_IPV4_LEGACY_RE.fullmatch(h))


def _wiki_url_problem(url: str, schemes: tuple = ("https",)) -> str:
    """Why ``url`` may not be a wiki URL, or "" when it may: a scheme in ``schemes`` (compared case-insensitively;
    urllib is case-insensitive too, so FILE:///x must not slip past a case-sensitive check), a host, no userinfo, https on
    port 443 only, no IP-literal host (public literals included), and not an internal/link-local host. Does not require an
    api.php path -- normalize_api normalizes page URLs with this check."""
    try:
        parts = urllib.parse.urlsplit((url or "").strip())
        host = parts.hostname
    except ValueError:
        return "unparseable url"
    scheme = parts.scheme.lower()
    if scheme not in schemes:
        return f"scheme {parts.scheme!r} is not allowed"
    if not host:
        return "no host"
    if "@" in parts.netloc:
        return "credentials in the url"
    try:
        port = parts.port
    except ValueError:
        return "unparseable port"
    if scheme == "https" and port not in (None, 443):
        return f"port {port} is not allowed (https must use port 443)"
    if _is_ip_literal(host):
        return f"ip-literal wiki host {host!r} is not allowed"
    return _internal_host(host)


def _wiki_fetch_problem(url: str, schemes: tuple = ("https",)) -> str:
    """Everything a wiki fetch (initial URL and every redirect hop) must satisfy: _wiki_url_problem, a MediaWiki
    ``api.php`` path, and (unless WIKI_HOST_ALLOW=*) a host on the allowlist.

    Plain HTTP (only reachable with the WIKI_ALLOW_HTTP=1 test switch) is refused in WIKI_HOST_ALLOW=* mode: a vetted
    public hostname is fetched only through the pinned HTTPS connection, never through urllib's unpinned HTTP handler.
    A literal loopback host is the only exception (it is still refused below by _internal_host/_is_ip_literal unless a
    test explicitly stubs those)."""
    problem = _wiki_url_problem(url, schemes)
    if problem:
        return problem
    parts = urllib.parse.urlsplit((url or "").strip())
    if parts.scheme.lower() == "http" and _wiki_host_policy()[0] and not _is_loopback_name(parts.hostname or ""):
        return "plain http is not allowed in WIKI_HOST_ALLOW=* mode"
    if not _API_SUFFIX_RE.search(parts.path or ""):
        return "wiki url must point at a MediaWiki api.php endpoint"
    host = (parts.hostname or "").rstrip(".").lower()
    wildcard, allowed = _wiki_host_policy()
    if not wildcard and not _host_allowed(host, allowed):
        return f"disallowed wiki host {host!r} (not in WIKI_HOST_ALLOW)"
    return ""


def _internal_host(host: str) -> str:
    """Why ``host`` is an internal address, or "". Literal names and IPs only (no DNS lookup): localhost and any private,
    loopback, link-local, reserved, multicast or unspecified IP, so a wiki value or a redirect cannot aim the fetch at the
    machine or its network."""
    host = host.strip("[]").rstrip(".").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return "internal host"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is None and _IPV4_LEGACY_RE.fullmatch(host):
        # Legacy IPv4 spellings the resolver accepts (2130706433, 127.1, 0177.0.0.1, 0x7f000001): parse them as it would.
        try:
            ip = ipaddress.IPv4Address(socket.inet_aton(host))
        except OSError:
            return "internal host"  # all digits but not an address, so not a public name either
    if ip is None:
        return ""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return "" if ip.is_global and not ip.is_multicast else "internal host"


def _resolve_host(host: str, port: int = 443) -> list[str]:
    """Resolve ``host`` to its IPv4/IPv6 address strings (seam for tests)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addrs: list[str] = []
    for info in infos:
        addr = info[4][0]
        if addr not in addrs:
            addrs.append(addr)
    return addrs


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """False for private, loopback, link-local, CGNAT, multicast, reserved, unspecified and IPv4-mapped forms of those."""
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return bool(ip.is_global) and not (
        ip.is_multicast or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified
    )


def _vet_host(host: str) -> str:
    """Resolve ``host`` once and reject it if ANY resolved address is non-public; return the address to connect to.

    Used in WIKI_HOST_ALLOW=* mode; the returned IP is what the pinned HTTPS connection uses, so a later DNS answer cannot
    redirect the connection (no TOCTOU / rebinding)."""
    h = host.strip("[]").rstrip(".").lower()
    if not h or h == "localhost" or h.endswith(".localhost") or _is_ip_literal(h):
        raise ValueError(f"disallowed wiki host {host!r}")
    try:
        addrs = _resolve_host(h, 443)
    except OSError as e:
        raise ValueError(f"wiki host {host!r} did not resolve: {e}") from None
    if not addrs:
        raise ValueError(f"wiki host {host!r} did not resolve")
    for addr in addrs:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            raise ValueError(f"wiki host {host!r} resolved to an invalid address") from None
        if not _is_public_ip(ip):
            raise ValueError(f"wiki host {host!r} resolves to a non-public address")
    return addrs[0]


_API_SUFFIX_RE = re.compile(r"(?:^|/)api\.php$", re.IGNORECASE)


def normalize_api(url: str) -> str | None:
    """Reduce any wiki URL to its MediaWiki api base; None for anything that is not an http(s) URL with a host and no
    credentials (file://, ftp://, javascript:, a bare word): resolve_wiki then finds no wiki. http is accepted here and refused
    at fetch time unless WIKI_ALLOW_HTTP=1, so a config naming it fails in one place.

    A path that already ENDS in api.php is kept: a plain MediaWiki does not necessarily serve the api at the host root
    (Wikipedia and Bulbapedia use /w/api.php), and reducing those to <host>/api.php would 404 on a valid config.
    Every other path (/wiki/Spandam, /w/index.php) is dropped, as before."""
    if _wiki_url_problem(url, ("https", "http")):
        return None
    parts = urllib.parse.urlsplit(url.strip())
    base = f"{parts.scheme.lower()}://{parts.netloc}".rstrip("/")
    path = parts.path or ""
    if _API_SUFFIX_RE.search(path):
        return base + path
    return base + "/api.php"


def allpages_url(api: str, apcontinue: str | None = None) -> str:
    u = api + "?action=query&list=allpages&apnamespace=0&aplimit=500&apfilterredir=nonredirects&format=json"
    if apcontinue:
        u += "&apcontinue=" + urllib.parse.quote(apcontinue)
    return u


def parse_allpages(resp: dict) -> tuple[list[str], str | None]:
    """Titles and continuation from an allpages reply. Any API error or malformed shape raises ValueError so a partial
    pagination can never be mistaken for the complete wiki index."""
    if not isinstance(resp, dict) or "error" in resp:
        raise ValueError("malformed allpages response")
    query = resp.get("query")
    if not isinstance(query, dict):
        raise ValueError("malformed allpages response: no query")
    pages = query.get("allpages", [])
    if not isinstance(pages, list):
        raise ValueError("malformed allpages response: allpages is not a list")
    titles: list[str] = []
    for page in pages:
        if not isinstance(page, dict) or not isinstance(page.get("title"), str):
            raise ValueError("malformed allpages response: page without a title")
        titles.append(page["title"])
    cont = resp.get("continue", {})
    if cont is None:
        cont = {}
    if not isinstance(cont, dict):
        raise ValueError("malformed allpages response: continue is not an object")
    apcontinue = cont.get("apcontinue")
    if apcontinue is not None and not isinstance(apcontinue, str):
        raise ValueError("malformed allpages response: apcontinue is not a string")
    return titles, apcontinue


def _is_loopback_name(host: str) -> bool:
    h = (host or "").strip("[]").rstrip(".").lower()
    if h == "localhost" or h.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(h).is_loopback
    except ValueError:
        return False


def _wiki_schemes() -> tuple:
    """Allowed fetch schemes. WIKI_ALLOW_HTTP=1 is a test-only switch: plain HTTP is accepted only for a literal
    loopback host or an explicitly allowlisted test host; _wiki_fetch_problem refuses plain HTTP for every vetted
    public hostname in WIKI_HOST_ALLOW=* mode, including redirect hops, so it can never bypass the pinned connection."""
    return ("https", "http") if os.environ.get("WIKI_ALLOW_HTTP") == "1" else ("https",)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPSConnection that connects to a pre-vetted IP, with SNI, the Host header and certificate verification kept on
    the hostname (WIKI_HOST_ALLOW=* mode)."""

    def __init__(self, host, *args, pinned_ip: str | None = None, **kwargs):
        self._pinned_ip = pinned_ip
        super().__init__(host, *args, **kwargs)

    def connect(self):
        if not self._pinned_ip:
            return super().connect()
        self.sock = socket.create_connection((self._pinned_ip, self.port), self.timeout, self.source_address)
        try:
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self.host)
        except Exception:
            self.sock.close()
            self.sock = None
            raise


class _WikiHTTPSHandler(urllib.request.HTTPSHandler):
    """urllib HTTPS handler whose connection is pinned to the vetted IP in wildcard mode."""

    def https_open(self, req):
        vetted = getattr(req, "_wiki_vetted_ip", None)
        if vetted is None:
            wildcard, _ = _wiki_host_policy()
            if wildcard:
                vetted = _vet_host(urllib.parse.urlsplit(req.full_url).hostname or "")
        if vetted is not None:
            return self.do_open(
                lambda host, **kw: _PinnedHTTPSConnection(host, pinned_ip=vetted, **kw),
                req,
                context=self._context,
            )
        return super().https_open(req)


class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to a URL that _wiki_fetch_problem accepts (scheme, port 443, no userinfo/IP literal,
    api.php path, allowlist), so an https -> http / ftp / disallowed-host redirect never leaves the machine (urllib would
    follow it and only the final geturl() check would refuse the already-made request). In WIKI_HOST_ALLOW=* mode the
    redirect hostname is resolved and vetted too. Raises ValueError, which callers of _http_json already swallow."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        problem = _wiki_fetch_problem(newurl, _wiki_schemes())
        if problem:
            raise ValueError(f"refused wiki url: redirect to {problem}")
        newreq = super().redirect_request(req, fp, code, msg, headers, newurl)
        if newreq is not None:
            wildcard, _ = _wiki_host_policy()
            if wildcard:
                newreq._wiki_vetted_ip = _vet_host(urllib.parse.urlsplit(newurl).hostname or "")
        return newreq


def _urlopen(req, timeout=None):
    """urlopen with the guarded redirect handler (one seam for tests). In WIKI_HOST_ALLOW=* mode the opener also
    disables proxy env handlers with ProxyHandler({}) so HTTP(S)_PROXY can never rewrite the host or tunnel away from
    the pinned destination; in default/allowlist mode the default urllib proxy handling is kept, as before."""
    if _wiki_host_policy()[0]:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}), _GuardedRedirect, _WikiHTTPSHandler()).open(
            req, timeout=timeout
        )
    return urllib.request.build_opener(_GuardedRedirect).open(req, timeout=timeout)


def _http_json(url: str) -> dict:
    """GET ``url`` as JSON. https only, port 443 (http with WIKI_ALLOW_HTTP=1, for tests, and never for a vetted
    public hostname in WIKI_HOST_ALLOW=* mode): a wiki value from a glossary or an override must not reach urlopen as
    file:// or ftp://. Raises ValueError for a refused URL (callers already swallow any exception), and for a response
    that ended up on a scheme that is not allowed (a redirect). In WIKI_HOST_ALLOW=* mode the hostname is resolved,
    every address vetted, and the vetted IP pinned on the request for the HTTPS connection."""
    problem = _wiki_fetch_problem(url, _wiki_schemes())
    if problem:
        raise ValueError(f"refused wiki url: {problem}")
    req = urllib.request.Request(url, headers={"User-Agent": "DubTitlerr-glossary-verify"})
    wildcard, _ = _wiki_host_policy()
    if wildcard:
        try:
            req._wiki_vetted_ip = _vet_host(urllib.parse.urlsplit(url).hostname or "")
        except ValueError as e:
            raise ValueError(f"refused wiki url: {e}") from None
    with _urlopen(req, timeout=HTTP_TIMEOUT) as r:
        final = r.geturl() if hasattr(r, "geturl") else url
        if _wiki_fetch_problem(final, _wiki_schemes()):
            raise ValueError("refused wiki url: redirected to a scheme that is not allowed")
        return json.loads(r.read())


def resolve_wiki(title: str, override: str | None = None) -> str | None:
    """Resolve the show's Fandom MediaWiki API base (override wins; else probe candidates)."""
    if override:
        return normalize_api(override)  # None for a file:// / ftp:// / garbage value: no wiki
    for api in wiki_candidates(title):
        try:
            j = _http_json(api + "?action=query&meta=siteinfo&format=json")
            if j.get("query", {}).get("general"):
                return api
        except Exception:
            continue
    return None


def arc_categories_checked(wiki_api: str, arc: str) -> tuple[list[str], bool]:
    """Category pages that scope an arc, DISCOVERED rather than guessed, and whether the search itself succeeded.

    S-2. Arc category naming is not uniform and cannot be derived from the arc name:
    measured 2026-08-26 on the One Piece wiki, `Category:Dressrosa Arc` does not exist,
    while `Dressrosa Residents`, `Dressrosa Locations` and `Dressrosa Saga Antagonists` do.
    A search of namespace 14 finds whatever that wiki actually calls them.

    Non-canon categories are excluded: this feeds canonical spellings, and `Non-Canon
    Dressrosa Residents` is exactly the material that must not become one.

    The list is [] on any failure; the flag is what tells a FAILED search from the [S-7] signal -- a `season.nfo` title that
    is not an arc at all (`Gaimon` is a character) finds no arc categories, and the caller must degrade rather than tag from
    some unrelated page's cast."""
    arc = wiki_arc_name(arc)
    url = wiki_api + "?action=query&list=search&srnamespace=14&srlimit=25&format=json&srsearch=" + urllib.parse.quote(arc)
    try:
        resp = _http_json(url)
    except Exception:
        return [], False
    out = []
    for hit in resp.get("query", {}).get("search", []):
        title = hit.get("title", "")
        low = title.lower()
        if "non-canon" in low:
            continue
        # Episode/Chapter/Volume categories hold NUMBERED PAGES, not names. Measured
        # 2026-08-26: including `Dressrosa Arc Episodes` and `Arc Chapters` took the union
        # from 96 entries to 294, the excess being `Episode 629`-shaped noise.
        if any(w in low for w in ("episode", "chapter", "volume")):
            continue
        if arc.lower() in low:
            out.append(title)
    return out, True


_LINK_NAMESPACES = frozenset(
    "category file image media template help special user talk project portal forum blog thread board w wikipedia wikia c".split()
)


def _extract_links(wt: str, normalise: bool = False) -> set[str]:
    """[[...]] links from wikitext, templates/refs stripped, non-entity links dropped
    (Category:/File:/Image:/w: namespaces, lowercase-first, bare Chapter/Episode/Volume
    N). Shared by arc_page_links_checked (whole page) and plot_section_links (one section) so
    the filter cannot drift between them.

    ``normalise`` (the ARC stage only; plot_section_links keeps the old filter so acquire's per-episode admission is
    unchanged) turns a link into the page title MediaWiki would open: a ``#fragment`` is dropped ([[Trafalgar Law#Wano|Law]] ->
    Trafalgar Law), ``_`` is a space, the first letter is upper-cased instead of dropping a lowercase-first link
    ([[whitebeard]] -> Whitebeard), and links into other namespaces/interwikis are dropped by name. The verify gate compares
    these titles with verify's own canonicals (wiki page titles), so the stored form must be the title form."""
    for _ in range(4):  # nested templates
        wt = re.sub(r"\{\{[^{}]*\}\}", " ", wt)
    wt = re.sub(r"<ref[^>]*>.*?</ref>", " ", wt, flags=re.S)
    wt = re.sub(r"<[^>]+>", " ", wt)
    out = set()
    pattern = r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|[^\]]*)?\]\]" if normalise else r"\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]"
    for link in re.findall(pattern, wt):
        link = link.strip()
        if normalise:
            link = re.sub(r"\s+", " ", link.replace("_", " ")).strip()
            if link.partition(":")[0].strip().lower() in _LINK_NAMESPACES and ":" in link:
                continue
            link = link[:1].upper() + link[1:]
        if not link or link[:1].islower():
            continue
        if link.startswith(("Category:", "File:", "Image:", "w:")):
            continue
        if re.match(r"^(Chapter|Episode|Volume)\s+\d+$", link):
            continue
        out.add(link)
    return out


# Longer/more specific alternatives first so e.g. "Plot Details" is matched as itself
# rather than the engine settling for a partial "Plot" attempt that then fails the
# trailing \s*== and backtracks anyway -- correct either order, but this is the clearer one.
_PLOT_SECTION_RE = re.compile(
    r"==\s*(?:Plot Details|Short Summary|Long Summary|Plot|Synopsis|Summary)\s*==(.*?)(?=\n==[^=]|\Z)",
    re.S | re.I,
)


def plot_section_links(wikitext: str) -> set[str]:
    """Entity links from a wiki EPISODE page's plot/summary section(s) -- the per-episode
    candidate primitive [S-2]. Measured 2026-08-29 on SAO's wiki (==Plot==): 26-30 correct
    links per episode versus 1,281+ franchise-wide, zero navbox pollution.

    Different wikis use different headings for the same content, discovered 2026-09-01
    testing per-episode-acquire against real library data: One Piece Fandom uses "Short
    Summary"/"Long Summary" (the latter usually an unpopulated {{Empty section}} stub, not
    "Plot" at all) -- its OWN primary target show, silently inert until this fix. Jujutsu
    Kaisen uses "Plot Details". Spy x Family and My Hero Academia use "Synopsis"/"Summary"
    with no "Plot" heading. Every matching heading on the page is unioned rather than only
    the first: Cowboy Bebop's wiki populates both "Plot" and "Synopsis" with distinct real
    content on the same page, and an empty/stub section like {{Empty section}} naturally
    extracts to no links via _extract_links's own template-strip, so it costs nothing to
    include it in the union. Pure/no network; the caller supplies wikitext already fetched."""
    links: set[str] = set()
    for m in _PLOT_SECTION_RE.finditer(wikitext):
        links |= _extract_links(m.group(1))
    return links


def resolve_redirects(wiki_api: str, titles: set[str]) -> set[str]:
    """Both redirect directions in one MediaWiki call per chunk of <=50 titles [S-3]:
    an input title that is itself a redirect resolves to its target (query.redirects),
    and other pages redirecting TO a resolved target are pulled in too (each page's
    own "redirects" list) -- 'Kirito' linked in prose resolves to 'Kirigaya Kazuto',
    and 'Kirigaya Kazuto' linked directly still admits 'Kirito' as an alias. Fails
    open to the unresolved input set on any error -- never drops a title outright."""
    if not titles:
        return set()
    out = set(titles)
    items = sorted(titles)
    for i in range(0, len(items), 50):
        chunk = items[i : i + 50]
        url = (
            wiki_api
            + "?action=query&redirects=1&prop=redirects&rdlimit=500&format=json&titles="
            + urllib.parse.quote("|".join(chunk))
        )
        try:
            resp = _http_json(url)
        except Exception:
            continue  # this chunk's titles stay unresolved, already in `out`
        q = resp.get("query", {})
        for r in q.get("redirects", []):
            frm, to = r.get("from"), r.get("to")
            if frm and to:
                out.discard(frm)
                out.add(to)
        for page in q.get("pages", {}).values():
            title = page.get("title")
            if not title:
                continue
            out.add(title)
            for inc in page.get("redirects", []):
                inc_title = inc.get("title")
                if inc_title:
                    out.add(inc_title)
    return out


def fetch_episode_titles(wiki_api: str, show_key: str, page_title: str) -> list[str]:
    """Cached Plot-section entity titles for one wiki episode page [S-4]. One JSON
    cache file per SHOW (not per page), each page entry independently WIKI_TTL-gated
    -- mirrors fetch_titles' TTL-file pattern, not acquire_cache's token-verdict
    cache. Only positive results are cached, mirroring fetch_titles' own asymmetry:
    a missing page is retried every call rather than cached empty forever."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = os.path.join(CACHE_DIR, re.sub(r"[^A-Za-z0-9]+", "_", show_key) + "_episodes.json")
    try:
        doc = json.load(open(cache_path))
    except (OSError, ValueError):
        doc = {}
    pages = doc.get("pages", {}) if doc.get("api") == wiki_api else {}
    entry = pages.get(page_title)
    if entry and (time.time() - entry.get("fetched_at", 0)) < WIKI_TTL:
        return entry["titles"]
    url = wiki_api + "?action=parse&prop=wikitext&format=json&page=" + urllib.parse.quote(page_title)
    try:
        wt = _http_json(url)["parse"]["wikitext"]["*"]
    except Exception:
        return []
    titles = sorted(resolve_redirects(wiki_api, plot_section_links(wt)))
    if titles:
        pages[page_title] = {"fetched_at": time.time(), "titles": titles}
        common.write_json_atomic(cache_path, {"api": wiki_api, "pages": pages})
    return titles


def episode_page_titles(wiki_api: str, show_key: str, page_titles: list[str]) -> tuple[set[str], list[str], list[str]]:
    """Union Plot-section titles across several wiki pages, reporting which pages
    resolved and which didn't [S-5] -- the split S-13's partial-mapping status
    needs, without a second pass over the same pages."""
    union: set[str] = set()
    resolved: list[str] = []
    failed: list[str] = []
    for title in page_titles:
        titles = fetch_episode_titles(wiki_api, show_key, title)
        if titles:
            union |= set(titles)
            resolved.append(title)
        else:
            failed.append(title)
    return union, resolved, failed


def arc_page_links_checked(wiki_api: str, arc: str) -> tuple[set[str], bool]:
    """Entities linked from the arc page's PROSE, and whether the page was read.

    The primary arc source, because categories provably miss the leads: measured
    2026-08-26, neither `Rebecca` nor `Kyros` -- the arc's two most-mentioned characters --
    appears in any `Dressrosa *` category. Rebecca is filed under `Riku Family` and
    `Former Princesses`, which no arc-name search can reach.

    Read from the wikitext with templates and refs stripped, NOT from `prop=links`: that
    API returns the page's navboxes too, which on this wiki means 500 alphabetical
    franchise-wide entries (`100% Island`, `Abdullah`, ...) and is unusable as an arc
    signal. Verified 2026-08-26.

    Links are normalised to page titles (see _extract_links). A page that does not exist (the API's `missingtitle`) is a
    COMPLETE empty answer; any other failure is not, and the flag says so. Never raises; this runs inside the sweep."""
    url = wiki_api + "?action=parse&prop=wikitext&format=json&page=" + urllib.parse.quote(wiki_arc_name(arc) + " Arc")
    # ONLY the "<arc> Arc" page. Falling back to the bare title resolves a page that is not
    # an arc at all and harvests its links: measured 2026-08-26, `Gaimon` -- a season.nfo
    # title that names a CHARACTER -- returned 48 entities that way, which [S-7] requires be
    # treated as no resolution rather than a plausible-looking cast.
    try:
        resp = _http_json(url)
    except Exception:
        return set(), False
    try:
        wt = resp["parse"]["wikitext"]["*"]
    except (KeyError, TypeError):
        missing = isinstance(resp, dict) and (resp.get("error") or {}).get("code") == "missingtitle"
        return set(), bool(missing)
    return _extract_links(wt, normalise=True), True


CATEGORY_PAGE_CAP = 6  # pages of 500 per category (3,000 titles), far above the 96 measured for Dressrosa


def fetch_arc_titles_checked(wiki_api: str, arc: str) -> tuple[set[str], bool]:
    """(titles, complete): every ns0 page belonging to an arc, unioned across its categories, and whether the fetch was whole.

    COMPLETE means the arc page was read (or does not exist), the category search succeeded, and every category was listed to
    its end: no request failed and no listing was cut at CATEGORY_PAGE_CAP. A partial result is returned for logging but must
    never be cached or stored -- it would stay the show's universe for a whole cache TTL and block every name it missed.

    Members come back paged, so continuation is followed -- a truncated union would silently under-tag an arc, which is worse
    than not tagging it at all because the gap would be invisible. Never raises: this runs inside the sweep."""
    titles, complete = arc_page_links_checked(wiki_api, arc)
    cats, ok = arc_categories_checked(wiki_api, arc)
    complete = complete and ok
    for cat in cats:
        cont = None
        for page in range(CATEGORY_PAGE_CAP):
            url = (
                wiki_api
                + "?action=query&list=categorymembers&cmnamespace=0&cmlimit=500&format=json&cmtitle="
                + urllib.parse.quote(cat)
            )
            if cont:
                url += "&cmcontinue=" + urllib.parse.quote(cont)
            try:
                resp = _http_json(url)
            except Exception:
                complete = False
                break
            titles |= {m["title"] for m in resp.get("query", {}).get("categorymembers", [])}
            cont = resp.get("continue", {}).get("cmcontinue")
            if not cont:
                break
            if page == CATEGORY_PAGE_CAP - 1:
                complete = False  # still more to list: truncated
    return titles, complete


REDIRECT_MAX_CHUNKS = 20  # 50 titles per call: an arc beyond 1,000 links leaves the rest unresolved rather than looping


def redirect_targets(wiki_api: str, titles) -> tuple[dict[str, str], bool]:
    """({title: redirect target}, complete) for the titles that are redirects: one call per chunk of <=50, at most
    REDIRECT_MAX_CHUNKS. A chunk that fails or answers with an API error is skipped and the flag turns False; so does a title list
    longer than the cap reads. The caller keeps the plain titles either way."""
    items = sorted(titles)
    out: dict[str, str] = {}
    complete = len(items) <= REDIRECT_MAX_CHUNKS * 50
    for k in range(0, min(len(items), REDIRECT_MAX_CHUNKS * 50), 50):
        url = wiki_api + "?action=query&redirects=1&format=json&titles=" + urllib.parse.quote("|".join(items[k : k + 50]))
        try:
            resp = _http_json(url)
        except Exception:
            complete = False
            continue
        # A MediaWiki API error arrives as HTTP 200 with an `error` object and no `query`: that chunk did not come back, whatever
        # an empty redirect list would have meant. A reply that is not an object, or whose `query` is not one, is malformed too.
        # (A reply with a query and no `redirects` is the valid "nothing redirects".)
        query = resp.get("query", {}) if isinstance(resp, dict) and "error" not in resp else None
        if not isinstance(query, dict):
            complete = False
            continue
        for r in query.get("redirects", []):
            if r.get("from") and r.get("to"):
                out[r["from"]] = r["to"]
    return out, complete


def _wiki_cache_path(show_key: str) -> str:
    """Where fetch_titles keeps a show's wiki index (same filename rule the bake-off mirrors)."""
    return os.path.join(CACHE_DIR, re.sub(r"[^A-Za-z0-9]+", "_", show_key) + ".json")


# One-shot metadata from a fetch_titles call whose aliases were incomplete: the current run still needs the page types
# and partial aliases it just fetched, while the disk cache stays unwritten so the next run retries (#396).
_FRESH_WIKI_METADATA: dict[tuple[str, str], tuple[dict[str, str], dict[str, str]]] = {}


def _fetch_aliases_checked(wiki_api: str) -> tuple[dict[str, str], bool]:
    """({redirect title: target page title}, complete) for the wiki, best-effort.

    Redirects are the wiki's aliases ('Miss All Sunday' -> 'Nico Robin', 'World Nobles' -> 'World Noble'); the
    allpages index excluded them, so a heard word that is only in an alias had no candidate. `complete` is False when
    the redirect index or any resolution chunk failed (the returned map is then empty or partial); titles and page
    types still work without it."""
    redirect_titles: list[str] = []
    cont = None
    pages = 0
    complete = True
    while True:
        if pages >= 80:  # generous cap: One Piece's ~7.3k redirects take 31 pages, a giant wiki stops here
            complete = False
            break
        pages += 1
        url = wiki_api + "?action=query&list=allpages&apnamespace=0&aplimit=500&apfilterredir=redirects&format=json"
        if cont:
            url += "&apcontinue=" + urllib.parse.quote(cont)
        try:
            ts, cont = parse_allpages(_http_json(url))
        except Exception:
            complete = False
            break
        redirect_titles += ts
        if not cont:
            break
    if not complete:
        log("wiki aliases: redirect page index incomplete; alias candidates skipped")
        return {}, False
    aliases: dict[str, str] = {}
    complete = True
    for i in range(0, len(redirect_titles), 50):
        chunk = redirect_titles[i : i + 50]
        url = wiki_api + "?action=query&redirects=1&format=json&titles=" + urllib.parse.quote("|".join(chunk))
        try:
            resp = _http_json(url)
        except Exception:
            complete = False
            continue
        query = resp.get("query") if isinstance(resp, dict) and "error" not in resp else None
        if not isinstance(query, dict):
            complete = False
            continue
        for redirect in query.get("redirects", []) or []:
            if isinstance(redirect, dict) and isinstance(redirect.get("from"), str) and isinstance(redirect.get("to"), str):
                aliases[redirect["from"]] = redirect["to"]
    for alias in list(aliases):
        seen = {alias}
        target = aliases[alias]
        while target in aliases and target not in seen:
            seen.add(target)
            target = aliases[target]
        aliases[alias] = target
    if not complete:
        log(f"wiki aliases: {len(aliases)} of {len(redirect_titles)} redirects resolved; alias candidates may be missing")
    return aliases, complete


def fetch_aliases(wiki_api: str) -> dict[str, str]:
    """{redirect title: target page title} for the wiki, best-effort.

    Redirects are the wiki's aliases ('Miss All Sunday' -> 'Nico Robin', 'World Nobles' -> 'World Noble'); the
    allpages index excluded them, so a heard word that is only in an alias had no candidate. Any failure leaves
    the alias map partial or empty and logs it; titles and page types still work without it."""
    return _fetch_aliases_checked(wiki_api)[0]


def fetch_page_types(wiki_api: str, titles: list[str]) -> dict[str, str]:
    """{page title: page_type(categories)} for the wiki titles, best-effort.

    One categories query per 50 titles (cllimit=max); a failed chunk is skipped and logged, and those pages rank
    by title alone (unknown type) instead of failing the verify run."""
    out: dict[str, str] = {}
    items = [t for t in titles if isinstance(t, str)]
    complete = True
    for i in range(0, len(items), 50):
        chunk = items[i : i + 50]
        params: dict[str, str] = {
            "action": "query",
            "prop": "categories",
            "cllimit": "max",
            "format": "json",
            "titles": "|".join(chunk),
        }
        chunk_cats: dict[str, list[str]] = {}
        chunk_complete = True
        for _ in range(12):
            url = wiki_api + "?" + urllib.parse.urlencode(params)
            try:
                resp = _http_json(url)
            except Exception:
                chunk_complete = False
                break
            query = resp.get("query") if isinstance(resp, dict) and "error" not in resp else None
            if not isinstance(query, dict):
                chunk_complete = False
                break
            pages = query.get("pages", {})
            if isinstance(pages, dict):
                for page in pages.values():
                    if not isinstance(page, dict) or "missing" in page:
                        continue
                    title = page.get("title")
                    if not isinstance(title, str):
                        continue
                    # Continuation rounds repeat every page in the chunk, but only pages with more
                    # categories to come carry a categories key; merge instead of overwriting.
                    cats = chunk_cats.setdefault(title, [])
                    categories = page.get("categories")
                    if isinstance(categories, list):
                        cats.extend(c.get("title") for c in categories if isinstance(c, dict) and isinstance(c.get("title"), str))
            cont = resp.get("continue")
            if not isinstance(cont, dict) or not cont:
                break
            params.update({str(k): str(v) for k, v in cont.items()})
        else:
            chunk_complete = False
        if chunk_complete:
            for title, cats in chunk_cats.items():
                out[title] = page_type(cats)
        else:
            complete = False
    if not complete:
        log(f"wiki page types: {len(out)} of {len(items)} pages classified; the rest rank by title alone")
    return out


def wiki_metadata(wiki_api: str, show_key: str) -> tuple[dict[str, str], dict[str, str]]:
    """(aliases, page_types) from the fetch_titles call that just ran, else the cache beside the title list; ({}, {}) when
    absent or stale API."""
    fresh = _FRESH_WIKI_METADATA.pop((wiki_api, _wiki_cache_path(show_key)), None)
    if fresh is not None:
        return fresh
    try:
        doc = json.load(open(_wiki_cache_path(show_key)))
    except (OSError, ValueError):
        return {}, {}
    if not isinstance(doc, dict) or doc.get("api") != wiki_api:
        return {}, {}
    aliases = doc.get("aliases")
    page_types = doc.get("page_types")
    if not isinstance(aliases, dict) or not isinstance(page_types, dict):
        log(f"wiki cache for {show_key} has no aliases/page_types yet; candidates rank by title alone until it refreshes")
    return (
        aliases if isinstance(aliases, dict) else {},
        page_types if isinstance(page_types, dict) else {},
    )


def fetch_titles(wiki_api: str, show_key: str) -> list[str]:
    """Cached main-namespace (ns=0) page-title list for the wiki, with redirect aliases and page types.

    A pagination is all-or-nothing: an error, API error object or malformed reply on ANY page makes the result incomplete,
    so it is neither cached nor returned (the caller then has no titles and verifies nothing). Aliases and page types
    are fetched best-effort beside the titles and cached in the same file; a failed alias fetch still returns the titles
    for this run and hands the partial aliases and page types to wiki_metadata for that run, but leaves them uncached, so
    the next run retries the alias index instead of serving alias-less titles for the whole TTL."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache = _wiki_cache_path(show_key)
    _FRESH_WIKI_METADATA.pop((wiki_api, cache), None)
    try:
        c = json.load(open(cache))
        if (
            isinstance(c, dict)
            and c.get("api") == wiki_api
            and (time.time() - c.get("fetched_at", 0)) < WIKI_TTL
            and isinstance(c.get("aliases"), dict)
        ):
            return c["titles"]
    except (OSError, ValueError):
        pass
    titles: list[str] = []
    cont = None
    complete = True
    pages = 0
    while True:
        if pages >= 40:  # page cap (40 * 500 = 20k titles); a continuation still present is incomplete
            complete = False
            break
        pages += 1
        try:
            resp = _http_json(allpages_url(wiki_api, cont))
            ts, cont = parse_allpages(resp)
        except Exception:
            complete = False
            break
        titles += ts
        if not cont:
            break
    if not complete:
        return []
    if titles:
        aliases, aliases_complete = _fetch_aliases_checked(wiki_api)
        page_types = fetch_page_types(wiki_api, titles)
        if aliases_complete:
            doc: dict = {"api": wiki_api, "fetched_at": time.time(), "titles": titles, "aliases": aliases}
            if page_types:
                doc["page_types"] = page_types
            common.write_json_atomic(cache, doc)
        else:
            _FRESH_WIKI_METADATA[(wiki_api, cache)] = (aliases, page_types)
            log(f"wiki index for {show_key} not cached: aliases incomplete; the next run will retry")
    return titles


_STOPPED = object()  # _one's marker for a term skipped by the soft stop (None is "could not be adjudicated")


# ---- arc tagging (GLOSSARY_ARC_TAGS) -----------------------------------------------------------------------------------------
# [S-11]/[S-5]: ONE arc fetch per distinct arc serves both consumers -- the tags repair weights its prompt by, and the arc
# titles the verify gate (VERIFY_ARC_GATE) checks writes against. Nothing here runs unless gen_loop's GLOSSARY_ARC_TAGS=1
# step or `glossary_verify.py <glossary> --tag-arcs <show dir>` asks for it.


# SEAM -- feeding the same store from wiki_scope.py (design only, nothing here is built for it). A show with no arcs (Naruto-like
# seasons, or one whole-wiki scope) cannot use tag_arcs as it stands. What must change first:
#  1. Coverage per writer, not one global list: store per scope {"kind": "arc"|"season"|"wiki", "expected": true, "titles": n,
#     "complete": bool, "redirects": bool, "source": "tag_arcs"|"wiki_scope"} in arc_coverage, and COMPUTE missing inside
#     arc_universe (expected scopes without complete titles, across writers) instead of storing arc_titles_missing, which
#     tag_arcs recomputes from season.nfo on every run and would clobber, and which "no arcs" never clears.
#  2. arc_universe must use only kind in ("arc", "season"): a whole-wiki scope makes the universe the whole wiki, so the gate
#     would pass everything while reporting arc_gate.blocked 0. With only a "wiki" scope it is a logged no-op.
#  3. arc_tags are per arc name and repair weights by glossary.arc_for(video): a "wiki" scope must NOT call tag_names_by_arc
#     (every name tagged for no episode), and a "season" scope key must equal what arc_for returns for that season's videos
#     (test the round trip arc_for(path) -> scope key -> arc_tags).
#  4. Namespace the stored keys ("arc:Dressrosa", "wiki:*") or use separate top-level keys, so one writer's titles can never make
#     the other's coverage look complete; both writers keep the version-2 cache document and the complete-only rule.


def arcs_in_show(show_dir: str) -> list[str]:
    """The distinct arc names of the show's seasons: every directory under ``show_dir`` holding a season.nfo, read with
    glossary.arc_for (the repair stage's own resolver). Sorted; [] when there are none."""
    import common
    import glossary

    arcs = set()
    for root, _dirs, files in common.walk_library(show_dir):
        if "season.nfo" in files:
            arc = glossary.arc_for(os.path.join(root, "season"))
            if arc:
                arcs.add(arc)
    return sorted(arcs)


_config_logged: set = set()


def _config(gloss: dict, key: str, kind):
    """gloss[key] as a ``kind`` (list or dict), or an empty one -- logging ONCE per key when it has the wrong type. A bare string
    for a list key is a one-item list (arc_waived: "Gaimon")."""
    value = gloss.get(key)
    if value is None:
        return kind()
    if kind is list and isinstance(value, str):
        return [value]
    if isinstance(value, kind):
        return value
    if key not in _config_logged:
        _config_logged.add(key)
        log(f"arc tags: {key} must be a {'list of arc names' if kind is list else 'mapping of arc to wiki page'}; ignored")
    return kind()


def wiki_arc_name(arc: str) -> str:
    """The arc name to ask the WIKI for: a trailing parenthetical is dropped ('Wano (WIP)' -> 'Wano'). One Pace marks unfinished
    seasons that way in season.nfo, but the wiki's page is 'Wano Arc' and its categories 'Wano ...'. Only a trailing one, and
    never down to nothing; the stored key stays what glossary.arc_for returns."""
    bare = re.sub(r"\s*\([^()]*\)\s*$", "", arc).strip()
    return bare or arc


ARC_CACHE_VERSION = 2  # v1 (5722bb2) entries may be partial or hold raw links: never served


def arc_min_titles() -> int:
    """ARC_MIN_TITLES (default 10; the smallest real One Piece arc, Orange Town, has 38): an arc with fewer stored titles counts
    as missing, because a one-title 'arc' (Fishman Island resolving to a stub page) would block its whole cast."""
    try:
        return max(0, int(os.environ.get("ARC_MIN_TITLES", "10")))
    except ValueError:
        return 10


def _arc_cache_path(show_key: str) -> str:
    return os.path.join(CACHE_DIR, re.sub(r"[^A-Za-z0-9]+", "_", show_key) + "_arcs.json")


def fetch_arc_titles_cached(wiki_api: str, show_key: str, arc: str) -> tuple[set[str], str, bool]:
    """(titles, how, redirects_ok); how is 'cached' | 'fetched' | 'partial' | 'empty'.

    One JSON cache file per show, each arc WIKI_TTL-gated. Only a COMPLETE, non-empty result whose redirect step also finished
    is cached (the rules of fetch_episode_titles, plus completeness): 'empty' -- a non-arc title [S-7] -- and 'partial' -- a
    request failed or a listing was cut, see fetch_arc_titles_checked -- are returned without titles and asked again next
    time. The titles include each link's redirect target (Ace -> Portgas D. Ace), resolved once per arc here; if that step fails
    the plain links are kept and the result is simply not cached, so the next pass resolves them."""
    path = _arc_cache_path(show_key)
    try:
        doc = json.load(open(path))
    except (OSError, ValueError):
        doc = {}
    arcs = doc.get("arcs", {}) if doc.get("api") == wiki_api and doc.get("v") == ARC_CACHE_VERSION else {}
    entry = arcs.get(arc)
    if entry and (time.time() - entry.get("fetched_at", 0)) < WIKI_TTL:
        return set(entry["titles"]), "cached", True
    titles, complete = fetch_arc_titles_checked(wiki_api, arc)
    if not complete:
        return set(), "partial", False
    if not titles:
        return set(), "empty", False
    targets, redirects_ok = redirect_targets(wiki_api, titles)
    titles = titles | set(targets.values())
    if redirects_ok:
        arcs[arc] = {"fetched_at": time.time(), "titles": sorted(titles)}
        try:
            os.makedirs(CACHE_DIR, exist_ok=True)
            common.write_json_atomic(path, {"v": ARC_CACHE_VERSION, "api": wiki_api, "arcs": arcs})
        except OSError:
            pass  # a cache that cannot be written costs a refetch, nothing more
    return titles, "fetched", redirects_ok


# SxxExx, also S01E01E02 / S01E01-E02 / S01E01-E02-E03: every episode of a multi-episode file counts (a range written
# S01E01-03 is not recognised: only the first episode is read).
_MULTI_EPISODE = re.compile(r"[Ss](\d+)[Ee](\d+)((?:[-_ ]?[Ee]\d+)*)")


def scopes_in_show(cfg: dict, show_dir: str) -> list[dict]:
    """The wiki scopes a show with a wiki_scope config needs: [{key, season, episodes, video}].

    whole_wiki is ONE scope, key 'scope:whole_wiki:all'. arc_index / season_page are one per library season, key
    'scope:<rung>:<season>', with the season's episode numbers; both come from the SxxExx tag in the video file names (the same
    way arcs_in_show finds seasons from season.nfo). Keys are namespaced so they can never collide with an arc name.

    debt: a library whose files carry no SxxExx tag (absolute numbering in plain names, or no tag at all) cannot be mapped to
    seasons or episodes, so arc_index / season_page get NO scopes for it; whole_wiki still works. Revisit if such a show needs
    an arc index (e.g. read an absolute number from the name, or from the .nfo 'Covers anime episode(s)' line)."""
    import common

    rung = cfg.get("rung")
    if rung == "whole_wiki":
        return [{"key": "scope:whole_wiki:all", "season": None, "episodes": None, "video": None}]
    named = {str(k) for key in ("season_parts", "season_offsets") if isinstance(cfg.get(key), dict) for k in cfg[key]}
    seasons: dict[int, dict] = {}
    for root, _dirs, files in common.walk_library(show_dir):
        for name in sorted(files):
            if not name.lower().endswith(common.VIDEO_EXTS):
                continue
            m = _MULTI_EPISODE.search(name)
            if not m:
                continue
            s = int(m.group(1))
            if s == 0 and "0" not in named:
                continue  # S00 specials sit in no part of an index page: skipped unless the config names season 0
            entry = seasons.setdefault(s, {"episodes": set(), "video": os.path.join(root, name)})
            entry["episodes"].update([int(m.group(2)), *(int(x) for x in re.findall(r"[Ee](\d+)", m.group(3)))])
    return [
        {"key": f"scope:{rung}:{s}", "season": s, "episodes": sorted(v["episodes"]), "video": v["video"]}
        for s, v in sorted(seasons.items())
    ]


def _scope_cache_key(cfg: dict, scope: dict) -> str:
    import hashlib

    digest = hashlib.sha1(json.dumps([cfg, scope["episodes"]], sort_keys=True, default=str).encode()).hexdigest()[:10]
    return f"{scope['key']}|{digest}"


def fetch_scope_cached(cfg: dict, scope: dict, show_key: str) -> tuple[set[str], str]:
    """(titles, 'cached' | 'fetched' | 'incomplete') for one wiki_scope scope.

    Same cache document and rules as the arcs (version 2, WIKI_TTL, only COMPLETE non-empty results cached); the entry key
    includes a digest of the scope config and the episode list, so changing either refetches. resolve_scope's own redirect step
    is part of 'complete'. Never raises. Every request goes through this module's _http_json, looked up at call time and
    passed as the function itself (wiki_scope._resolve_redirects temporarily swaps that global for the function it is given,
    so a wrapper lambda would call itself)."""
    path = _arc_cache_path(show_key)
    wiki = (cfg.get("wiki") or "").rstrip("/")
    try:
        doc = json.load(open(path))
    except (OSError, ValueError):
        doc = {}
    arcs = doc.get("arcs", {}) if doc.get("api") == wiki and doc.get("v") == ARC_CACHE_VERSION else {}
    ck = _scope_cache_key(cfg, scope)
    entry = arcs.get(ck)
    if entry and (time.time() - entry.get("fetched_at", 0)) < WIKI_TTL:
        return set(entry["titles"]), "cached"
    try:
        import wiki_scope  # inside the try: a module missing from the image is an incomplete scope, not a crash

        res = wiki_scope.resolve_scope(cfg, scope["season"], scope["episodes"], http=_http_json)
    except Exception as e:  # noqa: BLE001 -- the sweep must never fail on a wiki
        log(f"arc tags: scope {scope['key']}: {type(e).__name__}")
        return set(), "incomplete"
    if not res.complete or not res.titles:
        log(f"arc tags: scope {scope['key']} incomplete: {'; '.join(res.notes[:3]) or 'no titles'}")
        return set(), "incomplete"
    arcs[ck] = {"fetched_at": time.time(), "titles": sorted(res.titles)}
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        common.write_json_atomic(path, {"v": ARC_CACHE_VERSION, "api": wiki, "arcs": arcs})
    except OSError:
        pass
    return res.titles, "fetched"


def tag_arcs(gloss_path: str, show_dir: str, override: str | None = None) -> dict:
    """tag_arcs under the glossary's lock (see glossary_lock): a busy glossary skips the stage, note 'glossary busy: tag-arcs
    skipped'. The work is _tag_arcs."""
    import glossary_lock

    with glossary_lock.locked(gloss_path, "tag-arcs") as ok:
        if not ok:
            return {"note": "glossary busy: tag-arcs skipped"}
        return _tag_arcs(gloss_path, show_dir, override)


def _tag_arcs(gloss_path: str, show_dir: str, override: str | None = None) -> dict:
    """Tag the glossary's names with the arcs of the show's seasons and store each arc's titles beside the tags.

    Additive and idempotent: tags are only added (glossary.tag_names_by_arc), an arc's stored titles are only unioned, and an
    unchanged glossary is not rewritten. An arc the wiki gives nothing for changes nothing [S-7], and so does an arc whose
    fetch was PARTIAL (a request failed or a listing was cut): both are logged, never fatal, never cached, and cannot clear
    what other arcs established. The write is atomic (glossary_acquire._write_json).

    Coverage is recorded so the verify gate can tell a whole universe from a partial one: `arc_titles` (arc -> titles),
    `arc_coverage` (arc -> {titles: n, redirects: whether the redirect step finished}) and, only while there is any,
    `arc_titles_missing` (the show's arcs with no stored titles, or fewer than ARC_MIN_TITLES). Returns a report; never
    raises. A pass that stops writes nothing.

    Per-glossary hand-edited keys (never written by code): `arc_aliases` {season arc: wiki page name} for a season whose arc
    page is named differently ("Water Seven" -> "Water 7"); `arc_waived` [season arcs] accepted as covered by the other arcs
    (non-arc seasons such as "Gaimon"), which are neither fetched nor missing. Without them VERIFY_ARC_GATE cannot turn on for
    One Pace (see arc_universe)."""
    import glossary

    try:
        gloss = json.load(open(gloss_path))
    except (OSError, ValueError) as e:
        return {"note": f"load-failed: {e}"}
    show = gloss.get("show") or os.path.splitext(os.path.basename(gloss_path))[0]
    rep = {
        "show": show, "arcs": 0, "fetched": 0, "cached": 0, "empty": 0, "partial": 0, "tiny": 0, "waived": 0,
        "names_tagged": 0, "written": False,
    }  # fmt: skip
    arcs = arcs_in_show(show_dir)
    rep["arcs"] = len(arcs)
    cfg = _config(gloss, "wiki_scope", dict)  # shows without arc names: see wiki_scope's docstring for the shape
    scopes = scopes_in_show(cfg, show_dir) if cfg else []
    if cfg:
        rep.update(scopes=len(scopes), scope_fetched=0, scope_cached=0, scope_incomplete=0)
    if not arcs and not scopes:
        return {**rep, "note": "no arcs"}
    aliases = _config(gloss, "arc_aliases", dict)
    waived = {a for a in _config(gloss, "arc_waived", list) if isinstance(a, str)}
    to_fetch = [a for a in arcs if a not in waived]  # waived arcs need no wiki
    api = resolve_wiki(show, override or gloss.get("wiki")) if to_fetch else None
    if to_fetch and not api:
        return {**rep, "note": "wiki unresolved (set a 'wiki' override)"}
    before = json.dumps(gloss, sort_keys=True)
    stopped = False
    for arc in arcs:
        if stop_requested():
            stopped = True
            break
        if arc in waived:
            rep["waived"] += 1
            continue  # a human accepted this season as covered by the other arcs: no fetch, never missing
        alias = aliases.get(arc)
        fetch_name = alias if isinstance(alias, str) and alias.strip() else arc  # the wiki page to ask for; data is keyed by arc
        titles, how, redirects_ok = fetch_arc_titles_cached(api, show, fetch_name)
        if how in ("empty", "partial"):
            rep[how] += 1
            why = (
                "partial: a request failed or a listing was cut" if how == "partial" else "not an arc, or the wiki is unreachable"
            )
            log(f"arc tags: no usable titles for arc {arc!r} ({why}): nothing changed for it")
            continue
        rep[how] += 1
        glossary.tag_names_by_arc(gloss, arc, titles)
        stored = gloss.setdefault("arc_titles", {})
        stored[arc] = sorted(set(stored.get(arc, [])) | titles)
        gloss.setdefault("arc_coverage", {})[arc] = {"titles": len(stored[arc]), "redirects": redirects_ok}
    incomplete_scopes: set[str] = set()
    for sc in scopes:
        if stopped or stop_requested():
            stopped = True
            break
        titles, how = fetch_scope_cached(cfg, sc, show)
        if how == "incomplete":
            rep["scope_incomplete"] += 1
            incomplete_scopes.add(sc["key"])  # a stored scope from before is stale evidence now: listed missing below
            continue  # nothing new stored for a scope that did not come back whole
        rep[f"scope_{how}"] += 1
        gloss.setdefault("arc_titles", {})[sc["key"]] = sorted(titles)  # replaced, not unioned: the config decides the scope
        gloss.setdefault("arc_coverage", {})[sc["key"]] = {
            "titles": len(titles), "kind": "scope", "rung": cfg.get("rung"), "complete": True, "redirects": True,
        }  # fmt: skip
        if cfg.get("rung") != "whole_wiki":
            # Only what the existing helper tags: under the arc name glossary.arc_for gives this season's videos (that is the
            # name repair weights by). A season with no season.nfo has none, so its names stay untagged; a whole-wiki scope
            # tags nothing (every name would get a tag that matches no episode).
            season_arc = glossary.arc_for(sc["video"]) if sc.get("video") else None
            if season_arc:
                glossary.tag_names_by_arc(gloss, season_arc, titles)
    rep["names_tagged"] = len(gloss.get("arc_tags") or {})
    if stopped:
        log("stop requested: leaving arc tagging; nothing written")
        return {**rep, "note": "stopped"}
    stored_now = gloss.get("arc_titles") or {}
    coverage_now = gloss.setdefault("arc_coverage", {})
    for a in sorted(waived & set(arcs)):
        coverage_now[a] = {"titles": len(stored_now.get(a, [])), "waived": True}
    expected = set(arcs) | {sc["key"] for sc in scopes}
    for a in sorted(set(stored_now) - expected):
        coverage_now[a] = {"titles": len(stored_now[a]), "stale": True}  # its season is gone: kept, but not in the universe
    if not coverage_now:
        gloss.pop("arc_coverage")
    floor = arc_min_titles()
    whole_keys = {sc["key"] for sc in scopes if cfg.get("rung") == "whole_wiki"}
    tiny = sorted(a for a in expected - whole_keys if a not in waived and a in stored_now and len(stored_now[a]) < floor)
    rep["tiny"] = len(tiny)
    for a in tiny:
        log(f"arc tags: arc {a!r} has only {len(stored_now[a])} titles (ARC_MIN_TITLES={floor}): counted as missing")
    # A whole-wiki scope is never in the gate's universe, so its absence cannot make the evidence partial.
    missing = sorted(
        ({a for a in expected if a not in waived and a not in stored_now} | set(tiny) | incomplete_scopes) - whole_keys
    )
    if missing:
        gloss["arc_titles_missing"] = missing
    else:
        gloss.pop("arc_titles_missing", None)
    if json.dumps(gloss, sort_keys=True) == before:
        return rep
    from glossary_acquire import _write_json

    try:
        _write_json(gloss_path, gloss)
    except OSError as e:
        try:
            os.remove(gloss_path + ".tmp")
        except OSError:
            pass
        return {**rep, "note": f"write-failed: {e}"}
    return {**rep, "written": True}


tag_arcs.__doc__ = (tag_arcs.__doc__ or "") + "\n\n" + (_tag_arcs.__doc__ or "")  # the stage's documentation lives on _tag_arcs


def verify(gloss_path: str, override: str | None = None, force: bool = False) -> dict:
    """Orchestrate verification of one glossary file; returns a report. Resilient — any failure
    leaves the glossary unchanged and is reported in `note`, never raised.

    On a hosted backend the run opens by saying which fields go to which host; on the decision backend it ends with one
    summary line and the report gains `decision` (calls / ok / failures / fallbacks / pending). A term whose decision call
    failed with VERIFY_DECISION_FALLBACK=none stays pending (counted in the report's `pending`), not verified, not flagged."""
    import glossary_lock

    with glossary_lock.locked(gloss_path, "verify") as ok:  # the whole read-adjudicate-write: a busy glossary skips the stage
        if not ok:
            return {"note": "glossary busy: verify skipped"}
        usable = not backend_problem()
        if usable:
            begin_run("verify")
        rep = _verify(gloss_path, override, force)
        return end_run(rep) if usable else rep


def _verify(gloss_path: str, override: str | None = None, force: bool = False) -> dict:
    try:
        gloss = json.load(open(gloss_path))
    except (OSError, ValueError) as e:
        return {"note": f"load-failed: {e}"}
    show = gloss.get("show") or os.path.splitext(os.path.basename(gloss_path))[0]
    if force:
        gloss["verified"] = []
    terms = pending_terms(gloss)
    rep = {"show": show, "checked": 0, "applied": 0, "flagged": 0}
    if not terms:
        return {**rep, "note": "nothing pending"}
    problem = backend_problem()
    if problem:
        log(f"glossary verify refused: {problem}")
        return {**rep, "note": f"refused: {problem}"}
    pinned = override or gloss.get("wiki")
    api = resolve_wiki(show, pinned)
    if not api:
        return {**rep, "note": "wiki unresolved (set a 'wiki' override)"}
    titles = fetch_titles(api, show)
    if not titles:
        return {**rep, "wiki": api, "note": "no titles fetched"}
    aliases, page_types = wiki_metadata(api, show)
    # sanity gate (auto-resolved only): if NONE of the known names exist on this wiki, it's
    # almost certainly the wrong wiki — refuse to verify rather than corrupt the glossary.
    if not pinned and len(gloss.get("names", [])) >= 3:
        tl = {t.lower() for t in titles}
        if not any(n.lower() in tl for n in gloss.get("names", [])):
            return {**rep, "wiki": api, "note": "wiki mismatch (no known names found) — set a 'wiki' override"}

    # V2 C2: adjudicate() is one blocking HTTP call to the local Ollama server per term --
    # a glossary with dozens of pending terms serialized those one at a time. Run them
    # concurrently (I/O-bound, so threads are fine); ThreadPoolExecutor.map preserves the
    # input order in its output, so zipping it back onto `terms` keeps the exact same
    # dict ordering/semantics as the old comprehension, just built concurrently.
    # Soft stop (SIGTERM at window close): the flag is checked before each term's adjudication,
    # so a term is either fully adjudicated or skipped. Skipped terms are left out of `results`
    # and therefore stay pending (apply_results marks every term in it as verified); the next
    # sweep picks them up. Everything completed is written once, atomically, below.
    # Each completed answer goes to the journal the moment it exists (adjudication_journal), so a kill loses only the call in
    # flight; a rerun reuses them and asks only what is left. Skipped when VERIFY_NO_JOURNAL=1.
    journal = open_verify_journal(show, read=not force)  # --force asks again; its fresh answers still replace the stored ones

    def _one(t):
        if stop_requested():
            return _STOPPED, []
        cands = (
            candidates(t, titles, aliases=aliases, page_types=page_types) if (aliases or page_types) else candidates(t, titles)
        )
        return adjudicate_journaled(t, cands, show, journal), cands

    with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count()) as ex:
        outcomes = list(ex.map(_one, terms))
    # None (decision backend could not answer) and "unavailable" (the backend returned nothing or no JSON object could
    # be decoded) both leave the term pending. ex.map returns one (adjudication, candidates) pair per term.
    adjudications = [a for a, _c in outcomes]
    candidates_by_term = {t: c for t, (_a, c) in zip(terms, outcomes, strict=True)}
    done = {
        t: a
        for t, (a, _c) in zip(terms, outcomes, strict=True)
        if a is not None and a is not _STOPPED and not (isinstance(a, dict) and a.get("unavailable"))
    }
    stopped = any(a is _STOPPED for a in adjudications)
    pending = sum(1 for a in adjudications if a is None or (isinstance(a, dict) and a.get("unavailable")))
    if stopped:
        log(f"stop requested: leaving verify after {len(done)} terms")
        if not done:
            return {**rep, "wiki": api, "note": "stopped"}
    if pending:
        log(f"{pending} of {len(terms)} terms left pending: the decision backend could not answer them")
        if not done:
            return {**rep, "wiki": api, "pending": pending, "note": "no adjudications (decision backend unavailable)"}
    results, malformed = {}, 0
    for t, a in done.items():
        results[t], bad = clean_adjudication(a)  # a list, a string or a non-string canonical is a no-match, counted below
        malformed += bad
    new = apply_results(gloss, results, candidates=candidates_by_term)
    new.setdefault("wiki", api)
    # Imported at call time for the same cycle reason as is_expansion below.
    from glossary_acquire import _write_json

    try:
        _write_json(gloss_path, new)
    except OSError as e:
        try:
            os.remove(gloss_path + ".tmp")
        except OSError:
            pass
        return {**rep, "wiki": api, "note": f"write-failed: {e}"}
    if journal is not None and not stopped:
        journal.compact()  # a clean apply: latest line per key, nothing older than the journal's age limit
    # Count what ACTUALLY happened, not what was proposed. Before 2026-08-21 every
    # high-confidence changed term was written straight into names/phrases, so "proposed"
    # and "applied" were the same number. They no longer are: a respelling is escalated,
    # not applied, and reporting it as applied would hide the escalation entirely.
    changed = [
        t
        for t, a in results.items()
        if a["confidence"] == "high" and _canonical_title(a["canonical"]) and _canonical_title(a["canonical"]) != t
    ]
    universe = arc_universe(gloss)
    decisions = [write_decision(t, results[t]["canonical"], universe, candidates_by_term.get(t, [])) for t in changed]
    applied = decisions.count("write")
    blocked = decisions.count("not-in-arc-pages")
    common_word_blocked = decisions.count("common-word")
    cw_on = skip_common_words()
    return {
        "show": show,
        "wiki": api,
        "checked": len(done),
        "applied": applied,
        "escalated": len(changed) - applied,
        **({"arc_gate": {"blocked": blocked, "universe": len(universe)}} if universe is not None else {}),
        **({"no_match": sum(1 for a in results.values() if is_no_match(a))} if not queue_no_match() else {}),
        **_blocked_report(changed, results, universe, candidates_by_term),
        **({"common_word": _common_word_block(common_word_blocked)} if cw_on else {}),
        "flagged": len(new.get("flagged", {})),
        **({"pending": pending} if pending else {}),
        **({"malformed": malformed} if malformed else {}),
        **({"note": "stopped"} if stopped else {}),
    }


def main():
    ap = argparse.ArgumentParser(description="Wiki-verify a DubTitlerr glossary.")
    ap.add_argument("glossary", help="path to <show>.json")
    ap.add_argument("--wiki", help="override wiki URL/api.php")
    ap.add_argument(
        "--force",
        action="store_true",
        help="re-verify all terms (ignore 'verified') and ask the model again: the adjudication journal is not read, "
        "but the fresh answers are written to it",
    )
    ap.add_argument(
        "--tag-arcs",
        metavar="SHOW_DIR",
        help="only tag the glossary's names with the arcs of SHOW_DIR's seasons (season.nfo) and store the arc titles; no verify",
    )
    a = ap.parse_args()
    if a.tag_arcs:
        rep = tag_arcs(a.glossary, a.tag_arcs, a.wiki)
        log(json.dumps(rep, ensure_ascii=False))
        tag_failure_exit(rep)
        sys.exit(0)
    rep = verify(a.glossary, a.wiki, a.force)
    log(json.dumps(rep, ensure_ascii=False))
    refusal_exit(rep)
    sys.exit(0)


if __name__ == "__main__":
    main()
