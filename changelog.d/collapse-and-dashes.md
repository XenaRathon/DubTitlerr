### Fixed

- **Identical cards far apart are no longer merged into one long card.** `collapse_runs` extends a run only across contiguous cards (within 1 s), so a real repetition loop still collapses while the same line said minutes apart stays separate.
- **Punctuation restoration no longer drops or duplicates words when the model adds or removes a dash.** The apply step tokenizes with the same dash separators the guard uses, so every word comes out once, in order.
