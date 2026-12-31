### Fixed

- **`compose.yaml` and Settings describe the stage switches and fansub font correctly.** `compose.yaml` now has commented lines for `VERIFY`, `REPAIR` and `DUB_FANSUB_LOOK`, and the help for **Match the fansub font** says it styles the dub dialogue, not the signs. Pulling a new image does not update your own `compose.yaml`. The 0.5.3 notes said `DUB_FANSUB_LOOK` can be set in Settings; Settings only shows it, so set it in `compose.yaml` (#339).
