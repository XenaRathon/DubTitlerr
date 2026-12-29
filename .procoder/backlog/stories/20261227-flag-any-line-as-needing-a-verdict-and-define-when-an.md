# Flag any line as needing a verdict and define when an episode is fully reviewed (#270)

Status: open
Created: 2026-12-27
Epic: review-every-line
Sprint: 018-0-6-0-step-1-measure-name-accuracy-show-all-lines-checked

## Description

A reviewer can open every card of an episode, not only the ones repair queued, and give any of them a verdict. Finished criteria (user, 2026-12-27): once no queued line is open, the reviewer presses a button declaring the episode fully reviewed and corrected, and confirms it in a popup. Without that declaration a published episode is at most "partially reviewed".

## Acceptance criteria

- [ ] Any card of an episode can be given a verdict from the review page, and the next apply uses it.
- [ ] The declare button is available only when no queued line is open and every correction is on screen, and asks for confirmation before it records anything.
- [ ] A declared episode is marked fully reviewed when shared; any other is not.
- [ ] The declaration is dropped if the pipeline later changes any card (new transcription, repair or glossary pass).

## Evidence
