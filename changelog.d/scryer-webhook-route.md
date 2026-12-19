### Added

- **Scryer webhook receiver.** `POST /api/webhook/scryer` accepts Scryer's `import_complete` and `upgrade` notifications and queues Download/Upgrade requests through the same queue, validation, dedup and path confinement as Sonarr and Radarr. Scryer authenticates with `?token=` because its plugin cannot send headers; ignored Scryer events return 200 and log one line with the event type and reason.

### Fixed

- **Webhook receiver fail-closed handling.** Deeply nested JSON returns 400, Scryer overlong season/episode digit groups are ignored as missing episode numbers, unusable payload fields on any webhook route return 200 ignored, and failed queue writes return 500 queue unavailable; guard and queue-failure log lines name only the source and exception class.

### Contract changes

- Added `POST /api/webhook/scryer` for Scryer's webhook notification plugin, with hand-written fixtures under `tests/fixtures/webhooks/` and a public entry in the route-role table.
- Webhook payload handling changed on all three routes: unusable payloads return `200 ignored` (`unusable payload`), failed queue writes return `500` (`queue unavailable`), deeply nested JSON returns `400`, and those guard/queue failure log lines name only the source and exception class.
