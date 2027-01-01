"""Build a show's glossary from its wiki, for a show that has none (#321).

    python -m tools.build_glossary --config SHOW.json --out DIR --cache DIR [--install GLOSSARY.json]

Run from the repository root with ``jellyfish`` installed and ``WORDLIST_PATH`` pointing at the image's word list; without
either, the correction rules cannot be checked and nothing is built. Writes ``<show>.json`` (a glossary) and
``<show>.report.md`` into ``--out``.

SHOW.json::

    {"show": "Name (2020) {tvdb-1}", "title": "Name", "wiki": "https://name.fandom.com/api.php",
     "characters": ["Characters+"], "episodes": ["Episodes"], "terms": {"place": ["Locations"]},
     "drop": [], "add": [], "verify": [], "respell": {"Wiki": "Dub"}, "about": "an animated series",
     "several_series": false}

A trailing "+" on a category also reads its direct subcategories, and ``episode_match`` (a regular expression) keeps only
those episode pages, for a wiki that files several series together. Only pages the episode pages link are used. Cast names come
from the character categories, ranked by how many episode pages link each; the most linked are the main cast, and the rest
are taken most linked first while the cast's names and full names fit ``CAST_CAP`` characters. ``add`` names are treated
as main cast (what a dub calls someone the wiki files under another name). Places, items and techniques are chosen by
``tools.wiki_terms.select``. The cleaning rules for
published glossaries are applied: an ordinary word stays only when it is a cast name or listed in ``verify``. Every term is
``exact_only`` except a main-cast name that is long enough to match by sound, is no ordinary word and rewrites no ordinary
word.

``--install`` is a glossary an install built for the show. Only its names and phrases are read. One the wiki build
misses is added when it is no ordinary word or plural of a held one and the wiki has a page for it (with
``several_series``, for a wiki filing several series together, an episode page must also link it or the install have a
count for it); where the page's title is a near spelling, the title is used unless the install heard its own more. A
close spelling with no page of its own is a disagreement, listed in the report; the install's spelling replaces the
wiki's only when the install heard it and never heard the wiki's.
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

import common
import community_glossary
import glossary
from tools import wiki_terms

MAIN_CAST = 12
CAST_CAP = 600  # characters of cast names and full names before no more minor characters are taken (the #321 batches)
WEAK_LENGTH = 8
MAX_PROMPT = 512
NEAR = 0.8  # how alike two spellings are before they are one name spelled two ways
SAME_PAGE_NEAR = 0.7  # lower, when the wiki also sends both to one page
ROOT = Path(__file__).resolve().parent.parent
CORPUS = [
    ROOT / "tests" / "fixtures" / "english_common_words.txt",
    ROOT / "tests" / "fixtures" / "english_asr_forms.txt",
    ROOT / "common_words.txt",
]
# Parts of a character page's title that are no name of the character.
TITLE_WORDS = frozenset(
    "the of de von van la le el mr mrs ms miss dr sir lady lord jr sr old young man woman boy girl king queen prince princess "
    "captain professor master general commander lieutenant sergeant officer chief doctor uncle aunt brother sister mother "
    "father grandma grandpa granny family".split()
)
_LINK_RE = re.compile(r"\[\[\s*([^\]\[|#]+)")


def _chunks(items: list, size: int = 50):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def _category_pages(api: str, categories: list) -> list[str]:
    titles: dict[str, None] = {}
    for entry in categories:
        category = entry.removesuffix("+")
        wanted = [category]
        if entry.endswith("+"):
            wanted += [t.split(":", 1)[1] for t in wiki_terms._members(api, category, "subcat")]
        for name in wanted:
            titles.update(dict.fromkeys(wiki_terms._members(api, name, "page")))
    return list(titles)


def _page_title(link: str) -> str:
    title = " ".join(link.replace("_", " ").split())
    return title[:1].upper() + title[1:]


def _existing(api: str, titles: list) -> dict[str, str]:
    """{title: the page it leads to} for the titles the wiki has, redirects followed."""
    found: dict[str, str] = {}
    for chunk in _chunks(titles):
        moved, there = {}, set()
        for reply in wiki_terms._query(api, titles="|".join(chunk), redirects="1"):
            moved.update({r["from"]: r["to"] for kind in ("normalized", "redirects") for r in reply.get(kind, [])})
            there |= {p["title"] for p in reply.get("pages", {}).values() if "missing" not in p and "invalid" not in p}
        for title in chunk:
            target = title
            for _ in range(3):  # normalised, then redirected, possibly twice
                target = moved.get(target, target)
            if target in there:
                found[title] = target
    return found


def gather(config: dict) -> dict:
    """What the show's wiki says: the linked cast with the number of episode pages linking each, and the linked term pages."""
    api = config["wiki"]
    wanted = re.compile(config.get("episode_match", ""))
    episodes = [t for t in _category_pages(api, config["episodes"]) if wanted.search(t)]
    if not episodes:
        raise RuntimeError(f"{api}: no episode pages under {config['episodes']}")
    texts: dict[str, str] = {}
    for chunk in _chunks(episodes):
        for reply in wiki_terms._query(api, prop="revisions", rvprop="content", rvslots="main", titles="|".join(chunk)):
            for page in reply.get("pages", {}).values():
                if "revisions" in page:
                    texts[page["title"]] = page["revisions"][0]["slots"]["main"]["*"]
    linked = {title: {_page_title(m) for m in _LINK_RE.findall(text)} for title, text in texts.items()}
    targets = _existing(api, sorted(set().union(*linked.values(), set())))
    counts: dict[str, int] = {}
    for titles in linked.values():
        for title in {targets[t] for t in titles if t in targets}:
            counts[title] = counts.get(title, 0) + 1
    characters = set(_category_pages(api, config["characters"]))
    people: dict[str, int] = {}
    for title, count in counts.items():
        if title in characters:
            name = title.split("/")[0]  # "Name/2003 Anime" is the series' page for Name
            people[name] = max(count, people.get(name, 0))
    cast = sorted(([t, n] for t, n in people.items()), key=lambda c: (-c[1], c[0]))
    if not cast:
        raise RuntimeError(f"{api}: no character page under {config['characters']} is linked from an episode page")
    terms = [p for p in wiki_terms.fetch_pages(api, config.get("terms", {})) if p["title"] in counts]
    return {"episodes": len(episodes), "cast": cast, "terms": terms, "linked": sorted(counts)}


