### Fixed

- **Identical cards far apart are no longer merged into one long card.** `collapse_runs` extends a run only while consecutive cards of the same loop are at most 2 s apart (the measured real loop gaps run 0.083 to 1.64 s), so a real repetition loop still collapses while the same line said minutes apart stays separate.
- **Punctuation restoration no longer drops or duplicates words when the model adds or removes a dash.** The apply step and the guard share one tokenizer, so every word comes out once, in order. Dashes inside a word record survive (including a changed dash), while a dash the model adds between separate word records stays an alignment separator and is not written back.
