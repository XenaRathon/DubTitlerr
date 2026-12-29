# fix: a deleted sidecar subtitle is made again (#280)

Status: closed 2026-12-27
Created: 2026-12-27
Type: code
Review: full
Extra review round after two rejections: pre-approved (user standing rule).
Route: none
Assigned: coder2 (code-coder2), reviewer: (code-critic), critic: (code-critic2)
Reason: approved overnight run (user 2026-12-26).
Owns: generate.py, merge_pass.sh, mux.py and the delivery code they call, review_server.py, web/, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar (worktree, branch `fix/deleted-sidecar`)

## Description

Read the repo AGENTS.md first. Issue #280 (https://github.com/XenaRathon/DubTitlerr/issues/280): found by code reading, not reproduced. Write a failing test first; if it does not reproduce, change nothing and show why. Re-deliver only from data already stored for the episode: never start a transcription or a model call because a file is missing, and never for more than the episodes whose sidecar is gone. Under Result, say what a user who deleted a subtitle on purpose would see.

User decision 2026-12-27: a deleted subtitle is made again ONLY when asked for on the review page, never automatically. This replaces the automatic re-delivery built earlier on this branch; keep what still serves the on-request action and remove the rest. Findings to fix: /home/xena/work/code/.team/reviews/20261227-deleted-sidecar/critic-fe86ca6.json. Reuse the existing button and request patterns in web/; no new visual style.

## Acceptance criteria

- [x] No pass re-delivers a deleted sidecar on its own (test).
- [x] The review page shows that an episode's delivered sidecar is missing and offers an action to make it again, behind the same login and role as other write actions; it delivers from stored data with every human correction (tests).
- [x] No transcription or model call is triggered by it, and mux mode is unchanged (tests).
- [x] A failed re-delivery leaves no new file beside the video, and a stale stored copy or a size-only match never ships text that lacks a correction (tests; critic-fe86ca6.json S1, N1, N2).
- [x] A `changelog.d/` fragment is added and `procoder check` and the tests of the touched files pass.

## Evidence

<!-- close-gate:begin sha256=f94d06f88590ffd33b8d14192e4800f285b672a73609de61b0cda331abbc7a38 -->

Head: 7b9db3edd30509377a447eb51dceacf80d18a51d
Criteria sha256: 5f96b816b12ae60343dcf33252e0a0155dcb197d29d813433495b3500d563822

- reviewer: code-reviewer; review_sha bf32c7f0d1b4daf05a78e89c36cbd32d98f463a0; verdict PASS; file /home/xena/work/code/.team/reviews/20261227-deleted-sidecar/reviewer-bf32c7f.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha bf32c7f0d1b4daf05a78e89c36cbd32d98f463a0; verdict PASS; file /home/xena/work/code/.team/reviews/20261227-deleted-sidecar/critic-bf32c7f.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157097639/job/161281191787 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157097639/job/161281192069 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157097639/job/161281192008 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161281470205                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099513/job/161281191022 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191764 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191742 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191733 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191367 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191649 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52157099592/job/161281191708 |

<!-- close-gate:end -->

## Result

Outcome: fixed the CodeQL #316 path-injection alerts at the root of every request flow: a request-supplied stem can now only select a stem the server itself discovered, and the returned path is normalised through `common.contain_under` before any path expression uses it. No suppression comments were added; no web or prettier config changed in this round.

**Trace from request input (all listed alerts):**

- `POST /api/redeliver` body `stem` -> `route` -> `handle_redeliver(stem)` -> `_resolve(stem)` -> `mux.redeliver_deleted_sidecar(ep)` -> `process(redeliver=True)`, `_rebuild_deleted_sidecar`, `_revive_stored_copy`, `_store_delivered_copy`, `_copy_file_atomic`, `_redeliver_candidates`, `deliver_sidecar`/`write_stamp`. This is the source of every `mux.py` alert (902-1273: mkstemp/open/chmod/replace/unlink/chown, delivered-copy stat/open/remove, repair summary open, rebuild/cleanup/signs/chown/stat, candidate existence checks) and `common.py:885,888` (`write_stamp` stat/hash of the delivered sidecar). `_resolve` no longer returns the request string at all: it returns `common.contain_under(os.path.dirname(known) or os.sep, known)` for a `known` entry from `known_stems()` that equals the request. The request value is used only for the equality match, never in a path expression.
- `GET /api/episode` query `stem` -> `handle_episode(stem)` -> `_resolve(stem)` -> `_missing_sidecar_path(ep)` -> `common.missing_delivered_sidecar(ep, stamp)` -> `common.py:1159` `os.path.exists(path)`. Same sanitised `ep`; the recorded sidecar path is built from the contained discovered stem. `handle_redeliver` also reaches this alert through `missing_delivered_sidecar`.
- Crafted stems therefore fail closed: unknown stems, sibling-prefix paths, empty strings, and dot-segment traversal strings (even if mistakenly present in the discovered list) return `unknown episode` before any path operation.

**OUTPUT_ROOT:** `contain_under` is lexical (`abspath` + prefix), not `realpath`, so a delivered stem under the media root with sidecars redirected under `OUTPUT_ROOT` keeps the same spelling and still re-delivers; `out_for`/`out_path` do the output redirect as before.

### What changed

- `review_server.py`: `_resolve()` now matches the requested string against the server-discovered `known_stems()` list and returns the contained/normalised discovered path via `common.contain_under` (all listed request paths use `_resolve`).
- `tests/test_deleted_sidecar.py`: added `test_a_crafted_stem_is_refused_before_any_path_use` (unlisted, sibling-prefix, empty, and traversal/dot-segment stems refused) and `test_redelivery_still_works_with_output_root_set`.

### Evidence

- **Crafted stem refusal + OUTPUT_ROOT:** `python3 -m pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py tests/test_review_apply_role.py` -> `32 passed in 1.82s`.
- **Related Python suites:** `python3 -m pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py tests/test_review_apply_role.py tests/test_review_server.py tests/test_review_classic_pages.py tests/test_review_dispatch.py tests/test_review_csrf.py tests/test_review_status.py tests/test_review_status_route.py tests/test_review_login.py tests/test_review_remove_line.py` -> `323 passed in 18.92s`.
- **Lint/gate:** `ruff check review_server.py tests/test_deleted_sidecar.py` -> `All checks passed!`; `ruff format --check review_server.py tests/test_deleted_sidecar.py` -> `2 files already formatted`; `PATH=/tmp/testbin:$PATH procoder check --paths-from /tmp/final-paths-r4.txt` -> `gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 38 hygiene finding(s) (0 blocking)`, exit 0.

### Escalations

- None; CodeQL itself cannot run locally, so the fix follows the `contain_under` form the repo's prior CodeQL-clean path guards use, with no suppressions.

## Review

4d2aed6 reviewer @ code-critic: REJECT, verdict file reviews/20261227-deleted-sidecar/reviewer-4d2aed6.json
criteria 3/3 met

