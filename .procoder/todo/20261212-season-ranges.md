# feat(requests): a run request can cover a range of seasons

Status: closed 2026-12-12
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: new Claude bench coder (user 2026-12-12; DeepSeek near its monthly cap); spec carried over from the 2026-11-05 plan, user-approved for 0.4.0.
Owns: review_requests.py, review_webhooks.py (episode regex only), ordering.py (season regex only), glossary_verify.py (the season regex near line 1344 only), common.py (new regex helper only), web/src/lib/runs.js, web/src/pages/Runs.svelte (form only), tests/test_review_requests.py, tests/test_generate_only_re.py, tests/test_season_regex.py (new), web/tests/runs.test.mjs, web/tests/fixture_server.py, .procoder/todo/20261212-season-ranges.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-seasons, branch `feat/season-ranges`, from origin/main 98ad3d5
Line numbers below are as of 88094fd; re-locate them at 98ad3d5 (main moved on).

## Description

A run request targets one season or a whole show. Users want one request for several seasons ("queue a show's early arcs in one request", wiki roadmap). Also, the season/episode filename regex is built in four places, which this task folds into one helper.

1. **One helper.** Add to `common.py` a function that builds the season/episode filename regex for a season range and an optional episode filter, e.g. `season_episode_re(season_from=None, season_to=None, episode_re=None) -> str`. It reproduces today's single-season branch exactly when from == to (`review_requests.py:369-392`, `derive_generate_only_re`), and for a range matches each season in it, bounded so S1–3 never matches S10 or S13, with `S01`-style padding accepted. Move `derive_generate_only_re` onto it. Then replace the other copies only where they build the same thing: `ordering.py:24`, `review_webhooks.py:97` and `:155` (`_episode_re`), `glossary_verify.py:1344`. If a copy differs in meaning, leave it and say why in Result.
2. **Request body.** `season` accepts a positive int (as today) or `{"from": a, "to": b}` with `1 <= a <= b` and `b - a <= 49` (span cap 50). Store `season_from`/`season_to` in the request document; a document with only `season` still reads as from == to. Validation errors are 400 with a message naming the field. Webhook-created requests are unchanged.
3. **Duplicate check** (`create`, around `review_requests.py:415-433`): a pending request is a duplicate only when show, season range, `episode_re` and (if present) `force` all match. Keep the current behaviour otherwise.
4. **Runs form** (`web/src/pages/Runs.svelte:102-125`, `web/src/lib/runs.js:29` and `:73`): "Season" plus an optional "to season" field; blank means a single season. Client validation mirrors the server (positive ints, from <= to, span <= 50). The table shows "S1–S3" for a range.
5. **Tests:** the helper (range bounds, S10/S13 not matched by 1–3, padding, with and without `episode_re`, from == to equals today's output byte for byte); request validation and storage; duplicate check; old single-season documents; the form and client validation. Stub any new behaviour in `web/tests/fixture_server.py`.

Out of scope: force/re-run, removing requests, run status, and everything not in Owns.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] The helper exists in `common.py`; `derive_generate_only_re` and the matching copies use it; from == to output is byte-identical to `origin/main` for the existing test cases (show the test).
- [x] A range request validates, stores `season_from`/`season_to`, and its regex matches exactly the seasons in range; S1–3 doesn't match S10/S13 (tests).
- [x] Invalid ranges (from > to, span > 50, zero or negative) get a 400 naming the field (tests).
- [x] The Runs form takes an optional "to season", validates it, and the table shows ranges (web tests).
- [x] Gate and suites pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=5f05bbb69458ca8c212bebdcd874f8128896d4a39269e02cbccc01b3e7ff5a9b -->

Head: 3a898e505175b1f9e6b35f845fe44e4bc3045956
Criteria sha256: 5490eeeb78c5a489b462826b3c834bdf86b954b8a665ecbbe007bc0342406e27

- reviewer: code-coder2; review_sha c5d05da14cdfaf00f0e80dd348f58e9ce0a7671f; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-season-ranges/reviewer-c5d05da.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha c623fa10b223a8ca1e967ccdd19be655200298ab; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-season-ranges/critic-c623fa1.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49022362662/job/150786783496 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49022362662/job/150786783566 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49022362662/job/150786783314 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49022362662/job/150786783555 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49022362662/job/150786783570 |

<!-- close-gate:end -->

## Result

Outcome: all five spec points done on `feat/season-ranges` (commits bdcf6f0, 1278b60), nothing pushed. Gate: 0 BLOCKING; full suite and web suite pass.

### What changed

