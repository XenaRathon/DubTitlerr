### Added

- **Scryer webhook receiver.** `POST /api/webhook/scryer` accepts Scryer's `import_complete` and `upgrade` notifications and queues Download/Upgrade requests through the same queue, validation, dedup and path confinement as Sonarr and Radarr. Scryer authenticates with `?token=` because its plugin cannot send headers; ignored Scryer events return 200 and log one line with the event type and reason.

### Fixed

- **Webhook receiver fail-closed handling.** Deeply nested JSON returns 400, overlong episode digit runs are ignored as missing episode numbers, and unusable payload fields on any webhook route return 200 ignored with one log line naming only the source and exception class.

### Contract changes

- Added `POST /api/webhook/scryer` for Scryer's webhook notification plugin, with hand-written fixtures under `tests/fixtures/webhooks/` and a public entry in the route-role table.
