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
