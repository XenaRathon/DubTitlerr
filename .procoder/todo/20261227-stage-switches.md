# feat: on/off switches for the verify and repair stages (#44)

Status: open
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

### Acceptance criteria
- [ ] `VERIFY` and `REPAIR` exist in the registry as specified, admin-only, and show the right takes-effect text (test).
- [ ] VERIFY=0 skips only the verify step and logs it; arc tags are unaffected (test).
- [ ] REPAIR=0 holds: no repair, signs or mux runs, no stamp or stage record is written, and the pass logs each held stem and the count (test, using merge_pass fixtures). Turning it back on processes the held episodes (test).
- [ ] REPAIR=1 and VERIFY=1 behaviour is unchanged (existing suites pass).
- [ ] Gate and suites pass; `git diff --stat origin/main...HEAD` lists only Owns files.

## Acceptance criteria

- [ ] Each switch is an admin-only runtime setting, default on; off skips that stage with a log line, and on behaves exactly as before (tests).
- [ ] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence
