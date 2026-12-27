# feat(review): undo a removed line on the review page (#251)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: user approved the 0.5.x backlog batch (2026-12-27); full review because it changes stored review decisions and may add an authenticated route.
Owns: review_server.py, review_apply.py, review_auth.py, decisions.py, web/, their tests, docs/wiki/How-To-Guides.md, docs/wiki/Reference.md, docs/review-api-v1.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-undo (worktree, branch `feat/undo-removed-line`, from origin/main after #107 merged)

## Description

Read the repo AGENTS.md first, then issues #251 and #234. A line removed with the `remove` verdict can only be restored through the API. Add a way on the review page to list an episode's removed lines and restore one; the restored line returns on the next apply. Removals live in the `removals` list described in docs/wiki/Reference.md; `decisions.py` already restores a line when a removal is replaced, but that happens only inside `record()`, which stores a new verdict that changes what ships; a restore must add no text verdict the user did not choose.

Two traps: `review_apply.apply_episode` writes nothing when no card counts as changed, so simply deleting the only removal never brings the line back; and `review_server.handle_index` skips an episode with no open lines, so one whose only activity is a removal cannot be found.

The same text can be removed at two times in one episode: restoring one leaves the other removed. Restoring needs the same role that removing needs (`user`, as `POST /api/decide`). A restore names one removal by a stable identifier, not a list position, and writes under the same locks as other decisions. Keep the page's existing components, layout and theme; it must work at 390 px and 1440 px, and by keyboard.

Gate before Result: `procoder check` 0 BLOCKING; `python -m pytest -q` with `.venv/bin` first on PATH; in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`, plus a browser test for the new control. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [ ] Removed lines of an episode are listed on the review page and one can be restored there; tests are written first and shown failing.
- [ ] After a restore, the next apply puts that line back and leaves other removals in place, including the same text at another time.
- [ ] Remove the only removed line, apply, deliver, restore, apply: the line is back, the stamp is dropped and a rebuild is queued. A pending restore survives a server restart and a failed Apply.
- [ ] After a reload, an episode whose only activity is a removal can be found, opened and restored, without raising the pending counts.
- [ ] Signed out is refused, a `user` session succeeds, a session request without the CSRF header gets 403, and an unknown episode or another episode's removal is refused; a stale or repeated restore changes nothing.
- [ ] A browser test covers the control at mobile and desktop widths; user docs and a `changelog.d/` fragment are added; gate and suites pass.

## Evidence
