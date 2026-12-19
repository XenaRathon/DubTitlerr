# feat(webhooks): add POST /api/webhook/scryer for Scryer's webhook notification plugin (#182)

Status: closed 2026-12-19
Created: 2026-12-19
Type: code
Review: reviewer then critic, both Freebuff (a different model for the critic); this adds a public, token-gated route, so the critic pass stays
Assigned: coder (pi OpenDesign Go DeepSeek V4.1 Flash 1214) - core coder seat, idle after task 20261219-offline-tools-confidence; the issue already holds the full design, so a cold seat can build it
Reason: issue XenaRathon/DubTitlerr#182 is filed and its five maintainer questions are answered (below). The route is the next step of the SaxxyToo coordination (#199): the fork will port it from the payload contract and fixtures.
Owns: review_webhooks.py, review_auth.py, tests/test_review_webhooks.py, tests/test_review_auth_roles.py, tests/fixtures/webhooks/scryer_*.json, tests/fixtures/webhooks/sonarr_radarr_base_b925a96.json, tests/fixtures/webhooks/README.md, specs/arr-webhooks/spec.md, docs/wiki/Reference.md, docs/AGENT-GUIDE.md, changelog.d/scryer-webhook-route.md, .procoder/todo/20261219-scryer-webhook-route.md (Result only)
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

- [x] `POST /api/webhook/scryer` is accepted by the receiver and the auth table: it is in `WEBHOOK_ROUTES`, listed `public` in `review_auth.py`, and a request-level test through the auth layer shows a valid `?token=` request is enqueued and not refused for lack of a role.
- [x] Token and method rules hold: `?token=` and `X-Webhook-Token` work; unset `WEBHOOK_TOKEN` gives 404, missing 401, wrong 403; `PUT` and `GET` give 404; the token never appears in logs, errors or responses.
- [x] `import_complete` enqueues Download, or Upgrade when `import.upgrade` is true; `upgrade` enqueues Upgrade; `download`, `grab`, `rename`, `import_rejected`, health, subtitle, request and unknown events return 200 ignored with a reason, and one log line with the event type and reason is written for Scryer ignores only.
- [x] The field mapping follows the issue's table with the decisions above: `title.path` with file-path fallback, `REMOTE_PATH_MAPPINGS` and `ANIME_ROOT` confinement, raw remote path stored in `webhook.remote_path`, string season and episode numbers coerced, multi-episode files, season 0 becomes `None`, movies get null season and `episode_re`, no anime hint.
- [x] The existing queue, validation, dedup and 409 handling are reused (no parallel queue), and every Sonarr and Radarr test and fixture passes unchanged.
- [x] The Scryer fixtures from the issue exist under `tests/fixtures/webhooks/` with their tests, the fixtures README and `specs/arr-webhooks/spec.md` describe them, and the wiki Reference table, the agent guide bullet and the changelog fragment (with a `### Contract changes` entry) are added.
- [x] The full suite and `procoder check` pass, and the diff touches only files listed under Owns.

## Evidence

<!-- close-gate:begin sha256=d023c710fcc5938764bcbad13faa5baef8221e38fc5d5fcbc1fb756a61dc189e -->

Head: f30d83a2f141cac6cc6a98577c8fcface13c00a0
Criteria sha256: 7773bfcf5c0a708e34f6a84f8b613ef12b63e4869dd9e54070324e4fa6265dff

- reviewer: reviewer @ freebuff Muse Spark 1.3; review_sha f30d83a2f141cac6cc6a98577c8fcface13c00a0; verdict PASS; file /home/xena/work/code/.team/reviews/20261219-scryer-webhook-route/reviewer-f30d83a.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: coder2; review_sha f30d83a2f141cac6cc6a98577c8fcface13c00a0; verdict PASS; file /home/xena/work/code/.team/reviews/20261219-scryer-webhook-route/critic-f30d83a.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466298346/job/155717110047 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466298346/job/155717109941 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466298346/job/155717110082 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/155717221640                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114204 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114473 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114494 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114488 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114432 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50466300817/job/155717114433 |

<!-- close-gate:end -->

## Result

