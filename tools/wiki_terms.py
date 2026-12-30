#!/usr/bin/env python3
"""Add creature, place, item and technique terms from each show's wiki to the shipped glossaries.

The terms are appended to ``names``/``phrases`` and marked ``exact_only``, so they are never a fuzzy or phonetic target (#353).
Each term is recorded with the wiki category it came from in tests/fixtures/glossary_additions_wiki_terms.json.

    python -m tools.wiki_terms --ordinary WORDLIST [WORDLIST ...] --cache DIR

A dev tool for the shipped glossaries, run from the repository root against the glossaries as they were before mining: it skips
terms already listed and rewrites the record with only what this run added. The page cache ignores later changes to SOURCES.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import unicodedata
import urllib.parse

import glossary
import glossary_verify

KINDS = ("creature", "place", "item", "technique")
PROMPT_CAP = 1000  # repair._glossary_terms
HEADROOM = 100  # left free for names a deployment mines later
RECORD = os.path.join("tests", "fixtures", "glossary_additions_wiki_terms.json")

_TOKEN_RE = re.compile(r"[a-z0-9']+")  # how the loop-removal exemption splits a listed term
_QUALIFIER_RE = re.compile(r"\s*\([^)]*\)$")

# Which categories of each wiki hold which kind. A trailing "+" also reads the category's direct subcategories.
# One Pace has no entry: its name list is already over the repair prompt's cap, so anything added would push older terms out.
SOURCES = {
    "Cowboy Bebop (1998) {tvdb-76885}.json": {
        "creature": ["Animals"],
        "place": ["Locations", "Planets"],
        "item": ["Ships", "Vehicles+", "Technology+", "Food"],
    },
    "Cyberpunk Edgerunners (2022) {tvdb-384541}.json": {
        "place": ["Cyberpunk Edgerunners locations"],
        "item": ["Cyberpunk Edgerunners cyberware", "Cyberpunk Edgerunners vehicles+", "Cyberpunk Edgerunners Technology+"],
    },
    "Darker Than Black (2007) {tvdb-80042}.json": {
        "creature": ["Species+"],
        "place": ["Locations"],
        "item": ["Important item"],
    },
    "Delicious in Dungeon (2024) {tvdb-423257}.json": {
        "creature": ["Monsters+", "Magical Creatures", "Races+"],
        "place": ["Locations"],
        "item": ["Dishes"],
    },
    "Fire Force (2019) {tvdb-355480}.json": {
        "creature": ["Animals"],
        "place": ["Locations"],
        "item": ["Tools+"],
        "technique": ["Techniques", "Techniques by Character+"],
    },
    "Frieren Beyond Journey's End (2023) {tvdb-424536}.json": {
        "creature": ["Species+", "Demons+"],
        "place": ["Locations+"],
        "item": ["Items"],
        "technique": ["Magic"],
    },
    "JUJUTSU KAISEN (2020) {tvdb-377543}.json": {
        "creature": ["Cursed Spirits+", "Shikigami+", "Ten Shadows Shikigami"],
        "place": ["Locations+"],
        "item": ["Cursed Tools", "Cursed Objects+"],
        "technique": ["Innate Techniques+", "Extension Techniques+", "Techniques by Character+"],
    },
    # Shares a wiki with My Hero Academia: the categories that name the spin-off, and places and gear listed in ONLY.
    "My Hero Academia Vigilantes (2025) {tvdb-458058}.json": {
        "place": ["Locations+"],
        "item": ["Equipment & Weapons+"],
        "technique": ["Vigilantes Original Quirks", "Vigilantes Original Ultimate Moves", "Koichi Haimawari's Ultimate Moves"],
    },
    "My Hero Academia {tvdb-305074}.json": {
        "creature": ["Animals"],
        "place": ["Locations+"],
        "item": ["Equipment & Weapons+"],
        "technique": ["Quirks+", "Ultimate Moves+"],
    },
    "Reborn as a Vending Machine, I Now Wander the Dungeon (2023) {tvdb-423121}.json": {"place": ["Locations"]},
    "SPY x FAMILY (2022) {tvdb-405920}.json": {
        "creature": ["Animals"],
        "place": ["Locations+", "Countries"],
        "item": ["Vehicles"],
    },
    "Serial Experiments Lain (1998) {tvdb-78814}.json": {"item": ["Technology"]},
    "TRIGUN STAMPEDE (2023) {tvdb-421378}.json": {"place": ["Locations"], "item": ["Weapons+", "Vehicles"]},
    "Trigun (1998) {tvdb-77680}.json": {"place": ["Locations"], "item": ["Weapons+", "Vehicles"]},
}
# A page in one of these is not part of the show: films, games and, on a shared wiki, the other series.
NOT_IN_SHOW = {
    "My Hero Academia {tvdb-305074}.json": (
        r"(movie|game|vigilantes|team-up missions|school briefs|smash).*(original|only)|non-canon"
    ),
    "TRIGUN STAMPEDE (2023) {tvdb-421378}.json": r"1998|maximum",
    "Trigun (1998) {tvdb-77680}.json": r"stampede|stargaze",
    "Cyberpunk Edgerunners (2022) {tvdb-384541}.json": r"non-canon",
}


# Creature kinds and common nouns: dialogue says them as ordinary words, so they are not names (#353).
GENERIC_NOUNS = frozenset(
    "Barometz Basilisk Bicorn Cockatrice Couatl Cyclops Doppelganger Hippogriff Jackalope Kaiju Kelpie Kobolds Kraken "
    "Longshot Quirkless Shapeshifter Undine Warg Wurm Wyvern".split()
)
# Places and gear whose wiki page gives a Vigilantes debut: they belong to the spin-off, though the wiki files them with the rest.
VIGILANTES_PAGES = frozenset(
    {
        "Captain Celebrity Corporation HQ",
        "Hopper's Cafe",
        "Knuckleduster's Warehouse",
        "Koichi's Penthouse",
        "Marukane Department Store",
        "Marvelous Central University",
        "Naruhata",
        "Naruhata Disaster Medical Center",
        "Onomura Pharma Corp.",
        "Purple Revolution Agency",
        "Recycle Shop: Hoppers",
        "Taser Knuckle",
        "Tokyo Sky Egg",
    }
)
# Pages whose own text puts the term outside the show: manga only, film or live action only, a sequel, or another series.
NOT_SPOKEN = {
    "Cowboy Bebop (1998) {tvdb-76885}.json": {"Cafe Ifrane", "Earthland", "WcDonald's"},
    "Delicious in Dungeon (2024) {tvdb-423257}.json": {"Doppelganger Takoyaki"},
    "JUJUTSU KAISEN (2020) {tvdb-377543}.json": {"Simuria"},
    "My Hero Academia {tvdb-305074}.json": {"Allmobile", "Klayd", "Otheon", "Terakoya", *VIGILANTES_PAGES},
    "TRIGUN STAMPEDE (2023) {tvdb-421378}.json": {"Felnarl", "Octovern", "Voldoor"},
    "Trigun (1998) {tvdb-77680}.json": {"Octovern"},
}
# On a shared wiki, the only pages of these kinds that are read for the spin-off.
ONLY = {"My Hero Academia Vigilantes (2025) {tvdb-458058}.json": (("place", "item"), VIGILANTES_PAGES)}


def term_of(title: str) -> str:
    """The spelling a wiki title gives a term: no trailing qualifier, no diacritics."""
    bare = _QUALIFIER_RE.sub("", title).strip()
    return "".join(c for c in unicodedata.normalize("NFKD", bare) if not unicodedata.combining(c))


def _tokens(term: str) -> set[str]:
    return {t.removesuffix("'s") for t in _TOKEN_RE.findall(term.lower())}


def _usable(term: str) -> bool:
    return (
        term.isascii()
        and len(term) >= glossary.MIN_FUZZY_LEN
        and len(term.split()) <= 4
        and not any(c.isdigit() for c in term)
        and not any(c in term for c in '/:,"()')
        and not term.lower().startswith("list of ")
    )


def select(pages: list, gloss: dict, ordinary: set, skip: set, headroom: int = HEADROOM) -> tuple[dict, dict]:
    """(names, phrases) to add to ``gloss``, each {term: {title, category, kind}}.

    Dropped: character pages, terms already listed or in ``skip``, ordinary single words, and any term that would newly exempt an
    ordinary word from loop removal. The rest take turns by kind, longest wiki page first, while the repair prompt's list still
    holds every term."""
    listed = [*gloss["names"], *gloss["phrases"], *gloss["token_fixes"].values(), *gloss["phrase_fixes"].values()]
    room = PROMPT_CAP - headroom - len(", ".join(dict.fromkeys(listed)))
    taken = {t.lower() for t in listed} | {t.lower() for t in skip}
    exempt = set().union(*(_tokens(t) for t in [*gloss["names"], *gloss["phrases"]]), set())

    queues: dict[str, list] = {kind: [] for kind in KINDS}
    for page in sorted(pages, key=lambda p: (-p["length"], p["title"])):
        queues[page["kind"]].append(page)

    names: dict[str, dict] = {}
    phrases: dict[str, dict] = {}
    for turn in itertools.zip_longest(*queues.values()):
        for page in filter(None, turn):
            term = term_of(page["title"])
            if any("character" in c.lower() for c in page["categories"]) or not _usable(term) or term.lower() in taken:
                continue
            single = len(term.split()) == 1
            if single and glossary.is_ordinary_word(term):
                continue
            if any(t in ordinary for t in _tokens(term) - exempt) or len(term) + 2 > room:
                continue
            (names if single else phrases)[term] = {k: page[k] for k in ("title", "category", "kind")}
            taken.add(term.lower())
            room -= len(term) + 2
    return names, phrases


def _query(api: str, **params) -> list[dict]:
    """Every page of one action=query, following continuation. A failed or refused request raises: a partial list is not used."""
    params = {"action": "query", "format": "json", **params}
    out, cont = [], {}
    for _ in range(100):
        reply = glossary_verify._http_json(api + "?" + urllib.parse.urlencode({**params, **cont}))
        if "error" in reply:
            raise RuntimeError(f"{api}: {reply['error']}")
        out.append(reply.get("query", {}))
        cont = reply.get("continue")
        if not cont:
            return out
    raise RuntimeError(f"{api}: more than 100 pages of results")


def _members(api: str, category: str, member_type: str) -> list[str]:
    replies = _query(api, list="categorymembers", cmtitle="Category:" + category, cmtype=member_type, cmlimit="500")
    return [m["title"] for r in replies for m in r.get("categorymembers", []) if member_type == "subcat" or m["ns"] == 0]


def fetch_pages(api: str, sources: dict) -> list[dict]:
    """Every main-namespace page under the listed categories, with its categories and length."""
    found: dict[str, tuple[str, str]] = {}
    for kind, categories in sources.items():
        for entry in categories:
            category = entry.removesuffix("+")
            wanted = [category]
            if entry.endswith("+"):
                wanted += [t.split(":", 1)[1] for t in _members(api, category, "subcat")]
            for name in wanted:
                for title in _members(api, name, "page"):
                    found.setdefault(title, (kind, name))

    pages = {t: {"title": t, "kind": k, "category": c, "categories": [], "length": 0} for t, (k, c) in found.items()}
    titles = sorted(pages)
    for i in range(0, len(titles), 50):
        chunk = "|".join(titles[i : i + 50])
        for reply in _query(api, prop="categories|info", cllimit="max", titles=chunk):
            for info in reply.get("pages", {}).values():
                page = pages.get(info.get("title"))
                if page:
                    page["categories"] += [c["title"].split(":", 1)[-1] for c in info.get("categories", [])]
                    page["length"] = info.get("length", page["length"])
    return list(pages.values())


def _cached_pages(api: str, show: str, cache: str) -> list[dict]:
    path = os.path.join(cache, re.sub(r"[^A-Za-z0-9]+", "_", show))
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    pages = fetch_pages(api, SOURCES[show])
    _write_json(path, pages)
    return pages


def _write_json(path: str, obj) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ordinary", nargs="+", required=True, help="word lists; a term may not newly exempt one of these words")
    ap.add_argument("--cache", required=True, help="directory for the fetched wiki pages")
    args = ap.parse_args()

    ordinary: set[str] = set()
    for path in args.ordinary:
        with open(path, encoding="utf-8") as f:
            ordinary |= {line.strip().lower() for line in f if line.strip() and not line.startswith("#")}
    with open(os.path.join("tests", "fixtures", "glossary_additions_353.json"), encoding="utf-8") as f:
        wikis = {show: entry["wiki"] for show, entry in json.load(f).items()}
    os.makedirs(args.cache, exist_ok=True)

    record = {}
    for show, wiki in wikis.items():
        record[show] = {"wiki": wiki, "names": {}, "phrases": {}}
        if show not in SOURCES:
            continue
        path = os.path.join("glossaries", show)
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        pages = _cached_pages(wiki, show, args.cache)
        if show in NOT_IN_SHOW:
            out_of_show = re.compile(NOT_IN_SHOW[show], re.I)
            pages = [p for p in pages if not any(out_of_show.search(c) for c in p["categories"])]
        if show in ONLY:
            kinds, titles = ONLY[show]
            pages = [p for p in pages if p["kind"] not in kinds or p["title"] in titles]
        pages = [p for p in pages if p["title"] not in NOT_SPOKEN.get(show, set())]
        skip = set(raw.get("flagged", {})) | GENERIC_NOUNS
        names, phrases = select(pages, glossary.load(path), ordinary, skip)
        record[show].update(names=names, phrases=phrases)
        for key, added in (("names", names), ("phrases", phrases), ("exact_only", [*names, *phrases])):
            if added:
                raw[key] = [*raw.get(key, []), *added]
        if names or phrases:
            _write_json(path, raw)
        print(f"{show}: {len(names)} names, {len(phrases)} phrases")
    _write_json(RECORD, record)


if __name__ == "__main__":
    main()
