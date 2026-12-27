# fix(glossary): wiki candidates for multi-word pages and aliases (#166, #167)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder (code-coder), reviewer: (code-critic), critic: (code-critic2)
Reason: user approved the 0.5.x backlog batch (2026-12-27).
Owns: the glossary mining, acquisition and verification code, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-wiki (worktree, branch `fix/wiki-candidates`)

## Description

Read the repo AGENTS.md first. First check whether current main already does any of this; if a part is done, change nothing for it and show the evidence. A first attempt was rejected three times; read /home/xena/work/code/.team/reviews/20261226-glossary-match/reviewer-2baad42.json (S1) before designing, and you may read the worktree /home/xena/work/code/DubTitlerr-glossmatch for reference without changing it. Ranking titles by share of words fails on the real One Piece wiki. Use real wiki page titles as test fixtures (fetch them read-only, then store them in the test so tests make no network call), and use the page type from categories or infobox where ranking by words is not enough.

### Issue #166: fix(glossary): wiki candidates miss multi-word pages and aliases containing the heard term

Found while hand-judging 42 glossary decisions where two decision models disagreed (2026-12-17). For several heard terms the wiki candidate list did not contain the page the term actually refers to, so no decision model could pick it:

- "Black" → the Black Cat Pirates
- "Mont" → Mont Blanc Cricket
- "Nobles" → World Noble
- "Sunday" → Miss All Sunday (an alias of a main character)
- "Knight" → the Sky Knight

The candidates come from fuzzy title matches on the single heard token. Multi-word pages where the token is one word of the title (or of a known alias) are missed or ranked out of the top candidates.

Fix: when building candidates, also look up wiki titles and redirects/aliases that contain the heard token as a whole word, and rank those alongside the fuzzy matches. Add tests with invented titles.

### Issue #167: fix(glossary): a wiki title that only contains the heard name is offered as that name's entity

Found while hand-judging glossary decisions (2026-12-17). The wiki page "Luffy, Law" is an animated short, not a character, but it was offered (and picked by one decision model) as the entity for the heard name "Luffy". A title that merely contains the heard name is not the same named entity.