- `common.py`: new `season_episode_re(season_from, season_to, episode_re)`. from == to (or `to` omitted) emits today's string; a range emits `[Ss]0*(?:1|2|3)` followed by the same bound, so S1–3 never matches S10/S13.
- `review_requests.py`: `derive_generate_only_re` now delegates to the helper (new optional 4th arg `season_to`). `validate` accepts `season` as null, a positive int or `{"from","to"}`, and returns `season_from`/`season_to` (plus `season`, set only for a single season). `create` stores `season_from`/`season_to`, and the duplicate check compares show, range, `episode_re` and `force`. New `_season_range` reads an old document with only `season` as from == to.
- `web/src/lib/runs.js`: `buildRequestBody` sends `{from, to}` for a larger "to season"; `validateForm` mirrors the server; new `formatSeason` and `MAX_SEASON_SPAN`.
- `web/src/pages/Runs.svelte`: "To season (blank = one season)" field; the table cell uses `formatSeason` ("S1–S3").
- Tests: new `tests/test_season_regex.py`; additions to `tests/test_review_requests.py` and `web/tests/runs.test.mjs`.

### Evidence per criterion

- Helper in `common.py`, `derive_generate_only_re` on it, from == to byte-identical: `tests/test_season_regex.py::test_single_season_is_byte_identical_to_origin_main`. It pins 8 outputs of the 98ad3d5 `derive_generate_only_re` as literals, so the check survives the merge. The existing `test_derive_generate_only_re*` tests still pass.
- Range validates, stores, matches exactly: `test_create_range_request_stores_range_and_regex`, `test_validate_season_range_stores_from_and_to`, `test_range_matches_exactly_the_seasons_in_range`, `test_range_spanning_double_digits_is_bounded` (S10/S11/S13, S1–3 and S9–11). Padding and `episode_re` are covered, as is the 50-season span.
- Invalid ranges get a 400 naming the field: `test_validate_rejects_bad_season_ranges_naming_the_field` (18 cases, e.g. `season.to` for from > to or span 51, `season.from` for 0 or negative).
- Duplicate check and old documents: `test_dedup_considers_the_whole_season_range`, `test_dedup_matches_old_documents_that_only_carry_season`.
- Form and client validation: `runs.test.mjs` (`buildRequestBody` range, `validateForm` mirror incl. span 50/51, `formatSeason`). In `web/`: `npx prettier --check src/lib/runs.js src/pages/Runs.svelte tests/runs.test.mjs` clean; `npm run check` 0 errors 0 warnings; `npm test` 113 pass, 0 fail; `npm run build` OK.
- `python -m pytest -q` (worktree `.venv/bin` first on PATH): full suite passes (3m28s).
- `procoder check --paths-from <branch diff>`: 0 blocking (it found one `eqeqeq` in my `formatSeason`, fixed in 1278b60). Remaining output is info-level and `unformatted`: `review_requests.py` and `tests/test_review_requests.py` were already unformatted at origin/main (192 diff lines there), so I left them; two web files read UNCHECKED because the gate can't find `prettier-plugin-svelte` (I ran prettier from `web/` instead).
- `git diff --stat origin/main...HEAD`: only Owns files plus the task file (8 files).
- A bug I hit and fixed: a top-level `from common import ...` in `review_requests.py` broke `gen_loop.sh`, which runs that file under a bare `python3` without pysubs2 (`test_gen_loop_runtime_env.py` failed). The import is now inside `derive_generate_only_re`. `test_review_requests_imports_without_pysubs2` covers it.

### Copies left alone (point 1)

`ordering.py:24` (`_SE`), `review_webhooks.py:97` (`_path_episodes`) and `glossary_verify.py:1344` (`_MULTI_EPISODE`) parse an `SxxEyy` tag out of a filename and don't build a filter. `review_webhooks._episode_re` builds an episode-only branch with no season token (and a `[Ss]0*0[Ee]` specials anchor), which differs in meaning. None of them touch the new helper. `test_generate_only_re.py` needed no change.

### Escalations

- Outside Owns: `web/tests/browser/runs.spec.ts` finds the field with `getByLabel('Season (optional)')`, which matches by substring. I named the new label "To season (blank = one season)" so the existing spec is not ambiguous. I did not run the Playwright specs, and the spec has no range case. unverified.
- No stub was needed in `web/tests/fixture_server.py`: it serves the real `review_server`, so the range body goes through the real `create`.
- `force`: nothing in this codebase has a `force` field yet, so the duplicate check's `existing.get("force") == clean.get("force")` is None == None today. It will matter once force exists.
- Decision for the lead: a range request stores `season: null` (only a single season keeps `season`), and consumers must read `season_from`/`season_to`. The only reader I found is the Runs table; the gen loop uses `generate_only_re`.

## Review

f2cffe0 reviewer @ code-coder2 (Claude Opus, standing in for the agy reviewer): PASS, verdict file reviews/20261212-season-ranges/reviewer-f2cffe0.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → f2cffe087a32…). Every criterion and every changed hunk checked.

