### Fixed

- **Publish never commits a killed export's temp file.** Before staging, `publish_subtitles.sh` removes only temp names our exporters and README renderer can leave anywhere in the subtitle checkout (including `manifest/` and the non-hidden `README.md.<random>.tmp` atomic-write name) and stages with a `*.tmp` / `.dubtitlerr-extract-*` exclusion as a second guard. Real published files and unrelated files are left untouched.
