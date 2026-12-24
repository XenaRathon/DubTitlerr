# fix(review): remove a subtitle line, and show why a save was refused

Status: closed 2026-12-24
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

User decision (2026-12-23, away: "keep going with the sprints"; earlier 11-20: extra review rounds are fine): fix rounds after rejections are pre-approved.
Lead: Owns also covers repair.py (and merge_pass.sh if needed) for the blocker in reviewer-73943ae.json.

## Acceptance criteria

- [x] A line marked Remove is absent from the rebuilt subtitles, every other card is unchanged, and undoing it restores the line.
- [x] Removal never affects the same text in another line or episode.
- [x] A refused save shows its reason at the Save button and leads to the blocking line, with staged choices kept, covered by a browser test.

## Evidence

<!-- close-gate:begin sha256=3d02026da8d0957a5c666f3409a53f6658e80c838b2c1dc32657fe3db4f164eb -->

Head: 66a523d04e0c6dc72b7ef3ff5c2506bc10cc5f4d
Criteria sha256: 9e9fecf37a3af8d89959531c280167e8a796ac7d924d896d09e1a6df570f3be8

- reviewer: code-reviewer; review_sha 2912d9166379711e49d1212c2a50b11c4204dd3d; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-remove-line/reviewer-2912d91.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha a9b1581817bc7408e21619c2b279a5f30b21f823; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-remove-line/critic-a9b1581.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597700507/job/159478440214 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597700507/job/159478440705 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597700507/job/159478440631 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159478636498                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478443032 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478443118 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478443039 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478442819 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478443159 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51597702833/job/159478443268 |

<!-- close-gate:end -->

## Review

