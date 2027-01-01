# Community glossary repo: download and upload from the app

Status: superseded 2026-12-23 by community-sharing (#218)

## Today

The shared repo is XenaRathon/DubTitlerr-glossaries. Installing it is a manual `git clone` into
`GLOSSARY_DIR` and `git pull` to update (README Roadmap, "Community glossary repo").

## Wanted

- **[C-1]** Download: fetch a show's glossary (or updates to it) from the community repo, from the
  web UI and/or on startup.
- **[C-2]** Upload: submit a mined or hand-curated glossary back to the repo.
- **[C-3]** Work out exactly how it works before building (user: "work out exactly how that works").
- **[C-4]** Publishing finished dubtitles moves into the main app, configurable in Settings and on for everyone by default; it replaces the `dubtitlerr-publish` systemd unit and timer (user, 2026-11-05).
- **[C-5]** Design input: the public manifest and title policy (release-group stripping, duplicate-encode handling) carries over and must be re-confirmed in the design.

## Open questions for the design

- Upload path: GitHub pull request (needs a GitHub token or a fork flow) vs a relay service.
- Merge with local edits: a downloaded glossary must not overwrite local hand fixes, verified/flagged
  terms or a user-set wiki; per-key merge rules needed (the acquire-apply bug that deleted curated
  hard fixes is the cautionary case).
- Trust: reviewing community submissions, and refusing unsafe content (wiki URLs go through the same
  private-host refusal as the Glossary page).
- Which fields are shareable (names, hard_fixes, wiki, wiki_scope) and which stay local (verified,
  flagged, caches, journals).

## Notes

- 2026-11-05: azrtydxb/procoder#301 is closed upstream, so the `uv.lock` workaround in `ci.yml` may no longer be needed. Workflow edits are the owner's.
- C-4 and C-5 were added on 2026-12-31 (#51), after this epic was superseded by `community-sharing` (#218).
