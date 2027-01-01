# feat(app): contribute a show's glossary or subtitles from the app (#223)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: app/, web/, the client code it needs, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-send, branch feat/contribute-send. Issue #223: a Contribute action that shows exactly what will be sent, then submits to the intake and gives the user a link to the submission. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Intake contract (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/ (read only). The receiving job is tools/submission_job.py; its payloads are the contract (read it, do not edit it). The intake address has no default: with none configured the action is not shown and nothing is ever sent. Nothing leaves without the user's explicit confirmation including the rights statement. No local paths, keys, addresses or personal data in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-contribute-send/. No real network in tests, no push.

## Acceptance criteria

- [x] The preview lists every file and field sent, and the request body matches it exactly (test).
- [x] Tests show no local path, key or personal data can be included, and nothing is sent without an address or confirmation.
- [x] A payload built by the app is accepted by the job's parser (test).
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=7626a75345e0e9449369229b41c9cbb07669a789c7437ed2b2badbde88ceb603 -->

Head: 1c5fd864789b62a3f90e5a397bd0f2c002c3e59d
Criteria sha256: 06d3ddd3abd541b0772c8dc3da2ada909bb6d9ea9dc476d0be673b12899495a2

- reviewer: dubtitlerr-reviewer; review_sha 9271c70498a14f4dcacba848d423206c79b574dd; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-contribute-send/reviewer-9271c70.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 9271c70498a14f4dcacba848d423206c79b574dd; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-contribute-send/critic-9271c70.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911358919/job/163809340040 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911358919/job/163809340448 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911358919/job/163809340181 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163809552723                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361682/job/163809344285 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809344905 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809344897 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809344639 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809345107 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809345170 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52911361800/job/163809344929 |

<!-- close-gate:end -->

## Result

Done: admins get a Contribute action for a show's glossary and an episode's subtitle lines. It previews the exact request, sends those stored bytes after a confirmation and returns the submission link. It is hidden and inert with no `CONTRIBUTE_URL`. All four criteria are met. Branch `feat/contribute-send`, not pushed.

### What changed

- `contribute.py` (new): builds the preview, checks it, keeps its bytes, sends once.
- `review_server.py`: routes `GET /api/contribute`, `POST /api/contribute/preview`, `POST /api/contribute/send`, all admin.
- `settings_registry.py`: `CONTRIBUTE_URL` (https, no default, category Connect, restart).
- `Dockerfile.builder`: copies `contribute.py`.
- `web/src/lib/Contribute.svelte` (new), `web/src/App.svelte`, `web/src/pages/Glossary.svelte`: the dialog and the two buttons.
- `tests/test_contribute.py`, `web/tests/browser/contribute.spec.ts` (new), `tests/test_settings_registry.py`.
- `docs/AGENT-GUIDE.md`, `docs/wiki/How-To-Guides.md`, `docs/wiki/Reference.md`, `changelog.d/contribute-action.md`.

### Commands and checks

With `PATH=/home/xena/work/dubtitlerr/DubTitlerr/.venv/bin:$PATH` and `PYTEST_XDIST_AUTO_NUM_WORKERS=8`:

- `pytest`: 9342 passed, 2 skipped, exit 0 (the last commit after this run only reformats a docs table).
- `procoder check --paths-from <files changed since eaaf7de6>`: exit 0, 0 blocking, 0 unformatted.
- `web/`: `npm run check` 0 errors; `npm test` 132 passed; `npx playwright test` 338 passed.
- Criterion 1: `test_what_the_intake_receives_is_exactly_what_was_previewed_and_the_job_takes_it`, `test_the_preview_lists_every_field_and_file`, and the glossary equivalent.
- Criterion 2: the private-data, no-address, confirmation, stale-preview, failed-lookup and unreadable-secrets tests in `tests/test_contribute.py`.
- Criterion 3: the received bytes go through `submission_content.parse`, then `apply_lines` / `apply_glossary` on a temporary tree.
- Screenshots at 390 and 1440: `/home/xena/work/dubtitlerr/.team/review/20261231-contribute-send/`. The server answers in them are mocked, except the hidden state.
- Intake reply shape (absolute `status_url`, 202 again for a repeat): `worker-share/src/index.js`, `test/submissions.test.js`.
- Real public subtitle repository, one read-only run of the lookup functions: branch, both directory listings (36 manifests) and one raw file read.
- TDD: the server tests failed first. The Svelte component was written before its browser spec, so that spec never failed first.

### How it behaves (for review)

