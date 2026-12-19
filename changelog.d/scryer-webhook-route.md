### Added

- **Scryer webhook receiver.** `POST /api/webhook/scryer` accepts Scryer's `import_complete` and `upgrade` notifications and queues Download/Upgrade requests through the same queue, validation, dedup and path confinement as Sonarr and Radarr. Scryer authenticates with `?token=` because its plugin cannot send headers; ignored Scryer events return 200 and log one line with the event type and reason.

### Contract changes

- Added `POST /api/webhook/scryer` for Scryer's webhook notification plugin, with hand-written fixtures under `tests/fixtures/webhooks/` and a public entry in the route-role table.
