### Fixed

- **A takedown also deletes queued submissions.** `submission_job.py remove` deletes every submission for the episode whose text the intake still holds, including one that was never published. The request stays open until all of them are deleted and every stored text could be read (#487).