1. [B1] `mux.py:925` — blocker: The rebuild loses a reviewer's stored correction and ships raw ASR in its place, without any warning. _rebuild_deleted_sidecar replays only the repair summary's repaired_lines and the decision store's removals. But repair.py:1984 records in repaired_lines only the repairs that went through the model loop. A human 'correct', 'force' or 'accept' wording applied to a ruled card that is not a model target (repair.py:2050-2085) is not in that list, and neither is a skipped card rescued by apply_human_text (repair.py:1342-1418, the verdict_rescued count). Yet that wording is what repair.py shipped. Reproduced at 4d2aed6 with the coder's own test helpers. conf.json holds 'hello again raw'; the store holds decisions.record(store, 'hello again raw', '', 'correct', text='Hello again, Zoro.'); the delivered .srt said 'Hello again, Zoro.'; the summary has repaired_lines=[] and verdict_rescued=1. After deleting the .srt, mux.process(video, apply=True) returns 'sidecar' and writes 'hello again raw'. The episode ends up worse than what was delivered, and the stamp now marks it as delivered and current, so nothing ever repairs it. Fix: the easiest exact fix is to keep a copy of the delivered file at delivery time, beside conf.json under out_path, and restore that copy; it is also byte-exact for an .ass. Otherwise, apply the stored human rulings the way repair.py's render pass does (_card_ruling, corrected_text, forced_text) instead of re-implementing a subset of it. Add this scenario as a test.
2. [N1] `merge_pass.sh:230` — nit: list_redeliver drops errors without a trace: the per-stem 'except Exception: pass' and the '2>/dev/null' on the python3 call. If common fails to import, or a stamp cannot be read, deleted sidecars are silently never re-delivered and the pass still prints MERGE PASS COMPLETE. The workspace rule is that a fallback logs that it happened. Print one line to stderr per stem that fails, and leave stderr visible.

### Result (round 2)

Outcome: resolved reviewer B1 and N1. Re-delivery now restores a byte-exact copy of what sidecar delivery shipped, or for a pre-copy delivery re-renders from stored data (including human rulings and rescued skipped cards) and refuses with a warning unless its byte size matches the stamp — so raw ASR is never shipped over delivered text. `list_redeliver` reports one stderr line per stem that fails and no longer discards stderr.

#### What changed

- `common.py`: added `DELIVERED_COPY_SUFFIX = ".dubtitles.delivered"` and `delivered_copy_path()` (beside `conf.json`, writer through `out_for`, reader through `out_path`).
- `mux.py`: sidecar delivery stores a byte-exact copy of the shipped file (`_store_delivered_copy`), mux success removes it (`_remove_delivered_copy`), and deleted-sidecar recovery restores that copy first (`_revive_stored_copy`). For a legacy delivery without the copy, the rebuild now replays `DECISIONS_APPLY` human rulings via `decisions.ruling_for` / `corrected_text` / `forced_text` (covering ruled cards outside model targets and rescued skipped cards) plus summary repairs and removals; after rebuilding it compares the artifact's size to the stamp's `sidecar_size` and refuses with a clear log line (removing the rebuilt file) on mismatch.
- `merge_pass.sh`: `list_redeliver` catches `common` import failures and per-stem exceptions, prints one `redeliver check failed for <stem>: ...` line to stderr each, and keeps stderr visible (removed `2>/dev/null`).
- `generate.py`: added `DELIVERED_COPY_SUFFIX` to `SIDECAR_SUFFIXES` so a replaced video's leftover copy is parked/dropped with the other sidecars.
- `tests/test_deleted_sidecar.py`: added the two B1 red-first tests (ruled card outside model targets, rescued skipped card, both with the stored copy removed to exercise legacy replay), a legacy no-copy byte-mismatch refusal test, and an N1 stderr-per-stem test; updated prior re-delivery tests to assert exact bytes.
- `docs/wiki/{Reference,How-To-Guides,Why-It-Works-This-Way}.md`, `docs/AGENT-GUIDE.md`, `changelog.d/deleted-sidecar.md`: updated for the delivered copy, exact restoration, size-checked refusal and stderr reporting.

#### Evidence (B1/N1)

- **Red first:** on the previous code, `tests/test_deleted_sidecar.py` with the two human-ruling tests + legacy refusal test gave `3 failed, 7 passed` (ruled card and rescued card both shipped `hello again raw`; legacy delivery shipped raw ASR as `sidecar` instead of refusing).
- **B1 fixed:** final `pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py` (repo venv, temp copy, touched test file only) -> `11 passed in 5.24s`. `test_a_ruled_card_outside_the_model_targets_keeps_its_human_wording_after_deletion` and `test_a_skipped_rescued_card_keeps_its_human_wording_after_deletion` assert the re-delivered file is byte-identical to what was shipped; `test_a_legacy_delivery_without_a_stored_copy_refuses_to_ship_different_bytes` asserts `no-stored-subtitle`, no file written, and the `refusing to deliver a different subtitle` warning.
- **N1 fixed:** `test_list_redeliver_reports_a_failure_per_stem_on_stderr` runs the real merge pass with a broken `common.py` and two stamps, asserting two `redeliver check failed for ...: cannot import common` stderr lines.
- **Format/syntax:** `procoder format` clean on `common.py`, `mux.py`, `generate.py`, `tests/test_deleted_sidecar.py`; `py_compile` and `sh -n merge_pass.sh` clean. Full suite and gate not rerun per instruction to run only the touched test files.