- `review_webhooks.py`: added `/api/webhook/scryer` to `WEBHOOK_ROUTES`, mapped the route to `source = "scryer"`, and added `_scryer_request` with the issue's event, path, season/episode, movie and queue mapping; ignored Scryer outcomes log one safe line with `event_type` and reason (token redacted, no query/URL/body); Sonarr/Radarr paths are unchanged and log nothing.
- `review_auth.py`: added `("POST", "/api/webhook/scryer"): "public"` next to the Sonarr/Radarr entries and updated the comment to "these three"; `_NO_PRINCIPAL_PREFIXES` already covers `/api/webhook/`, so no change there.
- `tests/test_review_webhooks.py`: added Scryer fixture, mapping, token/method/body, logging, dedup/conflict, queue-refusal and request-level `review_server.route` tests; existing Sonarr/Radarr tests untouched.
- `tests/test_review_auth_roles.py`: added the Scryer route to the public-route and no-principal-lookup lists.
- `tests/fixtures/webhooks/scryer_*.json` (10 new): hand-written SDK-shape fixtures for import complete, upgrade, multi-episode, movie, display fallback, test, failed download, rename and outside-library.
- `tests/fixtures/webhooks/README.md`: documents the Scryer fixtures as hand-written, synthetic and token-free and lists all ten.
- `specs/arr-webhooks/spec.md`: extended with a Scryer webhook section (route/auth, event mapping, field mapping, failure behaviour, fixtures/tests).
- `docs/wiki/Reference.md`: added the `POST /api/webhook/scryer` route row, noting `?token=` for Scryer because its plugin cannot send headers.
- `docs/AGENT-GUIDE.md`: updated the webhooks bullet with the Scryer route, its `?token=` auth, event handling and ignore logging.
- `changelog.d/scryer-webhook-route.md` (new): one `### Added` line and a `### Contract changes` entry for the new public route and auth entry.
- `review_server.py`: no change needed. Both `WEBHOOK_ROUTES` reads (route dispatch and raw-body handling) consult the tuple at request time, and `review_auth._NO_PRINCIPAL_PREFIXES` already includes `/api/webhook/`; verified with `test_scryer_request_through_review_server_auth_layer` (valid `?token=` enqueues through `review_server.route` with a wrong `X-Api-Key` present and no account/role refusal).
- Follow-ups for the release docs pass (outside Owns): `docs/wiki/How-To-Guides.md`, `compose.yaml`, `README.md`.

**Verification**

