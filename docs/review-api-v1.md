# Review workspace API, version 1

This describes the API used by `/review`. Routes remain unversioned for compatibility;
this document versions their contract. Stems are opaque server-issued episode identifiers.
Clients must not construct paths or infer filesystem access from a stem.

## Authorization and response handling

Send `X-Api-Key: <token>` on every `/api/*` request except the open routes below.
Existing cookie authorization also remains supported by the Python handler. Missing/invalid
credentials return HTTP 401 with `{"error":"a token is required"}` unless `REVIEW_AUTH=off`
was explicitly configured. Tokens do not belong in URLs. All responses carry
`Cache-Control: no-store`.

The token is the only credential the server checks. An operator may additionally enable a
human login (`REVIEW_USERNAME` with `REVIEW_PASSWORD` or `REVIEW_PASSWORD_FILE`): a correct
username and password fetch the token from `POST /api/login`, and every other route still
takes the token exactly as before. **The password travels in clear text over plain HTTP.**
Use it only on a trusted LAN or behind TLS.

Routes that need no token (the explicit list `OPEN_ROUTES` in `review_server.py`, plus the
`/review` document and its assets): `GET /healthz`, `GET /api/auth-mode`, `POST /api/login`.

Except audio success and static assets, bodies are JSON. Existing mutation endpoints may
return HTTP 200 with an `error` field or per-item `errors`; clients must inspect the body
and must not treat HTTP 200 alone as a saved batch.

## Routes

| Method and path             | Request                                                                                                                                                                                                | Response                                                                                                                                                                                                                                                                                                                                                                                                      |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| GET `/review`, `/review/`   | None                                                                                                                                                                                                   | Inert HTML application; no authentication or private data                                                                                                                                                                                                                                                                                                                                                     |
| GET `/review/assets/<name>` | None                                                                                                                                                                                                   | Allow-listed static JS/CSS/font/SVG build asset                                                                                                                                                                                                                                                                                                                                                               |
| GET `/api/episodes`         | Optional `all=1` (or `include_empty=1`) adds every known episode, including ones with no queued repair, removal or review record; omitted/false keeps the default list and cost                        | `{"episodes":[Episode]}`                                                                                                                                                                                                                                                                                                                                                                                      |
| GET `/api/episode`          | Query `stem`; optional `all` (any non-empty value, including `0`, adds the guard-refusal backlog)                                                                                                      | `{"stem","name","entries":[Entry],"settled_elsewhere","removals":[RemovedLine],"stale_changes":[StaleChange],"lines":[ReviewLine],"review":EpisodeReview}`                                                                                                                                                                                                                                                    |
| GET `/api/shared`           | None                                                                                                                                                                                                   | `{"pairs":[SharedPair]}`                                                                                                                                                                                                                                                                                                                                                                                      |
| POST `/api/decide`          | `{"stem","decisions":[Decision]}`. The legacy single form `{"stem","index","verdict","text","note"}` is also accepted and answered as `{"saved":true,"verdict","show","queue_cleared"}` or `{"error"}` | `{"saved":number,"show":string,"errors":[],"queue_cleared":boolean}`; optional `warning`. Always these four keys, also when nothing was saved. An unknown episode, a show that cannot be resolved, or a store that could not be written answer `{"error":string}` (the last with `errors`) instead                                                                                                            |
| POST `/api/lines`           | `{"stem","decisions":[LineDecision]}` for non-queued spoken lines: `{"id","verdict","text","reason","note"}` where verdict is `accept`, `correct` or `remove`                                          | `{"saved":number,"errors":[{"id","error"}]}`; `error` when the show or store cannot be resolved. A queued line, stale ID or unusable correction is refused per item                                                                                                                                                                                                                                           |
| POST `/api/declare`         | `{"stem"}`                                                                                                                                                                                             | `{"declared":true,"status":"reviewed","review":EpisodeReview}`; blocked as `{"declared":false,"error":reason,"review":EpisodeReview}` while a queued line is open, a correction is not on screen, saved corrections or removals are not in the last Apply yet (apply saved decisions first), a stale saved change is not discarded yet, or the episode is already declared including one with no spoken lines |
| POST `/api/shared`          | `{"decisions":[SharedDecision]}`                                                                                                                                                                       | `{"saved":number,"errors":[]}`                                                                                                                                                                                                                                                                                                                                                                                |
| GET `/api/auth-mode`        | None                                                                                                                                                                                                   | `{"password_login":boolean}`: whether `POST /api/login` exists. Nothing else                                                                                                                                                                                                                                                                                                                                  |
| POST `/api/login`           | JSON `{"username","password"}`, `Content-Type: application/json`, at most 4 KiB                                                                                                                        | 200 `{"token"}`; 401 `{"error":"wrong username or password"}`; 404 when password login is not configured; 413/415 for a large body or another content type; 429 `{"error","retry_after"}` with a `Retry-After` header                                                                                                                                                                                         |
| POST `/api/restore`         | `{"stem","id"}` where `id` is a `RemovedLine.id` from `/api/episode`                                                                                                                                   | 200 `{"restored":true,"show":string,"id":string}`; an unknown episode, an id from another episode, or a stale/repeated id changes nothing and answers `{"error":string}` (with `restored:false` for no such removal)                                                                                                                                                                                          |
| POST `/api/discard`         | `{"stem","id"}` where `id` is a `StaleChange.id` from `/api/episode`                                                                                                                                   | 200 `{"discarded":true,"show":string,"id":string,"kind":string}`; an unknown episode, an id from another episode, or an active (not stale) id changes nothing and answers `{"discarded":false,"error":string}`                                                                                                                                                                                                |
| POST `/api/apply`           | `{"stem"}`                                                                                                                                                                                             | Existing apply report including `changed`, optional `restored`, `stamp_dropped`, `ass_dropped`, or `error`                                                                                                                                                                                                                                                                                                    |
| DELETE `/api/requests/<id>` | Admin only; `<id>` is a request id from `GET /api/requests`                                                                                                                                            | 200 `{"id","status":"removed","removed_by","removed_at",...}` with the full stored request; 400 malformed id; 404 unknown id; 409 when the request is running, done, failed or already removed; 401/403 without an admin credential                                                                                                                                                                           |
| GET `/api/audio`            | Query `stem`, `index`, `id`, optional `occurrence` and `line_start` (names the card to play)                                                                                                           | `audio/wav` on 200; JSON error otherwise                                                                                                                                                                                                                                                                                                                                                                      |
| GET `/healthz`              | None                                                                                                                                                                                                   | Unauthenticated `{"ok":true}` on 200, or `{"ok":false,"reasons":[]}` on 503                                                                                                                                                                                                                                                                                                                                   |