def _words_of(term: str) -> list[str]:
    return [w.strip(".'") for w in term.split()]


def _is_name(word: str) -> bool:
    return len(word) > 1 and word.lower() not in TITLE_WORDS


def _usable(term: str) -> bool:
    return (
        term.isascii() and 0 < len(term) <= 80 and len(term.split()) <= 4 and not any(c.isdigit() or c in '/:,"()' for c in term)
    )


def _is_description(title: str) -> bool:
    """A page titled by what someone is ("Vell's friend", "English teacher") or by what it lists, not by a name."""
    words = title.split()
    return (
        title.lower().startswith("list of ")
        or any(w.endswith(("'s", "s'")) for w in words[:-1])
        or any(w[:1].islower() and w.lower() not in TITLE_WORDS for w in words[1:])
    )


def _cast_terms(config: dict, data: dict, report: dict) -> tuple[list, list, list, list]:
    """(names, phrases, main cast, main-cast names and full names), in rank order. What is left out goes into ``report``."""
    respell = config.get("respell", {})
    drop = {d.lower() for d in config.get("drop", [])}
    cast = [(wiki_terms.term_of(title), count) for title, count in data["cast"]]
    people = [(full, count) for full, count in cast if not _is_description(full)]
    floor = people[min(MAIN_CAST, len(people)) - 1][1] if people else 0
    names: dict[str, None] = {}
    phrases: dict[str, None] = {}
    main, leads, left_out = [], [], []
    no_room, full_up = 0, False
    for title, count in cast:
        if _is_description(title):
            left_out.append(title)
            continue
        full = respell.get(title, title)
        words = [respell.get(w, w) for w in _words_of(full)]
        full = " ".join(words) if len(words) > 1 else full
        if not _usable(full) or full.lower() in drop:
            continue
        lead = count >= floor
        parts = [w for w in words if _is_name(w)] if len(words) > 1 else words
        # A character whose every word is ordinary ("Young Man") is a description, unless the show is about them.
        if not lead and all(glossary.is_ordinary_word(p) for p in parts):
            left_out.append(full)
            continue
        parts = [p for p in parts if p.lower() not in drop and (len(p) > 1 or (lead and len(words) == 1))]
        if not lead:
            parts = [p for p in parts if len(p) > 2]
            added = [p for p in parts if p not in names] + ([full] if len(words) > 1 and full not in phrases else [])
            full_up = full_up or len(", ".join([*names, *phrases, *added])) > CAST_CAP
            if full_up:
                no_room += 1
                continue
        names.update(dict.fromkeys(parts))
        if len(words) > 1:
            phrases[full] = None
        if lead:
            main.append(full)
            leads += [*parts, full]
    report.update(left_out=left_out, no_room=no_room)
    return list(names), list(phrases), main, leads


