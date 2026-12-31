# feat(app): flag a bad shared glossary entry from the app (#231)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the glossary page and contribute client code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-flagapp, branch feat/flag-from-app (stacked on feat/contribute-send, with origin/main merged). Issue #231: on the Glossary page a user flags an entry that came from a shared glossary; it stops being used locally at once, survives later syncs of the shared glossary, can be undone, and the flag is sent through the same preview-and-confirm Contribute route. Flag payload contract: docs/submission-job.md (the job side of #232). With no CONTRIBUTE_URL configured, hiding locally still works and nothing is sent or offered to send. No personal data or paths in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-flag-from-app/. No real network, no push.

## Acceptance criteria

- [x] A flagged entry is no longer used locally, including after the shared glossary syncs again, and can be restored.
- [x] The preview shows exactly what is sent, with no personal data, and the job's parser accepts it (test).
- [x] The user needs no GitHub account; nothing is sent without an address and confirmation.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=c0269cfe561f7127b2b5568cb07c9e55ac531f1394bfa47b0f54a1993d4aac3c -->

Head: 21ceb05e1e45b5cfb1f77533e40dc44c64392101
Criteria sha256: 830af3d591d7ff585832836b0613a7f202b3487ffd6354599e9b5889adac887f

- reviewer: dubtitlerr-reviewer; review_sha 21ceb05e1e45b5cfb1f77533e40dc44c64392101; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-flag-from-app/reviewer-21ceb05.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 21ceb05e1e45b5cfb1f77533e40dc44c64392101; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-flag-from-app/critic-21ceb05.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920278879/job/163838448703 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920278879/job/163838449132 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920278879/job/163838449104 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163838757393                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283564/job/163838458727 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458906 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458824 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458424 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458799 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458687 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52920283458/job/163838458800 |

<!-- close-gate:end -->

## Result

Done: a shared-glossary entry can be flagged on the Glossary page, stops being used at once, stays unused after the glossary is overwritten or merged again, can be restored, and is sent through the Contribute preview-and-confirm route. Commits `686be71d`, `ed51156d`, `8230a869`, `0e9ca961`. Not pushed.

### What changed

- `glossary.py`: flag record `GLOSSARY_DIR/.flagged/<show>.json`; `load` leaves flagged entries out of the lists and the prompt's name list. An unreadable record loads no glossary.
- `review_glossary.py`: `flag` and `restore` ops on `POST /api/glossary`, `flagged` in the show reply, restore adds back an entry a sync removed, adding the right spelling corrects a flagged hard fix.
- `contribute.py`, `review_server.py`: `kind: flag` preview built from the local record only; a shared glossary copy leaves flagged entries out.
- `review_apply.py`: the cached glossary is reloaded after a flag or restore.
- `glossary_acquire.py`: a flagged entry is not an anchor for new hard fixes.
- `web/src/pages/Glossary.svelte`, `web/src/lib/Contribute.svelte`: Flag button, "Flagged as wrong" list with Restore and Send flag; row buttons stack on a phone.
- `tests/test_glossary_user_flags.py`, `web/tests/browser/flag.spec.ts`: new. `tests/test_review_glossary.py`, `web/tests/fixture_server.py`: the new reply key and reset.
- `docs/`, `changelog.d/flag-from-app.md`: how-to, API line, agent guide, submission-job note.

### Evidence

- Verified, flagged entry not used after overwrite or `merge_into`, and restorable: `tests/test_glossary_user_flags.py` (35 passed).
- Verified, the job's `submission_content.parse` and `glossary_flags.parse_flag` accept the previewed body for all three lists; the sent bytes are the previewed ones: same file.
- Verified, nothing sent without confirmation, and hiding works with no `CONTRIBUTE_URL`: same file and `flag.spec.ts`.
- Verified at `0e9ca961`: `python -m pytest` with 8 workers, 9477 passed, 2 skipped; `npx playwright test` 342 passed.
- Verified, `procoder check` on each commit's changes: 0 blocking.
- Verified, web: `npm test` 132 passed, `svelte-check` 0 errors, `prettier --check` clean; no `web/` file changed since those three ran.
- Verified, prompts in `glossaries/*.json`: of 158 name or phrase mentions that look like list items, flagging removes all but 2, both `Wolfwood` inside the longer entry `Nicholas D. Wolfwood`, which is left as it is.
- Screenshots at 390 and 1440 wide: `/home/xena/work/dubtitlerr/.team/review/20261231-flag-from-app/`. The preview and send states use mocked contribute routes (no network).