73943ae reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-review-remove-line/reviewer-73943ae.json
criteria 1/3 met; not met: 1 (F1 (repair.py:1854, called by merge_pass.sh:245): review_apply.apply_episode() drops the removed card and the .done stamp, which re-opens the episode, and merge_pass.sh then runs repair.py against the full conf.json; repair.py's _render_srt() does not consult decisions.removals_for(), so every removed line is silently re-added before mux on the real pipeline. (In isolated review_apply tests, removal and undo do work.)), 2 (F2 (decisions.py:93): _same_episode() falls back to os.path.basename(), so Show/Season 1/Episode 01 and Show/Season 2/Episode 01 collide and a removal in Season 1 deletes the matching line in Season 2 (reproduced directly). F3 (decisions.py:173): _clear_removals() with an empty episode (e.g. a Shared lines verdict) deletes episode-specific removals for the same pair (reproduced directly).)

1. [F1] `repair.py:1854` — blocker: Removed lines are silently re-added before mux on the real pipeline. review_apply.apply_episode() writes the rebuilt SRT without the removed card and drops the .ass and .done stamp to re-open the episode. merge_pass.sh:239-245 then runs repair.py on the episode's conf.json, and repair.py:_render_srt() (repair.py:1854-1863) emits every row in conf without consulting decisions.removals_for(). Every Remove line verdict is undone on the next merge pass before mux. (Coder escalated this honestly because repair.py was outside Owns.) Fix: expand Owns to include repair.py, filter decisions.removals_for(store, stem) in repair.py (or a shared renderer used by both review_apply.py and repair.py), and add an integration test running apply_episode followed by repair confirming the removed card stays absent.
2. [F2] `decisions.py:93` — should-fix: _same_episode() falls back to os.path.basename(a) == os.path.basename(b), causing cross-season removal leakage when two seasons share episode filenames. Reproduced directly in Python probe: recording a removal on 'Show/Season 1/Episode 01' ('Sing', line_start=4.0) and calling review_apply.apply_episode('Show/Season 2/Episode 01', store, apply=True) returned changed=1, removed=1 and dropped the line from Season 2's SRT. Fix: match normalized show-relative episode path (e.g. season/basename or show/season/basename), not bare basename.
3. [F3] `decisions.py:173` — should-fix: _clear_removals() wipes episode-specific removals when called with an empty episode (such as a Shared lines verdict or legacy episode-less decisions.record() call). Reproduced directly in Python probe: recording a removal for ('Sing', 'Sing.') on s1 (line_start=4.0) and then calling decisions.record(store, 'Sing', 'Sing.', 'reject') left s1 removals empty ([]). This contradicts episode scoping (and violates the requirement that removal is never altered or undone show-wide). Fix: only clear a removal when an explicit matching episode (and matching line_start when specified) is supplied; leave store['removals'] untouched for episode-less verdicts.
4. [F4] `review_server.py:778` — nit: Minor validation/fallback issues in handle_decide_batch: (a) line 778 accepts arbitrary reason strings without checking decisions.REMOVE_REASONS ('' or one of lyrics, unintelligible, not_speech); (b) line 816 uses float(r.get('line_start', line_start)) - line_start, which defaults a missing stored line_start to the searched line_start and falsely matches a lineless removal entry; (c) lines 798-799 store line_start=None when omitted and card_starts is empty, which in review_apply.py:132 matches the first card with that text.
5. [F5] `review_apply.py:182` — nit: Removing every card in an episode writes a 0-byte empty SRT (reproduced directly: {'changed': 1, 'cards': 1, 'removed': 1, 'stamp_dropped': True}, srt content: ''). Confirm downstream dub_signs_merge.py and mux.py handle an empty .eng.dubtitles.srt cleanly (not verified here).
6. [F6] `` — info: Checks: git-ro HEAD equals 73943ae1333647d2cca032b76542d26e04034acb; criteria_sha256 matches 9e9fecf3...; git-ro status clean; diff origin/main...73943ae touches only the 12 Owns files; test-first commit 149037f verified test-only; review_server.py keeps Shared lines free of 'remove'; older stores without 'removals' keep working; pytest passed on targeted suite (61 passed in test_review_remove_line.py, test_review_apply.py, test_decisions.py) and web npm test exited 0 (PASS). All four screenshots (remove-line-1440.png, refused-save-1440.png, remove-line-390.png, refused-save-390.png) visually inspected and clear/readable at both widths (minor note: on refused-save-390.png scrolled content peeks through the semi-transparent sticky topbar as expected). Playwright (268 passed), svelte-check, format:check, npm run build, full Python suite, and procoder check (0 blocking) from Result were not re-run in this sandbox. Re-transcription shifting line_start by >1ms leaves the removal unmatched (safe against deleting the wrong line).

ddc5162 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-remove-line/reviewer-ddc5162.json
criteria 3/3 met

1. [F1] `repair.py:1461` — nit: repair.py builds removed_flags with any(removal_matches_card(...)) instead of consuming each removal once with a used_removals set like review_apply.py. This only differs if two distinct rows in conf.json share the exact same text and start/end within 1ms (unlikely in real ASR output).
2. [F2] `` — info: Checks: git-ro HEAD equals ddc51629d1bab8387ef354624272cf9f2997a41a; criteria_sha256 matches 9e9fecf3...; git-ro status clean; diff origin/main...HEAD stays inside expanded Owns (13 files, including repair.py); test-first commit c3d9a6f verified test-only (tests/test_review_remove_line.py, +222 lines). Round-1 F1 (blocker), F2, F3, F4 (reason validation, missing line_start refusal, removal_line_matches), and F5 (all-cards-removed refusal in both review_apply.py and repair.py) all verified fixed. Targeted suite passed (502 passed in 3.77s across test_review_remove_line.py, test_decisions.py, test_review_server.py, test_review_apply.py, test_review_apply_role.py, test_review_blank_correction.py, test_repair.py). merge_pass.sh:261 confirmed to pass the repaired .eng.dubtitles.srt to dub_signs_merge.py and stop on stage_failure repair. Full Python suite, web checks, Playwright, and procoder check from Result were not re-run in this sandbox.

### Result

Outcome: fixed all five review findings from `reviewer-73943ae.json`: removals now survive the real repair render before mux, episode identity is season-safe, episode-less/show-wide verdicts no longer delete an episode's removal, removal reasons and missing line times are validated, and an episode whose every card is removed is refused instead of written/merged as an empty subtitle.

### What changed in this fix round

- **F1 blocker — `repair.py` honours removals before mux.** `repair.process` loads `decisions.removals_for(store, stem)` and marks matching cards with `decisions.removal_matches_card` (original text + required stored start, and stored end when present). Removed cards are excluded from `targets` (never sent to the repair model), skipped by `_render_srt`, and `summary` reports `removed`. If every card in `conf` is removed, repair logs `REFUSED ...`, writes stage `repair/refused/all-cards-removed` and returns `refused` without touching the shipped SRT; `merge_pass.sh` stops on that failed stage (`skip mux: repair failed (refused)`). Any removal matching a card now also keeps the episode from returning early as `clean`.
- **F2 — `decisions.py` episode identity includes the season.** `_episode_tail` compares the last two path components (season + episode filename; single-component legacy stems compare as themselves), so `Show/Season 1/Episode 01` and `Show/Season 2/Episode 01` never share a removal. Used by `removals_for`, `record_removal` replacement, and `_clear_removals`.
- **F3 — episode-less verdicts cannot clear removals.** `_clear_removals` returns immediately unless it receives an explicit matching episode; with an episode it clears only that episode's removals for the pair, and when `line_start` is specified clears only the matching line occurrence. Shared-lines and legacy episode-less `decisions.record()` calls leave `store["removals"]` untouched.
- **F4 — reason and line-time validation.** `review_server.handle_decide_batch` rejects a removal reason outside `""`/`lyrics`/`unintelligible`/`not_speech` (`reason must be ...`) and rejects a removal with no resolvable `line_start` time (`a removal needs a line_start time ...`) before calling `decisions.record`, leaving the queue entry pending. After recording it verifies the stored entry with `decisions.removal_line_matches` (finite stored start required, ±0.001), so a lineless audit entry cannot report a timed removal as saved. `decisions.record_removal` also treats an invalid reason as a no-op rather than storing it. `review_apply.apply_episode` and `repair.py` both use `removal_matches_card`, requiring a stored line start so a removal recorded without a time never picks an arbitrary card.
- **F5 — no empty subtitle for an all-removed episode.** `review_apply.apply_episode` refuses (`res["error"]` set) when rows existed and every card was removed, before writing the SRT or dropping the `.done` stamp; `repair.py` refuses the same all-removed case. No changes were needed in `dub_signs_merge.py` or `mux.py` because the refusal happens before an empty `.eng.dubtitles.srt` can be produced.

### Test-first evidence

- RED commit `c3d9a6f` added 8 failing tests and ran before implementation: `tests/test_review_remove_line.py` → `8 failed, 8 passed in 0.41s`. Failures were the repair integration (`result == 'repaired'` instead of refusing / repair re-added the removed line), cross-season removal leakage (`changed == 1`, `removed == 1` in Season 2), episode-less verdict wiping the removal, unknown reason accepted, missing line time saved, lineless stored removal counted as saved, all-cards-removed writing an empty SRT instead of error, and repair rendering the removed card instead of refusing.
- After implementation: `tests/test_review_remove_line.py` → `16 passed in 0.34s`.
- Regression target set `tests/test_review_remove_line.py tests/test_decisions.py tests/test_review_server.py tests/test_review_apply.py tests/test_review_apply_role.py tests/test_review_blank_correction.py tests/test_repair.py` → `502 passed in 3.30s`.
- Full Python suite `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/remline2-full-suite.txt`).
- Web untouched, rechecked anyway: `cd web && npm run format:check` clean; `npm run check` `svelte-check found 0 errors and 0 warnings`; `npm test` `126 pass, 0 fail`; `npm run build` exit 0.
- `procoder format` clean on all changed files; `ruff check` on changed Python files → `All checks passed!`.
- Gate (after formatting): `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `12 clean, 0 unformatted, 0 unchecked, 1 out of scope, 48 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline2-gate3.txt`)

### Acceptance criteria

- [x] A line marked Remove is absent from the rebuilt subtitles, every other card is unchanged, and undoing it restores the line. New test `test_apply_then_repair_keeps_the_removed_line_out_of_the_rendered_srt` runs `review_apply.apply_episode` followed by `repair.process` against the full `conf.json` and asserts the repaired SRT keeps only the untouched cue and the removed card is never sent to the model.
- [x] Removal never affects the same text in another line or episode. New test `test_a_removal_in_one_season_does_not_apply_to_the_same_episode_name_in_another_season` asserts Season 2 keeps its stamp and text while Season 1 drops only its own line; new `test_an_episode_less_verdict_does_not_wipe_an_episodes_removal` asserts `reject` and `correct` without an episode leave the removal intact.
- [x] A refused save shows its reason at the Save button and leads to the blocking line, with staged choices kept, covered by a browser test. Previous round's `web/tests/browser/review-remove-line.spec.ts` (4 passed desktop+mobile) remains green; web unit suite `126 pass, 0 fail`.

### Escalations / notes

- None outside `Owns:` after the lead expanded `Owns` to `repair.py` (and `merge_pass.sh` if needed; no change was required in `merge_pass.sh`).
- `reason` is validated at the review API and in `record_removal`; a direct caller passing a bogus reason gets a no-op rather than a stored removal. A stale/lineless removal entry already in an older store stays in the audit list but is never applied or counted as a saved timed removal.
- All-removed episodes are now refused before any SRT is written; `dub_signs_merge.py` and `mux.py` did not need edits because no empty sidecar reaches them from the review/repair paths.

862869c reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-review-remove-line/reviewer-862869c.json
criteria 1/3 met; not met: 1 (F1 (review_server.py:878, decisions.py:217): removing occurrence 0.0 keeps twin 5.0 open in the inbox, but then submitting accept/reject/correct on 5.0 calls decisions.record() without line_start, so _clear_removals() wipes 0.0's removal and silently restores the deleted line (verified directly: STEP2_STARTS=[5.0], reject 5.0 -> removals=[], apply removed=0).), 2 (R2 mutation check holds (dropping the time check fails all 4 same-line tests) and R1 keeps the queue open for the remaining twin. However, F2 (decisions.py:191, REMOVAL_TIME_SHIFT=2.0): tolerant matching deletes the WRONG repeated short line within 2.0s when the removed occurrence is dropped or edited (verified directly in ATTACK_1A and ATTACK_1B), and hides unreviewed twins in handle_episode (ATTACK_3).)

1. [F1] `review_server.py:878` — should-fix: Removing one occurrence of a repeated line and then saving accept/reject/correct on its remaining twin wipes the first removal and restores the deleted line. Reproduced directly via handle_decide_batch: episode has 'garbled line here' at 0.0 and 5.0; remove 0.0 succeeds (queue stays open with STEP2_STARTS=[5.0]); reject 5.0 (even passing line_start=5.0) succeeds (queue_cleared=True), leaving removals_for(store, ep) == [] and review_apply returning removed=0, changed=2. Root cause: review_server.py:878 calls decisions.record(store, orig, prop, verdict, text=text, note=note, episode=ep) without line_start, so decisions._clear_removals() (decisions.py:217) deletes every removal for that pair in the episode. Fix: forward line_start on non-remove verdicts when the client supplies it (and never clear an unrelated occurrence's removal when another occurrence was targeted; if no line_start is sent for an entry that has active removals, leave those removals intact unless explicitly undoing them).
2. [F2] `decisions.py:191` — should-fix: REMOVAL_TIME_SHIFT = 2.0 is wide enough to delete the wrong repeated short line (e.g. 'Yeah!', 'Stop.', 'No!') when the removed occurrence is dropped or edited during re-transcribe/reflow. Reproduced directly in Python probes: (a) ATTACK_1A: 'Yeah!' at 0.0 removed, then dropped leaving kept 'Yeah!' at 1.2 -> match_removals_to_cards returned removed={0}, unmatched=0 (deletes the kept 1.2 line); (b) ATTACK_1B: 'Yeah!' at 1.2 removed while 'Yeah!' at 0.0 kept, then 1.2 edited to 'Yes!' -> removed={0}, unmatched=0 (deletes the kept 0.0 line); (c) BOUNDARY_2.0S: 'Stop.' at 10.0 matches 'Stop.' at 12.0; (d) ATTACK_3: handle_episode with 'yeah' at 1.2 and 10.0 (and a removal recorded at 0.0) returned starts=[10.0], hiding the unreviewed 1.2 line from the reviewer. Fix: tighten the automatic shift tolerance substantially (and/or only allow a shifted match when the time shift is small relative to line duration and no other occurrence could be confused), preferring to surface an ambiguous or shifted removal as unmatched rather than deleting a different line.
3. [F3] `review_server.py:606` — nit: handle_episode() uses the same tolerant match_removals_to_cards() (with REMOVAL_TIME_SHIFT=2.0) to hide removed starts from the inbox, which amplifies F2 into hiding an unreviewed twin (ATTACK_3). Tightening F2 fixes both.
4. [F4] `.procoder/todo/20261223-review-remove-line.md:126` — info: close-gate --criteria-hash exited 2 ('task file has more than one Result heading'), so criteria_sha256 was copied from critic-d8e5442.json (9e9fecf3...); the criteria section itself is unchanged in git diff d8e5442..HEAD. Collapse the duplicate Result heading before closing. Note also review_status.py and Dashboard.svelte were changed for R4 unmatched-removal surfacing. Checks: git-ro HEAD equals 862869c36869818cf876aac2d7fd48dd42289eca; git-ro status clean; test-first commit 5b77e96 verified test-only (tests/test_review_remove_line.py, web/tests/browser/review-remove-line.spec.ts); targeted Python suite passed (523 passed in 3.68s); R2 mutation check confirmed all 4 same-line tests fail when the time guard is dropped. Full Python suite, web checks, Playwright (270 passed), and procoder check from Result were not re-run in this sandbox.

48dc212 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-remove-line/reviewer-48dc212.json
criteria 3/3 met

1. [F1] `decisions.py:185` — nit: If a reviewer intentionally removes both of two identical lines sitting inside the same 0.25s window (e.g. 10.0 and 10.1), len(candidates) == 2 leaves both removals unmatched rather than removing both (safe and conservative; surfaces as needing a decision again).
2. [F2] `` — info: Checks: git-ro HEAD equals 48dc2125e46db640508d128eaf266dd45f231a7c; criteria_sha256 matches 9e9fecf3... (duplicate Result heading resolved, close-gate --criteria-hash exits 0); git-ro status clean; test-first commit a611cab verified test-only (tests/test_review_remove_line.py, +126/-5); targeted Python suite passed (534 passed in 3.72s across 8 modules); all 7 attack probes verified clean. Full Python suite, web checks, Playwright, and procoder check from Result were not re-run in this sandbox.

c9bd090 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-review-remove-line/reviewer-c9bd090.json
criteria 1/3 met; not met: 1 (F1 (repair.py:1435): when a removal becomes unmatched after a rebuild, _reopen_unmatched_removals() checks only queued[i]['resolved'] and ignores both decisions.lookup(store, orig, proposed) and queued[index]['accepted']. Reproduced directly: removing 0.0 then accepting twin 5.0 creates a durable accept verdict; shifting 0.0 to 0.4 triggers reopen(), stripping accepted=True and leaving a zombie queue entry (PENDING_COUNT: 1, INBOX_COUNT: 0) because unresolved.undecided() hides entries that have a durable decision.), 2 (Nothing is deleted on a guess and unrelated (different orig/proposed) entries are not matched, but F1 reopens an entry already settled by a durable accept/reject/correct verdict on its twin (same orig/proposed pair), erasing its accepted/note metadata and creating a hidden pending hold.)

1. [F1] `repair.py:1435` — should-fix: _reopen_unmatched_removals() reopens queue entries already settled by a durable human decision (accept/reject/correct) or superseded, because it checks only `queued[i].get('resolved')` without consulting `store` (decisions.lookup(store, orig, proposed)) or checking `accepted` / `superseded`. Reproduced directly: episode has 'garbled line here' at 0.0 and 5.0; remove 0.0, then accept 5.0 (BEFORE_REPAIR resolved=True, accepted=True, decisions.lookup returns verdict='accept'); rebuild shifts 0.0 to 0.4 -> repair logs 'REOPENED 1 queue entry(ies)', unresolved.reopen() drops accepted=True and note, leaving AFTER_REPAIR resolved=False, reopened=1, accepted=None, PENDING_COUNT=1, INBOX_COUNT=0 (unresolved.undecided() hides it from the review page because decisions.lookup still has the durable verdict — a permanent zombie pending hold). Fix: pass `store` into _reopen_unmatched_removals() and skip any pair where decisions.lookup(store, orig, proposed) is not None, where queued[index].get('accepted') is True, or where the entry was superseded (and add a regression test for remove-0.0 -> accept-5.0 -> shift-0.0).
2. [F2] `` — info: Checks: git-ro HEAD equals c9bd090e06fb5b0d3f912bed9f56dc7f2bec0e14; criteria_sha256 matches 9e9fecf3...; git-ro status clean; commit 3e19e2d verified test-only (tests/test_review_remove_line.py, +60 lines); af988bd changes only repair.py and changelog.d/review-remove-line.md; targeted Python suite passed (536 passed in 3.69s across 8 modules). Apostrophe test (N1: don't -> dont) passes. Full suite, web checks, Playwright, and procoder check were not re-run in this sandbox.

05962a9 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-remove-line/reviewer-05962a9.json
criteria 3/3 met

1. [F1] `` — info: Checks: git-ro HEAD equals 05962a96374124d02e42946bb621f8d341d686d8; criteria_sha256 matches 9e9fecf3...; git-ro status clean; commit 51e4392 verified test-only (tests/test_review_remove_line.py, +78 lines); f928b73 edits only repair.py (+19/-4); targeted Python suite passed (541 passed in 3.79s across 8 modules). Guard probes confirmed: dropping decisions.lookup fails the reject test (AssertionError), and direct superseded probe returns reopened_with_guard=0 vs reopened_without_guard=1. Full suite, web checks, Playwright, and procoder check were not re-run in this sandbox.

2912d91 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-remove-line/reviewer-2912d91.json
criteria 3/3 met

1. [F1] `` — info: Checks: git-ro HEAD equals 2912d9166379711e49d1212c2a50b11c4204dd3d; criteria_sha256 matches 9e9fecf3...; git-ro status clean; commit 0b8df10 verified test-only (tests/test_review_remove_line.py, +83 lines); both POST /api/decide shapes verified in review_server.py:1221-1235 to route through handle_decide_batch() with line_start forwarded and validated (True, '5.0', [5.0], nan, inf refused); targeted Python suite passed (580 passed in 3.90s across 9 modules including test_unresolved.py). Full suite, Playwright, and procoder check were not re-run in this sandbox.

## Result

Outcome: fixed the four should-fix findings from critic review `d8e5442` (`critic-d8e5442.json`). Removing one occurrence of a repeated line no longer settles the other occurrences; a removal stays on its own line through apply and repair; a server refusal is explained at the Save button and brings the blocked line into view; and a removal follows a small reflow/retranscribe time shift or punctuation change, or is surfaced as unmatched instead of silently disappearing.

### What changed

- **R1 — one occurrence removed, the others stay open.** `decisions.match_removals_to_cards` matches each removal once (cardinality 1:1, nearest exact match first); `review_apply.py` and `repair.py` use it so removing one line leaves identical lines elsewhere. `review_server.handle_decide_batch` now resolves a queue entry only when no unreviewed occurrence start of that same `(orig, proposed)` pair remains in the episode (`handle_episode` also strips already-removed starts and their `context` entries), reports the count actually stored as `saved`, and only clears the queue when entries were resolved. Removing one of two identical lines therefore leaves the single remaining occurrence as a pending review entry; removing the last one clears it.
- **R2 — removal stays on its own line through apply and repair.** `match_removals_to_cards` requires the removal's recorded `line_start` and matches one-to-one, so a removal recorded for `sing along` at 5s cannot take the identical `sing along` at 0s in `review_apply.apply_episode` or in `repair.process`; tests run both stages over the same fixtures and assert only the removed occurrence disappears from the rendered SRT.
- **R3 — server refusal shown at the Save button and blocking line revealed.** In `web/src/App.svelte`, `save()` maps each `result.errors` entry back to its row by `id` or `index`, sets `saveError` (rendered in the sticky `.save-bar` as `role="alert"`), clears the general `error` banner, keeps every staged choice, clears any filter hiding the row, selects it, scrolls/focuses its input (textarea or `#remove-reason` for a rejected removal), and only falls back to the general banner when no row can be identified. The client-side refused-save path keeps its existing deterministic blocking behaviour.
- **R4 — tolerant matching and visible unmatched removals.** `decisions._tolerant_removal_text` ignores punctuation/case/apostrophe differences without dropping letters or digits; `match_removals_to_cards` accepts a shifted time up to `decisions.REMOVAL_TIME_SHIFT` (2.0s), prefers exact time/exact text/nearest, and never matches a different line or a distant same-text occurrence. Removals with no match are returned in `unmatched` and never applied. `review_apply.apply_episode` returns `removals_unmatched` plus a `warning` (which the Apply message now shows); `repair.py` logs a WARNING for each unmatched removal and a summary count, and writes `removals_unmatched` / `removals_unmatched_lines` to `repair-summary.json`; `review_status.py` reads that count, adds it to `pending_review_count`, emits `removals_unmatched` on the episode payload and fallback, and the Dashboard shows a red `N unmatched removal(s)` note in the pending cell.

