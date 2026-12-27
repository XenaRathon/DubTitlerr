# Send review work on a downloaded subtitle back to the community (#325)

Status: open
Created: 2026-12-27
Epic: review-community-subtitles
Sprint: -

## Description

Corrections to a downloaded shared subtitle reach other users. Partial reviews are sent too: the shared copy records which lines a person has checked, so the next reviewer only does the rest, and it can be declared fully reviewed once none are left (user, 2026-12-27). Submission and publishing are #223 and #224, both required for 0.6.0. The shared format needs a checked-line record, so it is settled before the download and publishing pull requests (#271, #294) merge.

## Acceptance criteria

- [ ] Corrections and checked lines from a partial review can be submitted, and the next download shows which lines are already checked.
- [ ] A checked line changes only when a second, separate install submits the same change; one submission alone changes nothing on it.

## Evidence