def _fold(term: str) -> str:
    return re.sub(r"[^a-z0-9]", "", term.lower())


def _heard(install: dict, term: str) -> int:
    """How often the install's transcripts held this spelling as the right one. A spelling its mining marked as a variant of
    another is what the speech model wrote, so its count says nothing about the dub."""
    rows = [row for key in ("acquired", "flagged") for row in (install.get(key) or {}).values() if isinstance(row, dict)]
    return max([row.get("canonical_count") or 0 for row in rows if row.get("canonical") == term], default=0)


def _near(term: str, have: list, cutoff: float = NEAR) -> str | None:
    """The one of ``have`` spelled almost as ``term``."""
    close = difflib.get_close_matches(term.lower(), [t.lower() for t in have], n=1, cutoff=cutoff)
    return next(t for t in have if t.lower() == close[0]) if close else None


def _as_variant(install: dict, term: str) -> int:
    """How often the speech model wrote this spelling where the install's mining took another to be right."""
    rows = [(install.get(key) or {}).get(term) for key in ("acquired", "flagged")]
    return max([row.get("variant_count") or row.get("count") or 0 for row in rows if isinstance(row, dict)], default=0)


def _merge_install(config: dict, install: dict, data: dict, names: list, phrases: list, report: dict) -> dict:
    """Add the install's missing names and phrases to ``names``/``phrases`` and settle spellings. Returns {wiki: dub}."""
    near = config.get("near", NEAR)
    drop = {d.lower() for d in config.get("drop", [])}
    respell = config.get("respell", {})
    linked = set(data.get("linked", []))
    linked_words = {w for title in linked for w in _words_of(title)}
    theirs = {
        term: have
        for have, key in ((names, "names"), (phrases, "phrases"))
        for term in dict.fromkeys(install.get(key) or [])
        if isinstance(term, str) and _usable(term) and _fold(term) not in {_fold(t) for t in have}
    }
    for term in [t for t in theirs if t.lower() in drop]:
        report["install_rejected"][term] = "dropped by the config"
        del theirs[term]
    ordinary = {t for t in theirs if len(t.split()) == 1 and glossary.is_ordinary_word(t)}
    asked = [t for t in dict.fromkeys([*theirs, *names, *phrases]) if t not in ordinary]
    pages = _existing(config["wiki"], asked) if theirs else {}
    known = {_fold(t) for t in [*names, *phrases, *theirs] if t not in ordinary}
    respelled: dict[str, str] = {}
    for term, have in sorted(theirs.items(), key=lambda item: pages.get(item[0]) != item[0]):  # the wiki's own titles first
        if term in ordinary:
            report["install_rejected"][term] = "ordinary word"
            continue
        if term.lower().endswith("s") and {_fold(term[:-1]), _fold(term[:-2])} & known:
            report["install_rejected"][term] = "plural of a held name"
            continue
        if _fold(respell.get(term, term)) in {_fold(t) for t in have}:
            continue
        target = pages.get(term)
        wiki = _near(term, have, near)
        if wiki is None and target is not None:
            wiki = _near(term, [t for t in have if pages.get(t) == target], SAME_PAGE_NEAR)
        if wiki is not None:
            # Its own page makes it another name; one page for both, or none, makes it another spelling of this one.
            if target is None or target == pages.get(wiki) or wiki in _words_of(target):
                row = {"wiki": wiki, "install": term}
                for side, spelling in (("wiki", wiki), ("install", term)):
                    row[f"heard_{side}"] = _heard(install, spelling)
                    row[f"variant_{side}"] = _as_variant(install, spelling)
                row["kept"] = term if row["heard_install"] and not row["heard_wiki"] else wiki
                report["disagreements"].append(row)
                if row["kept"] == term:
                    respelled[wiki] = term
                continue
        if target is None:
            report["install_rejected"][term] = "no wiki page"
            continue
        spelled, title = term, wiki_terms.term_of(target)
        if title != term and _near(term, [title]) and _heard(install, term) <= _heard(install, title):
            spelled = title
        if _fold(respell.get(spelled, spelled)) in {_fold(t) for t in have}:
            continue
        on_a_page = target in linked or term in linked_words
        if config.get("several_series") and not (on_a_page or _heard(install, term) or _heard(install, spelled)):
            report["install_rejected"][term] = "no episode link, no count recorded"
            continue
        have.append(respell.get(spelled, spelled))
        report["install_added"].append(respell.get(spelled, spelled))
    report["install_hard_fixes"] = dict(install.get("hard_fixes") or {})
    return respelled