### Test-first evidence

- **Failing tests were committed alone first:** `5b77e96` `20261223-review-remove-line: failing tests for removal critic findings` touched `tests/test_review_remove_line.py` and `web/tests/browser/review-remove-line.spec.ts` only. RED run: Python `5 failed, 17 passed` (new tests for R1 queue keeping, R2 apply+repair isolation, R4 time shift, punctuation, unmatched surfacing, status surfacing); browser spec failed because `.save-bar [role="alert"]` was not found.
- **Implementation commit:** `12619c3` `20261223-review-remove-line: fix removal critic findings` (10 files changed). No push.
- **Targeted Python suite after implementation:** `tests/test_review_remove_line.py tests/test_decisions.py tests/test_review_server.py tests/test_review_apply.py tests/test_review_apply_role.py tests/test_review_blank_correction.py tests/test_review_status.py tests/test_repair.py` → `523 passed in 3.33s` (exit 0).
- **Full Python suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (no failures; `/tmp/remline3-full-suite.txt`).
- **Web checks:** `cd web && npm run format:check` → all matched files formatted; `npm run check` → `svelte-check found 0 errors and 0 warnings`; `npm test` → `126 pass, 0 fail`; `npm run build` → built; full Playwright suite `npx playwright test --reporter=line` → `270 passed (2.6m)` (exit 0; new R3 test passes on desktop and mobile).
- **Lint/format:** `ruff check` on all changed Python files → `All checks passed!`; `procoder format` clean on changed Python files; Prettier check clean on web files.
- **Gate:** scoped `git diff --name-only origin/main | procoder check --paths-from -` (temporary root `node_modules -> web/node_modules` symlink removed afterwards) → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 50 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline3-gate2.txt`). The 2 out-of-scope files are pre-existing branch files outside this round's `Owns:`; hygiene findings are info-only (existing C901/docstring notes plus the single `match_removals_to_cards` C901 note above).

### Escalations / notes

- Tolerant time matching is deliberately bounded at 2.0 seconds; a larger reflow shift is surfaced as unmatched (warning + repair summary + pending-review status) rather than risking deletion of a different same-text line, matching the critic's "match tolerantly ... or surface it as needing a decision again" requirement.
- `match_removals_to_cards` adds one maintain-level C901 info finding (complexity 12 > 10); non-blocking.
- No new out-of-scope source changes; existing unverified note remains that no real media/mux end-to-end run was possible here.

### Result (exact-line removal design)

Outcome: replaced the 2 s tolerant removal matching with the exact-line design from the lead: a removal applies only to the card matching its normalised text with a start within 0.25 s and only when that picks exactly one candidate; no unique match deletes nothing and surfaces the removal as needing a decision again. A verdict on a repeated line's twin no longer clears the other occurrence's removal.

#### What changed

- `decisions.py`: replaced `REMOVAL_TIME_SHIFT = 2.0` with `REMOVAL_START_TOLERANCE = 0.25`; added `_removal_candidates` and rewrote `match_removals_to_cards` so candidate = normalised (punctuation-insensitive) text equal + start within 0.25 s, requires exactly one unclaimed candidate, and returns every zero/ambiguous/out-of-window removal in `unmatched` with no card removed. All callers (`review_apply.py`, `repair.py`, `review_server.handle_episode`, `review_server.handle_decide_batch`) use this matcher, so the old tolerance is gone everywhere including `handle_episode`.
- `review_server.py`: validates and forwards `line_start` on every verdict, not only removals; a non-remove verdict with no `line_start` leaves active removals for that pair untouched, and one with an explicit `line_start` clears only a removal on that same line via `decisions.record`. `handle_decide` accepts an optional `line_start` and forwards it. Unmatched/ambiguous removals remain surfaced through the existing `review_apply` warning, `repair.py` warning/repair-summary `removals_unmatched`, and `review_status` pending-review count/Dashboard note.
- `review_apply.py`: updated the removal comment to the exact-line 0.25 s/two-or-more-candidates rule.
- `changelog.d/review-remove-line.md`: documents exact-line matching, ambiguous removal surfacing, and twin verdicts not clearing another occurrence's removal.
- `tests/test_review_remove_line.py`: made the reviewer's ATTACK probes tests: F1 twin verdicts (`reject`/`accept`/`correct`, with and without `line_start=5.0`), ATTACK_1A (dropped removed line at 0.0 vs kept twin at 1.2), ATTACK_1B (edited removed line at 1.2 vs kept twin at 0.0), BOUNDARY_2.0S (0.25 s matches, 0.26 s and 2.0 s do not), ambiguous two-candidate removal deletes nothing and warns "needs a decision again", and ATTACK_3 (`handle_episode` keeps both twins visible). Updated the existing reflow-shift test from 0.35 s to 0.2 s to fit the 0.25 s window.

#### Test-first and verification evidence

- Failing tests committed alone first: `a611cab` (`20261223-review-remove-line: failing tests for exact-line removal design`) touched only `tests/test_review_remove_line.py`; RED run: `11 failed, 22 passed in 0.47s` (`/tmp/remline4-red2.txt`). After implementation: `tests/test_review_remove_line.py` → `33 passed in 0.14s`.
- Implementation commit: `60cfb87` (`20261223-review-remove-line: exact-line removal matching and twin-safe verdicts`); no push.
- Targeted Python suite (`test_review_remove_line`, `test_decisions`, `test_review_server`, `test_review_apply`, `test_review_apply_role`, `test_review_blank_correction`, `test_review_status`, `test_repair`) → `534 passed in 3.35s` (exit 0).
- Full Python suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/remline4-full-suite.txt`, no failures).
- `ruff check` on changed Python files → `All checks passed!`; `procoder format` clean on changed files.
- Gate (after formatting this Result): `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` with temporary root `node_modules -> web/node_modules` symlink (removed afterwards) → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 51 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline4-gate2.txt`).

#### Escalations / notes

- No new out-of-scope changes; web files were not changed this round.
- Matching uses normalised text (punctuation-insensitive via `_tolerant_removal_text`), but only within 0.25 s and only for a unique candidate; larger shifts or ambiguity surface the removal rather than guessing.

### Critic fix (round 5)

Outcome: fixed critic REJECT `fd1c10a` (`critic-fd1c10a.json`). A `Remove line` verdict that no longer matches after a rebuild now reopens its resolved review queue entry, so the line is held for review and shown as a decision again; removal matching also ignores apostrophe differences.

- **S1 — unmatched removal reopens its queue entry.** `repair.py` adds `_reopen_unmatched_removals(stem, unmatched_removals)`, called from `_process_episode` before the unmatched-removal warnings. For each unmatched removal it finds the queue entry with the same `(decisions.key(original_text), decisions.key(proposed_text))` pair that is already resolved, reopens it through `unresolved.reopen()` (clearing `accepted`/`note` and incrementing `reopened`), and logs the reopened count. `queue_proposal()` then sees the pair as open rather than settled, and `review_server.handle_episode` returns the reopened entry (with its current card starts), so the review page presents the decision again and `mux.held_for_review` holds the episode.
- **N1 — apostrophe-insensitive matching.** Added `test_a_removal_tolerant_match_ignores_an_apostrophe_change` confirming `don't go` matches `dont go` for removal matching.
- `changelog.d/review-remove-line.md` now states the unmatched removal reopens its queue entry so the line is held and shown in the inbox.
- **Test-first:** failing tests committed alone in `3e19e2d`; RED run on `tests/test_review_remove_line.py` was `1 failed, 34 passed` (`assert 0 == 1` on `unresolved.pending(stem)` after `repair.process`, while the N1 regression guard passed). Implementation committed in `af988bd` (2 files: `repair.py`, `changelog.d/review-remove-line.md`). No push.
- **Targeted tests after fix:** `tests/test_review_remove_line.py tests/test_repair.py tests/test_review_apply.py tests/test_review_server.py tests/test_decisions.py` → `504 passed in 3.56s`.
- **Full Python suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (1 skipped).
- **Gate:** `git diff --name-only $(git merge-base HEAD origin/main)..HEAD | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` with temporary root `node_modules -> web/node_modules` symlink (removed afterwards) → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 51 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline5-gate-own.txt`). The 2 out-of-scope files are pre-existing branch files outside this round's `Owns:`; `origin/main` advanced past this branch so the gate is scoped to the branch's merge-base.

### Result (reviewer c9bd090 fix round)

Outcome: fixed F1 from reviewer `c9bd090`. An unmatched removal no longer reopens a review-queue entry already settled by a human decision (accept, reject, correct, force) or retired as superseded; only an entry left resolved by the removal itself is reopened and held for review.

### What changed

- `repair.py::_reopen_unmatched_removals(stem, unmatched_removals, store)` now receives the decision store and skips any `(orig, proposed)` pair where `decisions.lookup(store, orig, proposed)` is not `None`; it also skips entries with `accepted is True` and entries whose note starts with `SUPERSEDED_NOTE`, filtering to reopenable matches before choosing the last one. `_process_episode` passes the already-loaded `store`. The docstring states why the queue's `resolved` flag alone is insufficient: a removal resolves the entry, but so do human verdicts and superseding.
- `changelog.d/review-remove-line.md` documents that an unmatched removal surfaces the line again only unless a human decision (accept, reject, correct, force) or a superseded note already settles that pair.
- Tests in `tests/test_review_remove_line.py`: new parameterized `test_an_unmatched_removal_never_reopens_an_entry_settled_by_a_decision` covers accept, reject, correct and force (each with the removal kept at its own line while the durable verdict exists on the pair), plus `test_an_unmatched_removal_never_reopens_a_superseded_entry`; both assert the entry stays resolved with its metadata intact, no pending zombie entry remains, `handle_episode` returns no inbox entry, and the summary still reports `removals_unmatched == 1`. The existing remove-only reopen test still passes.

### Evidence per criterion

- **Never reopen a human-settled entry / consult the decision store:** tests first commit `51e4392` (test-only, `tests/test_review_remove_line.py` +78) failed RED `5 failed, 35 passed in 0.23s` (`/tmp/remline5-red2.txt`) before the fix; implementation commit `f928b73` makes them pass (`40 passed in 0.13s`, `/tmp/remline5-green2.txt`). The prior round's `af988bd` failure was `REOPENED 1 ... resolved=False reopened=1`; now no `REOPENED` log appears for settled entries.
- **Every verdict kind covered:** `accept`, `reject`, `correct`, `force` parameterized plus `superseded` note; the `remove` verdict is still reopened by `test_an_unmatched_removal_reopens_its_queue_entry_for_the_review_page` (`40 passed`).
- **Targeted regression suite:** `pytest tests/test_review_remove_line.py tests/test_review_apply.py tests/test_review_server.py tests/test_review_status.py tests/test_decisions.py tests/test_unresolved.py tests/test_repair.py` → `556 passed in 3.38s` (`/tmp/remline5-targeted.txt`), exit 0.
- **Full Python suite:** `python -m pytest -q` → `6532 passed, 1 skipped in 343.05s` (`/tmp/remline5-full-suite.txt`), exit 0.
- **Lint/format:** `ruff check repair.py tests/test_review_remove_line.py` → `All checks passed!`; `procoder format` clean on changed files.
- **Commit hygiene:** tests-only commit `51e4392`; implementation commit `f928b73` (`repair.py`, `changelog.d/review-remove-line.md`); task file Result only; not pushed.
- **Gate:** `git diff --name-only $(git merge-base HEAD origin/main) | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 53 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline5-gate3.txt`).

### Escalations / notes

- None outside `Owns:`; no new escalation. `origin/main` has advanced with other merged story branches, so the gate is scoped to this branch's changed paths against its merge base (`git diff --name-only $(git merge-base HEAD origin/main)`) to avoid checking files from other worktrees merged into main.

### Merge origin/main

Outcome: merged `origin/main` (`37fa745`, including the split visible-save-error work from PR #243) into `fix/review-remove-line` in merge commit `a4f0508`. Main's save-error behaviour is kept once (no duplicate state, handlers, CSS, or helper) and Remove line still works. Not pushed.

- **Conflict resolution:** `web/src/App.svelte` kept the Remove line draft fields/reason handler and the `remove-reason` focus branch alongside main's single save-error implementation (`saveError`, `evidenceEl`, `revealBlockingLine`, `blockingCorrection`, server-error mapping). `web/tests/review.test.mjs` kept main's `blockingCorrection` test and the branch's Remove line label/reason test. `web/src/app.css` and `web/src/review.ts` auto-merged without duplicates: one sticky save bar/`save-actions`/`save-error` implementation plus `#remove-reason`, and one `blockingCorrection` helper plus Remove line labels/reasons. Main's `web/tests/browser/review-save-error.spec.ts` is present alongside the branch's `review-remove-line.spec.ts`.
- **Web checks:** `npm run format:check` clean; `npm run check` → `svelte-check found 0 errors and 0 warnings`; `npm test` → `126 pass, 0 fail`; `npm run build` built.
- **Full browser suite:** `npx playwright test --reporter=line` → `274 passed (2.4m)`, exit 0 (`/tmp/remline6-playwright.log`), including both `review-remove-line` tests and both `review-save-error` tests on desktop and mobile.
- **Python review tests:** `pytest -q tests/test_review*.py tests/test_decisions.py tests/test_repair.py` → `1314 passed, 1 failed in 43.36s`; the single failure is the pre-existing order-dependent `tests/test_review_server.py::test_an_unset_token_is_generated_persisted_0600_and_required`, which passes when run alone (`1 passed in 0.35s`). No merge-related Python failure.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` with temporary root `node_modules -> web/node_modules` symlink (removed afterwards) → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 53 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline6-gate.txt`).

