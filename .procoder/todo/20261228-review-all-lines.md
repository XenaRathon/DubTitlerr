# feat(review): show every line, and declare an episode fully reviewed (#270)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order (#320).
Owns: card_fit.py, repair.py and Dockerfile.builder (the shared fit check; approved by the lead 2026-12-28), review_server.py, review_auth.py, review_apply.py, decisions.py, review_record.py (only if a gap needs it), web/src/, web/tests/, tests/, docs/review-api-v1.md, docs/wiki/How-To-Guides.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-alllines (worktree, branch `feat/review-all-lines`, from origin/main)

## Description

Read the repo AGENTS.md first, then issue #270 and its comments, `review_record.py` and `docs/review-record-format.md` (from #326). Today only lines the repair stage selected can be judged.

The user's decisions (binding):

- Every spoken line can be listed ("Show all lines") and judged, not only queued ones: the user can accept it or type a correction, and remove or restore it as for queued lines. Signs and songs are not part of this.
- Once no queued line is open, a button declares the episode fully reviewed and corrected, with a confirmation popup. No ticking lines one by one: declaring marks every line checked in the same write.
- The button stays blocked while any correction is not on screen (for example one that does not fit its card and was not applied), and says why.
- Any later change to a card (new transcription, repair, glossary pass, a further edit) drops the declaration.

Use `review_record.py` for the record and its rules rather than inventing a second one; say where the local record lives and how export (#294, not merged) would pick it up. Nothing is published by this task. Splitting cards (#308) is out of scope. Keep the page usable on a phone (390 px) as well as desktop; save screenshots of the new states at 390 and 1440 px (invented data only) into `/home/xena/work/dubtitlerr/.team/review/20261228-review-all-lines/`.

Tests first. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] All spoken lines of an episode can be listed and a non-queued line can be corrected, removed and restored, with API and web tests.
- [ ] The declare button confirms, is blocked with a reason while a queued line is open or a correction is not on screen, and marks every line checked.
- [ ] A later card change drops the declaration, shown on the page, with tests for an edit and for a pipeline change.
- [ ] A browser test covers the flow at 390 and 1440 px and screenshots are saved.
- [ ] `procoder check`, the Python suite and the web checks and tests pass.

## Evidence

## Result