- An episode's lines are what the publisher would export (`export_episode` into a temporary folder), then the job's own `apply_lines` runs over a copy of what is published. An unstamped or refused episode cannot be sent.
- A glossary is checked against the shared format only, not the published glossary, so the job can still answer `nothing_new`.
- Preparing an episode reads the public repository, which tells GitHub which show is looked at. The dialog says so.
- The private-data check refuses the whole submission on a path, email, IPv4 address, local host name, key-shaped string or this install's own secret or folder. Dialogue containing such text (for example "localhost") is refused too.
- Sent links are appended to `contributions.jsonl` in the config folder.
- Previews are held in memory for 30 minutes (20 at most); a server restart means previewing again. A resend after the job has already processed the first copy is a new submission, which the job should refuse as unchanged.
- Not run against a deployed intake (none exists).

### Escalations

1. **Rights statements: I wrote both, please approve or reword** (`SUBTITLE_RIGHTS`, `GLOSSARY_RIGHTS` in `contribute.py`; bump the version with any change).
2. **`Owns:`** names `app/`, which does not exist. I edited the root files listed above as the app's code.
3. **Test environment (outside this task):** the suite is green only with the `DubTitlerr/.venv` on `PATH`. With `uv run` in this checkout 3 tests fail, and with system `python3` 6 fail, on the base commit `eaaf7de6` too (`test_community_glossary` nested JSON, `test_review_webhooks` nested JSON, `test_export_subtitles` publisher and backfill).

### Review fixes (critic @ 244af20)

All findings are addressed in `contribute.py`, each with a test in `tests/test_contribute.py` that failed first (30 failures before the fix; the other-case entry test after its fixture was corrected was not run red).

- **C1:** secrets are now every registry `secret` and any environment name holding key, token, secret, password or PAT, in any case. Folders come from the registry (every path-like setting), so a new one is covered without editing a list.
- **N1:** IPv6 literals, `file://`, `ssh://` and similar, PEM private-key headers, AWS key ids, `/etc/`, `/usr/` and `*.ts.net` are refused; timestamps and ratios are not.
- **N2:** the link must be exactly `<CONTRIBUTE_URL path>/v1/submissions/<id>`.
- **N3 and I1a:** the lookup copies the `subtitles/` names around the episode, so the job's own `name_mismatch` and `unlisted_files` checks run in the preview; an entry under another case is `name_mismatch`.
- **N4:** expired previews are dropped before a live one. **I1c:** `contributions.jsonl` is not opened through a symlink. **I1b:** a tailnet wiki host is now refused; other hosts allowed by a local `WIKI_HOST_ALLOW=*` are still sent and left to the job to refuse.

Checks: `pytest` 9380 passed, 2 skipped; `procoder check --paths-from` 0 blocking; one read-only lookup of a really published episode returned its manifest hash. `web/` is unchanged, so its checks were not rerun.

A preview of an episode in an already shared season now makes six GitHub API calls instead of three; without a token GitHub allows 60 an hour, about ten previews, and over that the preview refuses with `lookup_failed`.

## Review

244af20 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-contribute-send/reviewer-244af20.json
criteria 4/4 met

244af20 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261231-contribute-send/critic-244af20.json
criteria 3/4 met; not met: 2 (Address gating, literal-True confirmation, double-click lock, unreadable settings/secrets refusal, and admin-only route registration (review_auth._required_role returns ('admin', True) for all 3 routes; POST routes in _JSON_REQUIRED) all verified. However, an adversarial check of contribute._own_values() against settings_registry.REGISTRY found that GITHUB_PAT (settings_registry.py:179, editable=False so skipped by settings_store.load()) is not matched by _SECRET_NAME (no PAT, case-sensitive), and registered root/path_list variables MEDIA_ROOT (settings_registry.py:169), MUX_ROOTS, CONFIG_ROOT, REQUESTS_DIR, and WIKI_CACHE_DIR are absent from _ROOT_NAMES. Probes confirmed non-prefixed values in GITHUB_PAT, lowercase secret env vars, and custom paths in MEDIA_ROOT pass _private() with no refusal (C1).)

