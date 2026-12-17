# feat(tools): a CC-track answer key for the glossary bake-off

Status: open
Created: 2026-12-16
Type: code
Review: single
Assigned: freebuff
Reason: the Celeris vs Jev glossary comparison (issue #152) has no gold labels, and model judges disagree. One Piece S23E09 has an embedded human English CC track whose spellings of names can serve as an answer key for the One Piece verify items whose term occurs in that episode. The maintainer's rule (recorded on #152): a term that is a name part of a candidate (given name, surname, one word of a longer title) or a spelling variant of it counts as a match; a common word or a truncated prefix that is not a name part does not.
Owns: tools/glossary_cc_key.py, tests/test_glossary_cc_key.py, docs/glossary-bakeoff/PLAN.md (one short paragraph), CHANGELOG.md (one line)
Checkout: a worktree on branch `feat/cc-answer-key`, from origin/main

## Description

Two subcommands in a new `tools/glossary_cc_key.py`, reading `items.jsonl` (from `glossary_bakeoff build-set`) and a CC subtitle file given by path:

- `derive --items items.jsonl --cc FILE.srt --show-prefix "One Piece" --out gold-cc.jsonl --unsure unsure.jsonl`: for each verify item of that show that has candidates and is not a no-call control, decide from the CC text only. Clean the CC first (drop `<i>` and other tags, music-note and bracketed sound-effect lines). A candidate is *attested* when its full title, or one of its name parts (a word of 3+ letters that starts with a capital), occurs capitalised in the CC and the lowercase form of that word is not the way the CC mostly uses it. Then: exactly one candidate attested -> gold = that candidate (accepted set = every attested candidate); the term occurs in the CC only as an ordinary lowercase word and no candidate is attested -> gold = `none`; anything else (several conflicting candidates, only a sentence-initial capital, the term not in the CC at all, a near spelling variant with no attested candidate) -> `unsure`, written with the reason, never guessed. Every gold row records its basis (which CC word attested it) so it can be checked by hand.
- `score --items items.jsonl --gold gold-cc.jsonl --results FILE [FILE ...]`: for each arm in the results, over the gold items it answered: correct, wrong title, missed (said none where a title was right), over-matched (picked a title where none was right), n, and rates with Wilson 95% intervals; an arm's failed or missing rows count as a miss and are listed. Use the same row shape and canonical-answer convention as `glossary_bakeoff score` (reuse its helpers, do not copy them). Results files may contain explain-mode rows (an extra `explanation` field): ignore it.

The tool takes the CC path as an argument. IMPORTANT, public repo: never commit any real subtitle text, real episode lines or real CC content; tests use tiny synthetic fixtures only (made-up names and lines). The task file and the docs carry no local paths or personal data.

## Acceptance criteria

- [ ] `derive` produces a gold row (accepted titles and a recorded basis) only when exactly the rules above hold, `none` gold for a term used only as an ordinary word, and writes every other case to the unsure file with a reason; it never guesses.
- [ ] A name part or spelling variant of an attested candidate counts as a match (given name, surname, one word of a longer title); a common word or a truncated prefix that is not a name part does not; there are tests for each of these with synthetic names.
- [ ] CC cleaning drops tags, music-note lines and bracketed sound cues before matching, and handles a sentence-initial capital without treating it as attestation on its own.
- [ ] `score` reports correct / wrong / missed / over-matched per arm with Wilson intervals over the gold items, counts failed or missing rows as misses, and ignores an `explanation` field.
- [ ] Tests first with RED lines; the full suite, `procoder check` and ruff pass; no real subtitle text anywhere in the diff.

## Evidence

## Result

1. What changed:

- `tools/glossary_cc_key.py`: new `derive` and `score` subcommands. `derive` cleans the CC track given by path (tags removed; music-note and bracket-only sound-cue cues dropped), selects the show-prefix verify items with candidates that are not no-call controls, attests candidates from full titles or 3+-letter capitalised name parts (capitalised away from sentence start, lowercase not the majority usage), applies the maintainer match rule (equal, name part, or spelling variant; common lowercase words and truncated prefixes do not match), writes gold rows with `gold_accept` and the attesting CC word in `basis`, writes gold `none` for an ordinary lowercase-only term, and writes every other case to the unsure file with its reason. `score` reuses `glossary_score`'s `load_items`, `load_results`, `row_pick` and `wilson`, ignores an `explanation` field, reports correct / wrong title / missed / over-matched counts and Wilson 95% interval rates per arm, and counts failed or missing rows as misses and lists them.
- `tests/test_glossary_cc_key.py`: 13 tests with synthetic names and lines only for CC cleaning, each match-rule case (given name, surname, word of longer title, spelling variant, truncated prefix, common word), lowercase majority, sentence-initial capital, conflicts, unsure reasons, selection filters, and scoring (failed/missing rows listed, explain field ignored).
- `docs/glossary-bakeoff/PLAN.md`: one short paragraph on the CC-track answer key.
- `CHANGELOG.md`: one line under `[Unreleased] > Added`.

2. Evidence:

- RED before implementation (stub module): `pytest tests/test_glossary_cc_key.py -q` -> 13 failed, one per test:
  `test_clean_cc_strips_tags_and_drops_music_and_bracketed_sound_cue_lines`, `test_music_and_bracket_lines_never_attest_a_candidate`, `test_full_title_or_given_name_or_surname_or_word_of_longer_title_is_a_match`, `test_spelling_variant_of_an_attested_candidate_is_a_match`, `test_truncated_prefix_that_is_not_a_name_part_is_not_a_match`, `test_common_lowercase_word_is_not_a_match`, `test_term_used_only_as_an_ordinary_lowercase_word_gives_gold_none`, `test_lowercase_majority_blocks_attestation`, `test_a_sentence_initial_capital_alone_is_not_attestation`, `test_several_attested_candidates_conflict_and_go_to_unsure`, `test_term_not_in_cc_and_near_variant_only_go_to_unsure`, `test_derive_skips_items_off_the_show_or_without_candidates_or_no_call_controls`, `test_score_counts_correct_wrong_missed_overmatched_and_lists_failed_or_missing` (all `NotImplementedError`).
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary_cc_key.py` -> `13 passed in 0.08s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5951 passed in 312.16s (0:05:12)`.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 26 hygiene finding(s) (0 blocking)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check .` -> `All checks passed!`; `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `2 files already formatted`. (The whole-repo `ruff format --check .` still lists 17 pre-existing unformatted files outside this diff.) `git diff --check` clean.
- No real subtitle text in the diff: tests use made-up names and lines; the CC file is a path argument.

3. Escalations: none. No push made.
