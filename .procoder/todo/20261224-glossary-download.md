# feat(glossary): download a show's shared glossary in the app

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #81 (epic #218, sprint 017)
Assigned: coder2 (code-coder2)
Reason: top community feature; designed and the merge/validation code is merged (#197).
Owns: glossary_share.py and related app code, review_server.py, web/, settings_registry.py, tests/, docs/wiki (one section), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gloss, branch `feat/glossary-download`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, `/home/xena/work/code/.team/research/community-sharing-design.md` (with its lead corrections), and the merged `glossary_share.py`. Source: the public repo XenaRathon/DubTitlerr-glossaries (its index).

On the Glossary page a user fetches the show's shared glossary, sees a preview of exactly what would be added, and applies it. A download only adds: it never changes or removes local entries, fixes or review state. A failed or invalid download leaves files untouched. Size limits and checksum from the index; fixed host only. This also fixes the two critic nits recorded on #197 if still open (check the merged code and the review files under .team/reviews/_glossary_).

Test first with a fake index server; no real network in tests. Gate: module and web tests, Playwright for the page, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots at 390 and 1440 with sample data into /home/xena/work/code/.team/review/glossary-download/. One `## Result` heading, Conventional Commits, leave the evidence section empty. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/glossary-download.done`.

## Acceptance criteria

- [ ] A preview shows exactly what would be added before anything is written.
- [ ] Applying adds only; existing names, fixes and review state are unchanged.
- [ ] A failed or invalid download leaves local files untouched.

## Evidence

## Result

Outcome: the Glossary page now lists the shared glossary index, previews exactly what would be added for the selected show without writing, and lets an admin apply the additive merge with backup, version check and one audit log line. Failed or invalid downloads return a clean error and leave local files byte-identical. The two open #197 nits (F1 wiki_scope deny leak in `merge_into`; F2 repair prompt cap crowding out local hard-fix values) are fixed, and the F3 hard-fix interaction is called out in the preview and docs.

### What changed

- `community_glossary.py`: added the fixed-host fetch/downloader (stdlib `urllib`, 256 KiB raw/index caps, 5 s connect / 15 s total timeout, redirects off the configured host refused, index checksum verified before parsing), index schema validation, TVDB/title/year/alias matching (never `show` alone), preview/report payloads, additive apply under `glossary_lock` with 409 version conflict, backup and one audit line, and the authenticated route handler. `_merge_scalars` now strips local-only `deny` and unknown nested keys from a shared `wiki_scope` (F1).
- `repair.py`: `_glossary_terms` gives hard-fix values the first claim on the 1000-char prompt budget only when the existing order would drop one (F2).
- `review_auth.py` / `review_server.py`: registered `GET /api/community/glossaries` (user) and `POST /api/community/glossaries/apply` (admin), with invalid JSON on apply answered as 400.
- `web/src/lib/glossary.js` / `web/src/pages/Glossary.svelte`: **Community glossaries** panel with matched-entry picker, **Preview merge**, exact additions/skips/conflicts/rejected list, hard-fix precedence note, admin-only **Download / update**, and plain "nothing changed" failures.
- `docs/wiki/How-To-Guides.md`: one new section, "Download a show's community glossary". `changelog.d/community-glossary-download.md`: Added and Contract changes.
- `tests/test_community_download.py` (fake loopback index server, no real network), `tests/test_community_glossary.py`, `tests/test_repair.py`, `tests/test_review_auth_roles.py`, `web/tests/glossary.test.mjs`, `web/tests/browser/glossary.spec.ts`, `web/tests/fixture_server.py`.

### Evidence

- TDD RED before implementation: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_community_download.py ...` failed on the new module/routes/helpers (test commit `7615342`); web `npm test` failed on the missing `previewAddedSummary`/`communityEntryLabel`/`describeDownloadError` exports.
- Acceptance criterion 1 (preview shows exact additions before writing): `tests/test_community_download.py::test_preview_lists_exact_additions_conflicts_and_rejected_fields_without_writing` passes; it asserts the payload additions/conflicts/rejected and that no local file, backup or temp file changed. Browser test `community glossaries: preview shows exactly what would be added before anything is applied` passes at desktop and phone.
- Acceptance criterion 2 (applying adds only, local entries/fixes/review state unchanged): `tests/test_community_download.py::test_apply_adds_only_preserves_local_fixes_and_review_state_and_writes_one_audit_line` passes; it checks disk merge preserves `verified`, `flagged`, `known`, `acquired`, `_curated`, `unanchored_repair`, `arc_tags`, unknown keys and local fixes, records `_community`, and logs exactly one `glossary download:` line with operator/source/sha256/counts/backup. Second apply is a no-op (`changed: False`, `backup: None`, no new backup). The real fixture-server browser test previews and applies twice at desktop and phone.
- Acceptance criterion 3 (failed/invalid download leaves local files untouched): `test_failed_or_invalid_download_leaves_local_files_untouched` passes for offline, HTTP 500, checksum mismatch, oversize, invalid JSON, bad schema and bad path, for both preview and apply, checking local bytes unchanged and no backups/temp files; `test_a_busy_lock_returns_503_and_leaves_local_untouched`, `test_apply_requires_admin_and_a_stale_version_writes_nothing`, and `test_fetch_refuses_any_host_but_the_fixed_repository_host` pass.
- Nits: `tests/test_community_glossary.py::test_merge_into_drops_local_only_deny_and_unknown_keys_from_shared_wiki_scope` and `tests/test_repair.py::test_glossary_terms_keeps_hard_fix_spellings_when_a_community_merge_adds_many_names` pass; F3 is documented in the preview note and the new how-to section.
- Targeted Python after merging origin/main: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_community_download.py tests/test_community_glossary.py tests/test_repair.py tests/test_review_auth_roles.py tests/test_review_dispatch.py tests/test_review_server.py tests/test_review_remove_line.py tests/test_review_glossary.py tests/test_review_routes_invalid_json.py` -> exit 0.
- Full Python suite: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (`/tmp/gloss-full-suite2.log`; 1 skipped, existing thread warning in `tests/test_repair_transport_retry.py:267`).
- Web checks: `npm run format:check` -> "All matched files use Prettier code style!", `npm run check` -> "svelte-check found 0 errors and 0 warnings", `npm test` -> "129 pass, 0 fail", `npm run build` -> "built in 1.78s".
- Playwright: targeted `npx playwright test tests/browser/glossary.spec.ts` -> `42 passed (19.0s)` at desktop and phone after the merge; full suite before the merge -> `278 passed (2.5m)`.
- Screenshots with sample fixture data: `.team/review/glossary-download/desktop-1440.png` (1440x1000) and `.team/review/glossary-download/phone-390.png` (390x1156).
- Gate command: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` (temporary root `node_modules -> web/node_modules` for prettier-plugin-svelte, removed after) -> exit 0, `procoder gate: 15 clean, 0 unformatted, 0 unchecked, 1 out of scope, 264 hygiene finding(s) (0 blocking)` (`/tmp/gloss-gate-final.txt`).

### Escalations / notes

- No `glossary_share.py` exists in this checkout; the merged #197 module is `community_glossary.py`, so the downloader was added there. The new routes are documented in `changelog.d/community-glossary-download.md` under Contract changes; no env var/setting was added (auto-fetch remains story #220).
- The F3 shared hard-fix precedence interaction is documented in the preview and how-to rather than changing `glossary.correct()` ordering; a future change to ordering would be a separate task.

### Round 2 — reviewer 3756bb2 fixes

- **S1 (remote TOCTOU):** `POST /api/community/glossaries/apply` now requires `expected_sha256` (400 if missing/malformed) and compares it with the index entry's sha256 before fetching; a mismatch returns 409 `{"error": "remote content changed", "sha256": ...}` without downloading or writing. `Glossary.svelte` sends `preview.source.sha256`; the 409 path reloads the local glossary and index. Tests: `test_apply_refuses_a_remote_content_change_since_preview` (preview old sha, update index to new file, apply refuses and leaves local bytes/backups untouched; missing/bad sha refused), browser `community glossaries: a remote content change refuses the apply with 409` and the updated admin apply body expectation.
- **S2 (dot-segment escape):** `_check_fetch_url` now repeatedly percent-decodes the path, rejects `.`/`..` segments, backslashes and NUL, and checks the normalized path against the normalized configured `RAW_BASE_URL` path before any fetch or same-host redirect. Tests: `test_fetch_refuses_dot_segments_and_encoded_dot_segments` (raw `..`, `%2e%2e`, `%2E%2E`, `./`).
- **N1 (comma-space hard-fix value):** `repair._glossary_terms`'s `cap()` now returns the exact included-term set instead of splitting the joined string on `", "`; a value like `"Yes, sir"` is no longer mistaken for a dropped term and does not reorder the prompt list. Test: `test_glossary_terms_does_not_reorder_for_a_hard_fix_value_containing_comma_space`.
- Contract docs updated: `changelog.d/community-glossary-download.md` now lists `expected_sha256` on apply and the remote-changed 409; `docs/wiki/How-To-Guides.md` explains the refusal.
- Test-first commit: `0ef4728` (`test(glossary): cover preview sha check and path dot segments`); RED: `test_apply_refuses_a_remote_content_change_since_preview`, all four `test_fetch_refuses_dot_segments_and_encoded_dot_segments` cases and `test_glossary_terms_does_not_reorder_for_a_hard_fix_value_containing_comma_space` failed, and both browser apply tests failed on the missing `expected_sha256` body.
- Fix commit: `60e83b6` (`fix(glossary): verify previewed sha256 on apply and reject path dot segments`).
- Post-fix evidence: targeted Python (`tests/test_community_download.py`, `tests/test_community_glossary.py`, `tests/test_repair.py`, `tests/test_review_auth_roles.py`, `tests/test_review_dispatch.py`, `tests/test_review_server.py`, `tests/test_review_remove_line.py`, `tests/test_review_glossary.py`, `tests/test_review_routes_invalid_json.py`) -> exit 0; full Python `python -m pytest -q` -> exit 0 (`/tmp/gloss-full-suite4.log`); `npm run format:check` clean, `npm run check` 0 errors/0 warnings, `npm test` 129 pass/0 fail, `npm run build` succeeded; Playwright `tests/browser/glossary.spec.ts` -> 44 passed, full Playwright -> 286 passed (2.5m, `/tmp/gloss-playwright-full2.log`).
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` (temporary root `node_modules -> web/node_modules`, removed after) -> exit 0, `procoder gate: 15 clean, 0 unformatted, 0 unchecked, 1 out of scope, 268 hygiene finding(s) (0 blocking)` (`/tmp/gloss-gate-r2.txt`).

## Review

940fe43 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-glossary-download/reviewer-940fe43.json
criteria 3/3 met

1. [I1] `` — info: Checks: git-ro HEAD equals 940fe4315761268fd1d9f8ffddbca37b5dff8642; criteria_sha256 matches 6b47a726...; git-ro status clean; test-first commit 0ef4728 verified test-only (+164/-7). S1, S2, and N1 confirmed fixed and verified to fail against 3756bb2. Targeted Python tests passed (401 passed across community_download, community_glossary, repair). Web unit/Playwright tests, full suite, and procoder check were not re-run in this sandbox.

### Round 3 — critic 940fe43 fixes

- **S1 (hard fixes must be add-only in effect):** `merge_into` now refuses to add any shared `hard_fixes` key that would change how an existing local entry or ordinary English word comes out. The safety check in `community_glossary.py` skips a key that matches (fold/NFC/casefold) a local name, local phrase or local hard-fix value; an ordinary single English word token (`glossary.is_ordinary_word`); a phrase key containing a local hard-fix key (so longest-first phrase matching cannot override it); a phrase key containing a local name/phrase/hard-fix value; or a key contained within a local name, phrase or hard-fix value. Skipped keys are listed in `skipped["hard_fixes"]` and, with a human-readable reason, in `skipped_reasons` on the merge report, preview and apply responses. The Glossary preview shows a **Skipped (not added)** list (`Skipped: hard_fixes <key> — <reason>`) and no longer relies on a generic precedence note.
- **N1 (slow-drip fetch timeout):** `_fetch` now reads with `response.read1()` and resets the response socket timeout to the remaining `FETCH_TIMEOUT` budget before each read, so a server sending one byte at a time cannot hold a read open past the deadline; a timeout reports `offline, nothing changed: download timed out`.
- Test-first commit: `393b890` (`test(glossary): cover hard-fix effect skips and slow-drip timeout`); RED: `test_merge_skips_hard_fixes_that_would_change_local_entries_in_effect`, `test_preview_reports_unsafe_hard_fixes_as_skipped_with_reasons`, `test_fetch_timeout_bounds_a_slow_drip_reply` failed; web `previewSkippedSummary` missing and browser preview tests failed without the skipped section.
- Fix commit: `033bd3b` (`fix(glossary): skip hard fixes that change local entries and bound slow-drip fetches`).
- Evidence: targeted Python (`tests/test_community_download.py`, `tests/test_community_glossary.py`, `tests/test_repair.py`, `tests/test_review_auth_roles.py`, `tests/test_review_dispatch.py`, `tests/test_review_server.py`, `tests/test_review_remove_line.py`, `tests/test_review_glossary.py`, `tests/test_review_routes_invalid_json.py`) -> exit 0; full Python `python -m pytest -q` -> exit 0 (`/tmp/gloss-full-suite5.log`); `npm run format:check` clean, `npm run check` 0 errors/0 warnings, `npm test` 130 pass/0 fail, `npm run build` succeeded; Playwright glossary spec 44 passed, full Playwright 286 passed (2.6m, `/tmp/gloss-playwright-full3.log`).
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` (temporary root `node_modules -> web/node_modules`, removed after) -> exit 0, `procoder gate: 15 clean, 0 unformatted, 0 unchecked, 1 out of scope, 273 hygiene finding(s) (0 blocking)` (`/tmp/gloss-gate-r3.txt`).

61e74f1 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-glossary-download/reviewer-61e74f1.json
criteria 2/3 met; not met: 2 (Whitespace phrases and exact matches against local names/phrases/hard-fix keys/values and ordinary single words are skipped while legitimate fixes (zolo, loofy, ro ro no a, usopp, go mu go mu, kaelin) are added. However, non-whitespace possessive/honorific/hyphenated keys containing a local name (e.g., "zoro's", 'luffy-kun', 'luffy-sama') have is_phrase=False and bypass the containment checks, rewriting existing local names (S1).)
1. [S1] `community_glossary.py:416` — should-fix: _hard_fix_skip_reason computes `is_phrase = any(char.isspace() for char in key)` (line 410) and runs the `_word_contains(folded, local_key)` / `_word_contains(folded, text)` containment checks only inside `if is_phrase:` (line 416). In anime dubtitles, possessive and honorific/hyphenated keys contain no whitespace, so they skip containment checks entirely. Verified by probe with local names ['Zoro', 'Luffy']: shared fixes {"zoro's": "Zolo's", 'luffy-kun': 'X', 'luffy-sama': 'Y'} were all added (skipped=[]) and glossary.correct() rewrote "Zoro's is here" -> "Zolo's is here", "Luffy-kun is here" -> "X is here", and "Luffy-sama is here" -> "Y is here". Run the local_key and entries containment checks for every shared hard-fix key, not only keys containing whitespace (word boundaries still keep 'zolo'/'loofy'/'kaelin' allowed), and add tests for possessive and hyphenated keys.
2. [N1] `community_glossary.py:411` — nit: The ordinary-word guard applies only to single tokens (`not is_phrase`), so a phrase made entirely of ordinary English words (verified: {'in the': 'on teh'}) is added. Leaving phrases allowed intentionally keeps legitimate phrase fixes like {'gum gum': 'Gomu Gomu'} working, so noting this as a trade-off rather than blocking.
3. [I1] `` — info: Checks: git-ro HEAD equals 61e74f1dc5f82bc729cb2bd46263d9e04f48598b; criteria_sha256 matches 6b47a726...; git-ro status clean; test-first commit 393b890 verified test-only (+172/-6). Confirmed critic S1 cases (zoro, the, gomu gomu no, luffy) were allowed on 940fe43 and are skipped on 61e74f1 with reasons while legitimate fixes (zolo, loofy, ro ro no a, usopp, go mu go mu, kaelin) remain added. NFC normalization also protects local 'Café' against NFD 'cafe\u0301'. Slow-drip read1() timeout confirmed present (absent on 940fe43). Targeted pytest passed (108 passed across test_community_download.py, test_community_glossary.py). Web/Playwright tests, full suite, and procoder check were not re-run in this sandbox.