Added a read-only all-lines view and local fully-reviewed declaration on top of `review_record.py`; nothing is published and no card splitting (#308) was attempted.

- **Show every spoken line and judge non-queued lines.** `plan_lines()` lists every dialogue card (signs/songs excluded) with its effective text, queued flag and fit state; `POST /api/lines` accepts, corrects or removes a non-queued line (queued/stale IDs refused) and the existing restore path brings a removed line back. The page adds **Show all lines** with Accept / Write correction / Remove line, **Removed lines** restore and the drop notice. New Python coverage is `tests/test_review_all_lines.py`; browser flow is `web/tests/browser/review-all-lines.spec.ts`.
- **Declaration and blockers.** `POST /api/declare` (confirmation in the page) is refused with `blocked_reason` while a queued line is open, a saved correction cannot fit its card and is not on screen, or the episode is already declared; otherwise `declare_reviewed()` marks every line checked in one write. `review_record.py` gained `set_checked()`, and the local record lives in the show decision store at `review_records["<show>/<season>/<episode>"]` with the install peer secret in `review_install_secret` beside `DECISIONS_DIR` (documented in `docs/review-api-v1.md` and `docs/wiki/How-To-Guides.md`).
- **Later changes drop the declaration.** Any further line edit or pipeline card change reconciles the record, clears `declared_reviewed`, stores a notice in `review_notices` and renders it on the page until redeclaration; tests cover an edit, a card change and unchanged lines keeping their IDs.
- **Read path stays model-free.** The card-fit check lives in shared `card_fit.py`, imported by both `repair.py` and `review_apply.py`; the review page never imports `repair` (`tests/test_deleted_sidecar.py::test_the_review_action_makes_the_sidecar_again_from_stored_data` regression) and a new test asserts both modules share the same `fits_card` object.
- **Web/docs.** UI styles and responsive layout added in `web/src/app.css` / `web/src/App.svelte`; labels tested in `web/tests/review.test.mjs`; API and how-to docs updated plus `changelog.d/review-all-lines.md`. Screenshots of the blocked, all-lines, declared, dropped and pipeline-change states at 390 and 1440 px are in `.team/review/20261228-review-all-lines/`.

Evidence:

- `.venv/bin/pytest -q tests/test_review_all_lines.py tests/test_review_workspace.py tests/test_review_remove_line.py tests/test_review_restore_line.py tests/test_review_record.py tests/test_decisions.py tests/test_review_apply.py` — passed (exit 0).
- `.venv/bin/pytest -q` — full Python suite passed (exit 0).
- `cd web && npm run format:check && npm run check && npm test && npm run test:bundle` — Prettier clean, svelte-check 0 errors/0 warnings, 128 node tests passed, bundle tests 4 passed.
- `cd web && npm run build && npx playwright test tests/browser/review-all-lines.spec.ts` — 2 passed (desktop 1440 and mobile 390), screenshots saved in `.team/review/20261228-review-all-lines/`.
- `cd web && npx playwright test tests/browser/review-all-lines.spec.ts tests/browser/review.spec.ts tests/browser/review-remove-line.spec.ts tests/browser/review-narrow.spec.ts tests/browser/review-save-error.spec.ts tests/browser/missing-sidecar.spec.ts tests/browser/brand.spec.ts tests/browser/sort.spec.ts` — 40 passed.
- `procoder format` (ruff) on changed Python files and `procoder format` on `docs/review-api-v1.md` and this task file — formatted; `PATH="$PWD/.venv/bin:$PATH" procoder check <all changed paths>` — 0 blocking, 0 unformatted; Python test leg passed.

Follow-up fixes in the same round:

- **No duplicate Correction row.** `App.svelte` shows the correction row only when `line.correction !== line.text`, so accepted repairs and applied corrections no longer repeat the line; unfittable corrections still show the attempted wording alongside the warning. The browser test asserts no row for accepted/effective lines and a row for the differing unfittable correction.
- **Declaration waits for the last Apply.** `review_apply.plan_lines()` checks saved human corrections and removals against the Apply record / existing `.srt` and reports `unapplied`; `_review_state()` blocks with “Saved corrections or removals are not in the last Apply yet; apply saved decisions before declaring”. Tests cover save-without-Apply then Apply → declare for both a correction and a removal. “Episode is already declared fully reviewed” is sentence-cased and asserted.
- **Shared fit check.** `card_fit.py` holds `fits_card`; `repair.py` and `review_apply.py` both import it, and `Dockerfile.builder` copies it. `tests/test_review_all_lines.py::test_repair_and_review_use_the_same_card_fit_check` pins the shared function.
- **Screenshots retaken.** The browser spec neutralises sticky/fixed chrome via CSSOM for the capture and asserts the computed positioning, then rewrites all five screenshot states at 390 and 1440 px in `.team/review/20261228-review-all-lines/`.

Latest round:

- **Every episode is reachable.** `GET /api/episodes` keeps its default list and per-file cost unchanged; `?all=1` (also `include_empty=1`) returns every known stem, adding zero-work rows for episodes with no queued repair, removal, restore, missing sidecar or saved review record. The episode panel adds an off-by-default **Include episodes with nothing to review** toggle beside the turned-down one, and opening an untouched episode now lists its cards. Python and browser tests cover the flag, toggle and opening the empty episode.
- **A just-declared episode stays in the left list.** `filteredEpisodes` now includes rows with a saved `review_status`, so declaring no longer drops the open episode; the browser test asserts the pill reads `fully reviewed` after declaration.
- **Mux-safe Apply record.** Apply writes `review_applies[episode_key]` (`cards_sha256`, `changes_sha256`, `applied_at`) in the show decision store. `plan_lines()` uses it first, so an applied correction survives mux deleting the `.srt`, while a later save or conf card change invalidates the hashes and blocks again; with no record the on-disk `.srt` remains the fallback. Tests cover applied-then-muxed-with-no-`.srt`, saved-without-Apply, a new correction after Apply, and a card change invalidating the record. **Declaring in applied-but-mux-not-yet-run means** the reviewer signed off and the last Apply covered every saved correction and removal; it does not mean the queued rebuild/remux or the mux has finished yet.
- **Screenshots + checks.** Toggle off/on screenshots at 390 and 1440 px are saved as `review-empty-toggle-off-<width>.png` and `review-empty-toggle-on-<width>.png` in `.team/review/20261228-review-all-lines/`; the existing state screenshots were retaken. `procoder check` on all changed paths, the Python suite and the web checks/tests pass.

Reviewer follow-up (F1, repeated lines):

- **Queued cards are matched per occurrence.** `review_apply.queued_card_indices()` maps each open queue entry to its own card using the entry's `source_start`/`source_end` (matched against the card's source or display timing), with a legacy row that has no timing naming the first matching card. `_line_rows()` and `handle_lines()` now use those indices instead of a text-key set, so a second identical line elsewhere keeps its actions and is accepted by `POST /api/lines` while only the queued occurrence is refused. After a correction changes the line's text, line IDs change and the page reloads the fresh record.
- **Removals, restores and Apply record checked.** Removals/restores match text plus their start/end window (tested with two identical lines: removing at 0:10 leaves the 0:06 twin and Apply writes one cue; restoring brings only that cue back). The Apply record hashes every card and expectation with its timing, not just text.
- **Tests / checks:** repeated-line tests were added first (queue timing 6/10/none and removal/restore); `tests/test_review_all_lines.py` passes, the full Python suite and web checks/tests pass, and `procoder check` on changed paths shows 0 blocking and 0 unformatted.

