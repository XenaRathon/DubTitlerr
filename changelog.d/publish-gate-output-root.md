### Fixed

- `publish_gate.artifact_names` now checks paths under `OUTPUT_ROOT` via `common.out_path` before falling back to paths beside the video, so the command-line audit (`load_cues`) finds built subtitles when `OUTPUT_ROOT` is separate from `MEDIA_ROOT` (#331).