### Result (critic 2282789 fix round)

Outcome: fixed critic F1 and F2 from `critic-2282789.json`. The single-verdict `POST /api/decide` route forwards `line_start` and rejects non-numeric values instead of dropping them, and an omitted `line_start` skips occurrences already removed so repeated lines can be removed one at a time through the default path.

### What changed

- `review_server.py`: single-verdict `/api/decide` now passes `line_start=body.get("line_start")` to `handle_decide`; `handle_decide` forwards it to `handle_decide_batch`, whose existing validation refuses bool/non-number/non-finite values with `line_start must be a number; the entry stays pending`. Added a `remaining_starts(store_now, orig_text, prop_text)` helper inside `handle_decide_batch` that matches active removals for the pair against the episode's cards; an omitted `line_start` now picks the first start not already removed, and the post-record remaining check uses the same helper.
- `tests/test_review_remove_line.py`: added `test_the_single_verdict_route_forwards_line_start_to_the_removal` (route remove at 5.0 stores 5.0 and apply removes the 5.0 card), parameterized `test_the_single_verdict_route_rejects_a_non_numeric_line_start` (`True`, `"5.0"`, `[5.0]`, `nan`, `inf` are refused and nothing is stored), and `test_omitting_line_start_removes_each_occurrence_once_then_clears_the_queue` (default remove records 0.0 then 5.0 and clears the queue). Added `_route_token` helper and isolated `review_server._GENERATED` so the token test is unaffected.
- `changelog.d/review-remove-line.md`: documents the single-verdict `line_start` forwarding/validation and omitted-`line_start` occurrence skipping.

