# Checked-lines review records

DubTitlerr can publish which dialogue lines of an episode a person has checked. The
per-episode format lives beside the subtitle as `*.review.json`; the manifest keeps a
small pointer to it. This page documents the record format owned by `review_record.py`
(#326). Export, download and the review page wire it in separately (#294, #271, #270).

The record covers spoken dialogue lines only. ASS signs and songs remain outside the
checked set; they are roadmap work (#328).

## Where the record lives

A published record sits under the public `subtitles/` tree beside its episode, and the
manifest entry may point to it:

```json
"review": {
  "path": "subtitles/Maple Harbor Chronicles/Season 01/Maple Harbor Chronicles - S01E01.review.json",
  "sha256": "<sha256 of the record file bytes>"
}
```

The pointer is optional. A manifest entry with no `review` field is the legacy shape and
downloads as before; a malformed pointer is refused. Record paths are relative,
`subtitles/.../*.review.json`, with no traversal, absolute form, backslash, query,
fragment, control or Unicode format character (including bidi overrides), whitespace-only
segment or encoded traversal. The subtitle files themselves carry no hidden metadata.

## Record schema

Top-level fields are exact; unknown or missing fields are refused. All hashes are
lowercase SHA-256 hex.

| Field                  | Meaning                                                                                     |
| ---------------------- | ------------------------------------------------------------------------------------------- |
| `format`               | `"dubtitlerr-review-lines"`                                                                 |
| `version`              | `1`                                                                                         |
| `episode_key`          | public `show/season/episode_title` key, never a local path                                  |
| `subtitle`             | `{"ass_uncompressed_sha256": hex-or-null, "srt_sha256": hex-or-null}`, at least one present |
| `subtitle_fingerprint` | SHA-256 of the canonical JSON of `subtitle`                                                 |
| `lines_digest`         | SHA-256 of the ordered canonical tuples `(id, start_ms, end_ms, text_sha256)`               |
| `lines`                | ordered dialogue lines, shape below                                                         |
| `declared_reviewed`    | `null` or a valid declaration, shape below                                                  |
| `pending`              | array of first submissions waiting for a second distinct install                            |
| `supersedes`           | `null` or `{"record_sha256", "subtitle_fingerprint"}` naming the prior record               |

Each line is:

```json
{
  "id": "l_7Q2M4V6R8T0X2Z4B6D8F",
  "start_ms": 1000,
  "end_ms": 2500,
  "text_sha256": "<sha256 of canonical visible text>",
  "checked": true
}
```

`start_ms` and `end_ms` are integers with `0 <= start_ms <= end_ms`. Canonical visible
text strips ASS override tags (`{...}`), turns `\N`, `\n` and `\h` into spaces, collapses
whitespace runs and trims the ends. No per-line contributor, time, path or free-text note
exists. There is no `status` field: the manifest status is derived.

A declaration is:

```json
{
  "by": "<per-episode peer token>",
  "at": "2026-12-27T18:04:11Z",
  "lines_digest": "<current lines_digest>",
  "subtitle_fingerprint": "<current subtitle_fingerprint>"
}
```

It is valid only while both bindings match and every line is `checked: true`. Otherwise
validation drops it to `null` rather than trusting a stale claim. Declaring an episode
marks every line checked and writes the declaration in the same write; it is never
refused because lines were unchecked beforehand. A record with no lines cannot be
declared reviewed: `declare_reviewed()` refuses it, and a declaration on an empty record
is dropped on validation.

Validation is strict and bounded: records are limited to 1 MiB, 10,000 lines, 128
operations per proposal, 4,096 characters of proposed text and 64 levels of JSON nesting.
Malformed JSON, duplicate keys, non-finite numbers, wrong scalar types, booleans used as
integers, mismatched derived hashes and duplicate line IDs are refused. Unsafe episode
keys and record paths are refused too. `load_record()` and `dumps_record()` round-trip a
valid record.

Example (invented show and dialogue):

```json
{
  "format": "dubtitlerr-review-lines",
  "version": 1,
  "episode_key": "Maple Harbor Chronicles/Season 01/Maple Harbor Chronicles - S01E01",
  "subtitle": {
    "ass_uncompressed_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
    "srt_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  },
  "subtitle_fingerprint": "<derived>",
  "lines_digest": "<derived>",
  "lines": [
    {
      "id": "l_7Q2M4V6R8T0X2Z4B6D8F",
      "start_ms": 1000,
      "end_ms": 2500,
      "text_sha256": "<sha256 of 'The ferry leaves at dawn.'>",
      "checked": true
    },
    {
      "id": "l_9K1P3S5U7W9Y1A3C5E7G.1",
      "start_ms": 3000,
      "end_ms": 3600,
      "text_sha256": "<sha256 of 'Bring the lantern'>",
      "checked": true
    },
    {
      "id": "l_9K1P3S5U7W9Y1A3C5E7G.2",
      "start_ms": 3700,
      "end_ms": 4500,
      "text_sha256": "<sha256 of 'and the map.'>",
      "checked": false
    }
  ],
  "declared_reviewed": null,
  "pending": [],
  "supersedes": null
}
```

## Line identity

- A new record assigns each line a random 128-bit opaque ID: `l_` plus 26 characters of
  unpadded base32. The ID does not derive from text, order, timing or a local path, so it
  survives edits, reordering and re-downloads.
- Splitting line `L` into ordered parts gives deterministic children `L.1`, `L.2`, …; a
  split of `L.1` gives `L.1.1`, `L.1.2`. The parent is retired, and the children inherit
  its `checked` state.
- Moving words between two cards keeps both line IDs; only timing and text hashes change.
- Reconciliation against a new card list preserves the ID and checked state of every
  line whose `(start_ms, end_ms, text_sha256)` fingerprint is unchanged. Changed or new
  lines get fresh `l_` IDs and start unchecked. Reordering unchanged lines keeps their IDs.
- A legacy file with no record bootstraps deterministic `b_` IDs from the episode key,
  the 1-based ordinal and the line fingerprint, so independent installs opening the same
  legacy file derive the same IDs. Lines start unchecked; legacy status never invents
  per-line checks.
- Any card change changes `lines_digest` and drops `declared_reviewed` until someone
  redeclares.

## Pending proposals and two-install confirmation

A proposal is a list of operations, each carrying the base line content hash and its
result. Shapes (one per line for readability):

```text
edit       {"op": "edit", "line_id": "...", "from": {start_ms, end_ms, text_sha256}, "to": {start_ms, end_ms, text}}
split      {"op": "split", "line_id": "...", "from": {...}, "parts": [{id, start_ms, end_ms, text}, ...]}
move_words {"op": "move_words", "from_line_id": "...", "to_line_id": "...", "words": "...", "from": {before, after}, "to": {before, after}}
add        {"op": "add", "id": "...", "after_line_id": "...", "line": {start_ms, end_ms, text}}
remove     {"op": "remove", "line_id": "...", "from": {...}}
```

Split part IDs must be the deterministic `parent.1`, `parent.2` children; an added line
uses a fresh random `l_` ID with no `.` suffix, so it cannot collide with them.

`change_sha256` is the canonical hash of the proposal's base
(`lines_digest`, `subtitle_fingerprint`) plus its operations, so two installs submitting
the identical visible change compute the same value.

- A change touching no checked line publishes immediately after the normal checks, and
  keeps any unrelated pending proposals that are still live (see _Waiting proposals_).
- A change touching any checked line is held in `pending` with one confirmation; the
  checked line is untouched, so a first submission alone changes nothing.
- A second, different install peer submitting the identical `change_sha256` against the
  same base applies the whole proposal atomically: IDs are preserved, split children
  inherit checks, previously checked lines stay checked, the pending entry is removed and
  `declared_reviewed` is dropped because `lines_digest` changed.
- An `add` touches its anchor line: `after_line_id`, or the last line of the record when
  `after_line_id` is `null`. An add after a checked line, and any add on a fully reviewed
  episode, is held in `pending` until a second distinct peer confirms; an add after an
  unchecked line publishes immediately.
- The same peer twice does not confirm. A different change on the same checked line and
  base is refused while a live one waits. A proposal built on a stale base is refused and never
  partially applies.
- A stored pending entry whose base is no longer current can never be confirmed and does
  not block fresh submissions built on the current base. `prune_stale_pending(record)`
  returns the record with only current-base pending entries;
  `prune_stale_pending(record, at)` also drops those that are not live at `at`.

A pending entry has `id`, `change_sha256`, `base`, `line_ids` (sorted every touched ID;
for `add`, the new line and its explicit `after_line_id` anchor), `ops` and exactly one
`confirmations` entry `{"peer", "at"}`. Confirmation by a second peer applies
immediately rather than persisting two confirmations.

### Waiting proposals

A pending proposal never holds a line or the queue for ever.

- A proposal is live up to and including 30 days (`PENDING_TTL`) after its
  `confirmations[0].at`. After that it neither blocks another proposal nor can be
  confirmed.
- A proposal dated more than 5 minutes (`PENDING_CLOCK_SKEW`) ahead of the submission's
  `at` is treated the same way as an expired one.
- The next accepted submission drops proposals that are not live. Submitting an expired
  change again starts a new proposal with one confirmation; the same peer repeating a
  live one keeps its original date.
- One peer may have at most 16 proposals (`MAX_PEER_PENDING`) and 64 KiB
  (`MAX_PEER_PENDING_BYTES`, their canonical JSON added up) waiting per episode. Only
  live proposals on the current base count. A submission over either limit raises
  `PendingLimitError`. A peer at a limit can still confirm another peer's proposal.
- Proposals on an old base are kept until a change would take the record past 128
  pending entries or its file past 1 MiB, then dropped to make room.
- `at` is the clock these ages are measured against, so the publisher supplies it from
  its own clock, never from a contribution.
- Peer tokens are cheap to create, so the per-peer limits stop accidents, not a
  determined sender.

## Install peer token

Each install generates one random 256-bit install secret stored in its config volume,
never published. For each episode it derives:

```text
peer = base32(HMAC-SHA256(install_secret, "dubtitlerr-peer-v1\0" + episode_key))[:26]
```

The same install has one peer per episode and unrelated peers across episodes, so
contributions cannot be linked across episodes. Only the per-episode peer appears in a
declaration or confirmation; the secret, account names, hostnames, paths and emails never
do. Equality within one episode means the same install; a distinct peer confirms. This is
an anti-accident/honest-reviewer rule, not proof of two humans; the reinstall risk is
accepted.

## Derived manifest status and the replacement guard

Status has the existing three values and is derived only from the record:

- `reviewed`: a valid declaration and every line checked;
- `partially_reviewed`: at least one line checked;
- `unreviewed`: otherwise.

No new status values are added.

`check_loss()` reports every way a new record would lose checks or a declaration from the
prior record: a checked line removed, unchecked or changed under the same ID, or a
declaration dropped, or a checked/reviewed record replaced by an unreviewed one.
`guard_replacement(prior, new)` raises `CheckLossError` on those losses.

A change never silently loses checks: an unreviewed file never replaces a reviewed or
checked one. Only a genuinely confirmed change to a checked line (the second-install path)
may drop the declaration or lose a confirmed checked line, and callers pass
`confirmed_change=True` only for that path. Pipeline export and contributions must use the
guard before replacing a published subtitle.