- Red before implementation, on pre-change origin/main: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_review_webhooks.py tests/test_review_auth_roles.py` -> exit 1, 19 failures (all new tests except the missing-field test, whose expected reason was then pinned and failed separately with `assert ('ignored', 'event None ignored') == ('ignored', 'missing episode numbers')`); representative failures: `AssertionError: assert (None, 401) == ('public', None)` in the auth-role list and request-level test, `KeyError`/failed mapping on Scryer fixtures, and `AttributeError`/old Sonarr fallback results in the route tests.
- Green: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_review_webhooks.py tests/test_review_auth_roles.py` -> exit 0; `PATH="$PWD/.venv/bin:$PATH" python -m pytest tests/test_review_webhooks.py tests/test_review_auth_roles.py` -> exit 0, `110 passed in 0.19s`.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -o cache_dir=/tmp/pytest-cache-scryer` -> exit 0; `6202 passed in 335.89s (0:05:35)`.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0; `procoder gate: 19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 163 hygiene finding(s) (0 blocking)`.
- Changelog dry run: `PATH="$PWD/.venv/bin:$PATH" python3 -I scripts/changelog_fold.py --version 0.4.5 --date 2026-12-19 --dry-run` -> exit 0; folds the Added line and Contract changes entry under the release.
- Follow-up nits: restored every pre-Scryer Sonarr/Radarr line in `specs/arr-webhooks/spec.md` and `tests/fixtures/webhooks/README.md` while keeping the Scryer sections appended, removed the trailing blank line from `tests/test_review_webhooks.py`, and restored the dispatch text before decision 1 in this task file.
- Follow-up verification (HEAD `89430eebda877281e6609a408ab98089c3092368`): `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (110 tests; dots output); `PATH="$PWD/.venv/bin:$PATH" procoder check` exit 0 (`procoder: no changed files`); `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`.
- Format follow-up: formatted `specs/arr-webhooks/spec.md`, `tests/fixtures/webhooks/README.md` and this task file with `procoder format`; the changed-path gate passed with exit 0 and 0 unformatted.
- Format verification (HEAD `92a8cff5cec67ef483aa2fe3dbe30d57c12732e5`): `procoder check --paths-from /tmp/scryer-changed.txt` exit 0 with `procoder gate: 20 clean, 0 unformatted, 0 unchecked, 0 out of scope, 144 hygiene finding(s) (0 blocking)`; `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (110 tests, dots output); `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`; `review_webhooks.py`, `review_auth.py` and all `scryer_*.json` fixtures are byte-identical to the previous head.
- Critic follow-up: hardened shared path and episode parsing so unusable paths (NUL, lone surrogates, over-long names, non-string fields) and unbounded digit runs return 200 ignored instead of escaping; added Scryer and Sonarr regression tests, confirmed Sonarr/Radarr outputs on the 10 existing fixtures match b925a96 byte-for-byte, corrected the Scryer spec wording for GET/PUT auth-layer behavior, and checked the wiki Reference row and agent-guide bullet already describe POST only.
- Critic verification (HEAD `0367488e47b73015a0faba1e5d9e1bd03d585c26`): targeted tests `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (114 tests, dots output); full suite `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer` exit 0 (6206 tests, dots output); changed-path gate `procoder check --paths-from /tmp/scryer-changed.txt` exit 0 with `procoder gate: 20 clean, 0 unformatted, 0 unchecked, 0 out of scope, 148 hygiene finding(s) (0 blocking)`; `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`; Sonarr/Radarr outputs for all 10 existing fixtures byte-identical to b925a96 (sha256 50c11fde6cb4b3266138d64ae7451f3213ec358a002e8c74dcc385e574c933d1); changelog dry-run exit 0 so no Fixed line was added.
- Critic second follow-up: catch RecursionError from deeply nested JSON as 400; overlong episode digit runs now return 200 ignored with reason `missing episode numbers` on all three routes while preserving Sonarr legacy episode forms; added a fail-closed `handle()` guard for `build_request` exceptions returning 200 ignored `unusable payload` with one source/exception-class log line; updated the module docstring and webhook docs; confirmed Sonarr/Radarr fixture outputs still match b925a96 byte-for-byte.
- Critic second verification (HEAD `abe5e543a6ebd9c1d109d3a082ebeb4d443f03ba`): red before fix had 5 failing tests (deep nesting, guard, Sonarr/Radarr overlong paths, malformed fields); targeted tests `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (119 tests, dots output); full suite `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer` exit 0 (6211 tests, dots output); changed-path gate `procoder check --paths-from /tmp/scryer-changed.txt` exit 0 with `procoder gate: 20 clean, 0 unformatted, 0 unchecked, 0 out of scope, 155 hygiene finding(s) (0 blocking)`; changelog dry-run exit 0 with the Fixed line; `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`; Sonarr/Radarr outputs for all 10 existing fixtures byte-identical to b925a96 (sha256 50c11fde6cb4b3266138d64ae7451f3213ec358a002e8c74dcc385e574c933d1).
- Critic third follow-up: scoped Scryer overlong checks to parsed season/episode digit groups only while keeping dates and ids valid; restored base b925a96 Sonarr/Radarr behavior for all non-raising inputs and added a differential test against the base module plus a mutation corpus; handle() now catches non-refusal create() failures as 500 queue unavailable with a source/exception-class log line; clarified spec logging, wiki/guide 500 notes, and added the Contract changes bullet.
- Critic third verification (HEAD `8099daeec22fc1218b4eb42a4d67298a6043fb4e`): red before fix had 3 failing new tests (Scryer valid dates/ids, queue failure 500, base differential); targeted tests `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (120 tests, dots output); full suite `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer` exit 0 (6212 tests, dots output); changed-path gate `procoder check --paths-from /tmp/scryer-changed.txt` exit 0 with `procoder gate: 20 clean, 0 unformatted, 0 unchecked, 0 out of scope, 155 hygiene finding(s) (0 blocking)`; changelog dry-run exit 0 with the Contract changes bullet; `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`; differential test against b925a96 passes for all 10 fixtures and the mutation corpus; Sonarr/Radarr outputs on the 10 fixtures remain byte-identical (sha256 50c11fde6cb4b3266138d64ae7451f3213ec358a002e8c74dcc385e574c933d1).
- Critic fourth follow-up: replaced the git-history differential test with the checked-in golden fixture `tests/fixtures/webhooks/sonarr_radarr_base_b925a96.json`, generated once from `b925a96` review_webhooks.py over the 10 existing fixtures and mutation corpus; the test loads the golden snapshot with no subprocess git or repo-history dependency, and the fixtures README documents how it was generated and that it must not be regenerated from head.
- Critic fourth verification (HEAD `0b7ea7e1f2d3258fcd8060fb807fcf2212cf1768`): depth-1 clone `python -m pytest -q tests/test_review_webhooks.py` exit 0 (dots output); full suite `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer` exit 0 (6212 tests, dots output); targeted tests `python -m pytest -q -o cache_dir=/tmp/pytest-cache-scryer tests/test_review_webhooks.py tests/test_review_auth_roles.py` exit 0 (120 tests, dots output); changed-path gate `procoder check --paths-from /tmp/scryer-changed.txt` exit 0 with `procoder gate: 21 clean, 0 unformatted, 0 unchecked, 0 out of scope, 156 hygiene finding(s) (0 blocking)`; `git diff --check b925a96 HEAD` exit 0 (no output); em dash count for `git diff HEAD~1` = `0`; scratch teeth check with `_path_episodes` rejecting 5000-digit runs made `test_sonarr_radarr_match_base_b925a96_on_non_raising_inputs` fail (`ValueError: teeth`, exit 1).