#### Escalations

- None.

fe86ca6 reviewer @ code-critic: PASS, verdict file reviews/20261227-deleted-sidecar/reviewer-fe86ca6.json
criteria 3/3 met

1. [N1] `mux.py:924` — nit: A failed copy write leaves the previous delivery's copy in place, and the warning text is wrong about what happens next. _store_delivered_copy runs after the new stamp is written; on OSError it only logs 'a later delete will use stored data'. In fact the stale copy is restored if its size equals the new stamp's. Reproduced with dummy text: v1 'Zolo.' is delivered and copied; v2 'Zoro.' is delivered while the copy write raises OSError; after deleting the .srt, mux.process returns 'sidecar' and ships 'Zolo.'. This needs a copy write that fails after an earlier one worked (for example a disk filling up), so it is rare. Fix: on failure, remove the old copy, so the legacy rebuild and its size check run instead, or write the copy before the stamp.
2. [N2] `mux.py:1160` — nit: The legacy rebuild (deliveries from before this change, which is every existing install's library) proves it matches the shipped file by byte size alone. Most subtitle fixes keep the length: a name respelled ('Zolo' to 'Zoro'), a case change, a swapped punctuation mark. So a rebuild that misses a shipped correction of the same length still passes. Old stamps record only size and mtime, so nothing stronger is available for them. But the changelog's 'raw ASR is never shipped over what was delivered' claims more than the check proves; say 'refuses when the size differs' instead.
3. [I1] `mux.py:1160` — info: Not measured: how often the legacy rebuild of an already-delivered episode matches the stamped size on a real library. Episodes whose repair returned 'clean' shipped the .srt that generate wrote, not repair's render, so they may always be refused. The outcome is safe (a logged refusal, no subtitle), but for existing libraries #280 may only partly go away until each episode is delivered again. Worth one dry run on her library after release.

fe86ca6 critic @ code-critic2: REJECT, verdict file reviews/20261227-deleted-sidecar/critic-fe86ca6.json
criteria 3/3 met
prior findings: N1 confirmed, N2 confirmed, I1 refuted

1. [S1] `mux.py:1153` — should-fix: A failed legacy .ass rebuild leaves its intermediate dialogue-only .srt beside the video even though re-delivery reports failure. In _rebuild_deleted_sidecar, srt_out is removed on the success path (line 1129) and on the final size mismatch (line 1161), but the early returns when dub_signs_merge cannot be imported (line 1114) or returns non-ok/build-error (line 1153) leave stem.eng.dubtitles.srt in place. Reproduced at fe86ca6: legacy .ass delivery (stored copy removed), delete the .ass, dub_signs_merge.build returns ('build-error', 0, 0) -> mux.process returns 'no-stored-subtitle' and logs a WARNING, yet <stem>.eng.dubtitles.srt exists beside the video (and .ass does not). Players/Bazarr can pick that file up as the episode's English subtitle -- the demoted dialogue-only .srt outcome mux.py's own signs-regression guard (line 1345) exists to prevent -- and it sits there on every failing retry. Fix: remove srt_out (and any part file) on those early failure returns too, as the size-mismatch refusal already does.
2. [N1] `mux.py:924` — nit: Confirmed reviewer N1 by independent reproduction: _store_delivered_copy runs after write_stamp and leaves the old copy on OSError. Delivered v1 ('Zolo.'), re-delivered same-length v2 ('Zoro.') with the copy write raising OSError('disk full'), deleted the .srt, and mux.process restored 'Zolo.' from the stale copy (its byte size equals the new stamp's sidecar_size). Removing the old copy on failure or writing it before the stamp fixes both the stale restore and the misleading warning text.
3. [N2] `mux.py:1160` — nit: Confirmed reviewer N2 and made the missed-correction case concrete: on a legacy rebuild where repair-summary.json is unreadable/corrupt, the model repair is not replayed, yet a same-length correction ('Zolo is here.' shipped as 'Zoro is here.') passes the byte-size check and delivers 'Zolo is here.' (reproduced: mux.process returned 'sidecar' and wrote the raw text). The changelog's closing claim 'so raw ASR is never shipped over what was delivered' overstates what a size-only check proves; reword to say it refuses when the size differs.

a8d5356 reviewer @ code-reviewer: REJECT, verdict file reviews/20261227-deleted-sidecar/reviewer-a8d5356.json
criteria 4/5 met; not met: 2 (The action itself works: POST /api/redeliver has the user role, the same as /api/apply, and an admin-only mutant fails a test. It restores the byte-exact copy, and the legacy rebuild replays rulings and rescues (rulings_off fails 2 tests, rescue_off fails 1). But the page only offers it for an episode the user can open, and both the API index and the classic index list only episodes with undecided review items (S1).)

1. [S1] `review_server.py:402` — should-fix: The Make subtitle again action cannot be reached for most delivered episodes. handle_index (GET /api/episodes) lists only stems with undecided open entries ('if not live: continue'). The Svelte app opens an episode only from that list (App.svelte:908 selectEpisode), and the notice renders only for that selected episode. The classic index lists the same episodes; the classic episode view opens only from a hand-typed '/?stem=<full stem path>'. Delivered episodes usually have nothing left to review: a clean repair, or every line already ruled. Probe on a copy, through the test module's own _delivered helper: deliver 'Zqxprobe S01E07', delete its .srt. handle_episode(stem)['missing_sidecar'] is True, but handle_index()['episodes'] == [] and render_page('') does not mention the episode. A user who deleted a subtitle and wants it back cannot find the button, though How-To-Guides.md:110 tells them to 'open the episode's review page and press Make subtitle again'. The tests call handle_episode/render_page with the stem directly, so nothing covers the path a user takes. Fix: list episodes whose delivered sidecar is missing in /api/episodes (for example a 'missing_sidecar' flag, or listed with pending 0) and in the classic index, so they can be selected. Add a test that goes through handle_index (and the web episode list) with no open entries. Mind the cost: handle_index walks every known stem, so read the stamp only when the recorded sidecar is gone, or reuse the stems cache.
2. [N1] `mux.py:1056` — nit: Two refusals and one cleanup have no test; each mutant passes all 24 tests. (a) The DECISIONS_APPLY=0 refusal in the legacy rebuild. (b) The recovery-marker refusal in redeliver_deleted_sidecar (process() also checks the marker, so this one is belt and braces). (c) _remove_delivered_copy after a successful mux: without it, a library switched to OUTPUT_MODE=mux keeps a stale <stem>.dubtitles.delivered beside every video until a later sidecar delivery overwrites it. A test for (c) would pin 'mux mode is unchanged'.
3. [I1] `.procoder/todo/20261227-deleted-sidecar.md:1` — info: Checks: git-ro HEAD = a8d535631f0e2655d6a13848a340320823dae2bb = REVIEW_SHA; status clean before render; close-gate --criteria-hash = 5f96b816... matches. The rework is one commit, afa81762, with the fix and tests together, so the red-first run cannot be seen in history; the mutants above stand in for it. a8d53563 is a clean merge of origin/main 0.5.2. /api/redeliver needs a stem from known_stems (_resolve), and api() in App.svelte throws on any body with 'error', so a refusal shows as an error, not a false success. The delivered copy is listed in Reference.md:63 and the agent guide. generate.SIDECAR_SUFFIXES now includes it, and that tuple only feeds park_stale_sidecars, so a superseded delivery's copy is parked and dropped with the rest. procoder check was not re-run: it hung on every other review today, and the coder's run reported 0 blocking. The round-check hook was not triggered for this task.

5f68140 reviewer @ code-reviewer: REJECT, verdict file reviews/20261227-deleted-sidecar/reviewer-5f68140.json
criteria 5/5 met

1. [S1] `web/.prettierrc.json:2` — should-fix: This commit removes "plugins": ["prettier-plugin-svelte"] from web/.prettierrc.json and moves it to --plugin flags in the two npm format scripts, so procoder's root-level prettier can check web .ts files. But the override '{"files": "*.svelte", "options": {"parser": "svelte"}}' still names the svelte parser, which only that plugin provides. Any prettier run that reads the config without the flag now fails on every .svelte file. Verified in the checkout's web/: './node_modules/.bin/prettier --check src/App.svelte' prints '[error] Couldn't resolve parser "svelte"', while the same command with --plugin=prettier-plugin-svelte passes. The editor case is the concrete failure: the VS Code Prettier extension and other format-on-save integrations read web/.prettierrc.json, so a contributor saving App.svelte gets that error instead of a format. That matters in a public repo with outside contributors. CI is not affected (ci.yml:107 runs npm run format:check, which passes the flag), and the change is unrelated to #280. The missing plugin under procoder is our team's gate environment (no node_modules at the repo root, the same 'Cannot find package prettier-plugin-svelte imported from .../noop.js' seen on other reviews today), and the glossary coder worked around it with a temporary root node_modules symlink. Fix: revert web/.prettierrc.json and web/package.json to origin/main, and escalate the gate environment to the lead instead of changing repo tooling.
2. [N1] `review_server.py:318` — nit: Two parts of the S1 fix are untested; each mutant passes all 29 tests. (a) forget() dropping the stem from _MISSING_SIDECARS: the 'no longer listed after handle_redeliver' check runs with a monkeypatched known_stems, so the cached map is never in play. Without the pop, a warm index would keep showing 'subtitle missing' and the notice for a re-made episode until the stems cache expires. (b) The classic index's client filter (the '||miss' term). It is JavaScript, so a Python test cannot see it; removing it hides a missing episode with zero admitted repairs unless 'show all' is ticked. Cover (a) with a test on a real cached walk, and (b) in the Playwright classic-page tests if they exist.
3. [I1] `.procoder/todo/20261227-deleted-sidecar.md:1` — info: Checks: git-ro HEAD = 5f681409bb07ba07954908acb198c158bf117d00 = REVIEW_SHA; status clean; close-gate --criteria-hash = 5f96b816... matches. The one commit since a8d5356 (5f681409) is the S1 fix, N1 tests, a Playwright spec, the prettier change and the task file (it also commits my earlier rendered REJECT block). Fix and tests share the commit; the mutants stand in for a red run. Cache cost: the stems walk reads a stamp only for stems whose current-suffix sidecar is absent, and a warm index reads none (test_missing_sidecar_state_is_cached_with_the_stems_walk). A subtitle deleted after the last walk appears once the stems cache expires (REVIEW_STEMS_TTL 30 s, or 20x the walk time). Not re-run here: the Playwright spec (it would write build and test output into the worktree; the coder reports 42 passed including missing-sidecar.spec.ts) and procoder check (hung on the other reviews today). For the lead: the round-check hook counts rejections since the 2026-12-27 user decision and this task file records no pre-approval of extra rounds.

890a236 reviewer @ code-reviewer: PASS, verdict file reviews/20261227-deleted-sidecar/reviewer-890a236.json
criteria 5/5 met

1. [I1] `web/.prettierrc.json:2` — info: reviewer-5f68140/S1 is fixed: git diff origin/main HEAD for web/.prettierrc.json and web/package.json is empty. In web/, './node_modules/.bin/prettier --check src/App.svelte tests/browser/missing-sidecar.spec.ts' passes with the shared config and no flag. Checks: git-ro HEAD = 890a2361ccd31b2ebead8098a2b1cab1bf9b2c01 = REVIEW_SHA; status clean; close-gate --criteria-hash = 5f96b816... matches. The commits since 5f68140 are 91a4d06a (the lead's review trail, which also adds the header line recording pre-approval of extra rounds) and 890a2361 (prettier revert, the forget() test, the Playwright classic-filter test and the Result). The Playwright test injects data-missing=1 into a real zero-admitted row and checks the row stays visible under the filter, so it pins the client filter, not the server's data-missing value. The Python index tests cover the server side. Not re-run here: Playwright and procoder check.

890a236 critic @ critic: PASS, verdict file reviews/20261227-deleted-sidecar/critic-890a236.json
criteria 5/5 met
prior findings: reviewer-890a236/I1 confirmed, reviewer-5f68140/S1 fixed, reviewer-5f68140/N1 fixed, critic-fe86ca6/S1 fixed, critic-fe86ca6/N1 fixed, critic-fe86ca6/N2 fixed

bf32c7f reviewer @ code-reviewer: PASS, verdict file reviews/20261227-deleted-sidecar/reviewer-bf32c7f.json
criteria 5/5 met

1. [N1] `review_server.py:426` — nit: _resolve now refuses or rewrites stems that known_stems() discovered under an unusual but working MERGE_ROOTS spelling, because the walk keeps the root's spelling (review_server.py:99 splits the env value without normalising it). Probed directly: a root with a '.' segment, such as '/data/./Media', makes contain_under raise on every stem, so every review route answers 'unknown episode' where main served it. A doubled slash ('/data//Media/...') or a relative root comes back normalised or made absolute. The files are the same, but the string differs from the index's key, so forget(ep) at 1068/1142 does not pop the walk's _MISSING_SIDECARS entry, and 'subtitle missing' lingers until the stems cache expires. The default and the container's absolute roots are unaffected. Fix in one line: normalise ROOTS once at load with os.path.abspath, so walked stems are already in contain_under's form.
2. [I1] `.procoder/todo/20261227-deleted-sidecar.md:30` — info: Checks: git-ro HEAD = bf32c7f0d1b4daf05a78e89c36cbd32d98f463a0 = REVIEW_SHA; status clean; close-gate --criteria-hash = 5f96b816... matches. Since the 890a236 PASS there are two commits: 7c835bd9 (the critic trail) and bf32c7f0 (the CodeQL #316 path-injection fix in _resolve, two tests and the Result). The new Result replaces the earlier rounds' evidence (the prettier revert, the forget() and Playwright tests) rather than adding to it; those still stand in the 890a236 verdicts. Not re-run here: Playwright (web unchanged this round), procoder check and CodeQL.

bf32c7f critic @ critic: PASS, verdict file reviews/20261227-deleted-sidecar/critic-bf32c7f.json
criteria 5/5 met
prior findings: reviewer-bf32c7f/N1 confirmed, reviewer-bf32c7f/I1 confirmed

1. [N1] `review_server.py:426` — nit: Confirmed reviewer N1 by direct probes: _resolve now passes the matched walk stem through common.contain_under, which refuses '.' segments and returns abspath-normalised paths. With MERGE_ROOTS root '/tmp/..././Media', known_stems() yields stems containing '/./' and _resolve returns None for every one, so all review routes answer 'unknown episode' where main served them. With MERGE_ROOTS '/tmp/...//Media' (doubled slash), known_stems() keys _MISSING_SIDECARS with '//' while _resolve returns a single-slash path (strings unequal), so forget(ep) misses the cache key and 'subtitle missing' lingers until the stems cache TTL. Default and container roots are clean absolute paths and unaffected. Normalising ROOTS with os.path.abspath at load fixes both.