User decision — all-lines corrections and removals are card-scoped:

- A correction or removal saved from **Show all lines** carries `all_lines: true` with episode/`line_start` (and `line_end` for removals) and changes that card only. An identical line in the same episode or another episode of the same show stays unchanged in the plan, on Apply and after later rebuilds. Repair-queue verdicts keep their existing show-wide-by-text behaviour (including across episodes).
- Pipeline and mux rebuilds cannot reapply a card-scoped correction to the wrong card: show-wide readers (`lookup`, `corrected_text`, `forced_text`, wide `for_orig`) exclude `all_lines` entries, while `ruling_for`/`ruling_for_card` resolve them only for the named episode and start. `repair.apply_human_text` rescues the named card and leaves the twin and another episode untouched; `review_apply.apply_episode` applies it only to that occurrence.
- The show-wide correction warning was removed from `POST /api/lines`, the all-lines panel and its CSS because it no longer applies; docs and changelog now state the card-only rule and the queue show-wide exception.
- Repeated-line tests cover the same episode twin, another episode of the show, removals/restores, the queue show-wide case, and the rebuild helper. Screenshots are now viewport-sized with scroll steps at 390x844 and 1440x900 (`review-*-<width>-<step>.png`) in `.team/review/20261228-review-all-lines/`.

Latest round — card-scoped decisions keyed by their card (critic 540489d N1–N7):