1. [C1] `contribute.py:61` — should-fix: _own_values() misses this repository's own registered secret GITHUB_PAT and registered root/path variables MEDIA_ROOT, MUX_ROOTS, and CONFIG_ROOT (and uses a case-sensitive _SECRET_NAME regex). settings_registry.py:179 registers GITHUB_PAT as type='secret', editable=False, scope=['container']; settings_store.py:204 skips non-editable secrets, so GITHUB_PAT is absent from state.secret_values, and _SECRET_NAME = re.compile(r"KEY|TOKEN|SECRET|PASSWORD") misses PAT and lowercase names. settings_registry.py:169 registers MEDIA_ROOT (and MUX_ROOTS as path_list, plus CONFIG_ROOT, REQUESTS_DIR, WIKI_CACHE_DIR), none of which appear in _ROOT_NAMES. Python probe confirmed contribute._private({'text': ...}) returned [] for a non-prefixed GITHUB_PAT value, a lowercase api_key env var, and a custom MEDIA_ROOT path ('/custom-media-library/Show/S01/ep1.mkv'). Fix: match _SECRET_NAME case-insensitively with PAT included (and/or include all os.environ values whose key has entry['secret'] in settings_registry.REGISTRY), and include MEDIA_ROOT, MUX_ROOTS, CONFIG_ROOT, REQUESTS_DIR, and WIKI_CACHE_DIR in _ROOT_NAMES, with regression tests for GITHUB_PAT and a custom MEDIA_ROOT.
2. [N1] `contribute.py:66` — nit: _PRIVATE misses IPv6 literals, file:// and ssh:// URIs, PEM private-key headers, /etc/ and /usr/ paths, AWS access-key prefixes (AKIA...), and tailnet (*.ts.net) hostnames. Python probe confirmed contribute._private({'text': ...}) returned [] for 'connect to ::1', 'http://[::1]:8090', 'fd00:1234:5678::1', 'fe80::1ff:fe23:4567:890a', '2001:db8::1', 'file:///etc/passwd', 'ssh://admin@mybox/home/x', '-----BEGIN OPENSSH PRIVATE KEY-----', '-----BEGIN RSA PRIVATE KEY-----', 'AKIAIOSFODNN7EXAMPLE', '/etc/passwd', '/usr/local/bin/foo', and 'mybox.tail12345.ts.net'. For lines submissions, contribution_checks refuses URLs/markup but not bare IPv6, PEM headers, /etc/ paths, or AKIA keys; for glossaries, those can appear in names/phrases/hard_fixes/initial_prompt. Consider narrow, low-false-positive patterns for these (avoiding timestamps like 00:12:34).
3. [N2] `contribute.py:403` — nit: _receipt() checks link.path.endswith(f'/v1/submissions/{item}') instead of matching the configured base path exactly. Python probe confirmed _receipt() accepted 'https://intake.test/evil/v1/submissions/<id>' and 'https://intake.test//v1/submissions/<id>' for CONTRIBUTE_URL='https://intake.test', and 'https://intake.test/other/v1/submissions/<id>' for CONTRIBUTE_URL='https://intake.test/sub'. The scheme and host/port match still restricts this to the configured intake origin, and worker-share/src/index.js:272 returns `${url.origin}/v1/submissions/${row.id}`. Fix: require link.path == f"{home.path.rstrip('/')}/v1/submissions/{item}".
4. [N3] `contribute.py:281` — nit: _fetch_published() returns None without inspecting subtitles/ when manifest/<show>.json does not exist. Probe with subtitles/<show.lower()>/<season>/<title>.srt present and no manifest/<show>.json: _fetch_published() returned None (preview proceeds with base_sha256=null), whereas submission_content.apply_lines() on that tree raises Refused('name_mismatch: ...'). Safe at publish time because the job checks subtitles/ itself, but the preview misses this refusal.
5. [N4] `contribute.py:194` — nit: _PENDING eviction removes the oldest-inserted preview even when newer entries have already expired. Probe inserted 1 fresh entry and 19 expired entries; inserting a 21st evicted the fresh entry instead of an expired one. Dropping expired entries before evicting the oldest prevents unnecessary preview loss.
6. [I1] `contribute.py:294` — info: Other verified edge cases and task escalations: (a) _fetch_published() fetches using the sender's season/title casing, so a case mismatch in an existing manifest entry fails closed as lookup_failed (HTTP 404) instead of name_mismatch; (b) preview_glossary() allows a wiki host on a local WIKI_HOST_ALLOW=* install (e.g. https://secret-wiki.tail12345.ts.net) — the job's own allowlist refuses it; (c) _keep() opens contributions.jsonl without os.O_NOFOLLOW in the operator-owned config dir; (d) preview_glossary(None|123|[]|{}) cleanly refuses with unknown_show; (e) coder's stated escalations (rights wording for user approval, Owns listing app/ vs root modules, pre-existing venv-dependent suite failures) are noted for lead/user.

9271c70 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-contribute-send/reviewer-9271c70.json
criteria 4/4 met

9271c70 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-contribute-send/critic-9271c70.json
criteria 4/4 met

1. [I1] `contribute.py:65` — info: All critic findings from 244af20 (C1, N1-N4, I1a-c) are verified fixed at 9271c70 with passing regression tests and independent probes. Minor notes only: (a) _IPV6's (?<![\w:.]) lookbehind intentionally avoids false positives like 'Re:Zero::Season', so a colon-glued string like 'addr:2001:db8::1' is not flagged while whitespace/bracket/slash-delimited IPv6 forms are; (b) _receipt(reply, 'https://intake.test/') called directly with a trailing slash rejects valid URLs, though _address() strips trailing slashes on all production paths; (c) _mirror_names() doubles unauthenticated GitHub API calls per preview in an already-shared season (3 to 6, ~10 previews/hour before failing closed with lookup_failed), as already noted in Result; (d) coder's stated escalations (rights texts for user approval, Owns listing app/ vs root modules, pre-existing venv-dependent suite failures) remain for lead/user.
