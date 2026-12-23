# fix(review): remove a subtitle line, and show why a save was refused

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #234 (bug; the user chose to fix it now, 2026-12-23)
Assigned: coder (code-coder)
Reason: she is working her repair backlog and a refused save silently holds back every choice in the batch.
Owns: web/, review_server.py, review_apply.py, decisions.py and their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-remline, branch `fix/review-remove-line`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `gh`-free: the issue text is in /home/xena/work/.team/handoffs/homelab-to-code-2026-12-23-issue-review-remove-line.md.

Today a correction with empty text is refused (`blank()` in web/src/review.ts, `save()` in web/src/App.svelte, review_server.py around lines 700 and 775), no verdict means "remove this line", and the error is not visible from the Save button.

1. A **Remove line** verdict with an optional reason (lyrics, unintelligible, not speech, free note), kept in the audit trail, reversible like other verdicts. It removes that line **in that episode only**: it is never applied show-wide or to the same text elsewhere. Applying rebuilds the episode's subtitles without the line; no other card changes its text or timing. Older stores and verdicts keep working.
2. A refused save says why next to the Save button and takes the user to the blocking line, on phone and desktop. Staged choices are not lost.
   Saving the valid part of a batch is out of scope.

Test first: commit failing tests alone, record the failing run, then implement. Gate: web unit, bundle and Playwright tests, the Python review and apply tests, the full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots of both new states at 390 and 1440 (sample data only) into /home/xena/work/code/.team/review/review-remove-line/. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/review-remove-line.done`.

## Acceptance criteria

- [ ] A line marked Remove is absent from the rebuilt subtitles, every other card is unchanged, and undoing it restores the line.
- [ ] Removal never affects the same text in another line or episode.
- [ ] A refused save shows its reason at the Save button and leads to the blocking line, with staged choices kept, covered by a browser test.

## Evidence

## Result

Outcome: implemented a `Remove line` verdict scoped to one episode and line occurrence, with its reason and note in the audit trail, and made a refused review save explain itself next to Save and lead to the blocking line with staged choices kept.

### What changed

- `decisions.py:106` — added separate `removals` audit entries (`record_removal`, `removals_for`, `REMOVE_REASONS`, with `episode`, `line_start`/`line_end`, `reason`, `note`, `at`). `record(..., "remove")` delegates here and requires an episode; it never touches the show-wide `decisions` list. Normal verdicts for the same pair clear a matching removal (`_clear_removals`), so undo restores the line; episode matching tolerates moved paths via basename. Older stores without `removals` read as no removals.
- `review_server.py:539` — inbox rows append `"remove"` to their offered verdicts; shared rows keep the existing show-wide `OFFERED` set and still refuse it with `verdict not offered`. `handle_decide_batch` (`:719`) validates and stores removals with the episode, line occurrence, reason and note, resolves only that queue entry, and keeps partial-error reporting. `handle_decide` passes `reason` through for the single-verdict path.
- `review_apply.py:117` — `apply_episode` consults `decisions.removals_for(store, stem)` and omits matching cards (episode + original text + recorded line start/end) from the rebuilt SRT, leaving every other card's text/timing untouched; reports `changed` and `removed`.
- `web/src/review.ts:8`, `web/src/types.ts:1`, `web/src/App.svelte:424`, `web/src/app.css:1057` — added `Remove line` to the verdict labels and UI, the optional `Reason for removing` select (`removeReasons`: No reason / Lyrics / Unintelligible / Not speech), `line_start` and `reason` on the posted draft, `blockingCorrection()`, and the refused-save path: the Save bar shows `role="alert"` with the reason, clears hiding filters, scrolls the blocking line into view and focuses its correction textarea; staged choices remain and Save stays enabled. The save bar is sticky and the panel clips only horizontally (`overflow-x: clip; min-width: 0`), keeping the message visible at 390px without causing sideways overflow.
- Tests and changelog: `tests/test_review_remove_line.py`, `web/tests/review.test.mjs`, `web/tests/browser/review-remove-line.spec.ts`, `changelog.d/review-remove-line.md`.

### Test-first evidence

- RED commit `149037f` (tests only) run alone before implementation: `tests/test_review_remove_line.py` failed with `AttributeError: module 'decisions' has no attribute 'removals_for'` and inbox `offered` was `['accept', 'reject', 'correct']` (no `remove`); the browser spec failed at `getByRole('button', { name: /Remove line/ })`.
- After implementation, `tests/test_review_remove_line.py`: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_review_remove_line.py -o addopts="" -q` → `8 passed in 0.07s`.

