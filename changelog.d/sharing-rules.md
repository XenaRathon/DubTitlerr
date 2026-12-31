### Changed

- **Deleting a wrong line counts as a correction.** The submission job and the publisher count removed lines with checked and corrected ones, so a contribution that only removes a wrong line is accepted and an export that still has it does not replace the file on a tie. A version that lacks more than 20% of an episode's lines, counting earlier removals, is refused; see "What counts" in `docs/submission-job.md`.
- **A shared-glossary entry needs two reports to be removed.** They must come from different networks. The show's wiki not listing the term no longer counts as the second signal.

### Contract changes

- Manifest entries published by the submission job hold `removed`, `dropped` and `baseline` in `corrections`, and the job can refuse a `lines` submission as `mass_removal`.