**Criteria:**

1. **Met.**
   - `common.season_episode_re` exists (`common.py:1026`), and `derive_generate_only_re` delegates to it (`review_requests.py:399-411`).
   - I checked independently that the output is byte-identical: origin/main's `derive_generate_only_re` (extracted with `git-ro show`) against the branch's, over 7 seasons (None, 1, 2, 9, 10, 31, 100) × 9 episode filters (None, blank, padded, alternation, trailing `(?!\d)`, a doubled guard): 63 compared, 0 diffs.
   - The four other copies are left alone, and the reasons given are true. `ordering.py:24`, `review_webhooks.py:97` and `glossary_verify.py:1346` parse `SxxEyy` out of a name and don't build a filter. `review_webhooks._episode_re` (`:147-156`) builds an episode-only/specials branch with no season token.
2. **Met.**
   - The range is validated and stored, with `season_from`/`season_to` in the document.
   - I probed the regex for 1–3: it matches S1, S3, S003E01, s02e03 and a bare `S1`, and does not match S10, S13E01, S0 or S4E1.
   - Tests cover the S9–11 and S1–50 bounds as well.
3. **Met.** `_validate_season` (`review_requests.py:272-293`) refuses with 400, naming the field: `season.from` or `season.to` (missing, non-int, bool, ≤0), from > to, a span over 50 (`b-a+1 > 50`, which is the spec's `b-a <= 49`), and unknown keys. 18 parametrized cases.
4. **Met.**
   - The Runs form has a "To season" field.
   - `validateForm` mirrors the server: a positive int, a season required first, from ≤ to, span ≤ 50.
   - `buildRequestBody` sends `{from, to}` only when to > from.
   - `formatSeason` renders `S1–S3`, and an old document with only `season` reads as a single season.
   - Web unit tests: 113 pass, 0 fail.
5. **Met.**
   - Full pytest run through review-run: exit 0, no failures.
   - Targeted tests pass: season_regex, review_requests, generate_only_re, review_webhooks, gen_loop_runtime_env.
   - `procoder check <changed files>`: 0 blocking.
   - The "unformatted" findings on `review_requests.py` were already there: I ran `procoder format` on origin/main's copy and got the same 192 diff lines. The two web files read UNCHECKED because `prettier-plugin-svelte` can't be resolved from the repo root.
   - `git diff --stat origin/main...HEAD` lists only Owns files plus the task file.

**Findings:**

- **nit** `common.py:1043`: `season_episode_re(3, 1)` (to < from) silently builds `[Ss]0*(?:)(?=…)`. That matches `Show S0E01.mkv`, `Show S.E01.mkv` and `Show_s_extra.mkv` (probed). It can't be reached through the API, because `_validate_season` refuses from > to first. A `ValueError` in the helper would stop a future direct caller from getting a near-match-all filter.
- **info:** the Runs table now shows `S1` where it used to show `1` for single-season requests. That's intended by the spec; no browser spec asserts the cell.
- **info, unverified:** I didn't run the Playwright browser specs, and the coder didn't either. `runs.spec.ts:8` uses `getByLabel('Season (optional)')`. The new label "To season (blank = one season)" doesn't contain that string, so the locator should stay unambiguous; I checked this by reading, not by running.

b1a3a36 critic @ critic: PASS, verdict file reviews/20261212-season-ranges/critic-b1a3a36.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → b1a3a363…). The code is the same as f2cffe0; HEAD adds only the task-file commit.

- **Reviewer findings:**
  - R1 confirmed, and widened in C1 below.
  - R2 confirmed.
  - R3 confirmed by reading only; the Playwright run is blocked (C3).
- **Regex bounds:** probed with `re.search` on basenames, the way `generate.filter_only_re` uses the regex.
  - 1–3 matches S1, S01, S001, s2e3, `S03 - 02`, `[S02E01]` and a bare S1. It does not match S10, S13, S12, S0, S00, S4 or S010.
  - 9–11 matches S9, S09, S10, S11 and S011. It does not match S1, S12, S91 or S110.
  - 1–12 backtracks correctly: S12 and S2 match, S13, S120 and S21 do not.
  - With `E0*5`: S1E05 and S03E5 match. S10E05, S13E05, S1E15, S1E050 and S0E05 do not.
  - A range starts at 1 or higher, so specials (S0) can't be in one.
  - `gen_loop.sh` passes the regex through `read -r` and a quoted env var, so the `|` a range adds is safe.
- **Old single-season documents:** I followed every reader.
  - `next`/`unpack`/the gen loop read only the stored `generate_only_re`.
  - `prune`, `start`, `finish` and `requeue` don't touch season.
  - `_season_range` reads an old `season: 2` as (2, 2), and a whole-show `season: null` as (None, None).
  - `formatSeason` gives `S2` or `—` for old documents.
  - Webhook requests still go through `create` with an int season.