### Acceptance evidence

1. **Remove is absent from rebuilt subtitles; other cards unchanged; undo restores — verified.**
   - `tests/test_review_remove_line.py::test_a_removed_line_is_absent_from_the_rebuilt_srt_and_same_text_elsewhere_is_untouched` passes (`review_apply.apply_episode` emits cues `sing along`, `keep this line` only; `changed == 1`; stamp dropped).
   - `...::test_a_removed_line_is_restored_by_recording_another_verdict` passes after recording `reject` for the same pair in that episode: `removals_for` is empty and the rebuilt SRT contains both cues again.
   - `...::test_a_remove_verdict_is_episode_scoped_and_keeps_reason_and_note_in_the_audit_trail`, `...::test_a_remove_verdict_requires_an_episode`, `...::test_older_stores_without_removals_keep_working` pass; `decisions.lookup(...)` stays `None` for a removal and `store["decisions"]` stays empty.
2. **Removal never affects same text in another line or episode — verified.**
   - The rebuilt-SRT test has two `sing along` cues at 0–2s and 4–6s in one episode: only the 4–6s cue is removed; the same rows in `ep2` produce `changed == 0` and keep its stamp. `...::test_recording_a_verdict_in_another_episode_keeps_this_episodes_removal` passes; `...::test_the_review_queue_offers_remove_and_records_it_for_this_episode_only` confirms ep1 clears and ep2 still lists the line; `...::test_the_shared_list_does_not_offer_remove_because_it_is_show_wide` confirms shared rows neither offer nor accept it.
3. **Refused save shows reason at Save and leads to blocking line, choices kept, browser-covered — verified.**
   - `web/tests/browser/review-remove-line.spec.ts` runs in both desktop and mobile projects: `PATH="$PWD/../../DubTitlerr/.venv/bin:$PATH" PLAYWRIGHT_CHROMIUM_EXECUTABLE=... npx playwright test tests/browser/review-remove-line.spec.ts --reporter=line` → `4 passed`. It asserts the `.save-bar [role="alert"]` contains “A correction needs visible text”, evidence shows the blocking line, correction textarea is visible/empty/focused/in viewport, alert is in viewport, `.save-count` remains `2`, Save is enabled, zero `/api/decide` POSTs occur, and fixing the text saves `2 choices saved`.
   - Web gate: `cd web && npm run format:check` → all matched files formatted; `npm run check` → `svelte-check found 0 errors and 0 warnings`; `npm test` → `126 pass, 0 fail`; `npm run build` → built; full Playwright suite `268 passed (2.6m)` exit 0.
   - Python full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/remline-full-suite.txt`, 91 lines of progress, no failures).
   - Screenshots (sample fixture data only) at 1440 and 390: `~/work/code/.team/review/review-remove-line/{remove-line,refused-save}-{1440,390}.png`.

### Escalations / notes

- **Outside `Owns:` — `repair.py` will re-add a removed line on the next merge pass (verified by reading, not modified).** `review_apply.apply_episode` writes the SRT without the line and drops the stamp, but `merge_pass.sh:245` then runs `repair.py` with the episode's `conf.json`; `repair.py:1432` loads the full conf and `_render_srt` (`repair.py:1854-1860`) emits every row without consulting `decisions.removals_for`. On the real pipeline this would undo removal before mux. I did not edit `repair.py` because it is outside this task's `Owns:`. Follow-up needed: teach `repair.py` to skip removals (and their LLM targets) when rebuilding, or move the removal filter into a shared renderer.
- Scoped gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` with a temporary ignored `node_modules -> web/node_modules` symlink (the worktree has no root link, so root-level prettier otherwise reports `UNCHECKED` for the web files) → `11 clean, 0 unformatted, 0 unchecked, 1 out of scope, 32 hygiene finding(s) (0 blocking)`, exit 0. The symlink was removed afterwards; direct `cd web && npm run format:check` passed. Hygiene findings are info-only (undocumented public defs, C901 existing functions).
- No real media/mux end-to-end run was performed in this environment (unverified); coverage is unit/integration tests, apply tests, and the Playwright fixture server.
