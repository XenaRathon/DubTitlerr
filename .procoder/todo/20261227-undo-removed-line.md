# feat(review): undo a removed line on the review page (#251)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: user approved the 0.5.x backlog batch (2026-12-27); full review because it changes stored review decisions and may add an authenticated route.
Owns: review_server.py, review_apply.py, review_auth.py, decisions.py, web/, their tests, docs/wiki/How-To-Guides.md, docs/wiki/Reference.md, docs/review-api-v1.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-undo (worktree, branch `feat/undo-removed-line`, from origin/main after #107 merged)

## Description

Read the repo AGENTS.md first, then issues #251 and #234. A line removed with the `remove` verdict can only be restored through the API. Add a way on the review page to list an episode's removed lines and restore one; the restored line returns on the next apply. Removals live in the `removals` list described in docs/wiki/Reference.md; `decisions.py` already restores a line when a removal is replaced, but that happens only inside `record()`, which stores a new verdict that changes what ships; a restore must add no text verdict the user did not choose.

Two traps: `review_apply.apply_episode` writes nothing when no card counts as changed, so simply deleting the only removal never brings the line back; and `review_server.handle_index` skips an episode with no open lines, so one whose only activity is a removal cannot be found.

The same text can be removed at two times in one episode: restoring one leaves the other removed. Restoring needs the same role that removing needs (`user`, as `POST /api/decide`). A restore names one removal by a stable identifier, not a list position, and writes under the same locks as other decisions. Keep the page's existing components, layout and theme; it must work at 390 px and 1440 px, and by keyboard.

Gate before Result: `procoder check` 0 BLOCKING; `python -m pytest -q` with `.venv/bin` first on PATH; in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`, plus a browser test for the new control. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [ ] Removed lines of an episode are listed on the review page and one can be restored there; tests are written first and shown failing.
- [ ] After a restore, the next apply puts that line back and leaves other removals in place, including the same text at another time.
- [ ] Remove the only removed line, apply, deliver, restore, apply: the line is back, the stamp is dropped and a rebuild is queued. A pending restore survives a server restart and a failed Apply.
- [ ] After a reload, an episode whose only activity is a removal can be found, opened and restored, without raising the pending counts.
- [ ] Signed out is refused, a `user` session succeeds, a session request without the CSRF header gets 403, and an unknown episode or another episode's removal is refused; a stale or repeated restore changes nothing.
- [ ] A browser test covers the control at mobile and desktop widths; user docs and a `changelog.d/` fragment are added; gate and suites pass.

## Evidence

## Result

### Outcome

Implemented restoring a removed line from the review page (issues #251 / #234). All six acceptance criteria are met. The change is **staged but not committed**: `git commit` was refused by the pi PreToolUse procoder commit gate because its 120 s gate deadline expired (`procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked — run procoder check directly.`). Per the task instruction, all changes are left staged. HEAD remains `4cbc46a7`.

### What changed

- `decisions.py`: added `removal_id()` (sha256 of episode tail, original/proposed text and `line_start`, never list position), `restores_for()`, `restore_removal()` (removes one matching removal, records a pending restore, adds no text verdict), `consume_restores()` and `_clear_restores()`. A new verdict clears pending restores.
- `review_apply.py`: matches pending restores through `match_removals_to_cards()`, counts `restored`, treats a restore-only card as changed so Apply writes the line back, reports `restores_unmatched` with a warning, and consumes matched restores only after a successful write.
- `review_server.py`: `handle_episode` returns `removals` (matched to cards where possible), `handle_index` includes episodes whose only activity is a removal or pending restore and adds `removed`/`restoring` counts, new `POST /api/restore` handler (`handle_restore`) runs under the write lock and `decisions.locked`, saves the store and clears the stem cache. Classic HTML lists removed lines with restore buttons and `data-rem`/`data-restoring` filtering. `handle_apply` consumes restores after success.
- `review_auth.py`: registered `POST /api/restore` as `user` role.
- `web/src/App.svelte`, `types.ts`, `review.ts`, `app.css`: removed-lines section with Restore buttons, reason labels, episode pill/filter for removed/restoring, mobile layout and keyboard-accessible controls; untimed removals show `no time`.
- `web/.prettierrc.json`, `web/package.json`: moved the Svelte prettier plugin from config to the `format`/`format:check` scripts so root `procoder check` can resolve prettier for web files while `npm run format:check` still formats `App.svelte`.
- `docs/review-api-v1.md`, `docs/wiki/Reference.md`, `docs/wiki/How-To-Guides.md`: documented list/restore, removed the "no undo" limitation, added the route and role.
- `changelog.d/undo-removed-line.md`: added release fragment.
- `tests/test_review_restore_line.py` (8 tests), `tests/test_review_restore_auth.py` (2 tests), `web/tests/browser/review-remove-line.spec.ts` (new restore-with-keyboard test at desktop and mobile).

### Evidence per criterion

1. **Removed lines listed and restorable on the review page; tests written first and shown failing.** `tests/test_review_restore_line.py` and `tests/test_review_restore_auth.py` fail against base `4cbc46a7` (`git archive 4cbc46a7` + new tests -> exit 1) and pass with the change in the full suite. Browser test `web/tests/browser/review-remove-line.spec.ts:113` exercises the Restore button with the keyboard at desktop and mobile: `npx playwright test tests/browser/review-remove-line.spec.ts` -> `8 passed (8.8s)` (4 existing scenarios x 2 widths, including restore at both widths). Classic page test `test_the_classic_pages_also_list_a_removal_and_offer_restore` covers listing and the restore button.
2. **Next apply restores that line and leaves other removals (including same text at another time).** `test_apply_after_restore_brings_the_line_back_and_keeps_the_twin_removed` and `test_restoring_the_only_removal_makes_apply_write_even_with_no_text_verdict` assert the restored text returns while the twin removal stays active; both pass in the full suite via `review_apply.apply_episode` / `decisions`. Pending restores survive restart and failed Apply: `test_a_pending_restore_survives_restart_and_a_failed_apply`.
3. **Remove only line, apply, deliver, restore, apply: line back, stamp dropped, rebuild queued; pending restore survives restart/failed apply.** Covered by `test_remove_apply_deliver_restore_apply_brings_the_line_back_drops_stamp_and_queues` and `test_a_pending_restore_survives_restart_and_a_failed_apply` (restore pending in store before Apply; failed Apply leaves it pending; restart retains it). Both pass in the full suite.
4. **After reload, an episode whose only activity is a removal can be found, opened and restored without changing pending counts.** `test_a_removal_only_episode_is_found_opened_and_restored_without_pending_counts` asserts `handle_index` lists it with unchanged pending/admitted/refused counts, `handle_episode` exposes the removal, and classic + Svelte paths can open/restore it; passes in full suite; browser test also reloads after restore.
5. **Auth: signed out refused, `user` succeeds, missing CSRF gets 403, unknown episode / other episode's removal refused, stale or repeated restore changes nothing.** `tests/test_review_restore_auth.py::test_the_restore_route_needs_the_user_role` and `::test_unknown_episode_another_episodes_removal_and_a_stale_restore_change_nothing` pass in full suite; `review_auth.py` route table maps `POST /api/restore` to `user`.
6. **Browser test at mobile and desktop; docs and changelog added; gate and suites pass.** Web commands run in `web/`: `npm run format:check` -> `All matched files use Prettier code style!` (including `App.svelte` through the script plugin flag); `npm run check` -> `svelte-check found 0 errors and 0 warnings`; `npm test` -> `127 passed`; `npm run build` -> built successfully. Python: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> exit 0. Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0, `procoder gate: 16 clean, 0 unformatted, 0 unchecked, 1 out of scope, 284 hygiene finding(s) (0 blocking)`. The single out-of-scope file is `web/src/App.svelte` (root prettier has no Svelte parser); it is covered by the web `format:check`, `svelte-check`, unit, build and Playwright runs above. Docs updated and `changelog.d/undo-removed-line.md` added.

### Escalations

- **Commit refused by hook time limit:** `git commit -m "20261227-undo-removed-line: restore a removed line on the review page"` was refused before running with the procoder PreToolUse hook message above; the full `procoder check` takes longer than the hook's 120 s deadline. All 17 code/test/doc/web files plus this Result edit are staged (`git status --short` shows `A`/`M` in the index) and no commit was created; the lead should commit or run the commit outside the 120 s hook.
- **Issue bodies #251/#234 not read:** `gh` returned 401 unauthenticated and `with-secret` failed with `seat-coder.role_id` missing; implementation follows the task description, existing docs and related tests.