- **One-card decisions live outside the show-wide shared list.** Corrections from **Show all lines** are stored in their own `card_rulings` list (episode, card `line_start`/`line_end`, text pair) and removals stay in `removals` (`card_scoped: true`); the `all_lines` flag is gone. Show-wide readers never see `card_rulings`: `unresolved.undecided` keeps folded `(orig, orig)` queue rows on twins and sibling episodes (N1), exports and reviewed manifests ignore card corrections (N6), and `lookup`/`for_orig`/`corrected_text`/`forced_text` remain show-wide. `ruling_for`/`ruling_for_card` resolve `card_rulings` for the exact episode and card timing first, so a later show-wide queue verdict or another episode's wide correction never overwrites the card decision (N5/N7).
- **Queue timing and removals track their own card.** Queue-row source timing scopes `remaining_starts` (except the legacy repeated-pair first-occurrence row), and explicit timing that matches no card locks no unrelated card in `queued_card_indices` (N4). A `card_scoped` removal matches the exact start+end window, while legacy queue removals keep their 0.25 s reflow window (N2).
- **Apply staleness after a revert.** `plan_lines()` checks the Apply record even when no saved changes remain, so reverting an applied card correction or restoring the only removal blocks declaration until another Apply (N3).
- **Tests and docs.** Failing-first tests in `tests/test_review_all_lines.py` cover N1–N7 plus one combined test that a card correction leaves the twin card, sibling episodes, the open review queue and export counts unchanged; `docs/review-api-v1.md` and `changelog.d/review-all-lines.md` describe the separate lists.

Decision-store readers and how card-scoped entries are treated:

- `decisions.lookup`, `decisions.lookup_scoped`, `decisions.for_orig` — read only `decisions`; `card_rulings` invisible (show-wide pair/eligibility).
- `decisions.corrected_text`, `decisions.forced_text` — through `for_orig`, show-wide only; never return a card-scoped correction.
- `decisions.ruling_for`, `decisions.ruling_for_card`, `decisions.lookup_card_ruling`, `decisions._card_ruling_hits` — card readers: exact episode + card timing in `card_rulings` first, above any show-wide entry; otherwise fall back to episode/queue rules on `decisions`.
- `decisions.removals_for`, `decisions.restores_for`, `decisions.match_removals_to_cards`, `decisions.removal_matches_card`, `decisions.removal_line_matches`, `decisions.restore_removal`, `decisions.consume_restores` — card-scoped removals/restores in their own lists; `card_scoped` removals exact start+end, legacy 0.25 s start tolerance.
- `unresolved.undecided` — builds `decided` from `decisions` only; card corrections never settle or hide queue entries.
- `unresolved._record_verdict` — writes show-wide `decisions` only.
- `review_server._open_queue`, `handle_index`, `handle_episode`, `_shared_rows_with_targets`, `handle_decide_batch` stale check — use `undecided`/`decisions` only; card corrections do not affect queue state.
- `review_server.remaining_starts` — reads card starts and `removals` only; card corrections are invisible to remaining-queue scope calculation.
- `review_server.handle_lines`, `handle_restore`, `handle_declare`, `handle_apply`, `_record_snapshot`, `_review_state` — writers/planners: card correction -> `card_rulings`, card removal -> `removals(card_scoped)`, declaration/Apply checks read `review_records`/`review_applies` and the exact-card plan; show-wide queue counts use `undecided`.
- `review_apply.plan_lines`, `review_apply.apply_episode` — per-card `ruling_for_card` sees the exact card ruling first; show-wide fallback `for_orig`/`corrected_text`/`forced_text` never sees `card_rulings`; Apply writes a card correction only to that card.
- `repair._card_ruling`, `repair.apply_human_text`, `repair._process_episode` — exact-card `ruling_for` sees card rulings first; fallback `corrected_text`/`forced_text`/`for_orig`/`lookup` show-wide only; process gate accepts a store with only `card_rulings`.
- `mux` re-delivery — `ruling_for` sees the exact card ruling first; fallback show-wide readers and removals never touch a twin/other episode.
- `tools/export_subtitles.episode_verdict_count` — `for_orig` + `removals_for`; card corrections not counted.
- `tools/export_reviewed.manifest_entry`, `qualifying_episodes` — `for_orig` + `undecided`; card corrections not counted in corrections or queue totals.
- `tools/verdict_bakeoff.targets_from_store` — iterates `decisions` only; card corrections skipped.
- `review_status._pending_count` — `undecided` only; card corrections do not change pending counts.

