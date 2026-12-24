### Fixed

- **Hosted speech stops re-billing an episode that keeps failing.** `generate.py` counts consecutive hosted-provider failures per episode, keyed by the video (size and mtime) and the speech settings (provider/model, prompt, audio filter, compute/beam and API key variable name). After three failures that may have billed, the episode is skipped on later sweeps, the transcribe stage detail on the Status dashboard says it is paused and names the `<stem>.dubtitles.crash.json` to delete to retry, and any changed video or speech setting starts the count over. A hosted result whose provider reports no cost (`cost_usd=None`) also counts as billed unless the episode fell back to local transcription; an explicit `0.0` cost does not. Spending-limit refusals and unreachable-service or pre-request failures that billed nothing do not count as strikes. Local transcription behaviour is unchanged.

### Contract changes

- `<stem>.dubtitles.crash.json` gains `consecutive_failures` and `retry_key` for hosted-provider failures; deleting the crash record clears the hosted retry cap.