Unknown workspace assets return 404. A missing frontend build returns 503 with build
instructions. Static paths are restricted to the built index and flat asset directory.
The SPA document carries a same-origin Content Security Policy; no inline scripts or
external resources are needed.

## Data shapes

`Episode` contains `stem`, `name`, `show`, `season`, and numeric `pending`, `admitted`,
`refused`, `removed` and `restoring` counts, plus optional `review_status` (`reviewed`,
`partially_reviewed`, `unreviewed` or null). The list represents episodes with something to
show, not the full library: pending questions, a missing delivered sidecar, removed lines, a
pending restore, or a saved review record. `removed` and `restoring` do not raise `pending`,
`admitted` or `refused`. Counts can include repeated pairs that one shared decision settles.

`ReviewLine` describes one spoken dialogue card: `id` (the stable line ID from the local
record), `start`, `end`, `text` (the effective line on screen after saved verdicts),
`original_text`, `checked`, `queued` (an open queue question names this card), optional
`correction`, and `fits` (false when a saved correction cannot be shown on its card).
Signs and songs are not included.

`EpisodeReview` contains `status`, `line_count`, `checked_count`, `declared_reviewed`
(the record's declaration or null), `can_declare`, `blocked_reason` (why the declare
action is disabled), `declaration_dropped` and `declaration_dropped_reason`. Declaring marks
every line checked in the same write, after every saved correction and removal is covered by
the last Apply; a gap blocks with a reason naming the last Apply. Any later edit or pipeline
card change reconciles the record and drops the declaration, which the page shows until the
episode is declared again.