Evidence:

- `.venv/bin/pytest -q tests/test_review_all_lines.py tests/test_decisions.py tests/test_review_apply.py tests/test_review_remove_line.py tests/test_review_restore_line.py tests/test_review_workspace.py tests/test_export_subtitles.py tests/test_export_reviewed.py tests/test_repair.py` — passed (exit 0).
- `.venv/bin/pytest -q --disable-warnings` — full Python suite passed (exit 0, 100%).
- `procoder format` on changed Python, docs/changelog and this task file via a temp file; `PATH="$PWD/.venv/bin:$PATH" procoder check decisions.py repair.py review_apply.py review_server.py tests/test_review_all_lines.py docs/review-api-v1.md changelog.d/review-all-lines.md .procoder/todo/20261228-review-all-lines.md` — exit 0, gate: 8 clean, 0 unformatted, 0 unchecked, 0 out of scope, 0 blocking.

Fix round (9eabb18 critic findings C1-C6):

- **One card identity.** `decisions.card_identity(episode, text, start, end)` is now the single four-part identity (episode tail, `key(text)`, millisecond start and end; every part required, no optional end). Card-scoped rulings, removals, restores, queue timing, queued-card matching, `handle_lines` confirmation, removal dedupe/ids and mux delivery all call it; legacy rows without both ends keep their old tolerant matching so older stores still work.
- **C1 stale-apply deadlock.** `review_apply.apply_episode()` refreshes `review_applies` when Apply runs with `changed=0` over a stale record, so a pipeline card change with nothing left to apply no longer blocks declaring. New test walks remove -> apply -> restore -> apply -> declare -> card change -> apply -> declare.
- **C2 queue timing.** `handle_decide_batch.remaining_starts()` matches queue timing with the full identity and only lets an earliest-card match span all occurrences; an unmatched `source_start`/`source_end` (e.g. 6.0-99.0) no longer writes scoped decisions onto both 6.0 and 10.0 cards.
- **C3 restore scope.** `restore_removal()` copies `card_scoped: True` into the pending restore so a shifted twin is unmatched instead of restored.
- **C4 mux delivery.** `mux.py:1153` passes `line_end=end` to `decisions.ruling_for()`, and `_same_card_scope()` fails closed when the end is absent, so a card ruling stops applying after the card's end time changes.
- **C5 same-start removals.** `record_removal()` dedupe, `removal_id()` and card-scoped `removal_matches_card()` include the end time; two cards sharing start 6.0 with ends 8.0/9.0 keep two removals with distinct ids.
- **C6 accept vs show-wide correct.** `apply_episode()` treats this episode's `accept` ruling as authoritative and uses its verbatim text (with the same reading-speed flag as `plan_lines()`), agreeing with the plan instead of another episode's show-wide correction.

Escalation: `mux.py:1153` was edited outside the listed `Owns:` paths, as the sharpened brief required `ruling_for` (called from mux.py) to supply the card end; the lead should widen `Owns:` or note approval.

Evidence (fix round):

- `.venv/bin/pytest -q tests/test_review_all_lines.py` — passed (39 passed, including the new C1-C6, card-identity and walk tests).
- `.venv/bin/pytest -q tests/test_decisions.py tests/test_review_apply.py tests/test_review_remove_line.py tests/test_review_restore_line.py tests/test_review_restore_auth.py tests/test_review_server.py tests/test_deleted_sidecar.py tests/test_export_subtitles.py tests/test_export_reviewed.py tests/test_review_all_lines.py` — passed (exit 0).
- `.venv/bin/pytest -q --disable-warnings` — full Python suite passed (exit 0).
- `cd web && npm run format:check && npm run check && npm test` — Prettier clean, svelte-check 0 errors/0 warnings, 128 node tests passed.
- `procoder format` via temp files on the changed Python/test files and this task file; `PATH="$PWD/.venv/bin:$PATH" procoder check decisions.py mux.py review_apply.py review_server.py tests/test_review_all_lines.py tests/test_review_remove_line.py .procoder/todo/20261228-review-all-lines.md` — exit 0, gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 0 blocking.

