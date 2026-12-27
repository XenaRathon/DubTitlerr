### Added

- **Fansub fonts are recognised by their real family name and carry their look.** A fansub dialogue font attached under an unrelated filename is now kept when the attached font's OpenType/TrueType `name` table family matches the style (including `.ttc` collections); a huge or damaged attachment is skipped without breaking the merge. When the fansub font is used, the merged `Dubtitles` style also carries its bold/italic flags and its font size scaled from the source script's `PlayResY` to the output canvas, clamped to a readable range; outline, shadow, colours and margins stay as before. Each episode logs the chosen font and why (`attached-by-filename`, `attached-by-family`, `safe set`, or `fallback`).

### Contract changes

- Added env var `DUB_FANSUB_LOOK` (default on); `0` keeps the default `Dubtitles` look while still choosing the fansub font. `DUB_FANSUB_FONT=0` still disables all fansub font and look reuse.
