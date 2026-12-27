# feat: on/off switches for the verify and repair stages (#44)

Status: closed 2026-12-27
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder4 (code-coder4), reviewer: (code-critic), critic: (code-critic2)
Reason: user approved the 0.5.x backlog batch (2026-12-27).
Owns: settings_registry.py, gen_loop.sh, merge_pass.sh, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-switches (worktree, branch `feat/stage-switches`)

## Description

Read the repo AGENTS.md first. First check whether current main already does any of this; if a part is done, change nothing for it and show the evidence. The user's design from 2026-11-05 is in the issue. The task was once dropped only to keep it out of 0.4.0 (branch jules/stage-kill-switches holds no code). Both switches default on, so an upgrade changes nothing.

### Issue #44: feat(settings): runtime switches for the whole verify stage and the whole repair stage

The epic wants admin-only runtime on/off switches for the whole verify stage and the whole repair stage, using the same mechanism as `ACQUIRE_APPLY`. The user decided the design on 2026-11-05:

- **`VERIFY`**: bool, default on, category `glossary`, scope `gen`, applies `next_show`. Off skips the per-show `glossary_verify.py` step in `prep_show` (`gen_loop.sh:150-176`) and logs `gen_loop: VERIFY off, skipping verify on <show>`. Arc tags (`GLOSSARY_ARC_TAGS`, `gen_loop.sh:140-148`) keep their own switch and are not affected. Safe mid-sweep: settings are re-read per show (`apply_runtime_env`, `gen_loop.sh:35-48`), verify is incremental and already allowed to fail, and skipped terms stay pending for the next run.
- **`REPAIR`**: bool, default on, category `repair`, scope `merge`, applies `next_merge_pass`. **Off holds, it does not bypass.** Today an episode muxed without repair gets a done stamp that never goes stale (`common.py:386`, `stamp_valid` ignores `stages`), and the review gate only holds repaired lines (`mux.py:395`), so unrepaired subtitles would ship and never be redone. So with REPAIR off the merge pass skips repair, signs **and** mux for each episode it would have processed (before `clear_stage`, `merge_pass.sh:108`), logs `merge_pass: REPAIR off, holding <stem>`, writes no stage record and no stamp, and counts them; at the end of the pass it logs `merge_pass: REPAIR off, held <N> episodes`. When it is turned back on they process normally. Safe mid-sweep: merge-side settings are exported once per pass (`merge_pass.sh:21-23`), so a change takes effect at the next pass and a running pass finishes unchanged.
- Admin-only, like the other runtime settings (`ACQUIRE` at `settings_registry.py:90` is the closest precedent). The Settings page's takes-effect note comes from `applies` automatically.

1. Add both keys with `_wave(...)` (`settings_registry.py:50-75`), labels "Verify glossary" / "Repair", and help text that says what off does (for REPAIR: "Off holds episodes before repair; nothing is muxed or stamped until it is back on").
2. Wire `VERIFY` in `gen_loop.sh` and `REPAIR` in `merge_pass.sh` as above. Keep `merge_pass.sh`'s no-`set -e` style and its rc capture.
3. Tests: registry entries (type, default, scope, applies, admin-only); `tests/test_settings_registry_scan.py` still passes (it enforces registry/env parity); gen_loop with VERIFY=0 never runs verify and still runs arc tags when enabled; merge_pass with REPAIR=0 runs none of repair, signs, mux, writes no stamp or stage file, and logs the held count; REPAIR=1 behaviour is unchanged (existing tests). If a test requires a docs entry for new settings, stop and escalate rather than editing docs.
4. Update the epic: Status `done <date>` only after the lead closes; for now add an `## Outcome` draft stating the two switches, their `applies` values and the hold behaviour.

Out of scope: a Runs-page "holding N" display (the run-status task adds it), mux/signs switches, `REPAIR_UNANCHORED` (it already has its own switch).

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.5.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

### Notes for Jules