## Review

c833ee4 reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-review-all-lines/reviewer-c833ee4.json
criteria 4/5 met; not met: 1 (All-lines listing, correct/remove/restore and API/web tests work in general, but a non-queued card whose text equals an open queued card is mislabelled queued and refused by handle_lines (F1).)

1. [F1] `review_server.py:807` — should-fix: Line 807 and handle_lines line 1359 treat any card whose normalised original text matches an open queued entry as queued. Reproduced with cards 'Yes.' at 6.0s (only card in the open repair queue) and a non-queued 'Yes.' at 10.0s: the 10.0s card is reported queued=True, the UI hides its all-lines actions, and POST /api/lines correct returns 'this line is in the review queue; decide it there'. Match queued state by queue entry/line timing or keep non-queued duplicate cards editable.
2. [F2] `card_fit.py:1` — info: Owns check: card_fit.py (new), repair.py:122 and Dockerfile.builder:81 are modified outside the task's Owns list without an updated Owns line (the extraction itself is justified: importing repair pulled model imports into the read-only review server and broke test_deleted_sidecar). Lead should widen Owns or note approval.

540489d critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-review-all-lines/critic-540489d.json
criteria 2/5 met; not met: 1 (Non-queued duplicate cards now stay editable (F1 fixed), but saving an all-lines correction hides open queue entries with the same folded (orig, orig) key across twin cards and sibling episodes (N1); removals also ignore line_end with 0.25s tolerance (N2) and stale queue timings fall back to matches[0] (N4).), 2 (Confirmation and normal blockers work, but N1 clears the open-queue blocker for folded (orig, orig) queue entries, and reverting an applied all-lines correction back to original text drops expectations to [] so can_declare becomes True while the stale correction is still in the .srt on disk (N3).), 5 (Targeted .venv/bin/pytest (277 tests across 7 files) and web format:check / svelte-check (0 errors/0 warnings) / node test (128 passed) passed. Full pytest -q was not re-run; procoder check exited 1 here due to missing eslint/semgrep/prettier and a python test-runner IndexError in this environment (unverified).)
prior findings: F1 fixed, F2 fixed

