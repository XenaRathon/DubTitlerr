# feat: automatic contribution checks (#224)

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: contribution_checks.py (new), tests/test_contribution_checks.py (new), Dockerfile.builder, docs/AGENT-GUIDE.md (file map row), this file (Result only)
Review: full
Route: none

## Description

Checkout `DubTitlerr-b224`, branch `feat/contribution-checks`. GitHub issue #224 and its decision comment of 2026-12-27: subtitle contributions, new files and corrections alike, publish automatically once they pass the checks; the contributor confirms they may share the file.

Build the checks as a standalone module with no network and no service, for the submission service (#223) and the publisher to call later. It takes a submission and what is published for that episode, and returns a verdict. It writes nothing. Reuse `review_record.py` for the record, status and replacement guard. A product decision the issue leaves open is listed under Result, not decided.

## Acceptance criteria

- [ ] A passing new contribution is accepted as `unreviewed` with no manual step: the verdict carries the files, record, status and content hash a publisher needs.
- [ ] A failing format, safety or timing check refuses the contribution with a code and a reason; hostile input never raises.
- [ ] A contribution never replaces a reviewed file, nor changes what is on screen during a checked line; published state that cannot be verified refuses.
- [ ] An accepted replacement names the version it replaces (content and record hashes), so the publisher can roll it back from history; a stale base is refused.
- [ ] The checks are run over the published subtitle repository and the refusal rate per rule is reported.
- [ ] Tests written first; the test suite and `procoder check` have no blocking finding.

## Evidence

## Result

The checks are built as `contribution_checks.py` and committed on `feat/contribution-checks` (not pushed): commits `24c9bd51`, `5b9b87b8`, `2ce091d2` and `56e07e40`, with `origin/main` merged in (`186504fa`, which brings #448's waiting-proposal changes to `review_record.py`) before the last of them. Nothing calls it yet. Acceptance boxes are left for close.

### What changed

- `contribution_checks.py` (new): `check_contribution(submission, published) -> Verdict`. No network, service or writes.
- `tests/test_contribution_checks.py` (new): 132 cases, invented text only.
- `Dockerfile.builder`: module added to `COPY`.
- `docs/AGENT-GUIDE.md`: file map row.

### What it checks

- **Envelope:** known fields only (a contributor cannot claim review state), `rights_confirmed` is `True`, safe episode key, positive duration, and `base_sha256` equal to what is published.
- **Format:** strict UTF-8, readable `.ass`/`.srt` with no cue silently dropped, only the known `.ass` section headers with one standard `Format:` line each, only `<i> <b> <u> <s>` markup in `.srt`, bounded line lengths and file sizes, no embedded fonts or graphics.
- **Safety:** no control or text-direction characters in spoken lines, no link or email address in anything visible or in the episode key, no local path in spoken lines or `.ass` headers. Aegisub editor sections are removed and the verdict says so.
- **Timing, per file:** positive durations, order, no overlap, nothing past the duration (+0.5 s), and the existing `publish_gate` minimums (last line at 90% of the episode, 6 lines a minute).
- **Human review:** a reviewed file is never replaced; nothing shown during a checked line may change in either format; a published format cannot be dropped; published state that does not verify refuses.

### Evidence, per criterion

1. **Passing new contribution:** `test_a_passing_new_contribution_is_unreviewed_and_ready_to_publish`.
2. **Refusals with reasons, never raises:** the envelope, format/safety, timing and hostile-text tests. Review of the first version found two ways to hang it (quadratic regexes: 23 s on 100k characters) and two ways to change a checked line unseen (`pysubs2` ignores `Format:` and drops `.srt` tags); each has a test. A last review found that a near-miss header such as `[V4+ Styles] x` skipped the `Format:` check; fixed in `56e07e40`, with its tests.
3. **Human review kept:** the `replacing a published episode` tests.
4. **Rollback:** `test_replacing_an_unreviewed_file_names_what_it_replaces` and the stale-base test. The revert itself is the publisher's.
5. **Published corpus** (`XenaRathon/DubTitlerr-subtitles` at `3e916bd`, code at `56e07e40`), each episode submitted as new: 1,794 of 1,811 accepted, 17 refused (0.94%). 515 had editor sections removed. An episode can hit more than one rule.

   | Rule                                 | Episodes |
   | ------------------------------------ | -------- |
   | `low_coverage` (`.ass` 10, `.srt` 1) | 10       |
   | `too_few_cards` (`.ass`)             | 5        |
   | `bad_episode_key`                    | 4        |
   | `link_or_email` (`.ass` signs)       | 2        |
   | `no_dialogue` (`.ass`)               | 1        |

   As a correction (every line checked but one, that line edited): 192 of 192 accepted; the `.ass` edit applied in all, the `.srt` edit in 144. The slowest of the 16 runs on the largest files took 10 s.

6. **Tests and gate:** tests written first and seen failing. Full suite with `PYTEST_XDIST_AUTO_NUM_WORKERS=8`: 8404 passed, 1 skipped. `procoder check --paths-from` over the changed files: 0 blocking. Both need `../DubTitlerr/.venv/bin` on `PATH`; without it three `publish_backfill` tests in `tests/test_export_subtitles.py` fail here.

### Escalations

**Product decisions the issue leaves open** (what the code does now):

- **Glossaries:** only subtitles are covered. The 2026-12-27 decision names subtitle contributions; the sharing design keeps glossary pull requests maintainer-reviewed.
- **Sync with the audio** is not checked, and for a new episode the duration is the contributor's claim. A small made-up episode can pass.
- **Links in signs** are refused (2 published episodes). The alternative is spoken lines only, which lets an advert in a sign publish with no review.
- **No maximum cue duration:** about 8% of published files have a cue over 7.5 s.
- **A correction to a partially reviewed file** publishes as `partially_reviewed`, following the format design; the issue says "unreviewed".
- **Thresholds:** 0.5 s past the end, 90% coverage, 6 lines a minute.

**Outside `Owns:`**

- **Published `.ass` files look broken** (dialogue stops early or is missing while the `.srt` is complete): Vending Machine S01E04, S02E08; One Pace S13E02, S13E08, S14E11, S19E04, S36E28; JoJo (2012) S01E17; Digimon S01E22; One Piece S23E03. Digimon S01E10 stops at 79% in both, so that one may be a false refusal.
- **Local paths are already public:** the published `.ass` files carry Aegisub `Video File` / `Audio File` lines with paths from the source subtitle authors.
- **Four JoJo specials with `#` in the title** cannot have a record path (`review_record.is_safe_record_path`), so they can never receive a contribution.
- **Download limit:** published `.ass` files reach 112 MiB uncompressed (12 exceed 32 MiB). The unmerged download (#271) refuses over 32 MiB; this module accepts up to 128 MiB.

**For #223 and the publisher**

- `published=None` must mean verified absent. Look keys up ignoring case and Unicode form, or a near-duplicate key bypasses the review guard.
- Send `reviewed` and `needs_second_install` refusals to `review_record.submit_proposal`. It does not update the record's `subtitle` hashes, and this module refuses a record whose hashes do not match the files. An accepted replacement makes pending proposals stale.
- It is Python with `pysubs2`, and the relay is a Cloudflare Worker, so it has to run in the publisher or CI.
- **Access:** `with-secret GH_TOKEN=GITHUB_PAT` returned 403 for this seat. I read #224, #223 and #81 and cloned the subtitles repository anonymously; all are public.