def _sweep_words(paths: list) -> list[str]:
    """Ordinary words a name must not be written over: the corpus files, every lowercase listed word of four or more letters,
    and the dropped-g form of every -ing word (the speech model writes "junkin")."""
    words: set[str] = set()
    for path in paths:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        words |= {w.strip().lower() for w in lines if w.strip() and not w.startswith("#")}
    words |= {w for w in glossary.ordinary_words() if len(w) >= 4}
    words |= {w[:-1] for w in words if w.endswith("ing") and len(w) > 4}
    return sorted(words)


def _rewrites(names: list, open_names: set, words: list) -> set[str]:
    """The open names some word would be rewritten into."""
    closed: set[str] = set()
    while True:
        live = open_names - closed
        gloss = {"names": names, "exact_only": [n for n in names if n not in live]}
        shut = {"names": names, "exact_only": names}
        found = set()
        for word in words:
            out = glossary.correct(word, gloss)[0]
            if out != word and out != glossary.correct(word, shut)[0]:
                found |= {n for n in live if n.lower() == out.lower().strip(".,!?'\"")}
        if not found:
            return closed
        closed |= found


def _sweep(names: list, open_names: set, corpus: list) -> set[str]:
    """``_rewrites`` under the installed word list and under the bundled list a host without one falls back to."""
    words = _sweep_words(corpus)
    closed = _rewrites(names, open_names, words)
    saved = (glossary.WORDLIST_PATH, glossary._WORDS)
    glossary.WORDLIST_PATH, glossary._WORDS = "", None
    try:
        closed |= _rewrites(names, open_names - closed, words)
    finally:
        glossary.WORDLIST_PATH, glossary._WORDS = saved
    return closed


def _weak(name: str) -> bool:
    return len(name) < WEAK_LENGTH and len(glossary.jellyfish.metaphone(name)) < glossary.MIN_PHONETIC_CODE_LEN


def _prompt(title: str, about: str, items: list) -> str:
    head = f"This is {title}, {about}. Spell names correctly: "
    picked: list[str] = []
    covered: set[str] = set()
    for item in items:
        words = set(item.split())
        if words <= covered or len(head + ", ".join([*picked, item])) + 1 > MAX_PROMPT:
            continue
        picked.append(item)
        covered |= words
    return head + ", ".join(picked) + "."


def build(config: dict, data: dict, corpus: list, install: dict | None = None) -> tuple[dict, dict]:
    """(glossary, report) from what ``gather`` read, by the rules in the module docstring."""
    if glossary.jellyfish is None:
        raise RuntimeError("jellyfish is not installed, so names cannot be checked against the sound-alike correction")
    if glossary.wordlist_status() == "missing":
        raise RuntimeError(f"word list {glossary.WORDLIST_PATH} unreadable: set WORDLIST_PATH to the image's word list")
    report: dict = {"install_added": [], "install_rejected": {}, "install_hard_fixes": {}, "disagreements": []}
    names, phrases, main, leads = _cast_terms(config, data, report)
    cast_names = list(names)  # only the wiki's cast pages and "verify" protect an ordinary word from cleaning
    added = config.get("add", [])
    names += [n for n in added if n not in names and len(n.split()) == 1]
    phrases += [p for p in added if p not in phrases and len(p.split()) > 1]
    leads += added

    if install is not None:
        respelled = _merge_install(config, install, data, names, phrases, report)

        def respell(term: str) -> str:
            return " ".join(respelled.get(w, w) for w in respelled.get(term, term).split())

        names, phrases, main, leads, cast_names = (
            list(dict.fromkeys(map(respell, terms))) for terms in (names, phrases, main, leads, cast_names)
        )

    listed = {"names": names, "phrases": phrases, "token_fixes": {}, "phrase_fixes": {}}
    ordinary = glossary.ordinary_words()
    term_names, term_phrases = wiki_terms.select(data["terms"], listed, ordinary, set(config.get("drop", [])))
    doc = {
        "show": config["show"],
        "wiki": config["wiki"],
        "names": [*names, *term_names],
        "phrases": [*phrases, *term_phrases],
        "hard_fixes": {},
        "verified": [*cast_names, *config.get("verify", [])],
    }
    doc, report["removed"] = community_glossary.clean_glossary(doc)

    candidates = {n for n in doc["names"] if n in leads and len(n) > 1 and not _weak(n) and not glossary.is_ordinary_word(n)}
    closed = _sweep(doc["names"], candidates, corpus)
    open_names = [n for n in doc["names"] if n in candidates - closed]
    doc["exact_only"] = [t for t in [*doc["names"], *doc["phrases"]] if t not in open_names]

    # Full names of the main cast first, then open names no full name carries; then the rest, without unheard technique
    # and item names.
    rest = [t for t, info in {**term_names, **term_phrases}.items() if info["kind"] not in ("technique", "item")]
    about = config.get("about", "a Japanese anime (English dub)")
    doc["initial_prompt"] = _prompt(config.get("title") or config["show"], about, [*main, *added, *open_names, *names, *rest])

    report.update(
        show=config["show"],
        episodes=data["episodes"],
        main_cast=main,
        open=open_names,
        closed_by_sweep=sorted(closed),
        kept_ordinary=[n for n in doc["names"] if glossary.is_ordinary_word(n)],
        counts={"names": len(doc["names"]), "phrases": len(doc["phrases"]), "cast_names": len(cast_names)},
    )
    return doc, report


