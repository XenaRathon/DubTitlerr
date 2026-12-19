# feat(webhooks): add POST /api/webhook/scryer for Scryer's webhook notification plugin (#182)

Status: open
Created: 2026-12-19
Type: code
Review: reviewer then critic, both Freebuff (a different model for the critic); this adds a public, token-gated route, so the critic pass stays
Assigned: coder (pi OpenDesign Go DeepSeek V4.1 Flash 1214) - core coder seat, idle after task 20261219-offline-tools-confidence; the issue already holds the full design, so a cold seat can build it
Reason: issue XenaRathon/DubTitlerr#182 is filed and its five maintainer questions are answered (below). The route is the next step of the SaxxyToo coordination (#199): the fork will port it from the payload contract and fixtures.
Owns: review_webhooks.py, review_auth.py, tests/test_review_webhooks.py, tests/test_review_auth_roles.py, tests/fixtures/webhooks/scryer_*.json, tests/fixtures/webhooks/README.md, specs/arr-webhooks/spec.md, docs/wiki/Reference.md, docs/AGENT-GUIDE.md, changelog.d/scryer-webhook-route.md, .procoder/todo/20261219-scryer-webhook-route.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-scryer, branch `feat/scryer-webhook-route`, from origin/main b925a96 (`.venv` is linked)

## Description

The design is the body of GitHub issue XenaRathon/DubTitlerr#182 ("Scryer webhook route"). Read it from `/home/xena/work/code/.team/notes/scryer-issue-draft.md`, lines 3 to 177 only (identical to the filed issue; ignore everything from the line `## For Xena` on, that is internal). Then read `/home/xena/work/code/DubTitlerr-scryer/review_webhooks.py` and `specs/arr-webhooks/spec.md` in full before changing anything. The issue names the payload fields, the mapping table, the failure behaviour, the fixture list and the criteria; build exactly that.

Decisions on the issue's five questions (user, 2026-12-18; they override the issue wherever it says "proposed" or asks):
1. `import_complete` with `import.upgrade: true` maps to Upgrade; with `upgrade` false or absent it maps to Download. `upgrade` events map to Upgrade.
2. The "ignored event" log line is for Scryer events only. Do not add logging to the Sonarr or Radarr paths. One line with the `event_type` and the ignore reason; never the token, query string, URL or payload body. Look at how the other modules emit diagnostics and follow that.
3. No anime hint for Scryer: leave `is_anime_hint` untouched.
4. Fixtures are hand-written from the SDK shape in the issue, in the style of the existing ones (synthetic library paths, fake ids, no tokens, no real names). `tests/fixtures/webhooks/README.md` says so and lists the new files.
5. Extend `specs/arr-webhooks/spec.md` with a Scryer section (route, payload mapping, fixtures, failure behaviour); do not add a second spec file.

One correction to the issue, found by the lead on 2026-12-19: wiring the route into `WEBHOOK_ROUTES` is not enough. `review_auth.py` keeps a role table (`register_routes`, around line 589) where the Sonarr and Radarr webhook routes are `"public"`; `_required_role` gives an unlisted route the `admin` role, so without a `("POST", "/api/webhook/scryer"): "public"` entry the route would be refused for every real request. Add that entry with the same comment style as the two beside it, and add the new route next to the Sonarr and Radarr entries in the two lists in `tests/test_review_auth_roles.py` (around lines 51 and 238). Also check `review_server.py` where it reads `review_webhooks.WEBHOOK_ROUTES` (around lines 1066 and 1732) and `_NO_PRINCIPAL_PREFIXES` in `review_auth.py`: say in the Result whether either needs a change (the issue says no; verify it with a request-level test through the server path, not only by reading).

Docs in scope, small: add the route to the table in `docs/wiki/Reference.md` (around line 644) and to the Sonarr and Radarr webhooks bullet in `docs/AGENT-GUIDE.md` (around line 131), saying `?token=` is how Scryer authenticates because its plugin cannot send headers. Leave `docs/wiki/How-To-Guides.md`, `compose.yaml` and the README for the release docs pass; list them in the Result as follow-ups.

Out of scope: any change to the Sonarr or Radarr behaviour (their tests and fixtures must pass unchanged), the review request queue format, `review_requests`, new env vars, new dependencies, Docker or image changes, `text/plain` support, `PUT` support, anything outside Owns.

Security checks the review will repeat, so test them: the token is accepted from `?token=` and from `X-Webhook-Token`; unset `WEBHOOK_TOKEN` gives 404, missing token 401, wrong token 403; `PUT` and `GET` give 404; the token never appears in a log line, an error body or a response; a path that maps outside `ANIME_ROOT` is ignored with 200, never enqueued.

Tests: add Scryer tests to `tests/test_review_webhooks.py` in its existing style, one per fixture in the issue's list (the issue lists ten, one optional) plus the route tests it names. Bug-fix rule does not apply, but each new test must fail on origin/main without your change; run the new tests before the implementation and paste the failure in the Result.

Changelog: one fragment `changelog.d/scryer-webhook-route.md` with a `### Added` line and a `### Contract changes` section (a new public route and its auth entry), as in the issue's example. Fix the wording if the fold script wants different headings: check with `python3 -I scripts/changelog_fold.py --version 0.4.5 --date 2026-12-19 --dry-run`.

Gate, from the checkout: the new tests first (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_review_webhooks.py tests/test_review_auth_roles.py`), then the full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -o cache_dir=/tmp/pytest-cache-scryer`, then `PATH="$PWD/.venv/bin:$PATH" procoder check`. Paste exit codes and the last summary line of each in the Result. No em dashes in code, docs or fragments. One `feat(webhooks): ...` commit with no AI trailer; do not push. Leave the Evidence section, Status and the criteria boxes untouched. If you need a file outside Owns, stop and put it in the Result as an escalation.

## Acceptance criteria

- [ ] `POST /api/webhook/scryer` is accepted by the receiver and the auth table: it is in `WEBHOOK_ROUTES`, listed `public` in `review_auth.py`, and a request-level test through the auth layer shows a valid `?token=` request is enqueued and not refused for lack of a role.
- [ ] Token and method rules hold: `?token=` and `X-Webhook-Token` work; unset `WEBHOOK_TOKEN` gives 404, missing 401, wrong 403; `PUT` and `GET` give 404; the token never appears in logs, errors or responses.
- [ ] `import_complete` enqueues Download, or Upgrade when `import.upgrade` is true; `upgrade` enqueues Upgrade; `download`, `grab`, `rename`, `import_rejected`, health, subtitle, request and unknown events return 200 ignored with a reason, and one log line with the event type and reason is written for Scryer ignores only.
- [ ] The field mapping follows the issue's table with the decisions above: `title.path` with file-path fallback, `REMOTE_PATH_MAPPINGS` and `ANIME_ROOT` confinement, raw remote path stored in `webhook.remote_path`, string season and episode numbers coerced, multi-episode files, season 0 becomes `None`, movies get null season and `episode_re`, no anime hint.
- [ ] The existing queue, validation, dedup and 409 handling are reused (no parallel queue), and every Sonarr and Radarr test and fixture passes unchanged.
- [ ] The Scryer fixtures from the issue exist under `tests/fixtures/webhooks/` with their tests, the fixtures README and `specs/arr-webhooks/spec.md` describe them, and the wiki Reference table, the agent guide bullet and the changelog fragment (with a `### Contract changes` entry) are added.
- [ ] The full suite and `procoder check` pass, and the diff touches only files listed under Owns.

## Evidence

## Result