1. [N1] `unresolved.py:358` — blocker: unresolved.undecided() builds decided = {(d.get('orig'), d.get('proposed')) for d in store.get('decisions', [])} without excluding card-scoped all_lines entries. handle_lines stores all-lines corrections with proposed == key(orig) and all_lines=True. Reproduced live: correcting S01E01@6.0 ('Yes.' -> 'Yes, sir.') immediately dropped open queue entry 'yes.' -> 'Yes.' on both S01E01@10.0 (twin) and S01E02@6.0 (sibling episode) from 1 entry to 0, flipping S01E02 to can_declare=True with blocked_reason=None (and handle_decide_batch refuses it as stale). Skip decisions._is_card_scoped(d) in unresolved.undecided() and add tests for twin and sibling-episode folded (orig, orig) queue entries.
2. [N2] `decisions.py:163` — should-fix: handle_lines records all_lines=True and line_end on card-scoped removals (review_server.py:1416, decisions.py:238), but _removal_candidates() / match_removals_to_cards() ignores both line_end and all_lines and matches with a 0.25s REMOVAL_START_TOLERANCE (whereas _same_line uses 0.001s for corrections). Reproduced live: a removal saved for 6.0-8.0s 'Yes.' removed a shifted twin card at 6.20-8.20s ({0}, 0 unmatched) even though decisions.removal_matches_card() already checks line_end.
3. [N3] `review_apply.py:479` — should-fix: plan_lines() skips the Apply-record / .srt check whenever disk_expect is empty ('if check_disk and disk_expect:'). Reproduced live: after correcting S01E01@6.0 ('Yes.' -> 'Yes, sir.'), applying (.srt has 'Yes, sir.'), and declaring, reverting S01E01@6.0 back to 'Yes.' via handle_lines drops the declaration and stores verdict='reject', but expectations becomes [] so review_state reports can_declare=True and blocked_reason=None while the .srt on disk still contains 'Yes, sir.'. The same gap applies after restoring the only applied removal.
4. [N4] `review_apply.py:396` — should-fix: queued_card_indices() falls back to chosen = matches[0] even when a queue entry carries explicit source_start/source_end that match no current card (e.g., after a rebuild removed or shifted the queued card while a repeated twin remains). Reproduced live: with 'Yes.' at 6.0s and 10.0s and a queue entry at source_start=99.0/source_end=101.0, queued_card_indices() returned {0}, locking the unrelated 6.0s card.
5. [N5] `review_server.py:1230` — should-fix: When an episode mixes a card-scoped all_lines correction ('No.' at 6.0s -> 'Nope.') and a later show-wide queue correction on a repeated twin ('No.' -> 'No!' at 10.0s -> 'No way.'): (1) handle_decide_batch() calls remaining_starts(store, orig, prop) by text alone, ignoring source_start=10.0, so it writes a newer queue entry onto 6.0s too and overwrites 'Nope.' with 'No way.'; (2) decisions.ruling_for() (decisions.py:717) filters to all_lines-only when queue=[], so repair.apply_human_text() returns 'No way.' with unresolved.items(ep3) but 'Nope.' with queued=[], disagreeing with plan_lines/apply_episode ('No way.').
6. [N6] `tools/export_subtitles.py:724` — nit: tools/export_subtitles.py:724 and tools/export_reviewed.py:68 call decisions.for_orig(store, ...) with default include_card_scoped=True. Reproduced live: an all_lines correction on S01E01 makes untouched S01E02 report episode_verdict_count == 1 and manifest_entry corrections == 1.
7. [N7] `review_apply.py:604` — info: Pre-existing divergence (not introduced by all_lines): when S01E02 has a show-wide queue correct ('Yeah.') and S01E01@6.0 has a non-all_lines queue reject for the same original text, plan_lines shows 'Yes.' on S01E01@6.0 while apply_episode checks wide and writes 'Yeah.' because card_scoped is False.

9eabb18 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-review-all-lines/reviewer-9eabb18.json
criteria 5/5 met
prior findings: F1 fixed, F2 fixed, N1 fixed, N2 fixed, N3 fixed, N4 fixed, N5 fixed, N6 fixed, N7 fixed

9eabb18 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-review-all-lines/critic-9eabb18.json
criteria 2/5 met; not met: 1 (Core listing, card_rulings separation and prior fixes (F1, N1, N2 core, N4, N6) hold, but queue-row timing still spills onto a twin when source_start matches the earliest card with a mismatched source_end (C2), restore_removal drops card_scoped (C3), and mux re-delivery omits line_end while _same_card_scope fails open (C4).), 2 (Confirmation and reverting/restoring blockers work (N3 core fixed), but the new stale-apply check deadlocks when a pure UI workflow leaves a review_applies record with zero remaining rulings/removals/restores and a later pipeline rebuild changes any card: plan_lines blocks with stale_apply while handle_apply exits early with changed=0 and never refreshes review_applies (C1).), 5 (Targeted 9-file .venv/bin/pytest passed (exit 0) and web npm run format:check, svelte-check (0 errors/0 warnings) and npm test (128/128) passed. Full pytest -q was not re-run and procoder check did not finish in this environment (prettier missing on PATH for the 3 markdown files; canceled while still running the check leg; unverified here).)
prior findings: F1 fixed, F2 fixed, N1 fixed, N2 fixed, N3 fixed, N4 fixed, N5 fixed, N6 fixed, N7 fixed