Fix: down-rank or filter candidates whose page is not a character/place/organisation entry (use the wiki's categories or infobox type where available), and never treat a title that only contains the term as a match for a bare name when a page for the name itself exists. Tests with invented titles.


## Acceptance criteria

- [ ] A whole-word match in a multi-word title or alias is offered as a candidate (#166).
- [ ] A title that only contains a bare name is not chosen over the page for the name itself, shown on real wiki titles including the S1 cases (#167).
- [ ] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence

## Result

Implemented both issues. Current main did none of this: `HEAD:glossary_verify.py`'s `candidates` was only `difflib.get_close_matches(term.lower(), titles, cutoff=0.62)`, with no whole-word, alias, or page-type pass.

### What changed

- `glossary_verify.py` — Added `page_type()` (character/place/organisation/other from wiki categories), `candidate_score()`, and whole-word candidate matching over multi-word titles and redirect aliases, in `WHOLE_WORD_SLOTS = 4` slots of their own so fuzzy hits survive. Entity pages rank above disambiguation/episode/animated-short pages, and the name's own page ranks first. Added `fetch_aliases()`, `fetch_page_types()`, and `wiki_metadata()`; `fetch_titles()` caches redirect aliases and page types beside titles; `_verify()` passes the cached metadata to `candidates()`.
- `glossary_acquire.py` — Loads cached aliases/page types and passes them to tier-B `candidates()`.
- `tools/glossary_bakeoff.py` — Candidate scores use production `candidate_score()` and cached metadata, so bake-off item scores match production ordering.
- `tests/test_glossary_verify.py` — Invented-title tests and real-One-Piece fixture tests for #166/#167, page types, metadata caching, and verify integration.
- `tests/fixtures/onepiece_wiki_candidates.json` — Read-only capture from `https://onepiece.fandom.com/api.php` (2026-12-27): 8,186 non-redirect titles, 7,276 redirect aliases, and categories for 315 relevant pages; tests make no network call.
- `docs/wiki/Reference.md`, `docs/wiki/How-To-Guides.md` — Documented alias/whole-word candidates, category ranking, and cache fallback.
- `changelog.d/glossary-wiki-candidates.md` — Changelog fragment for the fix.

### Evidence

- **#166 whole-word match offered** — `python3 -m pytest tests/test_glossary_verify.py tests/test_glossary_bakeoff.py tests/test_glossary_acquire.py tests/test_write_json_atomic.py` → `490 passed in 18.06s`. Real-fixture assertions offer `Black Cat Pirates` for `Black`, `Mont Blanc Cricket` for `Mont`, `World Noble` for `Nobles`, `Nico Robin` for `Sunday` (via `Miss All Sunday`), and `Gan Fall` for `Knight` (via `Knight of the Sky` on the recorded wiki).
- **#167 bare-name page wins** — Same run; real-fixture `candidates("Luffy")` returns `Monkey D. Luffy` first and `Luffy, Law` later; `Black Cat Pirates` ranks before `Black (Disambiguation)`; `page_type()` classifies `Monkey D. Luffy`/`Black Cat Pirates`/`Black Island` as character/organisation/place and `Luffy, Law` as other.
- **Changelog, docs, lint, touched tests** — `procoder lint glossary_verify.py glossary_acquire.py tools/glossary_bakeoff.py tests/test_glossary_verify.py` → `0 finding(s) (0 blocking)`. `procoder check --paths-from` on `tests/fixtures/onepiece_wiki_candidates.json docs/wiki/How-To-Guides.md docs/wiki/Reference.md changelog.d/glossary-wiki-candidates.md` → `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)` (exit 0). Touched-file tests above: 490 passed.

### Escalations

- **Full `procoder check` is blocked by three pre-existing suite failures outside this task's Owns.** `procoder check` invokes `pytest -q tests` (verified in process list) and the full suite run took 5m56s with exit 1, failing only `tests/test_community_glossary.py::test_deeply_nested_json_raises_value_error_not_recursion_error` and `tests/test_review_webhooks.py::test_deeply_nested_json_returns_400_on_all_routes` (Python 3.14 no longer raises on 10k-deep JSON) and `tests/test_export_subtitles.py::test_publisher_processes_every_show_when_ffmpeg_reads_stdin` (`ModuleNotFoundError: No module named 'pysubs2'` in the subprocess environment). I did not modify those unrelated tests. The changed Python files' lint and format checks are clean, and all 490 touched-file tests pass.
- **Wiki-data note:** on the recorded One Piece wiki, `Sky Knight` is not a page title/redirect; the matching alias is `Knight of the Sky` → `Gan Fall`. `Nobles` redirects to `Noble` while `World Nobles` redirects to `World Noble`; the candidate list offers both target pages, with `World Noble` (organisation) ranked above `Noble` (position/other).
- **Old cache behavior:** metadata (aliases/page types) is populated on the next normal title-cache refresh (or clearing `WIKI_CACHE_DIR`); until then candidates rank by titles alone and the fallback is logged.

## Review

e7618d9 reviewer @ code-reviewer: REJECT, verdict file reviews/20261227-wiki-candidates/reviewer-e7618d9.json
criteria 3/3 met
1. [S1] `glossary_verify.py:1817` — should-fix: fetch_page_types classifies a page from one response at a time and overwrites it on every continuation round. MediaWiki prop=categories continuation returns every page of the 50-title chunk in each response, but only pages with more categories to come carry a 'categories' key. A page fully listed in round 1 comes back in round 2 with no categories, and 'out[title] = page_type(cats)' sets it to page_type([]) = 'other'. Verified on the live One Piece API, read-only, with the coder's own fixture pages. At cllimit=max the 50 most-categorised pages total 482 categories, so one request suffices and all 50 match. With continuation forced (cllimit=100, 5 requests, 4 with 'continue'), 36 of 50 pages come back wrong, including Monkey D. Luffy, Nico Robin, Sanji, Jinbe and Brook as 'other' instead of 'character'. An 'other' page loses #167's protection: _exact_score drops the name's own page from 1.0 to CAND_CUTOFF (0.62), and candidates() drops 'other' pages from the whole-word slots. So on any chunk whose 50 titles carry more than 500 categories (a heavily categorised wiki, or a future One Piece category growth past the current 482-per-chunk peak), the character pages vanish or sink below an animated short, silently, for the 30-day cache life. The fixture's categories were captured outside this function, so no test exercises it. Fix: accumulate categories per title across rounds (out_cats.setdefault(title, []).extend(...)) and classify once after the chunk's last round, then add a mocked two-round continuation test.
2. [N1] `tests/test_glossary_verify.py:1` — nit: Each of these mutants passes all 471 glossary tests (each replacement checked to apply exactly once). (a) Redirect-chain flattening in fetch_aliases ('while target in aliases' -> no loop): an alias to a redirect would point at the redirect title, which is not in titles. (b) The glossary_acquire.py tier-B wiring: passing no aliases or page_types passes, so acquire's #166/#167 behaviour is untested. (c) The 'other' filter on whole-word extras in candidates(). (d) The entity band (0.90/0.87 flattened to 0.80/0.77). (e) WHOLE_WORD_SLOTS 4 -> 3. One more, the separator check in _whole_word_score, is equivalent, because candidates() filters separators before calling it. Add a fetch_aliases test with a two-hop chain, an acquire test that asserts the metadata reaches candidates(), and an invented-title test where an 'other' whole-word page would otherwise take a slot.
3. [I1] `glossary_verify.py:1881` — info: Request cost: a title-cache refresh now also fetches every redirect and the categories of every page. For One Piece that is about 15 redirect-index pages, 146 redirect-resolve calls and 164 category calls, so about 325 requests on top of the ~17 allpages pages. It runs once per WIKI_CACHE_TTL (30 days) inside the first verify or acquire run after expiry, under that run's timeout. A failure leaves the titles intact (best-effort, logged). This is acceptable, but a giant wiki multiplies it, and the redirect index gives up entirely past 80 pages (40k redirects), with a log line.
4. [I2] `.procoder/todo/20261227-wiki-candidates.md:1` — info: Checks: git-ro HEAD = e7618d9510e5f9ce21de4b16a945f7f75c3919bc = REVIEW_SHA; status clean; close-gate --criteria-hash = ae73f1fa... matches; one feature commit on top of the dispatch commit. reviewer-2baad42 S1 is addressed on the recorded real titles: entity page types plus the separator rule replace word-share ranking, and redirects supply Sunday, Nobles and Knight. The coder notes that 'Sky Knight' is not on the wiki and that 'Knight of the Sky' -> Gan Fall is offered instead; the lead may want to confirm that this is the page the hand-judged decision meant. For the lead: the coder's 'pre-existing suite failures' escalation is an environment artefact. With the DubTitlerr venv first on PATH the full suite passes, so procoder check should be re-run that way. The 16,613-line fixture is a read-only capture of public wiki titles, which is fine for a public repo.
