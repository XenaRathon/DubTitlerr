### Added

- **Monthly spending limit for hosted speech services.** `ASR_MONTHLY_LIMIT_USD` is editable in Settings (default $5.00; set 0 to turn it off). Every hosted provider request, including the setup test clip, retries and failed requests that may be billed, reserves its estimated cost in a persistent, lock-protected monthly ledger under `CONFIG_DIR` before it is sent; a request that would take the month's estimated spend over the limit is refused. A successful result replaces its reservation with the provider's reported `cost_usd` when known. A provider with no known price is refused while the limit is on and the error says to set `ASR_MONTHLY_LIMIT_USD=0` to use it. Before a sweep the builder logs the estimated cost and how many episodes fit under the limit. Local faster-whisper/turbo and audio.cpp paths do not use the ledger.

### Contract changes

- New editable setting `ASR_MONTHLY_LIMIT_USD` (float, default 5.0, minimum 0, scope `gen`, applies `next_show`).