- **Dedup without force:** the request side and the old document both give None, so the behaviour is unchanged. The clause is dead code today and has no test (C2, info).
- **Import moved into `derive_generate_only_re`:** only `create` calls it (grep). None of the gen-loop subcommands (`next`, `unpack`, `start`, `finish`, `requeue`, `prune`, `window-open`, `write-effective-env`) reach it, so a bare `python3` never imports `common`/pysubs2. `review_server` already imports `common`.
- **Tests:** critic re-run of 7 targeted suites (season_regex, review_requests, generate_only_re, review_webhooks, gen_loop_runtime_env, gen_loop_requests, review_routes_webhooks): rc 0, 186 passed.
- **New findings:**
  - C1 (nit, `common.py:1035`): the helper has no guards of its own. `season_episode_re(None, 3)` drops `season_to` and filters the whole show. `(0, 2)` includes specials. A reversed range is R1. The API can't reach any of these; a direct caller could.
  - C2 (info, `review_requests.py:454`): the force clause is dead code and has no test until force exists.
  - C3 (info): `runs.spec.ts` could not run here. All 18 tests fail at launch because `chromium_headless_shell-1248` is not installed. Run it before merge on a host that has the browsers.

c5d05da reviewer @ code-coder2 (Claude Opus, re-review after the merge of origin/main): PASS, verdict file reviews/20261212-season-ranges/reviewer-c5d05da.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → c5d05da1…). The merge parents are `fe7e2f3` (branch) and `863a334` (origin/main, the PR #70 merge). Between my earlier PASS (`f2cffe0`) and `fe7e2f3`, only the task file changed: the reviewer and critic PASS notes, `diff --stat f2cffe0 fe7e2f3` → 1 file.

**The merge adds nothing beyond PR #70, and resolves no conflict** (verified byte for byte):

- `git diff 863a334 HEAD` equals `git diff 98ad3d5 fe7e2f3` (the season-ranges change as reviewed, task file included), ignoring the `index` lines. It covers 8 files, +543/−36: the task file, `common.py`, `review_requests.py`, the two test files, `runs.js`, `Runs.svelte` and `runs.test.mjs`.
- `git diff fe7e2f3 HEAD` equals PR #70's own patch, `git diff 98ad3d5 863a334`, again ignoring the `index` lines. That's 4 files: the filelock-bump task file, `CHANGELOG.md`, `uv.lock` and `web/package-lock.json`.
- The two sides change no file in common (`comm -12` of their name lists is empty), so no hunk could have needed conflict resolution.

**Tests at the merge:**

- I ran the full suite on a scratch venv built from the merged lock (`filelock 4.3.0`, `av 18.1.1`): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `4916 passed in 204.99s`. That's main's 4,876 plus the branch's 40 new tests. The worktree stayed clean.
- Web: `npm test` → 113 pass, 0 fail.
- `procoder check` on the 7 changed source and test files → 0 blocking. The findings are the same as at `f2cffe0`: pre-existing "unformatted" on `review_requests.py` and `tests/test_review_requests.py`, and UNCHECKED on two web files (prettier plugin).

**Criteria:** all five stay met, as at `f2cffe0`. The merge changed none of the files they rest on, and the suites still pass.

**Findings:** none new. My earlier nit stands: `common.py:1043` (`season_episode_re` with to < from), which the API can't reach.

c623fa1 critic @ critic (post-merge): PASS, verdict file reviews/20261212-season-ranges/critic-c623fa1.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → c623fa10…), and the criteria hash matches. c5d05da's parents are fe7e2f3 (my earlier PASS) and 863a334 (origin/main, PR #70). Since the merge, HEAD adds only the task file.

- **The merge carries both patches through unchanged:**
  - The season-ranges patch survives the merge byte for byte: `git diff 863a334 c5d05da` = `git diff 98ad3d5 fe7e2f3` (cmp). This confirms the reviewer's check.
  - PR #70's patch lands in the branch byte for byte: `git diff fe7e2f3 c5d05da` = `git diff 98ad3d5 863a334` (cmp). The two patches touch no common file, and nothing was resolved by hand.
- **CHANGELOG, Unreleased / Security:** three bullets read in order. They are the earlier filelock → 4.2.10 plus setuptools bump, then PR #70's filelock 4.2.10 → 4.3.0 line, then its av 18.1.1 plus cross-spawn 7.1.2 line. Each appears once, and the versions chain correctly.
  - season-ranges adds no CHANGELOG line, per its docs freeze; the 0.4.0 release-docs pass owns that.
  - The missing blank line after `### Removed` is on origin/main already.
- **Not re-run:** the suites after the merge. The only new content is lockfile and CHANGELOG changes, which PR #70's review covered.
