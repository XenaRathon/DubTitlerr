# fix: mining, mux and repair skip recycle and other hidden folders (#521)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: mine_glossary.py, glossary_acquire.py, mux.py, repair.py, merge_pass.sh, gen_loop.sh, common.py, data/, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-521, branch fix/skip-recycle-folders. Issue #521 and your walker findings in 20270101-hash-show-record. One shared rule, used by every library walk (and the find calls in the shell scripts): skip a folder whose name starts with a dot and has no {tvdb-<digits>} tag, and known recycle/system folders that are not dot-named (#recycle, @eaDir, $RECYCLE.BIN). Real shows such as '.hack ... {tvdb-N}' and '#... {tvdb-N}' are still processed. Reuse what main has for extras pruning; check whether the generate step walks too. The mux backup pruning that acts on the program's own hidden backup files must keep working. An explicitly named file or show is still processed as asked.

## Acceptance criteria

- [ ] No walk mines, muxes or repairs a video or sidecar inside a recycle or untagged hidden folder; a test per walker fails without the change.
- [ ] Tagged dot and # shows are still processed, and backup pruning still works.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence
