# feat(requests): a run request can cover a range of seasons

Status: open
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

- [ ] The helper exists in `common.py`; `derive_generate_only_re` and the matching copies use it; from == to output is byte-identical to `origin/main` for the existing test cases (show the test).
- [ ] A range request validates, stores `season_from`/`season_to`, and its regex matches exactly the seasons in range; S1–3 doesn't match S10/S13 (tests).
- [ ] Invalid ranges (from > to, span > 50, zero or negative) get a 400 naming the field (tests).
- [ ] The Runs form takes an optional "to season", validates it, and the table shows ranges (web tests).
- [ ] Gate and suites pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
