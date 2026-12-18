# Changelog fragments

A PR with a user-visible change adds one file here, `changelog.d/<short-slug>.md`, instead of editing
`CHANGELOG.md`. A fragment has one or more `###` section headings (`### Added`, `### Changed`,
`### Fixed`, `### Security`, `### Removed`, and `### Contract changes`), each followed by the bullet
line(s) exactly as they should appear in the changelog. For example `changelog.d/audio-ssh.md`:

```markdown
### Added

- **Opt-in remote ffmpeg over SSH.** `FFMPEG_SSH=1` runs `ffmpeg` on the machine that holds the files.
```

### Contract changes

A **contract change** is anything a downstream fork or packager must react to:

- an env var added, renamed or removed;
- a changed default;
- stamp or output file names (for example `.dubtitles.done`, `OUTPUT_SUFFIX`);
- `TEXT_VERSION` or `TRANSCRIBE_VERSION`;
- webhook routes or payloads;
- image tags.

A PR that changes any of these adds a `### Contract changes` section to its fragment, beside its
normal heading:

```markdown
### Added

- **New feature.** What it does.

### Contract changes

- Added env var `EXAMPLE_SETTING` (default `off`).
```

The fold always places `### Contract changes` first in the release section. When no fragment in the
release supplies one, it still writes the heading with the single line `- None.` so the section is
never omitted. A release without the section is not tagged.

A release folds the fragments and the current `[Unreleased]` entries into a dated
`## X.Y.Z - YYYY-MM-DD` section with `scripts/changelog_fold.py --version X.Y.Z --date YYYY-MM-DD`
(use `--dry-run` to preview it) and deletes the folded fragments. Unique file names mean two PRs never
touch the same file.
