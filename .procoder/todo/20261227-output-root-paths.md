# fix: a separate OUTPUT_ROOT is read and written at the right paths (#107)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: user approved the 0.5.x backlog batch (2026-12-27); full review because a wrong path can re-deliver an old subtitle and the scripts run unattended.
Owns: common.py, repair.py, dub_signs_merge.py, generate.py, mux.py, merge_pass.sh, gen_loop.sh, mine_glossary.py, glossary_acquire.py, recreate_srt.py, review_apply.py, review_status.py, tools/reapply_glossary.py, tools/reopen_for_signs.py, tools/recover_dub_srt.py, tools/timing_compare.py, their tests, docs/AGENT-GUIDE.md, docs/wiki/Reference.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-outroot (worktree, branch `fix/output-root-paths`, from origin/main 2938738d)

## Description

User decision (2026-12-27, recorded on issue #107): a separate `OUTPUT_ROOT` tree, outside a pooled filesystem, is supported. docs/wiki/Reference.md "Output root" still describes a pooled filesystem only; rewrite it to match.

Read the repo AGENTS.md first, then issue #107 and its comment. Several places still read or write `stem + suffix` beside the video while the writers use `common.out_for`.

Start by listing every such place on the current branch. The issue's list is from 2026-12-14: some may be fixed since, and newer code (the pending-delivery marker from #279, the deleted-sidecar handling from #280, the stage switches from #318) may have added more. For each, show whether it is wrong under a separate `OUTPUT_ROOT`; change only the wrong ones, through shared helpers. The `awaiting-regeneration` hold in `common.delivery_state` comes first. Also the comment's nit: the cross-filesystem copy in `mux.deliver_sidecar` keeps owner and mode.

Do not swap every raw path for `common.out_path`. Two different questions look alike: "is there a build?" (the output tree) and "has this episode already been subtitled?" (the delivered subtitle, which `mux.sidecar_target` puts beside the video). Getting the second wrong re-mines or re-transcribes a whole delivered library (`mine_glossary.py`, `generate._has_sidecar` and the skip checks). A path found under `OUTPUT_ROOT` must map back to the media path before the video and stamp are looked up (`merge_pass.sh` derives the stem from it). `review_apply.py` reads `conf.json` and writes `.srt`/`.ass` at raw paths; its `waiting_state` is the age guard `merge_pass.sh` relies on, so both must agree. Apply drops the stamp, and the stamp is how mux recognises its own earlier delivery: without care our own subtitle is renamed to `.bak` or left beside a second one.

With `OUTPUT_ROOT` empty (the default) behaviour stays exactly as it is. An install that already has files left beside the video from the old behaviour must still be handled safely: show what happens to them.

Gate before Result: `procoder check` 0 BLOCKING and `python -m pytest -q` with `.venv/bin` first on PATH. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [ ] Each reader or writer found is listed with its verdict; every wrong one is fixed with a test that fails on 2938738d.
- [ ] Under a separate `OUTPUT_ROOT`, a leftover built subtitle is held as awaiting regeneration and is not delivered after a version bump.
- [ ] With separate trees, a second sweep over a delivered library does no mining, transcription or repair.
- [ ] With separate trees, Apply on a delivered episode leaves exactly one current DubTitlerr subtitle and no `.bak` of our own file; a Bazarr or hand-made subtitle beside the video stays byte-identical or is kept as `.bak`.
- [ ] A leftover build is never delivered or silently deleted; `.ass` and `.srt`, and a custom `OUTPUT_SUFFIX`, are covered.
- [ ] An end-to-end test with `OUTPUT_ROOT` in a separate tree passes, and the existing tests pass with `OUTPUT_ROOT` empty.
- [ ] The docs describe a separate `OUTPUT_ROOT` tree as supported and no longer call #107 an open gap, a `changelog.d/` fragment is added, and `procoder check` and the full test suite pass.
