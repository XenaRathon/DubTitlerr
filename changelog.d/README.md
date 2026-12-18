# Changelog fragments

A PR with a user-visible change adds one file here, `changelog.d/<short-slug>.md`, instead of editing
`CHANGELOG.md`. The first line is the section heading (`### Added`, `### Changed`, `### Fixed`,
`### Security` or `### Removed`), then the bullet line(s) exactly as they should appear in the
changelog. For example `changelog.d/audio-ssh.md`:

```markdown
### Added

- **Opt-in remote ffmpeg over SSH.** `FFMPEG_SSH=1` runs `ffmpeg` on the machine that holds the files.
```

A release folds the fragments and the current `[Unreleased]` entries into a dated
`## X.Y.Z - YYYY-MM-DD` section with `scripts/changelog_fold.py --version X.Y.Z --date YYYY-MM-DD`
(use `--dry-run` to preview it) and deletes the folded fragments. Unique file names mean two PRs never
touch the same file.
