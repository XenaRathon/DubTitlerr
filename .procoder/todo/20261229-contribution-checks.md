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

The checks are built as `contribution_checks.py` and committed on `feat/contribution-checks` (not pushed): commits `24c9bd51`, `5b9b87b8`, `2ce091d2` and `56e07e40`, with `origin/main` merged in (`186504fa`, which brings #448's waiting-proposal changes to `review_record.py`) before the last of them. The fixes for the reviewer's REJECT on `cf957955` are `0309b07b` and `c7438b7d` (not pushed). Nothing calls it yet. Acceptance boxes are left for close.

### What changed

- `contribution_checks.py` (new): `check_contribution(submission, published) -> Verdict`. No network, service or writes.
- `tests/test_contribution_checks.py` (new): 191 cases, invented text only.
- `Dockerfile.builder`: module added to `COPY`.
- `docs/AGENT-GUIDE.md`: file map row.

### Reviewer findings on `cf957955`

The cause: the checks read the file with their own patterns while publishing what `pysubs2` reads. A file is now accepted only where what is written and what `pysubs2` reads are the same. Each fix has tests seen failing first.

- **F1:** every `.srt` timing line must be the one `pysubs2` writes for the times it read, and every cue body must be its text once `<i> <b> <u> <s>` are removed. An old `.srt` that fails this cannot be compared, so a replacement over a checked line refuses. Tests: `..._srt_timing_line_in_another_form...`, `..._through_its_timing_line`, `..._cannot_hide_a_change`.
- **F2:** section headings are found with `pysubs2`'s own pattern and must be exact known ones. Tests: `..._only_the_parser_sees...`.
- **F3:** bare domains and shortened links are matched after invisible characters are dropped and full-width forms folded; spaced tags refuse as `markup`. Tests: `..._disguised_or_bare_link...`.
- **F4:** past-end and end-before-start are checked on every shown event, signs included. Overlap, coverage and lines per minute stay on dialogue only. **The reviewer's full-screen-drawing probe is still accepted** (see Escalations).
- **Also found while fixing:** `pysubs2` silently dropped text before the first `.srt` cue; nested braces hid a link in a sign; hostile `.srt` took 179 s at 16 MiB and 94 s at 2 MiB of blank lines. All refused now; the `.srt` probes at 1 MiB finish within 1.5 s.

### What it checks

- **Envelope:** known fields only (a contributor cannot claim review state), `rights_confirmed` is `True`, safe episode key, positive duration, and `base_sha256` equal to what is published.
- **Format:** strict UTF-8; `.srt` timing lines exactly `HH:MM:SS,mmm --> HH:MM:SS,mmm`, `.ass` times exactly `H:MM:SS.cc`; `.srt` text reads as written (so no `{...}` tags or other markup); only known `.ass` section headers with one standard `Format:` line each, and no unread line in the styles or events sections; bounded sizes (`.srt` 1 MiB, `.ass` 128 MiB), line lengths and `.srt` whitespace runs; no embedded fonts or graphics.
- **Safety:** no control or text-direction characters in spoken lines, no link, domain or email address in anything visible or in the episode key, no local path in spoken lines or `.ass` headers. Aegisub editor sections are removed and the verdict says so.
- **Timing, per file:** no reversed or past-duration (+0.5 s) time in any shown event; dialogue has positive durations, order and no overlap, and meets the `publish_gate` minimums (last line at 90% of the episode, 6 lines a minute).
- **Human review:** a reviewed file is never replaced; nothing shown during a checked line may change in either format; a published format cannot be dropped; published state that does not verify refuses.

### Evidence, per criterion

1. **Passing new contribution:** `test_a_passing_new_contribution_is_unreviewed_and_ready_to_publish`.
2. **Refusals with reasons, never raises:** the envelope, format/safety, timing, parser-agreement and hostile-text tests, including a seeded run of 1,500 mutated `.srt` files that checks each accepted one against what `pysubs2` would write back.
3. **Human review kept:** the `replacing a published episode` tests.
4. **Rollback:** `test_replacing_an_unreviewed_file_names_what_it_replaces` and the stale-base test. The revert itself is the publisher's.
5. **Published corpus** (`XenaRathon/DubTitlerr-subtitles` at `3e916bd`, code at `c7438b7d`), each episode submitted as new: 1,792 of 1,811 accepted, 19 refused (1.05%). An episode can hit more than one rule.

   | Rule                                      | Episodes |
   | ----------------------------------------- | -------- |
   | `low_coverage`                            | 10       |
   | `too_few_cards`                           | 5        |
   | `link_or_email` (domains shown on screen) | 4        |
   | `bad_episode_key`                         | 4        |
   | `no_dialogue`                             | 1        |

   As a correction (every ninth episode, every line checked but one, that line edited): 200 of 200 accepted; the `.ass` edit applied in all, the `.srt` edit in 199. The new parsing rules refused no published file.

6. **Tests and gate:** `pytest tests/test_contribution_checks.py`: 191 passed. Full suite with `PYTEST_XDIST_AUTO_NUM_WORKERS=8`: 8463 passed, 1 skipped. `procoder check --paths-from` over the module and its tests: 0 blocking. Both need `../DubTitlerr/.venv/bin` on `PATH`.

### Escalations

**Product decisions the issue leaves open** (what the code does now):

- **Glossaries:** only subtitles are covered. The 2026-12-27 decision names subtitle contributions; the sharing design keeps glossary pull requests maintainer-reviewed.
- **Sync with the audio** is not checked, and for a new episode the duration is the contributor's claim. A small made-up episode can pass.
- **Links and domains on screen** are refused (4 published episodes: fansub credit and watermark sites, and a spoken `Digitama.com` in Digimon S01E14). The alternative for signs is spoken lines only, which lets an advert in a sign publish with no review.
- **A sign or drawing can cover the dialogue** in a new file: overlap is judged on dialogue only, because signs overlap it normally. Detecting covering needs rendering rules that nobody has decided on.
- **Strict form:** a hand-made `.srt` with `{\an8}`, one-digit hours or `.` before the milliseconds is refused. Loosening any of these needs a check that the parser and players still agree.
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
