### Added

- **Docs drift checks run on pull requests.** The new `docs-drift` workflow runs `scripts/check_docs_drift.py` against shallow clones of the public site and subtitles repositories whenever docs, the checker, or the per-editor rule copies change; release PRs are skipped until the site is updated. No secrets are used and the job is read-only.
