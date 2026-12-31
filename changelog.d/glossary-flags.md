### Added

- **Glossary flags.** The submission job takes a flag on a shared glossary entry. One report changes nothing; a second report from another network, or the show's wiki not listing the term, removes the entry. Verified and curated entries stay, and `restore` undoes a removal; see `docs/submission-job.md` (#232).

### Contract changes

- The job takes submissions of `kind` `flag`, and the glossary repository may hold a `removals.jsonl`.
