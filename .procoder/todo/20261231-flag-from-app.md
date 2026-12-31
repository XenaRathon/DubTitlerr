# feat(app): flag a bad shared glossary entry from the app (#231)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the glossary page and contribute client code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-flagapp, branch feat/flag-from-app (stacked on feat/contribute-send, with origin/main merged). Issue #231: on the Glossary page a user flags an entry that came from a shared glossary; it stops being used locally at once, survives later syncs of the shared glossary, can be undone, and the flag is sent through the same preview-and-confirm Contribute route. Flag payload contract: docs/submission-job.md (the job side of #232). With no CONTRIBUTE_URL configured, hiding locally still works and nothing is sent or offered to send. No personal data or paths in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-flag-from-app/. No real network, no push.

## Acceptance criteria

- [ ] A flagged entry is no longer used locally, including after the shared glossary syncs again, and can be restored.
- [ ] The preview shows exactly what is sent, with no personal data, and the job's parser accepts it (test).
- [ ] The user needs no GitHub account; nothing is sent without an address and confirmation.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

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