### Evidence per criterion

- **Single-verdict route forwards line_start and rejects malformed values:** tests-first commit `0b8df10` (test-only `tests/test_review_remove_line.py` +83) RED `7 failed, 40 deselected in 0.50s` (`/tmp/remline7-red.txt`) — valid 5.0 saved removal at 0.0; invalid values returned `saved: True`. Implementation commit `1c81aa9` made `tests/test_review_remove_line.py` green `47 passed in 0.39s` (`/tmp/remline7-green.txt`).
- **Omitted line_start skips already removed occurrences:** the F2 test failed RED with `[0.0] == [0.0, 5.0]` before the helper fix and passes GREEN: first remove defaults to 0.0, second defaults to 5.0, removals are `[0.0, 5.0]`, queue resolves and inbox is empty.
- **Token isolation and focused test run:** the new route test initially left `review_server._GENERATED` set; the first combined run failed `tests/test_review_server.py::test_an_unset_token_is_generated_persisted_0600_and_required` (full rerun would fail the same). Fixed in `1badc35` by monkeypatching `_GENERATED` to `None` in `_route_token`; `pytest tests/test_review_remove_line.py tests/test_review_server.py` → `169 passed in 0.30s` (`/tmp/remline7-targeted2.txt`).
- **Full Python suite:** `python -m pytest -q` → `6625 passed, 1 skipped, 2 warnings in 325.54s` (`/tmp/remline7-full-suite2.txt`), exit 0. The 2 warnings are the pre-existing background-thread `IndexError` in `tests/test_repair_transport_retry.py:267`, unrelated to this change.
- **Lint/format:** `ruff check review_server.py tests/test_review_remove_line.py` → `All checks passed!`; `procoder format` clean on changed files.
- **Commits:** `0b8df10` tests-only failing tests; `1c81aa9` implementation (`review_server.py`, `changelog.d/review-remove-line.md`); `1badc35` route test token isolation; task Result committed separately. Not pushed.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` (with temporary root `node_modules -> web/node_modules` symlink, removed afterwards) → `13 clean, 0 unformatted, 0 unchecked, 2 out of scope, 55 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/remline7-gate.txt`).

### Escalations / notes

- None outside `Owns:`. The default-omitted `line_start` remains lenient (first unremoved occurrence) rather than requiring `line_start` when a line repeats, matching the critic's alternative.

### Evidence notes

### Result (before review 73943ae)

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