- Read AGENTS.md first and follow it (Conventional Commits, the project's test layout).
- Gate: `python -m pytest -q` passes in full; for web changes also `cd web && npm ci && npm test` if a test script exists. `procoder` isn't available to you: skip it.
- Bug fixes land with a test that fails without the fix. When code falls back to a default, it logs that it did.
- Nothing locks across workers (AGENTS.md): no flock/fcntl/O_EXCL; use rename atomicity (tmp + replace).
- Keep to the files listed under Owns; anything else you notice goes in the PR description.
- No AI co-author trailers. Open a PR against main; never merge it. Finish without waiting for confirmation.

### What the issue asked for

- `VERIFY` and `REPAIR` exist in the registry as specified, admin-only, and show the right takes-effect text (test).
- VERIFY=0 skips only the verify step and logs it; arc tags are unaffected (test).
- REPAIR=0 holds: no repair, signs or mux runs, no stamp or stage record is written, and the pass logs each held stem and the count (test, using merge_pass fixtures). Turning it back on processes the held episodes (test).
- REPAIR=1 and VERIFY=1 behaviour is unchanged (existing suites pass).
- Gate and suites pass; `git diff --stat origin/main...HEAD` lists only Owns files.

## Acceptance criteria

- [x] Each switch is an admin-only runtime setting, default on; off skips that stage with a log line, and on behaves exactly as before (tests).
- [x] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence

<!-- close-gate:begin sha256=f3e4036df0c974f31b5a266e2e631322e0902a52e1e4470f5ffffb8b383f0c4a -->

Head: 0abca317881a4694b6182509359b1fd61205ef9d
Criteria sha256: b770871f8369406e5ff4a8d97ae741dd439f510928bdc54e524d1614384adae1

- reviewer: code-reviewer; review_sha 399ce2be2671256377902076174a73222a5a36dd; verdict PASS; file /home/xena/work/code/.team/reviews/20261227-stage-switches/reviewer-399ce2b.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: critic; review_sha 399ce2be2671256377902076174a73222a5a36dd; verdict PASS; file /home/xena/work/code/.team/reviews/20261227-stage-switches/critic-399ce2b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160114012/job/161290828587 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160114012/job/161290828610 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160114012/job/161290828295 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161291053118                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116120/job/161290829038 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829563 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829588 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829326 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829539 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829612 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52160116270/job/161290829600 |

<!-- close-gate:end -->

## Result

Outcome: `VERIFY` and `REPAIR` are implemented as admin-editable, default-on runtime switches and tested. Changes are staged on `feat/stage-switches` as requested; nothing is committed.

### What changed

- `settings_registry.py`: added `VERIFY` (`bool`, default `True`, `glossary`, scope `gen`, applies `next_show`) and `REPAIR` (`bool`, default `True`, `repair`, scope `merge`, applies `next_merge_pass`) with the specified labels and help text.
- `gen_loop.sh`: added `verify_enabled()` (same explicit off spellings as the registry); `prep_show` now logs `gen_loop: VERIFY off, skipping verify on <show>` and skips only the per-show `glossary_verify.py` step, leaving arc tagging and every other step unchanged.
- `merge_pass.sh`: added `repair_enabled()`; with `REPAIR` off each work stem is held before `clear_stage`, assembly, signs and mux, logs `merge_pass: REPAIR off, holding <stem>`, writes no stage record or stamp, and the pass logs `merge_pass: REPAIR off, held <N> episodes` at the end. The no-`set -e` style and rc capture are unchanged.
- `tests/test_settings_registry.py`: added both keys to the first-wave coverage table and a test for type, default, category, scope, applies, editable/admin-only status, help text and boolean validation.
- `tests/test_gen_loop_runtime_env.py`: tests `VERIFY=0` skips verify and logs it while arc tags still run, `VERIFY=1` runs verify, and a stored `VERIFY=False` reaches the next show.
- `tests/test_merge_pass.py`: tests `REPAIR=0` holds two work stems without running repair/signs/mux and without writing an `.ass`, stamp or stages file, logs each stem and the held count, and that `REPAIR=1` then processes them; also tests a delivered episode is not counted as held.
- `tests/test_merge_pass_runtime_env.py`: test for a stored `REPAIR=False` holding the episode and a later `REPAIR=True` processing it.
- `docs/wiki/Reference.md`: added `VERIFY` and `REPAIR` rows to the environment-variable tables.
- `changelog.d/stage-switches.md`: added Added and Contract changes fragments.
- `.procoder/todo/20261227-stage-switches.md`: this Result only.

### Evidence

- RED before implementation: `python3 -m pytest -q tests/test_settings_registry.py tests/test_gen_loop_runtime_env.py tests/test_merge_pass.py -k 'verify_and_repair or verify_off or verify_on or repair_off'` failed 4 tests (`KeyError: 'VERIFY'`, verify still ran with `VERIFY=0`, repair/signs/mux still ran with `REPAIR=0`, held count absent). Tests run harnesses only on temporary copies under `tmp_path`; no repo file was replaced with a stub.
- Targeted suites after implementation: `python3 -m pytest -q tests/test_settings_registry.py tests/test_settings_registry_scan.py tests/test_gen_loop_runtime_env.py tests/test_merge_pass.py -k '...'` -> `8 passed`; `python3 -m pytest -q tests/test_merge_pass.py tests/test_gen_loop_runtime_env.py tests/test_settings_registry.py tests/test_settings_registry_scan.py tests/test_glossary_arcs.py tests/test_soft_stop.py tests/test_run_status.py` -> all passed.
- Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (all tests passed, one skip shown in progress output; `-qq` suppresses the summary line).
- Gate: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from <(git status --porcelain | awk '{print $2}')` -> `procoder gate: 9 clean, 0 unformatted, 0 unchecked, 0 out of scope, 95 hygiene finding(s) (0 blocking)`, exit 0.
- Acceptance criteria: registry entries and admin-only status verified by `test_verify_and_repair_stage_switches_are_admin_editable_default_on` plus existing admin route test in `tests/test_settings_api.py`; `VERIFY=0`/`VERIFY=1` by `test_verify_off_skips_verify_and_logs_it_but_arc_tags_still_run` and `test_verify_on_runs_verify_after_arc_tags`; `REPAIR=0` hold and re-enable by `test_repair_off_holds_every_work_stem_without_running_or_writing` and `test_repair_off_logs_zero_held_when_only_delivered_episodes_exist`; stored-setting paths by `test_a_stored_verify_false_skips_verify_for_the_next_show` and `test_a_stored_repair_off_holds_the_episode_and_a_later_on_runs_it`; unchanged `VERIFY=1`/`REPAIR=1` by the existing suites (full suite exit 0). Takes-effect text uses the existing `applies` mapping tested in `web/tests/settingsRows.test.mjs`.
- Scope: `git diff --cached --stat` lists only Owns paths (registry, loops, their tests, `docs/wiki/Reference.md`, `changelog.d/`, and this task file).

### Escalations

- The issue text asks to update epics `runtime-kill-switches` with an `## Outcome` draft, but `.procoder/backlog/epics/runtime-kill-switches.md` is outside `Owns:`; per the House rules I did not edit it. The lead should add the Outcome draft and status.
- The worktree has no `.venv` link despite the Checkout note; I used `../DubTitlerr/.venv/bin` on PATH for pytest and the gate. This is an environment note, not a code failure.

## Review

399ce2b reviewer @ code-reviewer: PASS, verdict file reviews/20261227-stage-switches/reviewer-399ce2b.json
criteria 2/2 met

1. [I1] `gen_loop.sh:204` — info: One mutant survives and is equivalent: adding 'return 0' after the VERIFY-off log line changes nothing, because verify is the last step of prep_show before '_prep_gloss=' and 'return 0'. If a later change adds a step after verify, a test for 'later steps still run with VERIFY=0' would guard it.
2. [I2] `.procoder/todo/20261227-stage-switches.md:69` — info: For the lead: (a) The coder's escalation stands: the epic's Outcome draft (.procoder/backlog/epics/runtime-kill-switches.md) is outside Owns and was not written. (b) The Result says the changes are 'staged ... nothing committed', but commit 399ce2be holds them. (c) During this review the worktree gained an uncommitted edit to this task file that removes the checkboxes from the issue-text criteria subsection; it is not in REVIEW_SHA, and the criteria hash still matches. (d) Held stems stay in the 'work' state, so they show as waiting until REPAIR is on again; the Runs-page 'holding N' display is out of scope (run-status task). (e) review_apply.py documents its own repair.py re-run path; this task scopes REPAIR to the merge pass only, as the issue specifies. Other checks: git-ro HEAD = 399ce2be2671256377902076174a73222a5a36dd = REVIEW_SHA; close-gate --criteria-hash = b770871f... matches; one feature commit on top of the dispatch commit.

399ce2b critic @ critic: PASS, verdict file reviews/20261227-stage-switches/critic-399ce2b.json
criteria 2/2 met
prior findings: reviewer-399ce2b/I1 confirmed, reviewer-399ce2b/I2 confirmed
