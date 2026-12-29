# fix(glossary): rejected names stay rejected, safe audit and doctor writes (#385 #392 #397 #417)

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: mine_glossary.py, glossary_acquire.py, tools/glossary_audit.py, tools/glossary_doctor.py, glossary_audit.py, glossary_doctor.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-glosstools (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #385, #392, #397 and #417 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. For #417 an explicit yes on a respelling that was not a wiki candidate is refused, like the expansion case. Do not edit `decisions.py`, `unresolved.py`, `review_server.py` or `review_apply.py` (another branch owns them); escalate in Result if a fix needs them. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=82b51f7a19b93f66722ebcdd370b1ba6ce825c89c9489adb3afbfed02c5055af -->

Head: 98aad5d5d00c61f169257f4cb9ab11a3759b3d4c
Criteria sha256: 210a603270ce2d581210d690132a157b734779c302737b6596a5972878388b66

- reviewer: dubtitlerr-reviewer; review_sha 98aad5d5d00c61f169257f4cb9ab11a3759b3d4c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-glossary-tools/reviewer-98aad5d.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha 98aad5d5d00c61f169257f4cb9ab11a3759b3d4c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-glossary-tools/critic-98aad5d.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548154653/job/162583180500 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548154653/job/162583180515 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548154653/job/162583179953 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162584567520                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583201383 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583201333 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583200557 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583201369 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583200978 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52548164018/job/162583201266 |

<!-- close-gate:end -->

## Result

**Outcome:** #385, #392, #397 and #417 are fixed on `fix/glossary-tools`, each with tests; the critic findings C1–C4 are also fixed (C5 documented) with tests that failed first. The full Python suite and the procoder gate pass. No version bump.

### What changed

- `glossary_acquire.py`
  - #385: `unmatched()` accepts `settled` and skips lowercased `known`/`acquired` terms; `_acquire` passes `_settled(gloss)`, so a rejected term never reaches tier B's LLM call or its flag write. Tier B now refreshes only its own `no-wiki-match` entry and leaves any other producer's flag untouched.
  - #392: `context_lines()` builds a character trie for word-bounded terms (regex fallback for tokens not starting/ending on a word character) and scans each line once; `_acquire` loads episode texts once per run and reuses them for all three lookups.
  - #417: `accept_effect()` refuses a `not-a-wiki-candidate` canonical before the normal/expansion hard-fix rule, so an explicit yes leaves the flag as `unsafe-canonical-rejected` instead of writing `hard_fixes`.
  - Critic C5: the `tier_b` return field is documented as what tier B adjudicated, not what was written when another producer owns the flag.
- `mine_glossary.py`: #385 `admit(..., deleted=...)` skips tombstoned names; `_mine` passes `cfg["deleted_names"]`. Critic C3: a malformed non-list `deleted` value is treated as empty instead of iterating characters.
- `review_glossary.py` (**outside Owns**, see Escalations): #385 deleting a `names` entry records the stored spelling in `deleted_names`, deduplicated case-insensitively; adding/renaming a name clears a matching tombstone so an intentional re-add works. Critic C3: a malformed non-list `deleted_names` value is treated as empty instead of being split into characters.
- `glossary_audit.py`
  - #397: `fix()` holds `glossary_lock.locked(..., wait=interactive, announce=True)` around the whole read-audit-write and returns a busy report without writing when held; `write_numbered_backup()` writes `.bak`, `.bak.1`, ... with exclusive create so a second run keeps the original.
  - Review S1: the busy report carries `"busy": true` and `main()` exits 1 for it, so `--fix` no longer reports success with `junk_count=0` when no audit ran; CLI test `test_cli_fix_on_busy_glossary_exits_nonzero` asserts the exit code.
  - Review N1: `near_titles()` uses real word boundaries (`(?<!\w)` / `(?!\w)`), so `Zorvax` no longer matches `Zorvax2` or `Project_Zorvax` and a no-match entry is not protected by such fragments; docstrings updated for numbered backups, wiki-title protection and `near_titles`'s caller.
  - #397 `no-match` rule decided: `no-match` stays in `JUNK_FLAG_REASONS`, but a name that is a whole word of any cached wiki title (e.g. Zorvax in "Zorvax the Bold") is protected only when `no-match` is its sole junk flag reason and it is not an ordinary word; exact-title protection and the existing pinned removal test are unchanged.
  - Critic C4: `near_titles` is computed once per entry, and the `--fix` help string says numbered backups.
- `tools/glossary_doctor.py`: #397 reuses `write_numbered_backup` + `common.write_json_atomic` under `glossary_lock` for `--fix`; report mode stays read-only; busy files are counted as needing repair and not written. Critic C1: `_repair_one` distinguishes `repaired` from `bad`, and `main()` tracks repaired and unrepaired files separately, exits 1 when any file is busy or the write fails, and no longer prints "need repair" after a successful repair.
- Tests: `tests/test_glossary_acquire.py`, `tests/test_glossary_audit.py`, `tests/test_glossary_doctor.py`, `tests/test_glossary_review_accept.py`, `tests/test_mine_glossary.py`, `tests/test_review_glossary.py` (invented names/lines only). Critic round added tests for C1 busy/write-failure exit codes, C2 ordinary-word and mixed-flag no-match protection, C3 malformed `deleted_names`, and C4 help text.
- `changelog.d/glossary-tools.md`: Fixed entries for #385, #392, #397, #417, updated for the critic fixes.

### Existing data affected (per issue)

- **#385:** Already processed episodes/subtitles are untouched. Existing glossaries are not migrated: previously deleted names have no tombstone retroactively (only future glossary-page deletes record `deleted_names`), and an existing `known` entry now suppresses tier B on the next acquire sweep.
- **#392:** Outputs are unchanged (trie preserves whole-word semantics); only runtime and episode-text reads decrease. No existing glossary or subtitle changes.
- **#397:** No automatic migration. Existing `.bak` files are left alone; the next `--fix` creates `.bak.1` instead of overwriting. `no-match` entries that are whole words of a cached wiki title will now be kept on the next audit instead of removed; previously removed names are not restored.
- **#417:** Already stored `not-a-wiki-candidate` flags remain in review queues; a future yes is refused. No automatic writes or data changes.
- **Critic round C1–C4:** No existing glossary or subtitle is modified. C1 changes only the doctor's exit code and summary on future runs; C2 changes only future audit decisions (an ordinary word or a term with another junk flag is reported again instead of protected); C3 ignores malformed `deleted_names` values without rewriting them; C4 is a report/help cleanup; C5 is a comment only.
- **Version:** no bump (`pyproject.toml` unchanged).

### Evidence

- Tests written first; before implementation the targeted new tests failed (9 failures including acquire tier-B skip/overwrite, mine tombstone, audit lock/backup, doctor atomic/lock, and #417 refusal). Corrected tests pass now: `.venv/bin/python -m pytest -o addopts="" -q tests/test_glossary_acquire.py tests/test_glossary_audit.py tests/test_glossary_doctor.py tests/test_mine_glossary.py tests/test_review_glossary.py tests/test_glossary_review_accept.py tests/test_glossary_lock.py tests/test_verify_safety.py tests/test_glossary_blocked_expansions.py` -> `501 passed in 1.81s`.
- #392 benchmark: same 4,000 terms x 20,000 lines synthetic data: old per-term regex loop `3.9s`, new `context_lines` `0.225s` (about 17x); regression test asserts <3 s.
- Review fixes (S1/N1): the three new tests failed before the fix (`3 failed`: `near_titles` digit/underscore boundaries, no-match alphanumeric-fragment protection, CLI busy exit 0) and pass now; `tests/test_glossary_audit.py` -> `33 passed in 1.47s`.
- Full Python suite: `.venv/bin/python -m pytest -o addopts="" -n auto -q` -> exit 0, `7631 passed, 1 skipped, 6 warnings in 93.70s`.
- Gate: `git diff --name-only origin/main...HEAD | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `procoder gate: 12 clean, 0 unformatted, 0 unchecked, 0 out of scope, 249 hygiene finding(s) (0 blocking)`.
- Critic round tests written first: 8 failed before the fix (doctor busy/write-failure exit codes, two ordinary-word/mixed-flag no-match cases, `--fix` help, malformed `deleted_names` in review and mine); after the fixes the 4 related files pass: `PYTEST_XDIST_AUTO_NUM_WORKERS=6 .venv/bin/python -m pytest -o addopts="" -q tests/test_glossary_doctor.py tests/test_glossary_audit.py tests/test_review_glossary.py tests/test_mine_glossary.py` -> `256 passed`.
- Full Python suite after critic round: `PYTEST_XDIST_AUTO_NUM_WORKERS=6 .venv/bin/python -m pytest -o addopts="" -n auto -q` -> exit 0, `7638 passed, 1 skipped, 7 warnings in 128.61s`.
- `procoder format .procoder/todo/20261228-glossary-tools.md` via temp file -> already formatted.
- `git diff --check` -> clean.

### Escalations

- **Outside Owns:** `review_glossary.py` had to be edited to record `deleted_names` on a glossary-page delete; #385's miner half cannot work without a producer for the deletion list, and the task only forbade `decisions.py`, `unresolved.py`, `review_server.py` and `review_apply.py`. The edit is small and covered by tests.
- **Outside Owns / docs:** `docs/wiki/Reference.md` still describes audit backups as only `.bak` and protection as exact-title only; it also does not mention the new `deleted_names` key. Docs were outside Owns and need a wording pass.
- **Decision note:** for #397 the `no-match` rule was implemented as "protect whole-word wiki-title matches" (the option that preserves the existing pinned test and avoids deleting real names); if the user prefers dropping `no-match` from `JUNK_FLAG_REASONS` entirely, that is a one-line follow-up.
