# feat(share): keep ordinary words out of contributed glossaries (#230)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_content.py, tools/submission_job.py, the glossary clean tool it reuses, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-clean230, branch feat/contrib-clean, from main. Issue #230 asks that shared glossaries hold no ordinary words. A one-off clean tool exists (PR #470) and the submission job (PR #486, #488) now accepts contributed glossaries. Check whether a contributed term that is an ordinary word can get through the job into the shared glossary. If it can, make the job apply the same rule the clean tool uses (one shared implementation, not a copy): drop or refuse those terms, report which ones and why in the job's log and dry run, and keep protected real names. Do not change what #493 is about (free-text fields). Publishing stays off by default. No real network, no push.

## Acceptance criteria

- [ ] An ordinary word in a contributed glossary never reaches the published glossary, and the job says which and why.
- [ ] Real names that are also ordinary words, as protected by the clean tool, still get through.
- [ ] The job and the clean tool share one rule.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

## Result

Done: the job now says which ordinary words it left out and why, and keeps a name the published glossary lists as `verified`. Committed as `16f2342d` plus this commit; not pushed.

Starting point (verified, `tools/submission_content.py` before `16f2342d`): the job already dropped ordinary words from new `names`. It logged only the note's code, the dry run logged nothing, and it ignored the published `verified` list.

What changed:

- `tools/submission_content.py`: calls the clean tool's `community_glossary.clean_glossary` with the published `verified` list; a refusal carries the untruncated notes.
- `tools/submission_job.py`: logs the dropped words in the run, the dry run and refusals; other notes stay code-only.
- `tests/test_submission_content.py`, `tests/test_submission_job.py`: eight new cases.
- `docs/submission-job.md`, `changelog.d/contributed-ordinary-words.md`: behaviour and how to protect a name.

Per criterion (verified; all eight new cases failed before the implementation):

- Ordinary word never published, job says which and why: the four `test_the_log_says_which_ordinary_words_were_left_out_and_why` cases, the long-list test and the repository-rejection test.
- Protected real names get through: `test_a_name_the_published_glossary_has_verified_is_added_though_it_is_an_ordinary_word`, with the limit below. The `_curated` drop and the refusal of a sender's `verified` are covered by older tests.
- One shared rule: the `clean_glossary` call and `test_the_job_drops_the_names_the_clean_tool_would`.
- Gate and suite: `pytest` exit 0, 9500 passed, 2 skipped; `procoder check` 0 blocking findings.

Escalations:

1. Limit on criterion 2, lead's decision: share copies have `verified` stripped and the job does not trust a sender's claim. A contributor's real name that is also an ordinary word gets through only if the published glossary already lists it as `verified`; for an unpublished show it is always dropped and reported. Alternative, not implemented: also trust the app checkout's `glossaries/`.
2. A single ordinary word can still arrive as a `hard_fixes` key or value. The clean tool does not cover those either, so extending the rule is a separate decision for both.

## Review

c46f85e reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-contrib-clean/reviewer-c46f85e.json
criteria 4/4 met

c46f85e critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-contrib-clean/critic-c46f85e.json
criteria 4/4 met
1. [I1] `tools/submission_content.py:442` — info: Adversarial probes confirmed: (a) published _curated=True does not shield a contributor's ordinary word; (b) sender-supplied verified/_curated are refused by validate_shared(); (c) duplicate/mixed-case ordinary words and their exact_only marks are all dropped and reported; (d) NFD ordinary words are dropped against an NFC word list and allowed when NFC-verified; (e) non-list published verified protects nothing; (f) _log_notes() logs the full ordinary-words note while redacting other notes to their code only. Coder's two stated escalations (unpublished shows cannot self-protect brand-new ordinary-word names; single ordinary words in hard_fixes are outside the clean tool's rule) are accurate and noted for lead/user.