1. [C1] `review_apply.py:672` — should-fix: Stale-apply deadlock after N3 fix. After a pure UI workflow that writes review_applies and leaves no active rulings/removals/restores (remove -> apply -> restore -> apply -> declare), a later pipeline change to any card invalidates cards_sha256. plan_lines() (review_apply.py:522-531) sets unapplied=[{'kind': 'stale_apply'}] and blocks declaration ('Saved corrections or removals are not in the last Apply yet'), but handle_apply -> apply_episode() exits early at line 672 ('if not changed or not apply: return res') with changed=0 and never refreshes review_applies. Reproduced live: handle_apply returned changed=0, error=None, and handle_declare remained blocked with the same message. Refresh review_applies when a stale record exists and no unmatched removals/restores block it, or drop the stale review_applies entry when disk_expect is empty and there is nothing left to apply.
2. [C2] `review_server.py:1148` — should-fix: In handle_decide_batch(), remaining_starts() sets spans_all = entry_start is not None and abs(entry_start - earliest) <= 0.001, ignoring both entry_end and matched. Reproduced live: with 'No.' at 6.0-8.0s and 10.0-12.0s and a queue entry carrying source_start=6.0, source_end=99.0 (queued_card_indices returns set(), matching no card), handle_decide_batch still saved decisions onto both line_start=6.0 and line_start=10.0. Require matched to be non-empty (and include the earliest card / honour entry_end) before letting source_start == earliest span all occurrences.
3. [C3] `decisions.py:318` — should-fix: restore_removal() omits card_scoped from the pending restore dict it appends to store['restores']. review_apply.apply_episode() (review_apply.py:585) matches pending restores through match_removals_to_cards(restores, rows), which only enforces exact start+end (0.001s) when card_scoped is True. Reproduced live: a card-scoped removal at 6.0-8.0s 'Yes.' restored against a shifted card at 6.20-8.20s 'Yes.' matched {0} with 0 unmatched instead of surfacing an unmatched restore. Copy 'card_scoped': True when entry.get('card_scoped') is True.
4. [C4] `decisions.py:444` — should-fix: mux.py:1148 (redeliver_deleted_sidecar) calls decisions.ruling_for() without line_end=end, unlike repair.py:1308 and review_apply.py:447,609. Because _same_card_scope() (decisions.py:444-447) skips the end-time check when line_end is None, mux re-delivery applies a card_rulings entry even after the card's end time changed. Reproduced live: with a card ruling on 6.0-8.0s 'Yes.' -> 'Yes, sir.' and a card at 6.0-9.0s 'Yes.', plan_lines returned 'Yes.' and repair._card_ruling returned None, while mux's ruling_for call returned 'Yes, sir.'. Either widen Owns to pass line_end=end at mux.py:1148 or fail closed in _same_card_scope() when stored_end is present and line_end is None.
5. [C5] `decisions.py:265` — nit: record_removal() deduplicates removals on (orig, proposed, episode, line_start) without checking line_end, and removal_id() omits line_end; handle_lines (review_server.py:1465-1474) also confirms removals with removal_line_matches(r, card['start']) alone. Reproduced live: removing two cards sharing start=6.0 with different ends (8.0 and 9.0) returned saved=2, errors=[] while store['removals'] kept only 1 entry (6.0-9.0) and left 6.0-8.0 visible.
6. [C6] `review_apply.py:619` — nit: Pre-existing divergence on non-card-scoped decisions: apply_episode() checks card_rule.get('verdict') in ('correct', 'force', 'reject'), omitting 'accept'. Reproduced live: when another episode holds a show-wide 'correct' ('Yeah.') and this episode holds a resolved 'accept' ('Yes?'), plan_lines shows 'Yes?' while apply_episode writes 'Yeah.'.
