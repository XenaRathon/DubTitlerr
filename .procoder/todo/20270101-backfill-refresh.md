# chore(publish): bring the one-time backfill up to date with main (#276)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/, tests/, changelog.d/, docs/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-backfill, branch feat/publish-backfill (reviewed 2026-12-24 as 20261224-publish-backfill, unmerged by design, now 444 commits behind origin/main). Read issue #276 and its comment: before 0.6.0 the backfill runs once, only for shows that have nothing published yet, after a quality sample, starting with one show. Merge origin/main and keep every protection main has since gained in the exporter and publisher (#475 and later: no published line lost, contributed and downloaded files not republished as the user's own). Make the run limitable to one named show that has nothing published, with a dry run that lists what would be pushed and needs no network or credential. The code stays unmerged. No push, and do not run it against any real library or repository. In your Result give the exact dry-run command for the host that has the library.

## Acceptance criteria

- [ ] The branch contains origin/main and the test suite passes.
- [ ] A show that already has anything published is skipped; a test covers it.
- [ ] Backfilled entries are partially_reviewed or unreviewed, never reviewed.
- [ ] A dry run writes nothing and lists per episode what would be pushed.

## Evidence
