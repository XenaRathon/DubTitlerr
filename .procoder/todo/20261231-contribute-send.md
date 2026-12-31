# feat(app): contribute a show's glossary or subtitles from the app (#223)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: app/, web/, the client code it needs, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-send, branch feat/contribute-send. Issue #223: a Contribute action that shows exactly what will be sent, then submits to the intake and gives the user a link to the submission. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Intake contract (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/ (read only). The receiving job is tools/submission_job.py; its payloads are the contract (read it, do not edit it). The intake address has no default: with none configured the action is not shown and nothing is ever sent. Nothing leaves without the user's explicit confirmation including the rights statement. No local paths, keys, addresses or personal data in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-contribute-send/. No real network in tests, no push.

## Acceptance criteria

- [ ] The preview lists every file and field sent, and the request body matches it exactly (test).
- [ ] Tests show no local path, key or personal data can be included, and nothing is sent without an address or confirmation.
- [ ] A payload built by the app is accepted by the job's parser (test).
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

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