Apply writes a small record under `review_applies[episode_key]` in the show decision store:
`saved_changes` (the corrections and removals, each with its card identity, that it covered),
`cards_sha256`, `changes_sha256` and `applied_at`. Declaring compares the saved changes that
still match a card with the last Apply's `saved_changes`; an applied entry whose card no
longer exists is ignored, so discarding a stale change never needs to touch the Apply record.
A new or re-worded correction or removal, a revert to the original wording, or a later
decision that changes a card's effective text blocks until another Apply. A plain
pipeline card change drops the declaration but does not block declaring again when no saved
change differs. The decision store survives mux deleting the `.srt`, so a finished muxed
episode can still be declared. When no record exists (an older install), the on-disk `.srt`
is the fallback check. Declaring means the reviewer signed off and the last Apply covered
every saved correction and removal; in mux mode or before a queued rebuild/remux runs, it
does not claim the video already contains them.

`ReviewLine.queued` marks only the card an open queue entry names: when the entry records
`source_start`/`source_end` (repair does for newer rows) it is matched against the card's
source timing, not merely its text, so a second identical line elsewhere stays editable; a
legacy row with no timing names the first matching card. Removals and restores match by text
plus start/end window, and the Apply record hashes every card and expected change by time,
not just wording.

Verdicts made from the repair queue apply to their own episode; a shared verdict covers every
episode the shared list shows, and only an entry saved with no episode applies across the show. A correction,
removal or restore made from **Show all lines** is card-scoped: corrections are stored in their
own `card_rulings` list and removals in `removals`, keyed by episode, card timing and text, and
changing only that card occurrence — an identical line in the same episode or another episode
of the show keeps its text and card. A removal from **Show all lines** supersedes any earlier
card-scoped correction on that same card, so restoring it later shows the card's original text.
A removal from the repair queue hides the card but keeps that correction, so restoring the line
brings the correction back. Show-wide
readers (`lookup`, `corrected_text`, `forced_text`, `for_orig`, `undecided` and the export
counts) never read `card_rulings`; `ruling_for`/`ruling_for_card` resolve it only for the named
episode and timing, with priority over any show-wide verdict for that card, so a repair or mux
rebuild reapplies a card-scoped correction to its own card and never to a twin.

The default `/api/episodes` list omits episodes with nothing to review (no queued line,
removal, restore, missing sidecar or saved review record). `GET /api/episodes?all=1` adds
those known stems with zero counts so every card of every episode can be opened; the default
call keeps its original loop and per-file cost, and the page only asks for `all=1` when the
**Include episodes with nothing to review** toggle is on.

The local checked-lines record uses the `review_record.py` format unchanged and lives in
the per-show decision store (`DECISIONS_DIR/<Show>.json`) under
`review_records["<show>/<season>/<episode>"]`; `review_notices` carries the dropped-declaration
notice. The install peer secret is beside that directory in `review_install_secret`, never
inside the store. Nothing is published by these routes, and the exporter
(`tools/export_subtitles.py`) does not
read `review_records`, so a declaration made on the page is not published. The exporter builds
each public `<episode>.review.json` from the published subtitle and any earlier published
record; a scheduled export checks a line when its published text reads what the human verdict in
force says. The local record binds to the dialogue SRT hash (`ass_uncompressed_sha256` is
null).

`Entry` includes queue fields `stage`, `reason`, `original_text`, `proposed_text`, optional
`reference`, and derived fields:

- `index`: legacy queue offset, not a stable identity.
- `id`: opaque identity of the exact stage/reason/original/proposed question. Submit it
  unchanged alongside `index`. Resolved, replaced, already-decided, or orphaned questions
  are refused as stale. IDs do not encode a request authorization.
- `risk`: `words`, `substitution`, or `punctuation`.
- `offered`: allowed verdict strings for this question; enforce these on the server.
- `starts`: occurrence times in seconds, aligned with `context` occurrences.
- `context`: array of `{before:string[], after:string[]}`.
- `permanent`: legacy field indicating absence of a subtitle anchor.
- `avg_logprob` (optional): the ASR model's average log-probability for the card, when the
  repair stage recorded one. Passed through from the queue record; absent otherwise.

`Decision` contains `index`, `id`, `verdict`, and optional `text` and `note`. Verdict is
`accept`, `reject`, `correct`, or `force`, restricted by `offered`. A correction needs
visible text. A correction equal to the original is normalized to rejection by the
existing store. Legacy clients may omit `id`; they retain index-only semantics.

`RemovedLine` contains opaque stable `id` (names one stored removal, never a list
position), `text`, numeric `line_start` (and optional `line_end`), and optional `reason`
(`lyrics`, `unintelligible` or `not_speech`) and `note`. Restoring one adds no text verdict;
it records a pending restore that the next successful apply clears when it writes the line
back.