### Escalations

1. **Outside `Owns:`** (needed for criterion 1): `glossary.py`, `review_glossary.py`, `review_server.py`, `review_apply.py`, `glossary_acquire.py`.
2. **No origin is recorded** for a glossary entry, so Flag is on every row. The job answers `not_found` for an entry that is only local.
3. **No in-app shared-glossary sync exists yet**, so "syncs again" is tested by overwriting the file and by `merge_into`.
4. **Judgement call:** a hard fix that writes a flagged name stays active (a separate entry), and repair is still offered that spelling.
5. **Judgement call:** an unreadable flag record turns off that show's whole glossary (log: `glossary load failed`), so nothing flagged is used by accident.
6. A curated prompt that mentions a flagged name in a sentence, not in a list, keeps it. Flagging a name that is in the prompt changes the prompt, so `tools/reapply_glossary.py` reports that show's transcripts as transcription-stale. It is the only caller of `stale_tier` found; nothing requeues them by itself (unverified beyond that search).
7. The job docs show `rights_text_version` as `"1"`; the app sends `1`, as for other kinds. The job's parser takes both; the intake Worker's check is unverified.
8. The flag does not touch the glossary file, so mining or verification may still read the raw entry; `load` hides it from transcription and repair.

### CodeQL follow-up on PR 496 (`7427ebb6`, merged with `origin/main` `74fa2795` in `5a5b07ff`)

- **Not reachable before the change.** Every request path ran `_check_show`, which accepts only a name already listed in the glossary folder, and entry text never goes into a path. Verified: the request calls in `test_a_show_name_cannot_leave_the_glossary_folder` were refused without the fix; only the direct calls to the path builders failed.
- **Contained where the paths are built:** `review_glossary._path` (basename, resolved folder, prefix check; the file itself stays unresolved so a symlinked glossary is still refused) and `glossary.flags_path` (resolved path, prefix check).
- **One behaviour change:** a `.flagged` folder or record that is a symlink to somewhere outside the glossary folder is now refused, and that show's glossary is not used.
- Verified: `python -m pytest` 9490 passed, 2 skipped; `flag.spec.ts`, `contribute.spec.ts` and the glossary browser specs 52 passed; `procoder check` 0 blocking.
- **Unverified:** that CodeQL now clears both alerts. It runs only on a push.

## Review

4159abd reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-flag-from-app/reviewer-4159abd.json
criteria 4/4 met

4159abd critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-flag-from-app/critic-4159abd.json
criteria 4/4 met

1. [N1] `glossary.py:249` — nit: _without() has two minor prompt-cleanup misses: (a) it matches NFC-folded `gone` terms against raw `prompt` without normalizing `prompt` to NFC, so flagging NFC 'Café' against a file with NFD 'Cafe\u0301' removes the entry from `names` but leaves 'Cafe\u0301' in `initial_prompt`; (b) removing the first item of a semicolon-delimited list ('Names: Quorra; Kaede.') leaves a stray semicolon ('Names:; Kaede.').
2. [N2] `glossary.py:223` — nit: read_flags() checks isinstance(r.get('entry'), str) but does not require isinstance(r.get('value'), str) when r['field'] == 'hard_fixes'. A manually corrupted flag record with value=null is accepted without raising ValueError and leaves the hard_fix active in glossary.load() instead of failing closed.
3. [N3] `glossary.py:217` — nit: read_flags() opens GLOSSARY_DIR/.flagged/<show>.json without os.O_NOFOLLOW, unlike review_glossary._load() and contribute._keep(). Low risk since GLOSSARY_DIR is operator-owned.
4. [I1] `contribute.py:446` — info: Additional verified properties and escalations: (a) case-changed hard_fix sync stays hidden while a corrected replacement becomes active; (b) flagging a name that is also in `phrases` leaves `phrases` and its prompt mention intact (matches per-field flagging); (c) Contribute.svelte suppresses the GitHub-read notice for kind='flag'; (d) worker-share/src/index.js only checks outer braces and NUL, so integer rights_text_version=1 works; (e) coder's stated escalations (files outside literal Owns, Flag shown on local-only rows since origin is unrecorded, hard_fix targeting a flagged name, unreadable flag record hiding the show glossary, stale_tier prompt change, rights_text_version doc note, raw-file readers) are accurate and noted for lead/user.

21ceb05 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-flag-from-app/reviewer-21ceb05.json
criteria 4/4 met