def format_report(config: dict, report: dict) -> str:
    def listed(terms) -> str:
        return ", ".join(f"`{t}`" for t in terms) or "none"

    counts = report["counts"]
    lines = [
        f"## {report['show']}",
        f"- wiki: {config['wiki']}; anime episode pages read: {report['episodes']}",
        f"- counts: {counts['names']} names ({counts['cast_names']} from the cast), {counts['phrases']} phrases",
        f"- main cast: {listed(report['main_cast'])}",
        f"- open to correction: {listed(report['open'])}",
        f"- closed because an ordinary word would become them: {listed(report['closed_by_sweep'])}",
        f"- ordinary words kept as verified cast names: {listed(report['kept_ordinary'])}",
        f"- characters left out as descriptions: {listed(report['left_out'])}",
        f"- minor characters left out once the cast filled {CAST_CAP} characters: {report['no_room']}",
        f"- removed by cleaning: {listed(report['removed'])}",
        f"- added from the install's glossary: {listed(report['install_added'])}",
        f"- in the install's glossary, not added: {listed(f'{t} ({why})' for t, why in report['install_rejected'].items())}",
        f"- install hard_fixes, not taken: {listed(f'{a} -> {b}' for a, b in report['install_hard_fixes'].items())}",
    ]
    for row in report["disagreements"]:
        lines.append(
            f"- disagreement: wiki `{row['wiki']}` (heard {row['heard_wiki']}, written {row['variant_wiki']} times as a "
            f"variant) / install `{row['install']}` (heard {row['heard_install']}, written {row['variant_install']} times): "
            f"kept `{row['kept']}`"
        )
    return "\n".join(lines) + "\n"


def _cached(config: dict, cache: str) -> dict:
    asked = {key: config.get(key) for key in ("wiki", "characters", "episodes", "episode_match", "terms")}
    asked["reads"] = "linked"  # what gather returns; change it when that changes, so an old cache is not used
    digest = hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:16]
    path = Path(cache) / f"{digest}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    data = gather(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    common.write_json_atomic(str(path), data, trailing_newline=True, ensure_ascii=False)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--cache", required=True)
    parser.add_argument("--install", type=Path, help="a glossary an install built for this show")
    parser.add_argument("--words", nargs="+", default=CORPUS, help="word corpora no name may be written over")
    args = parser.parse_args(argv)
    try:
        config = json.loads(args.config.read_text(encoding="utf-8"))
        show = config["show"]
        if Path(show).name != show:
            raise ValueError(f"show name {show!r} cannot be a file name")
        install = json.loads(args.install.read_text(encoding="utf-8")) if args.install else None
        doc, report = build(config, _cached(config, args.cache), args.words, install)
        args.out.mkdir(parents=True, exist_ok=True)
        common.write_json_atomic(str(args.out / f"{show}.json"), doc, trailing_newline=True, indent=2, ensure_ascii=False)
        (args.out / f"{show}.report.md").write_text(format_report(config, report), encoding="utf-8")
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f"build_glossary: {exc}", file=sys.stderr)
        return 1
    print(f"{show}: {report['counts']['names']} names, {len(report['open'])} open to correction")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