`StaleChange` contains opaque stable `id`, `kind` (`correction`, `removal` or `restore`),
the old `text`, `line_start` (and optional `line_end`), `saved_change` (the correction text,
removal description or restore), and optional `reason` and `note`. It lists every saved card
correction, removal or pending restore whose card no longer exists in the current conf.
Nothing is dropped automatically: declaring stays blocked while the list is non-empty,
and `POST /api/discard` removes exactly the named stale entry. Discarding never
changes the Apply record; an applied entry whose card is gone is ignored when declaring.

`SharedPair` contains opaque stable `id`, `show`, `original_text`, `proposed_text`,
`episodes`, `risk`, and `offered`. `pair` is a display order only. `SharedDecision`
contains `id`, `verdict`, and optional correction `text`. A shared decision writes one
entry for each episode and occurrence the list shows, and resolves those queue rows. No shared
audio endpoint exists.

Per-item save errors identify the item by `index` (episode saves) or `id` (shared saves);
`id` is `null` for a malformed item or a store failure, whose message names the show.
Re-fetch the authoritative list to determine which drafts remain open following partial
success; do not discard the whole draft batch on failure. A `text`, `note` or `reason` that is not
a string is a per-item error on `/api/decide`, `/api/shared` and `/api/lines`, as is a `/api/decide`
item for a timed queue row that matches no card.

## Password login

`POST /api/login` exists only when the operator configured it (otherwise 404, and
`/api/auth-mode` reports `false`). Both fields are compared in constant time on their UTF-8
bytes, always both, so a wrong username and a wrong password are indistinguishable. After
five consecutive failures from one client address within five minutes the address gets 429
with `Retry-After: 60` (the credentials are not compared during the lockout); a success
clears the count. The counter lives in memory, tracks a bounded number of addresses and
resets on restart. An empty configured username or password disables the login instead of
opening it. Neither the password nor which field was wrong is ever logged.

## Run requests

A queued run request is one `<id>.json` under the requests directory. `GET /api/requests` lists
pending, running, done, failed and removed requests; `POST /api/requests` is admin only. Removing
a pending request with `DELETE /api/requests/<id>` renames that file into `removed/` in one
operation; the worker's claim renames the same pending file to `.running` in one operation, so
whichever runs first wins and the other fails with 409 (removal) or FileNotFoundError (claim).
A removed request is kept with status `removed`, `removed_by`, `removed_at` and `finished_at`,
is pruned with done and failed requests after seven days, and writes one audit-log line naming
the request and the actor. A malformed id (anything but the `YYYYmmddTHHMMSS.ffffffZ-hex8` request id form) is refused with 400; a request that is running, done,
failed or already removed answers 409.

## Audio evidence

The server validates the entry identity and derives the card's time bounds from the
known episode, not from client-provided timestamps. `occurrence` is a zero-based index
into cards matching the original text; default 0. Clips include up to 1.5s context before
and after, capped at 20s. Longer cards are therefore truncated previews, not full-card
recordings. Only an English-tagged, non-commentary audio stream is selected.

The response is mono, 16 kHz PCM WAV. It requires no range requests or browser media
cookies: the frontend fetches with the token header and creates an in-memory blob URL.
Two extraction slots, a 10s probe timeout, and a 30s decode timeout bound resource use.
No preview file is persisted.

| HTTP status | Meaning                                                                                                                                                                                         |
| ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 400         | `invalid parameter: …` when `index` or `occurrence` is missing, not an integer or negative; `no playable card for this occurrence` when the index or occurrence does not point at a usable card |
| 401         | Authentication required                                                                                                                                                                         |
| 404         | Unknown episode, missing media, or evidence outside configured roots                                                                                                                            |
| 409         | Entry identity changed; reload before listening                                                                                                                                                 |
| 422         | No English dialogue audio track                                                                                                                                                                 |
| 429         | Both extraction slots busy; retry later                                                                                                                                                         |
| 502         | Probe/decode failed or timed out                                                                                                                                                                |

## Save versus apply

Saving writes decisions, not media. Applying is an explicit second action that rebuilds
subtitle sidecars and removes the completion stamp so the existing merge worker can
remux. It is not a synchronous mux or a new worker. Frontends should confirm this action
and must not imply that queued remux means remux has already completed.
